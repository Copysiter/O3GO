from itertools import product
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

import crud
import models
import schemas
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
    for metric in ('code_pct', 'sent_avg', 'delivered_pct'):
        assert calculate_report_metric({}, 'Alpha', metric) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize('is_superuser', [True, False])
async def test_build_report_rows_calculates_independent_totals(monkeypatch, is_superuser):
    profit_columns = ['account_profit', 'code_profit', 'message_profit']
    services = [
        SimpleNamespace(
            name='Alpha', alias='alpha', cost_1=4.5, cost_2=0.4, cost_3=1.25,
            columns=profit_columns,
        ),
        SimpleNamespace(
            name=None, alias='beta', cost_1=3, cost_2=2, cost_3=0.5,
            columns=profit_columns,
        ),
        SimpleNamespace(
            name='Hidden', alias='hidden', cost_1=10, cost_2=10, cost_3=10,
            columns=['account_cost', 'code_cost', 'message_cost'],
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
        'Hidden_sent_count': 50,
    }]
    get_all = AsyncMock(return_value=reports)
    get_by_user = AsyncMock(return_value=reports)
    monkeypatch.setattr(crud.service, 'get_all', AsyncMock(return_value=services))
    monkeypatch.setattr(crud.report, 'get_all', get_all)
    monkeypatch.setattr(crud.report, 'get_all_by_user', get_by_user)
    monkeypatch.setattr(crud.user, 'is_superuser', lambda user: is_superuser)
    user = object()

    rows, returned_services = await build_report_rows(
        db=object(), filters=[], current_user=user
    )

    assert returned_services == services
    row = rows[0]
    assert row['Alpha_account_profit'] == 13.5
    assert row['Alpha_code_profit'] == 2.5
    assert row['Alpha_message_profit'] == 1.6
    assert row['Beta_account_profit'] == 6
    assert row['Beta_code_profit'] == 0.5
    assert row['Beta_message_profit'] == 6
    assert row['account_profit'] == 19.5
    assert row['code_profit'] == 3
    assert row['message_profit'] == 7.6
    assert row['Alpha_account_cost'] == 4.5
    assert row['Alpha_code_cost'] == 1.25
    assert row['Alpha_message_cost'] == 0.4
    for kind in ('account', 'code', 'message'):
        assert row[f'Hidden_{kind}_profit'] == 0
    assert 'code_total' not in row
    if is_superuser:
        get_all.assert_awaited_once()
        get_by_user.assert_not_awaited()
    else:
        get_all.assert_not_awaited()
        get_by_user.assert_awaited_once()
        assert get_by_user.call_args.kwargs['user'] is user


@pytest.mark.asyncio
@pytest.mark.parametrize('visible', list(product([False, True], repeat=3)))
async def test_profit_visibility_is_independent_of_cost_visibility(monkeypatch, visible):
    kinds = ('account', 'code', 'message')
    service = SimpleNamespace(
        name='Alpha', alias='alpha', cost_1=4.5, cost_2=0.4, cost_3=1.25,
        columns=[f'{kind}_cost' for kind in kinds] + [
            f'{kind}_profit' for kind, enabled in zip(kinds, visible) if enabled
        ],
    )
    counts = {'Alpha_account_count': 3, 'Alpha_code_count': 2, 'Alpha_sent_count': 5}
    monkeypatch.setattr(crud.service, 'get_all', AsyncMock(return_value=[service]))
    monkeypatch.setattr(crud.report, 'get_all', AsyncMock(return_value=[counts]))
    monkeypatch.setattr(crud.user, 'is_superuser', lambda user: True)
    rows, _ = await build_report_rows(db=object(), filters=[], current_user=object())
    for kind, amount, enabled in zip(kinds, (13.5, 2.5, 2), visible):
        assert rows[0][f'Alpha_{kind}_profit'] == (amount if enabled else 0)
        assert rows[0][f'{kind}_profit'] == (amount if enabled else 0)


