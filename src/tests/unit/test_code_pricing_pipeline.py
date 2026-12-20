"""Independent account/code/message pricing through Excel and analytics."""
from io import BytesIO
from itertools import product
from types import SimpleNamespace
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

import crud
from api.v1.endpoints.export import export_report
from services.export import analyze_reports
from services.export.employee_analytics import _build_dataframe
from services.export.report_rows import build_report_rows


@pytest.mark.asyncio
@pytest.mark.parametrize('visible', list(product([False, True], repeat=3)))
async def test_independent_pricing_excel_and_analytics(monkeypatch, visible):
    kinds = ('account', 'code', 'message')
    labels = ('Accounts Profit', 'Code Profit', 'Messages Profit')
    expected = [amount if enabled else 0
                for amount, enabled in zip((13.5, 2.5, 2), visible)]
    service = SimpleNamespace(
        name='Click', alias='click', cost_1=4.5, cost_2=0.4, cost_3=1.25,
        columns=['code', 'account', 'account_cost', 'code_cost', 'message_cost',
                 'code_pct', 'sent_avg', 'delivered_pct'] + [
                     f'{kind}_profit'
                     for kind, enabled in zip(kinds, visible) if enabled
                 ],
    )

    async def services(**kwargs):
        return [service]

    async def reports(**kwargs):
        return [{
            'api_key': 'employee', 'device_ext_id': 'device',
            'Click_number_count': 4, 'Click_code_count': 2,
            'Click_account_count': 3, 'Click_sent_count': 5,
            'Click_delivered_count': 4,
        }]

    monkeypatch.setattr(crud.service, 'get_all', services)
    monkeypatch.setattr(crud.report, 'get_all', reports)
    monkeypatch.setattr(crud.user, 'is_superuser', lambda user: True)
    kwargs = dict(db=object(), filters=[], current_user=object())
    rows, configured_services = await build_report_rows(**kwargs)
    frame, _, _ = _build_dataframe(rows, configured_services, analyze_reports)
    enriched = analyze_reports.enrich(frame)
    for label, amount in zip(labels, expected):
        assert enriched[label].tolist() == [amount]
        assert enriched[f'click {label}'].tolist() == [amount]
    assert enriched['Итого_руб'].tolist() == [sum(expected)]
    assert enriched['Доход_Click'].tolist() == [sum(expected)]
    summary = analyze_reports.compute_summary(enriched, period_days=1)
    assert summary['Итого_руб'].tolist() == [sum(expected)]
    assert summary['Факт_руб_устр_сутки'].tolist() == [sum(expected)]

    response = await export_report(**kwargs)
    content = b''.join([chunk async for chunk in response.body_iterator])
    with ZipFile(BytesIO(content)) as archive:
        sheet = ElementTree.fromstring(archive.read('xl/worksheets/sheet1.xml'))
    ns = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    sheet_rows = sheet.findall('s:sheetData/s:row', ns)

    def values(row):
        result = []
        for cell in row.findall('s:c', ns):
            if cell.get('t') == 'inlineStr':
                result.append(''.join(cell.itertext()))
            else:
                result.append(cell.findtext('s:v', default='', namespaces=ns))
        return result

    exported = dict(zip(values(sheet_rows[0]), values(sheet_rows[1])))
    assert exported['Click Account Cost'] == '4.5'
    assert exported['Click Code Cost'] == '1.25'
    assert exported['Click Message Cost'] == '0.4'
    for label, amount, enabled in zip(labels, expected, visible):
        assert float(exported[label]) == amount
        if enabled:
            assert float(exported[f'Click {label}']) == amount
        else:
            assert f'Click {label}' not in exported
    assert exported['Click Accounts'] == '3'
    assert exported['Click Codes'] == '2'
    assert exported['Click Codes, %'] == '50'
    assert exported['Click Sent, avg'] == '1.7'
    assert exported['Click Delivered, %'] == '80'
