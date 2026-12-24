"""Memory Manager decisions with an in-memory fake of PostgreSQL (memories module) and Qdrant."""

import asyncio
from uuid import UUID

import pytest

from app import memories
from app.memories import Memory
from app.memory_manager import MemoryManager, MemoryStoreError
from tests.fakes import ScriptedLLM

USER = UUID("6f1c2d3e-4b5a-4c7d-8e9f-0a1b2c3d4e5f")
OLD = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")


def fact(text="Likes mornings", importance="medium", **extra) -> dict:
    return {
        "user_id": str(USER),
        "text": text,
        "type": "preference",
        "importance": importance,
        "expires_at": None,
        **extra,
    }


class FakeVectors:
    def __init__(self, hits=()):
        self.hits = list(hits)
        self.upserts, self.statuses = [], []

    async def search(self, vector, user_id, statuses, limit=5, min_score=None):
        return self.hits

    async def upsert(self, memory_id, vector, user_id, status):
        self.upserts.append((memory_id, status))

    async def set_status(self, memory_id, status):
        self.statuses.append((memory_id, status))


@pytest.fixture
def rows(monkeypatch):
    """A dict standing in for ai.memories."""
    table: dict[UUID, Memory] = {}

    async def insert(memory):
        table.setdefault(memory.id, memory)
        return True

    async def update(memory_id, **changes):
        from dataclasses import replace

        table[memory_id] = replace(table[memory_id], **changes)
        return True

    async def get_many(ids):
        return [table[i] for i in ids if i in table]

    monkeypatch.setattr(memories, "insert", insert)
    monkeypatch.setattr(memories, "update", update)
    monkeypatch.setattr(memories, "get_many", get_many)
    return table


def existing(rows, status="candidate", evidence=1, text="Likes mornings") -> Memory:
    rows[OLD] = Memory(OLD, USER, text, "preference", "medium", status, evidence_count=evidence)
    return rows[OLD]


def run(coro):
    return asyncio.run(coro)


def test_nothing_similar_adds_a_candidate_without_asking_the_llm(rows):
    llm, vectors = ScriptedLLM(), FakeVectors()
    assert run(MemoryManager(llm, vectors).ingest(fact(), job_id=7)) == "add"
    [memory] = rows.values()
    assert memory.status == "candidate" and memory.text == "Likes mornings"
    assert vectors.upserts == [(memory.id, "candidate")] and llm.calls == []


def test_high_importance_starts_active(rows):
    run(
        MemoryManager(ScriptedLLM(), FakeVectors()).ingest(fact("Gym Mon 18:00", importance="high"), job_id=1)
    )
    assert next(iter(rows.values())).status == "active"


def test_a_stated_constraint_starts_active(rows):
    # live: "I can't study right after the gym" stayed a candidate, so the next plan ignored it
    constraint = {**fact("Can't study right after the gym"), "type": "constraint"}
    run(MemoryManager(ScriptedLLM(), FakeVectors()).ingest(constraint, job_id=2))
    assert next(iter(rows.values())).status == "active"


def test_retrying_the_same_job_does_not_duplicate(rows):
    manager = MemoryManager(ScriptedLLM(), FakeVectors())
    run(manager.ingest(fact(), job_id=7))
    run(manager.ingest(fact(), job_id=7))
    assert len(rows) == 1


def test_already_known_counts_as_evidence_and_promotes(rows):
    existing(rows)
    llm = ScriptedLLM({"action": "none", "memory": "M1"})
    vectors = FakeVectors(hits=[(OLD, 0.93)])
    assert run(MemoryManager(llm, vectors).ingest(fact(), job_id=2)) == "none"
    assert rows[OLD].evidence_count == 2 and rows[OLD].status == "active"
    assert vectors.statuses == [(OLD, "active")]
    assert "M1: Likes mornings (preference)" in llm.calls[0][1]["content"]


