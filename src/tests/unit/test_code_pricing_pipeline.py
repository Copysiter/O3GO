"""Regression coverage for code pricing through Excel and employee analytics."""
from io import BytesIO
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
async def test_code_pricing_excel_and_analytics(monkeypatch):
    service = SimpleNamespace(
        name='Click', alias='click', cost_1=1.25, cost_2=0.4,
        columns=['code', 'account', 'code_cost', 'code_profit',
                 'message_profit', 'code_pct', 'sent_avg', 'delivered_pct'],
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
    assert enriched['Code Profit'].tolist() == [2.5]
    assert enriched['Итого_руб'].tolist() == [4.5]
    assert enriched['Доход_Click'].tolist() == [2.5]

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
    assert exported['Click Code Cost'] == '1.25'
    assert exported['Click Code Profit'] == '2.5'
    assert exported['Code Profit'] == '2.5'
    assert exported['Messages Profit'] == '2'
    assert exported['Click Accounts'] == '3'
    assert exported['Click Codes, %'] == '50'
    assert exported['Click Sent, avg'] == '1.7'
    assert exported['Click Delivered, %'] == '80'
    assert not any('Account Cost' in key or 'Accounts Profit' in key for key in exported)


@pytest.mark.asyncio
@pytest.mark.parametrize('rate,count', [(None, 5), (0, 5), (2, None), (2, 0)])
async def test_code_pricing_zero_and_null(monkeypatch, rate, count):
    async def services(**kwargs):
        return [SimpleNamespace(name='Click', alias='click', cost_1=rate,
                                cost_2=None, columns=['code_profit'])]

    async def reports(**kwargs):
        return [{'Click_code_count': count, 'Click_account_count': 100}]

    monkeypatch.setattr(crud.service, 'get_all', services)
    monkeypatch.setattr(crud.report, 'get_all', reports)
    monkeypatch.setattr(crud.user, 'is_superuser', lambda user: True)
    rows, _ = await build_report_rows(db=object(), filters=[], current_user=object())
    assert rows[0]['Click_code_profit'] == 0
    assert rows[0]['code_profit'] == 0
    assert rows[0]['message_profit'] == 0
