from types import SimpleNamespace

import pytest

import crud
from services.export.report_rows import build_report_rows, calculate_report_metric


def test_calculate_report_metric_matches_frontend_formulas():
    report = {
        'Alpha_number_count': 4,
        'Alpha_code_count': 3,
        'Alpha_account_count': 2,
        'Alpha_sent_count': 9,
        'Alpha_delivered_count': 7,
    }

    assert calculate_report_metric(report, 'Alpha', 'code_pct') == 75
    assert calculate_report_metric(report, 'Alpha', 'sent_avg') == 4.5
    assert calculate_report_metric(report, 'Alpha', 'delivered_pct') == 77.8
    assert calculate_report_metric({}, 'Alpha', 'code_pct') == 0
    assert calculate_report_metric({}, 'Alpha', 'sent_avg') == 0
    assert calculate_report_metric({}, 'Alpha', 'delivered_pct') == 0


@pytest.mark.asyncio
@pytest.mark.parametrize('is_superuser', [True, False])
async def test_build_report_rows_calculates_all_cost_totals(monkeypatch, is_superuser):
    services = [
        SimpleNamespace(
            name='Alpha', alias='alpha', cost_1=1.25, cost_2=0.4,
            columns=['code_profit'],
        ),
        SimpleNamespace(
            name=None, alias='beta', cost_1=0.5, cost_2=2,
            columns=['code_profit'],
        ),
        SimpleNamespace(
            name='Hidden', alias='hidden', cost_1=10, cost_2=0,
            columns=[],
        ),
    ]
    reports = [{
        'Alpha_code_count': 2,
        'Alpha_account_count': 3,
        'Alpha_sent_count': 4,
        'Beta_code_count': 1,
        'Beta_account_count': 2,
        'Beta_sent_count': 3,
        'Hidden_account_count': 100,
        'Hidden_code_count': 200,
    }]

    async def get_services(**kwargs):
        return services

    async def get_reports(**kwargs):
        return reports

    monkeypatch.setattr(crud.service, 'get_all', get_services)
    monkeypatch.setattr(crud.report, 'get_all', get_reports)
    monkeypatch.setattr(crud.report, 'get_all_by_user', get_reports)
    monkeypatch.setattr(crud.user, 'is_superuser', lambda user: is_superuser)

    rows, returned_services = await build_report_rows(
        db=object(), filters=[], current_user=object()
    )

    assert returned_services == services
    assert rows[0]['Alpha_code_profit'] == 2.5
    assert rows[0]['Alpha_message_profit'] == 1.6
    assert rows[0]['Beta_code_profit'] == 0.5
    assert rows[0]['Beta_message_profit'] == 6
    assert rows[0]['Hidden_code_profit'] == 0
    assert 'Alpha_code_total' not in rows[0]
    assert 'Beta_code_total' not in rows[0]
    assert 'code_total' not in rows[0]
    assert rows[0]['code_profit'] == 3.0
    assert rows[0]['message_profit'] == 7.6
    assert rows[0]['Alpha_code_cost'] == 1.25
    assert 'account_profit' not in rows[0]
    assert 'Alpha_account_profit' not in rows[0]