@pytest.mark.asyncio
@pytest.mark.parametrize('field,kind', [
    ('cost_1', 'account'), ('cost_2', 'message'), ('cost_3', 'code'),
    ('Alpha_account_count', 'account'), ('Alpha_sent_count', 'message'),
    ('Alpha_code_count', 'code'),
])
async def test_changing_one_rate_or_counter_does_not_change_other_profits(
    monkeypatch, field, kind
):
    service = SimpleNamespace(
        name='Alpha', alias='alpha', cost_1=4.5, cost_2=0.4, cost_3=1.25,
        columns=['account_profit', 'code_profit', 'message_profit'],
    )
    counts = {'Alpha_account_count': 3, 'Alpha_code_count': 2, 'Alpha_sent_count': 5}

    async def reports(**kwargs):
        return [dict(counts)]

    monkeypatch.setattr(crud.service, 'get_all', AsyncMock(return_value=[service]))
    monkeypatch.setattr(crud.report, 'get_all', reports)
    monkeypatch.setattr(crud.user, 'is_superuser', lambda user: True)
    kwargs = dict(db=object(), filters=[], current_user=object())
    before, _ = await build_report_rows(**kwargs)
    if field.startswith('cost_'):
        setattr(service, field, getattr(service, field) * 2)
    else:
        counts[field] *= 2
    after, _ = await build_report_rows(**kwargs)
    for profit_kind in ('account', 'code', 'message'):
        key = f'{profit_kind}_profit'
        assert after[0][key] == before[0][key] * (2 if profit_kind == kind else 1)


@pytest.mark.asyncio
@pytest.mark.parametrize('rate_field,counter,kind', [
    ('cost_1', 'account_count', 'account'),
    ('cost_2', 'sent_count', 'message'),
    ('cost_3', 'code_count', 'code'),
])
@pytest.mark.parametrize('rate,count', [(None, 5), (0, 5), (2, None), (2, 0)])
async def test_zero_and_null_rates_and_counters(
    monkeypatch, rate_field, counter, kind, rate, count
):
    service = SimpleNamespace(
        name='Alpha', alias='alpha', cost_1=4.5, cost_2=0.4, cost_3=1.25,
        columns=['account_profit', 'code_profit', 'message_profit'],
    )
    setattr(service, rate_field, rate)
    counts = {'Alpha_account_count': 3, 'Alpha_code_count': 2, 'Alpha_sent_count': 5}
    counts[f'Alpha_{counter}'] = count
    monkeypatch.setattr(crud.service, 'get_all', AsyncMock(return_value=[service]))
    monkeypatch.setattr(crud.report, 'get_all', AsyncMock(return_value=[counts]))
    monkeypatch.setattr(crud.user, 'is_superuser', lambda user: True)
    rows, _ = await build_report_rows(db=object(), filters=[], current_user=object())
    for profit_kind, amount in [('account', 13.5), ('code', 2.5), ('message', 2)]:
        expected = 0 if profit_kind == kind else amount
        assert rows[0][f'{profit_kind}_profit'] == expected
        assert rows[0][f'Alpha_{profit_kind}_profit'] == expected


@pytest.mark.asyncio
@pytest.mark.parametrize('columns', [[], None])
async def test_no_profit_columns_means_no_income(monkeypatch, columns):
    service = SimpleNamespace(
        name='Alpha', alias='alpha', cost_1=10, cost_2=20, cost_3=30,
        columns=columns,
    )
    monkeypatch.setattr(crud.service, 'get_all', AsyncMock(return_value=[service]))
    monkeypatch.setattr(crud.report, 'get_all', AsyncMock(return_value=[{
        'Alpha_account_count': 3, 'Alpha_code_count': 2, 'Alpha_sent_count': 5,
    }, {}]))
    monkeypatch.setattr(crud.user, 'is_superuser', lambda user: True)
    rows, _ = await build_report_rows(db=object(), filters=[], current_user=object())
    for row in rows:
        for kind in ('account', 'code', 'message'):
            assert row[f'{kind}_profit'] == 0


@pytest.mark.asyncio
async def test_service_schema_and_updates_keep_rates_independent():
    create = schemas.ServiceCreate(alias='alpha', cost_1=4.5, cost_2=0.4, cost_3=1.25)
    service = models.Service(id=1, **create.model_dump())
    response = schemas.Service(id=1, **create.model_dump()).model_dump()
    assert response['cost_3'] == 1.25
    assert schemas.ServiceCreate(alias='new').cost_3 == 0

    db = SimpleNamespace(add=Mock(), commit=AsyncMock(), refresh=AsyncMock())
    await crud.service.update(
        db=db, db_obj=service, obj_in=schemas.ServiceUpdate(cost_3=2.5)
    )
    assert (service.cost_1, service.cost_2, service.cost_3) == (4.5, 0.4, 2.5)
    await crud.service.update(
        db=db, db_obj=service, obj_in=schemas.ServiceUpdate(cost_1=9)
    )
    assert (service.cost_1, service.cost_2, service.cost_3) == (9, 0.4, 2.5)
    assert service.columns == create.columns
