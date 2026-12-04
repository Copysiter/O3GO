# API publication and separate Celery workers

## Scope

- `webhook` routes to `webhooks`, `analytics` and demo `create_task` route to `analytics`.
- `worker-webhook`: default concurrency 12; `worker-analytics`: default concurrency 2.
- Both workers use prefetch multiplier 1 and recycle children after 1000 tasks.
- No changes to SQL, event identifiers, acknowledgments, task retries or producer retry/socket policies.
- API awaits publication via Starlette's standard threadpool. No custom limiter, early success response or background fire-and-forget publication. The shared threadpool is finite; pending calls wait for a thread. Redis failure can still fail publication, and process termination can still lose a pending request.
- Each prefork child replaces the inherited SQLAlchemy pool with `dispose(close=False)`.

## Production environment

Keep production credentials, mounts, network/loopback port bindings and existing proxy configuration. The repository Compose file also serves development; do not overwrite a different production Compose blindly. `.env` and `.env.test` are not modified by this change.

Use these settings in the production `.env` (the first two are the previously reported production values):

```dotenv
ASGI_WORKERS=4
POSTGRES_MAX_CONNECTIONS=200
WEBHOOK_WORKER_CONCURRENCY=12
ANALYTICS_WORKER_CONCURRENCY=2
API_DATABASE_POOL_SIZE=20
API_DATABASE_MAX_OVERFLOW=10
WEBHOOK_DATABASE_POOL_SIZE=2
WEBHOOK_DATABASE_MAX_OVERFLOW=0
ANALYTICS_DATABASE_POOL_SIZE=2
ANALYTICS_DATABASE_MAX_OVERFLOW=0
```

Compose passes service-specific `DATABASE_POOL_SIZE` and `DATABASE_MAX_OVERFLOW`, overriding the shared values in `env_file`. Outside Compose the existing shared settings still apply.

Pool ceiling for one running deployment:

```
4 * (20 + 10) + 12 * (2 + 0) + 2 * (2 + 0) = 148 PostgreSQL connections
```

Pools are lazy: this is not the expected steady-state count. Budget separately for migrations, external clients, overlapping old/new deployments and any future additional engines. Flower does not perform application DB work. Keep PostgreSQL at 200 for now rather than increasing it. Concurrency limits task processes, not a hard CPU quota.

## Deployment

Test locally/staging first; no Redis outage tests on production. Preserve the current images for rollback. Validate the adapted production Compose without printing interpolated secrets:

```bash
docker compose config --quiet
docker compose build api worker-webhook worker-analytics
```

In a deployment window, stop the **old** `worker` service using the old Compose configuration before removing/renaming it. If the file has already been replaced, identify the old container with:

```bash
docker ps --filter label=com.docker.compose.project=o3go_stat --filter label=com.docker.compose.service=worker
```

Stop that specific container by its ID. Do not leave it running alongside the new workers. With source bind mounts, coordinate code updates and process restarts; publishing new queue names before new consumers are started leaves messages waiting until they start.

Then start the new services:

```bash
docker compose up -d --remove-orphans
docker compose ps
```

Old `celery` queue tasks are intentionally not drained or consumed by the new workers. They are not automatically deleted; an old/default worker started later could consume them. No purge command is run by this change. In-flight tasks in stopped workers can also be lost. Rollback must account for the new queues, which an old worker may not consume.

Flower is optional (previously commented out) and now uses the same built dependencies as API/workers:

```bash
docker compose --profile monitoring up -d --build flower
```

If production keeps its separate Flower image, retain its existing configuration and add an appropriate healthcheck/restart policy there instead. Check compatibility with the upgraded Celery. Separate log files are used for each worker service.

## Health checks and restart behavior

- DB: `pg_isready`; Redis: `PING` must return `PONG`.
- API: `/health/live`, HTTP 200 after startup. Deliberately no DB/Redis queries.
- Workers: addressed ping to `webhook@<hostname>` / `analytics@<hostname>`.
- Nginx: `/health/live`, HTTP 200; Flower: `/healthcheck`.
- Workers await only DB and Redis health. API awaits DB, Redis and both workers' health; Nginx awaits API health. This prevents API startup from accepting new tasks before the worker ping checks pass. An unavailable analytics worker also blocks API startup.
- API still runs `init_db` at startup. This ordering assumes an already initialized schema and `DATABASE_DELETE_ALL=False`. For an empty database, initialize it before starting consumers (see below). Schema migrations must also finish before workers start.
- Existing Redis backlog can still be consumed concurrently at worker startup. This change does not fix SQL deadlocks or guarantee that every prefork child is ready.
- `depends_on: service_healthy` gates startup; it does not continuously restart dependents when a dependency fails.
- `unless-stopped` restarts terminated containers, not live containers marked unhealthy. Existing autoheal is external and must be reviewed separately. Do not restart every worker merely because Redis is temporarily unreachable.
- Worker ping probes the parent/control path, not task completion or child progress. API probing a shared port does not verify each Uvicorn process. Monitor queue age, task failures and throughput separately.
- Worker shutdown grace is 5 minutes; longer tasks may be terminated at the deadline. Early acknowledgment policy is unchanged.

## First launch with an empty database

Before starting API or workers, verify `DATABASE_DELETE_ALL=False` and `DATABASE_CREATE_ALL=True`. Do not use this procedure as a schema migration or reset on production. With consumers stopped, initialize the schema and initial user:

```bash
docker compose up -d --wait db redis
docker compose run --rm --no-deps api python -c 'import asyncio; from db.init_db import init_db; asyncio.run(init_db())'
docker compose up -d
```

Check initialization logs and the initial user: existing superuser initialization logs exceptions rather than propagating them. `create_all()` does not migrate existing tables.

For an already running installation, changing `depends_on` does not stop API intake while workers restart. To enforce the new order during a planned restart, stop API intake first, then workers, then run `up`:

```bash
docker compose stop api
docker compose stop worker-webhook worker-analytics
docker compose up -d
```

This causes API downtime; requests during downtime can be lost when senders do not retry. Schedule it accordingly. No DB/Redis restart or queue purge is needed. Early-acknowledged tasks can still be lost if worker shutdown exceeds its grace period.

## Redis client limit: measure before changing

No `maxclients` increase or Redis persistence changes are included.

```bash
docker compose exec -T redis redis-cli CONFIG GET maxclients
docker compose exec -T redis redis-cli INFO clients
docker compose exec -T redis redis-cli INFO stats | grep rejected_connections
```

Default `maxclients` is 10000, potentially reduced by the process file-descriptor limit. Check current usage and whether `rejected_connections` grows during a failure. A maxclients rejection does not explain a DNS resolution failure. Number of requests is not number of connections: pools reuse connections.

## Validation

```bash
venv/bin/python -m unittest discover -s tests -p test_task_publication.py -v
docker compose config --quiet
```

The publication tests execute isolated real endpoint bodies with stubbed DB/broker dependencies. They verify thread execution, waiting for publication, unchanged arguments and propagation of publication errors. They are not full application/integration tests. On staging also verify queue routing, successful execution of both task types, healthcheck transitions, PostgreSQL connection counts and responsiveness while Redis is unavailable.
