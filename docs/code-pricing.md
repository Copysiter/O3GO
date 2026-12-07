# Code pricing

The first service rate remains `service.cost_1`, but represents **Code Cost**.
**Code Profit** is `cost_1 * code_count`, not `cost_1 * account_count`.
The second rate and message calculations are unchanged. Account counters and
`sent_avg = sent_count / account_count` are also unchanged.

As before, the first profit participates in totals only when its key is enabled
in `service.columns`; that key is now `code_profit`. This change does not fix the
pre-existing difference in message totals: the browser filters services by
`message_profit`, whereas the backend includes all services.

## Deployment

1. Back up `service` (especially `columns`, `cost_1`, `cost_2`) and check the
   database's current migration revision and the available migration branches.
2. Include `migrations/versions/6f2c8a9d013e_restore_code_pricing.py` and its
   predecessors in the deployment. The existing migration directory was
   untracked in this checkout; do not omit it when preparing the commit.
3. For a database already on `4d7a9e2c1b63`, apply the new revision
   `6f2c8a9d013e`. It maps `account_cost` to `code_cost`, and `account_profit`
   to `code_profit` inside `service.columns`, preserving order and removing
   duplicate keys. Remaining `account_total`/`code_total` keys also map to
   `code_profit`. Rates and report counters are not modified.
4. If the database is on an older revision, inspect its settings BEFORE running
   the migration chain: predecessor `4d7a9e2c1b63` deletes `code_total`. A later
   migration cannot recover that deleted configuration. Save the affected
   service IDs and explicitly restore `code_profit` for those services after
   migration. Do not enable it for every service indiscriminately.
5. Deploy frontend/backend together and restart analytics workers to avoid
   mixing old field names with new settings. Refresh browser assets.
6. Check a service where code and account counts differ. Compare its on-screen
   Code Profit, exported XLSX and newly generated employee analytics.

Review existing `cost_1` rates: they were used as account prices before this
change and are not automatically converted to code prices. Reports are computed
using current rates, including reports for past periods. Previously saved files
are not rewritten; new files can therefore differ for the same period.

New Excel/analytics use `Code Profit`, not `Accounts Profit` or legacy
`Total Code Cost`. Old spreadsheets are not automatically converted: those sums
may have been calculated using a different counter. Update external consumers.

Downgrading the new migration maps the code keys back to account keys; it cannot
restore duplicate keys or distinguish legacy aliases that were normalized.
Rollback also requires deploying the corresponding old application code.

## Local checks

```sh
venv/bin/python -m pytest src/tests/unit --confcutdir=src/tests/unit -q
venv/bin/python -m pytest tests/test_task_publication.py -q
node tests/test_code_pricing_grid.js
node --check html/report/js/grid.js
node --check html/services/js/form.js
node --check html/services/js/grid.js
```

The unit tests use mocked report/service queries (no database writes), generate
an actual XLSX, and verify analytics inputs and totals. The JavaScript test
executes grid templates with stubbed UI dependencies, not a real browser.
Database migration execution and live browser smoke tests must still be done
in staging before production deployment.
