import pytest

pd = pytest.importorskip('pandas')

from services.export.analyze_reports import enrich  # noqa: E402


def test_enrich_uses_code_and_message_profit():
    rows = pd.DataFrame([
        {
            'Total Code Cost': 10,
            'Code Profit': 4,
            'Messages Profit': 2,
            'click Code Total': 10,
            'click Code Profit': 4,
        },
        {
            'Total Code Cost': 3,
            'Code Profit': None,
            'Messages Profit': 2,
        },
    ])

    enriched = enrich(rows)

    assert enriched['Итого_руб'].tolist() == [6, 2]
    assert enriched['Доход_Click'].tolist() == [4, 0]
    assert enriched.loc[0, 'Code Profit'] == 4

    old_rows = enrich(pd.DataFrame([{
        'Total Code Cost': 3,
        'Messages Profit': 2,
    }]))
    assert old_rows['Итого_руб'].tolist() == [2]
