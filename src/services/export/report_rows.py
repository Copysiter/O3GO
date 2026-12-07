from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

import crud
import models


def calculate_report_metric(
    report: dict[str, Any], service_key: str, metric: str
) -> float | None:
    if metric == 'code_pct':
        number = report.get(f'{service_key}_number_count', 0) or 0
        code = report.get(f'{service_key}_code_count', 0) or 0
        return round(code / number * 100, 1) if number else 0
    if metric == 'sent_avg':
        sent = report.get(f'{service_key}_sent_count', 0) or 0
        account = report.get(f'{service_key}_account_count', 0) or 0
        return round(sent / account, 1) if account else 0
    if metric == 'delivered_pct':
        delivered = report.get(f'{service_key}_delivered_count', 0) or 0
        sent = report.get(f'{service_key}_sent_count', 0) or 0
        return round(delivered / sent * 100, 1) if sent else 0
    return None


async def build_report_rows(
    db: AsyncSession, *, filters: list | None, current_user: models.User
) -> tuple[list[dict[str, Any]], list[models.Service]]:
    services = await crud.service.get_all(db=db)

    if crud.user.is_superuser(current_user):
        reports = await crud.report.get_all(db=db, filters=filters or [])
    else:
        reports = await crud.report.get_all_by_user(
            db=db, filters=filters or [], user=current_user
        )

    costs = {}
    for svc in services:
        svc_key = (svc.name or svc.alias.title()).replace(' ', '_')
        costs[svc_key] = {
            'cost_1': svc.cost_1 or 0,
            'cost_2': svc.cost_2 or 0,
            'has_code_profit': 'code_profit' in (svc.columns or []),
        }

    for report in reports:
        code_profit = 0
        message_profit = 0
        for svc_key, svc_costs in costs.items():
            code_count = report.get(f'{svc_key}_code_count', 0) or 0
            sent_count = report.get(f'{svc_key}_sent_count', 0) or 0
            report[f'{svc_key}_code_cost'] = svc_costs['cost_1']
            service_code_profit = (
                svc_costs['cost_1'] * code_count
                if svc_costs['has_code_profit'] else 0
            )
            report[f'{svc_key}_code_profit'] = round(
                service_code_profit, 2
            )
            report[f'{svc_key}_message_cost'] = svc_costs['cost_2']
            report[f'{svc_key}_message_profit'] = round(
                svc_costs['cost_2'] * sent_count, 2
            )
            code_profit += service_code_profit
            message_profit += svc_costs['cost_2'] * sent_count
        report['code_profit'] = round(code_profit, 2)
        report['message_profit'] = round(message_profit, 2)

    return reports, services
