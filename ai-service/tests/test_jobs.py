import asyncio
import json
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from app import db, jobs
from app.router import Fact

USER = UUID("6f1c2d3e-4b5a-4c7d-8e9f-0a1b2c3d4e5f")


def test_each_fact_becomes_a_memory_ingest_job(monkeypatch):
    executed = []

    async def fake_execute(query, *args):
        executed.append((query, args))
        return True

    monkeypatch.setattr(db, "execute", fake_execute)
    expires = datetime(2026, 11, 29, 23, 59, tzinfo=ZoneInfo("Asia/Baku"))
    asyncio.run(jobs.enqueue_facts(USER, [Fact("Is sick this week", "constraint", "high", expires)]))

    [(query, (kind, payload))] = executed
    assert "INSERT INTO ai.jobs" in query and kind == "memory.ingest"
    assert json.loads(payload) == {
        "user_id": str(USER),
        "text": "Is sick this week",
        "type": "constraint",
        "importance": "high",
        "expires_at": "2026-11-29T23:59:00+04:00",
    }


def test_database_down_does_not_raise():
    assert db._pool is None
    asyncio.run(jobs.enqueue_facts(USER, [Fact("x", "habit", "low", None)]))
