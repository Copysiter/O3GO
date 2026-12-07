"""Replace account pricing report columns with code pricing.

Only service.columns is changed; cost_1 and cost_2 are preserved.

Revision ID: 6f2c8a9d013e
Revises: 4d7a9e2c1b63

"""
from alembic import op


revision = '6f2c8a9d013e'
down_revision = '4d7a9e2c1b63'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        WITH mapped AS (
            SELECT
                service.id,
                CASE item.value #>> '{}'
                    WHEN 'account_cost' THEN 'code_cost'
                    WHEN 'account_profit' THEN 'code_profit'
                    WHEN 'account_total' THEN 'code_profit'
                    WHEN 'code_total' THEN 'code_profit'
                    ELSE item.value #>> '{}'
                END AS column_key,
                item.ordinality
            FROM service
            CROSS JOIN LATERAL jsonb_array_elements(
                COALESCE(service.columns, '[]'::jsonb)
            ) WITH ORDINALITY AS item(value, ordinality)
        ), deduplicated AS (
            SELECT id, column_key, MIN(ordinality) AS ordinality
            FROM mapped
            WHERE column_key IS NOT NULL
            GROUP BY id, column_key
        )
        UPDATE service
        SET columns = COALESCE(
            (
                SELECT jsonb_agg(
                    to_jsonb(deduplicated.column_key)
                    ORDER BY deduplicated.ordinality
                )
                FROM deduplicated
                WHERE deduplicated.id = service.id
            ),
            '[]'::jsonb
        )
    """)


def downgrade() -> None:
    op.execute("""
        WITH mapped AS (
            SELECT
                service.id,
                CASE item.value #>> '{}'
                    WHEN 'code_cost' THEN 'account_cost'
                    WHEN 'code_profit' THEN 'account_profit'
                    ELSE item.value #>> '{}'
                END AS column_key,
                item.ordinality
            FROM service
            CROSS JOIN LATERAL jsonb_array_elements(
                COALESCE(service.columns, '[]'::jsonb)
            ) WITH ORDINALITY AS item(value, ordinality)
        ), deduplicated AS (
            SELECT id, column_key, MIN(ordinality) AS ordinality
            FROM mapped
            GROUP BY id, column_key
        )
        UPDATE service
        SET columns = COALESCE(
            (
                SELECT jsonb_agg(
                    to_jsonb(deduplicated.column_key)
                    ORDER BY deduplicated.ordinality
                )
                FROM deduplicated
                WHERE deduplicated.id = service.id
            ),
            '[]'::jsonb
        )
    """)
