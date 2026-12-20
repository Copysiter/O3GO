import pytest

pd = pytest.importorskip('pandas')

from services.export.analyze_reports import (  # noqa: E402
    enrich, has_report_columns, _load_by_filename, load_with_config,
)


def test_enrich_uses_independent_profits_without_legacy_total_aliases():
    rows = pd.DataFrame([
        {
            'Total Code Cost': 100,
            'Accounts Profit': 7,
            'Code Profit': 4,
            'Messages Profit': 2,
            'click Code Total': 100,
            'click Accounts Profit': 7,
            'click Code Profit': 4,
            'click Messages Profit': 2,
        },
        {
            'Total Code Cost': 100,
            'Accounts Profit': None,
            'Code Profit': None,
            'Messages Profit': 2,
        },
    ])
    enriched = enrich(rows)
    assert enriched['Итого_руб'].tolist() == [13, 2]
    assert enriched['Доход_Click'].tolist() == [13, 0]
    assert enriched.loc[0, 'Code Profit'] == 4
    assert enriched.loc[0, 'Accounts Profit'] == 7

    old_rows = enrich(pd.DataFrame([{
        'Total Code Cost': 100, 'Messages Profit': 2,
    }]))
    assert old_rows['Итого_руб'].tolist() == [2]


@pytest.mark.parametrize('channel,prefix', [
    ('Click', 'click'), ('Wa', 'wa_load'), ('Business', 'business'),
    ('Regular', 'regular'), ('Viber', 'viber'), ('Kakao', 'kakao'),
])
def test_each_channel_sums_all_independent_components(channel, prefix):
    enriched = enrich(pd.DataFrame([{
        'Accounts Profit': 7, 'Code Profit': 4, 'Messages Profit': 2,
        f'{prefix} Accounts Profit': 7, f'{prefix} Code Profit': 4,
        f'{prefix} Messages Profit': 2,
    }]))
    assert enriched[f'Доход_{channel}'].tolist() == [13]
    assert enriched['Итого_руб'].tolist() == [13]


@pytest.mark.parametrize('profit', ['Accounts Profit', 'Code Profit'])
@pytest.mark.parametrize('with_config', [False, True])
def test_loads_previous_explicit_profit_formats_without_relabeling(
    monkeypatch, tmp_path, profit, with_config
):
    # Stored exports keep their original meaning; the absent component is zero.
    frame = pd.DataFrame([{'API Key': 'employee', profit: 5, 'Messages Profit': 2}])
    monkeypatch.setattr(pd, 'read_excel', lambda path: frame.copy())
    files = [tmp_path / 'Employee.xlsx']
    if with_config:
        loaded, _, _ = load_with_config(files, {
            'key_to_emp': {'employee': 'Employee'},
            'all_employees': ['Employee'],
        })
    else:
        loaded, _ = _load_by_filename(files)
    assert loaded[profit].tolist() == [5]
    assert enrich(loaded)['Итого_руб'].tolist() == [7]


def test_legacy_or_incomplete_headers_are_not_accepted_as_new_profits():
    assert has_report_columns(['API Key', 'Accounts Profit', 'Code Profit', 'Messages Profit'])
    assert not has_report_columns(['API Key', 'Total Code Cost', 'Total Sent Cost'])
    assert not has_report_columns(['API Key', 'Total Code Cost', 'Messages Profit'])
    assert not has_report_columns(['Code Profit', 'Messages Profit'])
