"""Recall for planning, and deleting memories, with fakes for PostgreSQL and Qdrant."""

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest

from app import db, memories
from app.llm import LLMError
from app.memories import Memory
from app.memory_access import MemoryUnavailable, forget_memory, forget_user, recall
from tests.fakes import ScriptedLLM

USER = UUID("6f1c2d3e-4b5a-4c7d-8e9f-0a1b2c3d4e5f")
OTHER_USER = UUID("99999999-9999-4999-8999-999999999999")
NOW = datetime.now(timezone.utc)


def memory(n: int, text: str, importance="medium", type_="preference", expires=None, age_days=0) -> Memory:
    stamp = NOW - timedelta(days=age_days)
    return Memory(
        UUID(int=n),
        USER,
        text,
        type_,
        importance,
        "active",
        expires_at=expires,
        created_at=stamp,
        updated_at=stamp,
    )


FOOTBALL = memory(1, "Football every Tuesday at 18:00", importance="high", type_="constraint")
MORNINGS = memory(2, "Focuses best in the mornings")
GYM_TIRED = memory(3, "Tired after the gym", type_="habit")
SICK = memory(4, "Is sick", importance="high", type_="constraint", expires=NOW - timedelta(hours=1))


class FakeVectors:
    def __init__(self, hits=(), fail=False):
        self.hits, self.fail, self.deleted = list(hits), fail, []

    async def search(self, vector, user_id, statuses, limit=5, min_score=None):
        if self.fail:
            from app.vectors import VectorStoreError

            raise VectorStoreError("down")
        return self.hits

    async def delete(self, ids):
        self.deleted += ids

    async def delete_user(self, user_id):
        self.deleted.append(user_id)


@pytest.fixture
def active(monkeypatch):
    stored = [FOOTBALL, MORNINGS, GYM_TIRED, SICK]

    async def list_for_user(user_id, statuses=memories.LIVE):
        return [m for m in stored if m.status in statuses]

    monkeypatch.setattr(memories, "list_for_user", list_for_user)
    return stored


def run(coro):
    return asyncio.run(coro)


def test_rules_always_come_first_then_relevant_by_score(active):
    vectors = FakeVectors(hits=[(MORNINGS.id, 0.6), (GYM_TIRED.id, 0.9)])
    got = run(recall(USER, "plan my study", ScriptedLLM(), vectors))
    assert got == [FOOTBALL, GYM_TIRED, MORNINGS]


def test_expired_memories_are_never_recalled(active):
    got = run(recall(USER, "x", ScriptedLLM(), FakeVectors(hits=[(SICK.id, 0.99)])))
    assert SICK not in got


def test_search_failure_still_returns_the_rules(active):
    assert run(recall(USER, "x", ScriptedLLM(), FakeVectors(fail=True))) == [FOOTBALL]

    class NoEmbed(ScriptedLLM):
        async def embed(self, texts):
            raise LLMError("down")

    assert run(recall(USER, "x", NoEmbed(), FakeVectors())) == [FOOTBALL]


def test_no_memories_or_no_database_gives_nothing(monkeypatch):
    async def none(user_id, statuses=memories.LIVE):
        return None

    monkeypatch.setattr(memories, "list_for_user", none)
    assert run(recall(USER, "x", ScriptedLLM(), FakeVectors())) == []


def test_forget_memory_only_for_its_owner(monkeypatch):
    removed = []

    async def get_many(ids):
        return [MORNINGS]

    async def delete(memory_id, user_id):
        removed.append(memory_id)
        return True

    monkeypatch.setattr(memories, "get_many", get_many)
    monkeypatch.setattr(memories, "delete", delete)
    vectors = FakeVectors()
    assert run(forget_memory(OTHER_USER, MORNINGS.id, vectors)) is False and removed == []
    assert run(forget_memory(USER, MORNINGS.id, vectors)) is True
    assert removed == [MORNINGS.id] and vectors.deleted == [MORNINGS.id]


def test_forget_user_removes_rows_jobs_and_vectors(monkeypatch):
    queries = []

    async def execute(query, *args):
        queries.append(query)
        return True

    monkeypatch.setattr(db, "execute", execute)
    vectors = FakeVectors()
    run(forget_user(USER, vectors))
    assert any("DELETE FROM ai.memories" in q for q in queries)
    assert any("DELETE FROM ai.jobs" in q for q in queries)
    assert vectors.deleted == [USER]


def test_forget_user_reports_database_down():
    assert db._pool is None
    with pytest.raises(MemoryUnavailable):
        run(forget_user(USER, FakeVectors()))
