import time
import asyncio

from datetime import datetime, date, timedelta
from typing import Any, Optional, Tuple, Union
from celery import Celery, signals
from kombu import Exchange, Queue
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import update

from core.config import settings
from core.logger import logger, E
from db.session import async_session, engine
from services.export.employee_analytics import generate_analytics_files
from services.export.report_rows import build_report_rows

import models
import schemas
import crud


celery = Celery(__name__)
celery.conf.broker_url = settings.CELERY_BROKER_URL
celery.conf.result_backend = settings.CELERY_RESULT_BACKEND
celery.conf.broker_connection_retry_on_startup = True
celery.conf.worker_hijack_root_logger = False
celery.conf.worker_redirect_stdouts = False
# Separate exchanges also isolate us from old bindings on the default
# 'celery' exchange left in Redis by previous deployments.
celery.conf.task_queues = (
    Queue('webhooks', Exchange('o3go.webhooks', type='direct'), routing_key='webhooks'),
    Queue('analytics', Exchange('o3go.analytics', type='direct'), routing_key='analytics'),
)
celery.conf.task_routes = {
    'webhook': {
        'queue': 'webhooks', 'exchange': 'o3go.webhooks', 'routing_key': 'webhooks',
    },
    'analytics': {
        'queue': 'analytics', 'exchange': 'o3go.analytics', 'routing_key': 'analytics',
    },
    # The demo/sleep task must not occupy webhook processes.
    'create_task': {
        'queue': 'analytics', 'exchange': 'o3go.analytics', 'routing_key': 'analytics',
    },
}


@signals.worker_process_init.connect
def reset_db_pool_after_fork(**kwargs):
    # Never reuse connections inherited from the worker parent process.
    # close=False replaces the pool without touching the parent's connections.
    engine.sync_engine.dispose(close=False)


@signals.setup_logging.connect
def preserve_logging_config(**kwargs):
    # core.logger already called setup_logger(); do not overwrite it in Celery.
    pass


def _flat_filters(filters: Optional[Union[list, dict]]):
    if isinstance(filters, dict):
        filters = [filters]
    for item in filters or []:
        if not isinstance(item, dict):
            continue
        for key in ('filters', 'or'):
            nested = item.get(key)
            if nested:
                yield from _flat_filters(nested)
                break
        else:
            yield item


def _filter_date(value: Any) -> Optional[date]:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not value:
        return None
    text = str(value).strip()
    try:
        return datetime.fromisoformat(text.replace('Z', '+00:00')).date()
    except ValueError:
        pass
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _as_datetime(day: Optional[date]) -> Optional[datetime]:
    if day is None:
        return None
    return datetime.combine(day, datetime.min.time())


def resolve_analytics_period(
    filters: Optional[Union[list, dict]],
) -> Tuple[Optional[datetime], Optional[datetime], Optional[int]]:
    """Return inclusive start, exclusive end and duration in days."""
    date_from = None
    date_to = None
    period_result = None

    for item in _flat_filters(filters):
        field = item.get('field')
        operator = item.get('operator')
        value = item.get('value')

        if field == 'period' and value:
            text = str(value)
            if text.endswith('d') and text[:-1].isdigit():
                days = max(int(text[:-1]), 1)
                if int(text[:-1]) > 0:
                    start = date.today() - timedelta(days=days)
                    end = date.today()
                else:
                    start = date.today()
                    end = start + timedelta(days=1)
                period_result = (_as_datetime(start), _as_datetime(end), days)
                continue

        if field != 'date':
            continue

        parsed = _filter_date(value)
        if not parsed:
            continue
        if operator == 'eq':
            date_from = parsed
            date_to = parsed + timedelta(days=1)
        elif operator == 'gte':
            date_from = parsed
        elif operator == 'gt':
            date_from = parsed + timedelta(days=1)
        elif operator == 'lt':
            date_to = parsed
        elif operator == 'lte':
            date_to = parsed + timedelta(days=1)

    if date_from and date_to:
        days = max((date_to - date_from).days, 1)
        return _as_datetime(date_from), _as_datetime(date_to), days
    if period_result:
        return period_result
    return _as_datetime(date_from), _as_datetime(date_to), None


@celery.task(name="create_task")
def create_task(task_type):
    time.sleep(int(task_type) * 10)
    return True


