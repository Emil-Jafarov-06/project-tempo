"""Background job queue stored in ai.jobs.

Step 3 only adds jobs: each fact the Router extracts becomes a
"memory.ingest" job. Step 4 adds the worker that processes them with the
Memory Manager. Using a Postgres table (not an in-memory list) means queued
work survives restarts.
"""

# Facts are processed in the background (Step 4 worker) so the user never waits for memory housekeeping.
import json
import logging
from uuid import UUID

from app import db
from app.router import Fact

log = logging.getLogger("ai.jobs")

MEMORY_INGEST = "memory.ingest"


async def enqueue(kind: str, payload: dict) -> bool:
    return await db.execute(
        "INSERT INTO ai.jobs (kind, payload) VALUES ($1, $2::jsonb)", kind, json.dumps(payload)
    )


async def enqueue_facts(user_id: UUID, facts: list[Fact]) -> None:
    """Queue each fact for the Memory Manager. Losing a fact must never fail the user's request."""
    saved = 0
    for fact in facts:
        payload = {
            "user_id": str(user_id),
            "text": fact.text,
            "type": fact.type,
            "importance": fact.importance,
            "expires_at": fact.expires_at.isoformat() if fact.expires_at else None,
        }
        saved += await enqueue(MEMORY_INGEST, payload)
    if saved < len(facts):
        log.warning("queued %d of %d facts (database unavailable?)", saved, len(facts))
