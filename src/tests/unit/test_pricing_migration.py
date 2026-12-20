"""Offline migration checks; PostgreSQL execution still needs staging."""
import importlib.util
from io import StringIO
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations


MIGRATION = (Path(__file__).resolve().parents[3] / 'migrations' / 'versions'
             / '2c8e5f91a7b4_independent_code_and_account_pricing.py')


def render_migration(direction):
    spec = importlib.util.spec_from_file_location('independent_pricing', MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    output = StringIO()
    context = MigrationContext.configure(
        dialect_name='postgresql',
        opts={'as_sql': True, 'output_buffer': output},
    )
    module.op = Operations(context)
    getattr(module, direction)()
    return module, output.getvalue()


def test_upgrade_adds_zero_code_rate_and_restores_first_rate_visibility():
    module, sql = render_migration('upgrade')
    assert module.down_revision == '6f2c8a9d013e'
    assert "ALTER TABLE service ADD COLUMN cost_3 FLOAT DEFAULT '0'" in sql
    assert "WHEN 'code_cost' THEN 'account_cost'" in sql
    assert "WHEN 'code_profit' THEN 'account_profit'" in sql
    assert "WHEN 'account_total' THEN 'account_profit'" in sql
    assert "WHEN 'code_total' THEN 'account_profit'" in sql
    assert 'MIN(ordinality)' in sql
    assert 'ORDER BY deduplicated.ordinality' in sql
    assert 'cost_1' not in sql
    assert 'cost_2' not in sql
    assert 'UPDATE report' not in sql


def test_downgrade_discards_new_code_pricing_without_overwriting_account_rate():
    _, sql = render_migration('downgrade')
    assert "WHEN 'code_cost' THEN NULL" in sql
    assert "WHEN 'code_profit' THEN NULL" in sql
    assert "WHEN 'account_cost' THEN 'code_cost'" in sql
    assert "WHEN 'account_profit' THEN 'code_profit'" in sql
    assert 'WHERE column_key IS NOT NULL' in sql
    assert 'ALTER TABLE service DROP COLUMN cost_3' in sql
    assert 'cost_1' not in sql
    assert 'cost_2' not in sql
