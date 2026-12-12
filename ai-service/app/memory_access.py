"""Reading and deleting memories for the request path and the API.

recall()        -> the memories the Planner should see for one request
forget_memory() -> delete one memory (user removed it)
forget_user()   -> delete everything the AI service stores about a user (account deleted)

Writing memories is the Memory Manager's job (memory_manager.py); this module
only reads and deletes, so the two can change independently.
"""

import logging
from datetime import datetime, timezone
from uuid import UUID

from app import db, memories, metrics
from app.llm import LLMError, OllamaClient
from app.memories import Memory
from app.vectors import QdrantStore, VectorStoreError

log = logging.getLogger("ai.memory")

MAX_RECALLED = 8  # keeps the Planner prompt short
# Measured with bge-m3: unrelated requests ~0.49, a related one 0.596 ("Plan a gym session and my reading"
# vs "exhausted after the gym"), so 0.55 keeps related memories and drops noise.
MIN_RELEVANCE = 0.55
IMPORTANCE_WEIGHT = {"high": 1.0, "medium": 0.8, "low": 0.6}


class MemoryUnavailable(Exception):
    """PostgreSQL or Qdrant couldn't be reached for an API call."""


async def recall(user_id: UUID, request_text: str, llm: OllamaClient, vectors: QdrantStore) -> list[Memory]:
    """Active memories for planning: firm rules always, plus the ones most relevant to this request.

    Never raises: if memory is down, planning continues without it.
    """
    active = await memories.list_for_user(user_id, ("active",))
    if not active:
        return []
    now = datetime.now(timezone.utc)
    active = [m for m in active if m.expires_at is None or m.expires_at > now]  # worker may not have run yet
    always = [m for m in active if m.importance == "high" and m.type in ("constraint", "preference")]

    scores: dict[UUID, float] = {}
    try:
        [vector] = await llm.embed([request_text])
        hits = await vectors.search(vector, user_id, ("active",), limit=MAX_RECALLED, min_score=MIN_RELEVANCE)
        scores = dict(hits)
    except (LLMError, VectorStoreError) as exc:
        log.warning("memory search failed, using rules only: %s", exc)

    by_id = {m.id: m for m in active}
    relevant = sorted(
        (by_id[i] for i in scores if i in by_id),
        key=lambda m: scores[m.id] * IMPORTANCE_WEIGHT.get(m.importance, 0.6) * _recency(m, now),
        reverse=True,
    )
    chosen = list(dict.fromkeys(always + relevant))
    return chosen[:MAX_RECALLED]


async def list_memories(user_id: UUID, include_inactive: bool = False) -> list[Memory]:
    statuses = memories.STATUSES if include_inactive else memories.LIVE
    rows = await memories.list_for_user(user_id, statuses)
    if rows is None:
        raise MemoryUnavailable("database unavailable")
    return rows


async def forget_memory(user_id: UUID, memory_id: UUID, vectors: QdrantStore) -> bool:
    """Delete one memory of this user. Returns False if it doesn't exist (or belongs to someone else)."""
    rows = await memories.get_many([memory_id])
    if rows is None:
        raise MemoryUnavailable("database unavailable")
    if not rows or rows[0].user_id != user_id:
        return False
    if not await memories.delete(memory_id, user_id):
        raise MemoryUnavailable("database unavailable")
    try:
        await vectors.delete([memory_id])
    except VectorStoreError as exc:  # the row is gone, so the vector can never be used; logged for cleanup
        log.warning("memory deleted but vector not removed: %s", exc)
    await metrics.record_memory_op("forget")
    return True


async def forget_user(user_id: UUID, vectors: QdrantStore) -> None:
    """Delete all memories, vectors and queued facts of a user (privacy promise of the proposal)."""
    deleted = await memories.delete_for_user(user_id)
    queued = await db.execute("DELETE FROM ai.jobs WHERE payload->>'user_id' = $1", str(user_id))
    if not (deleted and queued):
        raise MemoryUnavailable("database unavailable")
    try:
        await vectors.delete_user(user_id)
    except VectorStoreError as exc:
        raise MemoryUnavailable("vector store unavailable") from exc


def _recency(memory: Memory, now: datetime) -> float:
    """1.0 for memories touched today, sliding to 0.5 after about half a year."""
    touched = memory.updated_at or memory.created_at
    if touched is None:
        return 1.0
    age_days = (now - touched).total_seconds() / 86400
    return max(0.5, 1.0 - age_days / 365)
