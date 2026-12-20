"""Container probes without importing the application or initializing its DB."""
import json
import os
import socket
import sys
from urllib.request import ProxyHandler, build_opener


def main():
    target = sys.argv[1]
    if target == 'worker':
        from celery import Celery

        app = Celery('healthcheck', broker=os.environ['CELERY_BROKER_URL'])
        node = f"{os.environ['CELERY_WORKER_NAME']}@{socket.gethostname()}"
        try:
            replies = app.control.ping(destination=[node], timeout=5)
            if not any(reply.get(node, {}).get('ok') == 'pong' for reply in replies):
                raise RuntimeError(f'No pong from {node}')
        finally:
            app.close()
    else:
        if target == 'api':
            port = os.environ.get('PROJECT_PORT', '8000')
            url = f'http://127.0.0.1:{port}/health/live'
        elif target == 'flower':
            url = 'http://127.0.0.1:5555/healthcheck'
        else:
            raise ValueError(f'Unknown probe: {target}')
        opener = build_opener(ProxyHandler({}))
        with opener.open(url, timeout=5) as response:
            if response.status != 200:
                raise RuntimeError(f'Unexpected health status: {response.status}')
            if target == 'api':
                payload = json.load(response)
                if payload.get('service') != 'o3go' or payload.get('status') != 'ok':
                    raise RuntimeError('Unexpected health response')


if __name__ == '__main__':
    main()