def test_update_rewrites_text_and_reembeds(rows):
    existing(rows, text="Gym on Mondays at 18:00")
    llm = ScriptedLLM({"action": "update", "memory": "M1", "text": "Gym on Mondays at 19:00"})
    vectors = FakeVectors(hits=[(OLD, 0.88)])
    run(MemoryManager(llm, vectors).ingest(fact("Gym is at 19:00 now"), job_id=3))
    assert rows[OLD].text == "Gym on Mondays at 19:00"
    assert llm.embedded == ["Gym is at 19:00 now", "Gym on Mondays at 19:00"]  # new wording, new vector
    assert vectors.upserts[-1][0] == OLD


def test_contradiction_archives_old_and_adds_new(rows):
    existing(rows, status="active", evidence=3)
    llm = ScriptedLLM({"action": "delete", "memory": "M1"})
    vectors = FakeVectors(hits=[(OLD, 0.85)])
    run(MemoryManager(llm, vectors).ingest(fact("Can't focus in the mornings anymore"), job_id=4))
    assert rows[OLD].status == "archived"  # kept for history, never used again
    assert vectors.statuses == [(OLD, "archived")]
    new = [m for m in rows.values() if m.id != OLD]
    assert len(new) == 1 and new[0].text == "Can't focus in the mornings anymore"


def test_similar_but_different_topic_is_added(rows):
    existing(rows)
    llm = ScriptedLLM({"action": "add", "memory": "M1"})
    run(MemoryManager(llm, FakeVectors(hits=[(OLD, 0.81)])).ingest(fact("Likes morning coffee"), job_id=5))
    assert len(rows) == 2 and rows[OLD].evidence_count == 1


def test_unknown_label_falls_back_to_the_closest_memory(rows):
    existing(rows)
    llm = ScriptedLLM({"action": "none", "memory": "M9"})
    run(MemoryManager(llm, FakeVectors(hits=[(OLD, 0.9)])).ingest(fact(), job_id=6))
    assert rows[OLD].evidence_count == 2


def test_database_failure_raises_so_the_job_is_retried(monkeypatch, rows):
    async def broken_insert(memory):
        return False

    monkeypatch.setattr(memories, "insert", broken_insert)
    with pytest.raises(MemoryStoreError):
        run(MemoryManager(ScriptedLLM(), FakeVectors()).ingest(fact(), job_id=8))


# ------------------------------------------------------------------ derived facts (from the Analyzer)


def test_derived_fact_starts_active(rows):
    run(
        MemoryManager(ScriptedLLM(), FakeVectors()).ingest(
            fact("Finishes tasks before noon", source="derived"), 4
        )
    )
    [memory] = rows.values()
    assert memory.status == "active" and memory.source == "derived"


def test_derived_fact_promotes_a_matching_candidate_at_once(rows):
    existing(rows, text="Likes mornings", evidence=1)
    llm = ScriptedLLM(
        {"action": "merge", "memory": "M1", "text": "Likes mornings and finishes tasks before noon"}
    )
    vectors = FakeVectors(hits=[(OLD, 0.81)])
    run(MemoryManager(llm, vectors).ingest(fact("Finishes tasks before noon", source="derived"), job_id=5))
    assert rows[OLD].status == "active" and rows[OLD].evidence_count == 2
    assert vectors.upserts[-1] == (OLD, "active")


def test_type_label_copied_by_the_model_is_removed(rows):
    # live test: the model wrote "...right after it (habit), and feels too tired..."
    existing(rows, text="Can't study right after the gym")
    llm = ScriptedLLM(
        {"action": "merge", "memory": "M1", "text": "Can't study right after the gym (habit), ever"}
    )
    run(MemoryManager(llm, FakeVectors(hits=[(OLD, 0.9)])).ingest(fact("Too tired after workouts"), job_id=6))
    assert rows[OLD].text == "Can't study right after the gym, ever"