async def get_device(
    db: AsyncSession, ext_id: str = None,
    root: bool = None, operator: str = None, api_key: str = None
) -> models.Device:
    device = await crud.device.get_by_ext_id(db, ext_id=ext_id)
    if not device:
        device = await crud.device.create(
            db, obj_in={'ext_id': ext_id}, commit=False
        )

    obj_in = {}
    if root is not None:
        obj_in['root'] = root
    if operator is not None:
        obj_in['operator'] = operator
    if api_key is not None:
        obj_in['api_key'] = api_key

    device = await crud.device.update(
        db=db, db_obj=device, obj_in=obj_in, commit=False
    )

    return device


async def get_service(db: AsyncSession, alias: str = None) -> models.Service:
    service = await crud.service.get_by_alias(db, alias=alias)
    if not service:
        service = await crud.service.create(
            db, obj_in={'alias': alias}, commit=False
        )

    return service


async def get_report(
    db: AsyncSession, status: str, api_key: str,
    device_id: int, service_id: int,
) -> models.Report:
    today = date.today()
    report = await crud.report.get_by(
        db=db, api_key=api_key, device_id=device_id,
        service_id=service_id, date=today
    )
    if not report:
        report = await crud.report.create(db, obj_in={
            'api_key': api_key,
            'device_id': device_id,
            'service_id': service_id
        }, commit=False)

    obj_in = {f'{status}_count': getattr(report, f'{status}_count') + 1}
    if status == 'code':
        obj_in.update({'ts_1': datetime.utcnow()})

    report = await crud.report.update(
        db=db, db_obj=report, obj_in=obj_in, commit=False
    )

    return report


async def get_proxy(
    db: AsyncSession, url: str,
    status: str, api_key: str = None
) -> models.Proxy:
    proxy = await crud.proxy.get_by_url(db, url=url)
    if not proxy:
        proxy = await crud.proxy.create(
            db, obj_in={'url': url}, commit=False
        )
    api_keys = list(proxy.api_keys)
    if api_key and api_key not in api_keys:
        api_keys.append(api_key)
    obj_in = {
        f'{status}_count': getattr(proxy, f'{status}_count') + 1,
        'api_keys': api_keys
    }
    if status == 'good':
        obj_in.update({'ts_1': datetime.utcnow()})
    proxy.api_keys = []

    proxy = await crud.proxy.update(
        db=db, db_obj=proxy, obj_in=obj_in, commit=False
    )

    return proxy


async def get_number(
    db, number: str, setting_group_id: int, api_key: str, proxy: str,
    device_ext_id: str, service_alias: str,
    info_1: str, info_2: str, info_3: str,
    info_4: str, info_5: str, info_6: str,
) -> models.Number:
    number_ = await crud.number.get_by_number(db, number=number)

    if not number_:
        number_ = await crud.number.create(db=db, obj_in={
            'number': number,
            'setting_group_id': setting_group_id,
            'service_alias': service_alias,
            'api_key': api_key,
            'proxy': proxy,
            'device_ext_id': device_ext_id,
            'info_1': info_1,
            'info_2': info_2,
            'info_3': info_3,
            'info_4': info_4,
            'info_5': info_5,
            'info_6': info_6
        }, commit=False)
    else:
        number_ = await crud.number.update(
            db=db, db_obj=number_, obj_in={
                'number': number,
                'setting_group_id': setting_group_id,
                'service_alias': service_alias,
                'api_key': api_key,
                'proxy': proxy,
                'device_ext_id': device_ext_id,
                'info_1': info_1,
                'info_2': info_2,
                'info_3': info_3,
                'info_4': info_4,
                'info_5': info_5,
                'info_6': 'updated'
            }, commit=False
        )

    return number_


async def update_report_info(
    db, device_id: int, api_key: str,
    info_1: str = None, info_2: str = None, info_3: str = None
) -> None:
    values = {}
    if info_1:
        values['info_1'] = info_1
    if info_2:
        values['info_2'] = info_2
    if info_3:
        values['info_3'] = info_3
    statement = (
        update(models.Report).
        where(
            (models.Report.device_id == device_id) &
            (models.Report.api_key == api_key)
        ).
        values(**values)
    )
    await db.execute(statement)


