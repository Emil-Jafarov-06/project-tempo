"""PostgreSQL connection for the AI service's own `ai` schema.

Only connection handling lives here. Code that needs a specific table
(e.g. metrics.py) calls execute() and owns its own SQL.

The backend owns every other table; we only create tables under `ai`.
If the database is unreachable the service still starts: writes are
skipped and /health/ready reports postgres as down.
"""

import asyncio
import logging

import asyncpg

log = logging.getLogger("ai.db")

# Errors that mean "the database is unreachable or refused us", not "our code has a bug".
DB_ERRORS = (OSError, asyncio.TimeoutError, asyncpg.PostgresError)

SCHEMA_SQL = """
CREATE SCHEMA IF NOT EXISTS ai;

-- One row per LLM call. Never store prompts or replies here, only numbers.
CREATE TABLE IF NOT EXISTS ai.llm_calls (
    id          bigserial PRIMARY KEY,
    created_at  timestamptz NOT NULL DEFAULT now(),
    component   text        NOT NULL,   -- router, planner, memory, embed, ...
    model       text        NOT NULL,
    latency_ms  integer     NOT NULL,
    ok          boolean     NOT NULL,
    json_valid  boolean,                -- null for calls that don't return JSON (embeddings)
    tokens      integer
);
CREATE INDEX IF NOT EXISTS llm_calls_created ON ai.llm_calls (created_at);

-- One row per plan request: valid on the first try, repaired in the second round, or rejected.
-- reasons holds short codes only (see app/reasons.py), never validator messages.
CREATE TABLE IF NOT EXISTS ai.plan_outcomes (
    id          bigserial PRIMARY KEY,
    created_at  timestamptz NOT NULL DEFAULT now(),
    outcome     text        NOT NULL,   -- valid | repaired | rejected
    reasons     text[]      NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS plan_outcomes_created ON ai.plan_outcomes (created_at);

-- Background work waiting to run, e.g. facts for the Memory Manager.
CREATE TABLE IF NOT EXISTS ai.jobs (
    id          bigserial PRIMARY KEY,
    created_at  timestamptz NOT NULL DEFAULT now(),
    kind        text        NOT NULL,                 -- e.g. memory.ingest
    payload     jsonb       NOT NULL,
    status      text        NOT NULL DEFAULT 'queued', -- queued | running | done | failed
    attempts    integer     NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS jobs_queued ON ai.jobs (created_at) WHERE status = 'queued';
"""

_pool: asyncpg.Pool | None = None


async def connect(database_url: str) -> None:
    """Open the connection pool and create the `ai` schema if needed."""
    global _pool
    try:
        _pool = await asyncpg.create_pool(database_url, min_size=1, max_size=5, timeout=5)
        log.info("connected to postgres")
    except DB_ERRORS as exc:
        _pool = None
        log.warning("postgres unavailable: %s", type(exc).__name__)
        return
    if not await execute(SCHEMA_SQL):
        log.warning("could not create the ai schema")


async def close() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


async def execute(query: str, *args) -> bool:
    """Run one statement. Returns False (and logs) instead of raising if the database is down."""
    if _pool is None:
        return False
    try:
        async with _pool.acquire() as conn:
            await conn.execute(query, *args)
        return True
    except DB_ERRORS as exc:
        log.warning("query failed: %s", type(exc).__name__)
        return False


async def ping() -> bool:
    return await execute("SELECT 1")
