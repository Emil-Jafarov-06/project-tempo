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


# ------------------------------------------------------------------ retries wait, crashed jobs come back


def test_failed_job_waits_longer_after_each_attempt(monkeypatch):
    executed = []

    async def fake_execute(query, *args):
        executed.append((query, args))
        return True

    monkeypatch.setattr(db, "execute", fake_execute)
    first = asyncio.run(jobs.fail(jobs.Job(5, "memory.ingest", {}, attempts=1)))
    second = asyncio.run(jobs.fail(jobs.Job(5, "memory.ingest", {}, attempts=2)))
    last = asyncio.run(jobs.fail(jobs.Job(5, "memory.ingest", {}, attempts=3)))
    assert (first, second, last) == ("queued", "queued", "failed")
    assert [args[2] for _, args in executed] == [30.0, 60.0, 90.0]  # seconds before it may run again
    assert "run_after" in executed[0][0]


def test_claim_takes_due_jobs_and_expired_leases(monkeypatch):
    seen = []

    async def fake_fetch(query, *args):
        seen.append((query, args))
        return [{"id": 9, "kind": "memory.ingest", "payload": '{"a": 1}', "attempts": 2}]

    monkeypatch.setattr(db, "fetch", fake_fetch)
    job = asyncio.run(jobs.claim())
    assert job == jobs.Job(9, "memory.ingest", {"a": 1}, 2)
    [(query, args)] = seen
    assert "status IN ('queued', 'running') AND run_after <= now()" in query
    assert args == (jobs.LEASE_MINUTES,)


def test_derived_facts_carry_their_source(monkeypatch):
    executed = []

    async def fake_execute(query, *args):
        executed.append(args)
        return True

    monkeypatch.setattr(db, "execute", fake_execute)
    facts = [Fact("Finishes tasks before noon", "habit", "medium", None)]
    assert asyncio.run(jobs.enqueue_facts(USER, facts, source="derived")) == 1
    assert json.loads(executed[0][1])["source"] == "derived"
