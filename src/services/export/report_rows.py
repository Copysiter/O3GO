from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

import crud
import models


# Each profit has its own rate, counter and visibility switch in service.columns.
REPORT_PRICING = (
    ('account', 'cost_1', 'account_count'),
    ('code', 'cost_3', 'code_count'),
    ('message', 'cost_2', 'sent_count'),
)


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
            kind: (getattr(svc, rate_field) or 0,
                   f'{kind}_profit' in (svc.columns or []))
            for kind, rate_field, _ in REPORT_PRICING
        }

    for report in reports:
        totals = {kind: 0 for kind, _, _ in REPORT_PRICING}
        for svc_key, svc_costs in costs.items():
            for kind, _, counter in REPORT_PRICING:
                rate, visible = svc_costs[kind]
                count = report.get(f'{svc_key}_{counter}', 0) or 0
                profit = rate * count if visible else 0
                report[f'{svc_key}_{kind}_cost'] = rate
                report[f'{svc_key}_{kind}_profit'] = round(profit, 2)
                totals[kind] += profit
        for kind, total in totals.items():
            report[f'{kind}_profit'] = round(total, 2)

    return reports, services
