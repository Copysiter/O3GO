"""Isolated endpoint tests: no application startup, credentials, DB or broker.

Compile the real endpoint function bodies with injected dependencies so importing
models/logger cannot connect to external services or mutate local log files.
"""
import ast
import asyncio
from pathlib import Path
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock

from starlette.concurrency import run_in_threadpool

ROOT = Path(__file__).resolve().parents[1]


def load_function(path, name, namespace):
    tree = ast.parse((ROOT / path).read_text(encoding='utf-8-sig'))
    node = next(n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    node.decorator_list = []
    node.args.defaults = []
    node.args.kw_defaults = [None] * len(node.args.kwonlyargs)
    module = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), node], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), str(path), 'exec'), namespace)
    return namespace[name]


class PublicationTests(unittest.IsolatedAsyncioTestCase):
    def namespace(self):
        return {
            'run_in_threadpool': run_in_threadpool,
            'logger': Mock(),
            'E': SimpleNamespace(TASK=SimpleNamespace(PUBLISH=SimpleNamespace(ERROR='error', SUCCESS='success'))),
        }

    async def test_webhook_waits_for_publish_without_blocking_event_loop(self):
        started = threading.Event()
        release = threading.Event()
        threads = []

        def delay(payload):
            threads.append(threading.get_ident())
            self.assertEqual(payload, {'device_id': 'example'})
            started.set()
            if not release.wait(3):
                raise TimeoutError('Test did not release publisher')
            return SimpleNamespace(task_id='task-1')

        ns = self.namespace()
        ns['webhook_handler'] = SimpleNamespace(delay=delay)
        endpoint = load_function('src/api/ext/v1/endpoints/webhook.py', 'webhook', ns)
        request = asyncio.create_task(endpoint(SimpleNamespace(model_dump=lambda: {'device_id': 'example'}), None))
        try:
            for _ in range(100):
                if started.is_set():
                    break
                await asyncio.sleep(.01)
            self.assertTrue(started.is_set())
            self.assertFalse(request.done())
            self.assertNotEqual(threads[0], threading.get_ident())
            ns['logger'].info.assert_not_called()
        finally:
            release.set()
        self.assertEqual(await request, {'task_id': 'task-1'})

    async def test_webhook_publish_error_is_not_swallowed(self):
        ns = self.namespace()
        ns['webhook_handler'] = SimpleNamespace(delay=Mock(side_effect=RuntimeError('broker unavailable')))
        endpoint = load_function('src/api/ext/v1/endpoints/webhook.py', 'webhook', ns)
        with self.assertRaisesRegex(RuntimeError, 'broker unavailable'):
            await endpoint(SimpleNamespace(model_dump=lambda: {}), None)
        ns['logger'].exception.assert_called_once()
        ns['logger'].info.assert_not_called()

    async def test_analytics_publishes_in_thread_and_preserves_arguments(self):
        item = SimpleNamespace(id=12, period='today')
        ns = self.namespace()
        ns['crud'] = SimpleNamespace(analytics=SimpleNamespace(create=AsyncMock(return_value=item)))
        calls = []

        def delay(*args):
            calls.append((threading.get_ident(), args))
            return SimpleNamespace(id='analytics-task')

        ns['analytics_handler'] = SimpleNamespace(delay=delay)
        endpoint = load_function('src/api/v1/endpoints/analytics.py', 'run_analytics', ns)
        result = await endpoint(db=object(), data=SimpleNamespace(period='today', filters=[]), current_user=SimpleNamespace(id=7))
        self.assertIs(result, item)
        self.assertEqual(calls[0][1], (12, [], 7, 'today'))
        self.assertNotEqual(calls[0][0], threading.get_ident())

    async def test_analytics_publish_error_is_not_swallowed(self):
        ns = self.namespace()
        ns['crud'] = SimpleNamespace(analytics=SimpleNamespace(create=AsyncMock(return_value=SimpleNamespace(id=12, period='today'))))
        ns['analytics_handler'] = SimpleNamespace(delay=Mock(side_effect=RuntimeError('broker unavailable')))
        endpoint = load_function('src/api/v1/endpoints/analytics.py', 'run_analytics', ns)
        with self.assertRaisesRegex(RuntimeError, 'broker unavailable'):
            await endpoint(db=object(), data=SimpleNamespace(period='today', filters=[]), current_user=SimpleNamespace(id=7))
        ns['logger'].info.assert_not_called()


if __name__ == '__main__':
    unittest.main()
