"""Memories in PostgreSQL (ai.memories): the source of truth for what Tempo knows about a user.

Only SQL lives here. Vectors are in vectors.py, and deciding what to store
is the Memory Manager's job. Functions return None when the database is
unavailable, so callers can tell "no rows" from "couldn't ask".
"""

from dataclasses import dataclass, fields
from datetime import datetime
from uuid import UUID

from app import db

STATUSES = ("candidate", "active", "expired", "archived")
LIVE = ("candidate", "active")


@dataclass(frozen=True)
class Memory:
    id: UUID
    user_id: UUID
    text: str
    type: str
    importance: str
    status: str
    evidence_count: int = 1
    source: str = "user"
    expires_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


COLUMNS = ", ".join(f.name for f in fields(Memory))
UPDATABLE = {"text", "type", "importance", "status", "evidence_count", "expires_at"}


async def insert(memory: Memory) -> bool:
    """Insert one memory. Inserting the same id twice is a no-op, so a retried job can't create duplicates."""
    return await db.execute(
        "INSERT INTO ai.memories (id, user_id, text, type, importance, status, evidence_count, source,"
        " expires_at) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9) ON CONFLICT (id) DO NOTHING",
        memory.id,
        memory.user_id,
        memory.text,
        memory.type,
        memory.importance,
        memory.status,
        memory.evidence_count,
        memory.source,
        memory.expires_at,
    )


async def update(memory_id: UUID, **changes) -> bool:
    """Change some columns of one memory. Only columns in UPDATABLE are allowed."""
    unknown = set(changes) - UPDATABLE
    if unknown or not changes:
        raise ValueError(f"cannot update {sorted(unknown) or 'nothing'}")
    names = list(changes)
    assignments = ", ".join(f"{name} = ${i}" for i, name in enumerate(names, 2))
    return await db.execute(
        f"UPDATE ai.memories SET {assignments}, updated_at = now() WHERE id = $1",
        memory_id,
        *(changes[name] for name in names),
    )


async def get_many(ids: list[UUID]) -> list[Memory] | None:
    rows = await db.fetch(f"SELECT {COLUMNS} FROM ai.memories WHERE id = ANY($1::uuid[])", ids)
    return None if rows is None else [Memory(**row) for row in rows]


async def list_for_user(user_id: UUID, statuses: tuple[str, ...] = LIVE) -> list[Memory] | None:
    rows = await db.fetch(
        f"SELECT {COLUMNS} FROM ai.memories WHERE user_id = $1 AND status = ANY($2::text[])"
        " ORDER BY created_at",
        user_id,
        list(statuses),
    )
    return None if rows is None else [Memory(**row) for row in rows]


async def delete(memory_id: UUID, user_id: UUID) -> bool:
    return await db.execute("DELETE FROM ai.memories WHERE id = $1 AND user_id = $2", memory_id, user_id)


async def delete_for_user(user_id: UUID) -> bool:
    return await db.execute("DELETE FROM ai.memories WHERE user_id = $1", user_id)


async def expire_due() -> list[UUID] | None:
    """Mark live memories whose expires_at has passed as expired. Returns their ids."""
    rows = await db.fetch(
        "UPDATE ai.memories SET status = 'expired', updated_at = now()"
        " WHERE status = ANY($1::text[]) AND expires_at < now() RETURNING id",
        list(LIVE),
    )
    return None if rows is None else [row["id"] for row in rows]


async def count() -> int | None:
    rows = await db.fetch("SELECT count(*) AS n FROM ai.memories")
    return None if rows is None else rows[0]["n"]