async def event_handler(data: schemas.WebhookRequest):
    async with async_session() as db:
        try:
            api_key = data.get('api_key')
            device_ext_id = data.get('device_id')
            device_root = data.get('root')
            device_operator = data.get('operator')
            setting_group_id = data.get('setting_group_id')
            service_alias = data.get('service')
            number = data.get('number')
            info_1 = data.get('info_1')
            info_2 = data.get('info_2')
            info_3 = data.get('info_3')
            info_4 = data.get('info_4')
            info_5 = data.get('info_5')
            info_6 = data.get('info_6')
            report_status = data.get('status')
            check_status = report_status in (
                'start', 'number', 'code', 'no_code', 'waiting',
                'bad', 'error_1', 'error_2', 'account', 'account_ban',
                'sent', 'delivered'
            )
            proxy_url = data.get('proxy')
            proxy_status = data.get('proxy_status')
            check_proxy_status = data.get('proxy_status') in ('good', 'bad')

            device, service = None, None

            if device_ext_id:
                device = await get_device(
                    db, ext_id=device_ext_id, root=device_root,
                    operator=device_operator, api_key=api_key
                )

            if check_status or number:
                service = await get_service(db, alias=service_alias)

            if check_status and device and service:
                _ = await get_report(
                    db, api_key=api_key, device_id=device.id,
                    service_id=service.id, status=report_status
                )

            if proxy_url and check_proxy_status:
                _ = await get_proxy(
                    db, url=proxy_url, status=proxy_status, api_key=api_key)

            if number and device and service:
                _ = await get_number(
                    db, number=number, setting_group_id=setting_group_id,
                    api_key=api_key, proxy=proxy_url,
                    device_ext_id=device.ext_id, service_alias=service.alias,
                    info_1=info_1, info_2=info_2, info_3=info_3,
                    info_4 = info_4, info_5 = info_5, info_6 = info_6
                )

            if not number and device:
                await update_report_info(
                    db, device_id=device.id, api_key=api_key,
                    info_1=info_1, info_2=info_2, info_3=info_3
                )

            await db.commit()
        except Exception as e:
            await db.rollback()
            raise


@celery.task(name="webhook")
def webhook_handler(data: schemas.WebhookRequest):
    context = {'task_name': 'webhook', 'task_id': webhook_handler.request.id}
    logger.info(event=E.TASK.EXECUTION.START, extra=dict(context))
    try:
        loop = asyncio.get_event_loop()
        loop.run_until_complete(event_handler(data))
    except Exception as error:
        logger.exception(event=E.TASK.EXECUTION.ERROR, extra={
            **context,
            'error': {'type': type(error).__name__, 'msg': str(error)},
        })
        raise
    logger.info(event=E.TASK.EXECUTION.SUCCESS, extra=dict(context))


async def analytics_event_handler(
    analytics_id: int, filters: list, user_id: int, period: str
) -> None:
    async with async_session() as db:
        item = await crud.analytics.get(db=db, id=analytics_id)
        if not item:
            return
        try:
            period_from, period_to, period_days = resolve_analytics_period(filters)
            await crud.analytics.mark_running(
                db=db, db_obj=item,
                period_from=period_from, period_to=period_to
            )
            user = await crud.user.get(db=db, id=user_id)
            if not user:
                raise ValueError(f'User {user_id} not found')
            rows, services = await build_report_rows(
                db, filters=filters or [], current_user=user
            )
            html_path, xlsx_path, html_filename, xlsx_filename = generate_analytics_files(
                analytics_id=analytics_id,
                period=period,
                rows=rows,
                services=services,
                period_from=period_from,
                period_to=period_to,
                period_days=period_days,
            )
            item = await crud.analytics.get(db=db, id=analytics_id)
            await crud.analytics.mark_done(
                db=db,
                db_obj=item,
                html_path=html_path,
                xlsx_path=xlsx_path,
                html_filename=html_filename,
                xlsx_filename=xlsx_filename,
            )
        except Exception as e:
            await db.rollback()
            item = await crud.analytics.get(db=db, id=analytics_id)
            if item:
                await crud.analytics.mark_failed(db=db, db_obj=item, error=str(e))
            raise


@celery.task(name="analytics")
def analytics_handler(
    analytics_id: int, filters: list, user_id: int, period: str
):
    context = {
        'task_name': 'analytics', 'task_id': analytics_handler.request.id,
        'analytics_id': analytics_id,
    }
    logger.info(event=E.TASK.EXECUTION.START, extra=dict(context))
    try:
        loop = asyncio.get_event_loop()
        loop.run_until_complete(
            analytics_event_handler(analytics_id, filters, user_id, period)
        )
    except Exception as error:
        logger.exception(event=E.TASK.EXECUTION.ERROR, extra={
            **context,
            'error': {'type': type(error).__name__, 'msg': str(error)},
        })
        raise
    logger.info(event=E.TASK.EXECUTION.SUCCESS, extra=dict(context))
