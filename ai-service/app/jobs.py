"""Background job queue stored in ai.jobs.

The request path adds jobs: each fact the Router extracts becomes a
"memory.ingest" job. The worker (worker.py) claims and processes them with
the Memory Manager. Using a Postgres table (not an in-memory list) means queued
work survives restarts.
"""

# Facts are processed in the background (Step 4 worker) so the user never waits for memory housekeeping.
import json
import logging
from dataclasses import dataclass
from uuid import UUID

from app import db
from app.router import Fact

log = logging.getLogger("ai.jobs")

MEMORY_INGEST = "memory.ingest"


async def enqueue(kind: str, payload: dict) -> bool:
    return await db.execute(
        "INSERT INTO ai.jobs (kind, payload) VALUES ($1, $2::jsonb)", kind, json.dumps(payload)
    )


async def enqueue_facts(user_id: UUID, facts: list[Fact], source: str = "user") -> int:
    saved = 0
    for fact in facts:
        payload = {
            "user_id": str(user_id),
            "text": fact.text,
            "type": fact.type,
            "importance": fact.importance,
            "expires_at": fact.expires_at.isoformat() if fact.expires_at else None,
        }
        if source != "user":
            payload["source"] = source
        saved += await enqueue(MEMORY_INGEST, payload)
    if saved < len(facts):
        log.warning("queued %d of %d facts (database unavailable?)", saved, len(facts))
    return saved


# ------------------------------------------------------------------ worker side

MAX_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 30  # 30 s after the first failure, 60 s after the second: rides out a restart
LEASE_MINUTES = 10  # a job still "running" after this belongs to a crashed worker and is taken again


@dataclass(frozen=True)
class Job:
    id: int
    kind: str
    payload: dict
    attempts: int  # including the current one


async def claim() -> Job | None:
    """Take the oldest due job and mark it running. SKIP LOCKED lets several workers run safely.

    Due means queued and past its retry delay, or running past its lease (the worker died mid-job).
    """
    rows = await db.fetch(
        "UPDATE ai.jobs SET status = 'running', attempts = attempts + 1,"
        "                   run_after = now() + make_interval(mins => $1)"
        " WHERE id = (SELECT id FROM ai.jobs"
        "             WHERE status IN ('queued', 'running') AND run_after <= now()"
        "             ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1)"
        " RETURNING id, kind, payload, attempts",
        LEASE_MINUTES,
    )
    if not rows:
        return None
    row = rows[0]
    return Job(row["id"], row["kind"], json.loads(row["payload"]), row["attempts"])


async def finish(job: Job) -> None:
    await db.execute("UPDATE ai.jobs SET status = 'done' WHERE id = $1", job.id)


async def fail(job: Job) -> str:
    """Queue the job again after a growing delay, or give up after MAX_ATTEMPTS. Returns the new status."""
    status = "queued" if job.attempts < MAX_ATTEMPTS else "failed"
    await db.execute(
        "UPDATE ai.jobs SET status = $2, run_after = now() + make_interval(secs => $3) WHERE id = $1",
        job.id,
        status,
        float(RETRY_DELAY_SECONDS * job.attempts),
    )
    return status
