"""Memories repository with a fake database: checks the SQL and the conversion to Memory objects."""

import asyncio
from uuid import UUID

import pytest

from app import db, memories
from app.memories import Memory

USER = UUID("6f1c2d3e-4b5a-4c7d-8e9f-0a1b2c3d4e5f")
MEMORY = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
ROW = {
    "id": MEMORY,
    "user_id": USER,
    "text": "Likes mornings",
    "type": "preference",
    "importance": "medium",
    "status": "candidate",
    "evidence_count": 1,
    "source": "user",
    "expires_at": None,
    "created_at": None,
    "updated_at": None,
}


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def fake_db(monkeypatch):
    calls = []

    async def execute(query, *args):
        calls.append((query, args))
        return True

    async def fetch(query, *args):
        calls.append((query, args))
        return [dict(ROW)]

    monkeypatch.setattr(db, "execute", execute)
    monkeypatch.setattr(db, "fetch", fetch)
    return calls


def test_insert(fake_db):
    assert run(memories.insert(Memory(**ROW)))
    query, args = fake_db[0]
    assert query.startswith("INSERT INTO ai.memories")
    assert args[:6] == (MEMORY, USER, "Likes mornings", "preference", "medium", "candidate")


def test_update_builds_numbered_placeholders(fake_db):
    run(memories.update(MEMORY, status="active", evidence_count=2))
    query, args = fake_db[0]
    assert "SET status = $2, evidence_count = $3, updated_at = now() WHERE id = $1" in query
    assert args == (MEMORY, "active", 2)


def test_update_rejects_unknown_or_empty_changes():
    with pytest.raises(ValueError):
        run(memories.update(MEMORY, user_id=USER))  # ownership must never change
    with pytest.raises(ValueError):
        run(memories.update(MEMORY))


def test_rows_become_memory_objects(fake_db):
    [memory] = run(memories.list_for_user(USER))
    assert memory == Memory(**ROW)
    query, args = fake_db[0]
    assert args == (USER, ["candidate", "active"])  # only live memories by default


def test_database_down_gives_none():
    assert db._pool is None
    assert run(memories.list_for_user(USER)) is None
    assert run(memories.get_many([MEMORY])) is None
    assert run(memories.count()) is None
