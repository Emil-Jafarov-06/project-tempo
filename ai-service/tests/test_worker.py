"""Worker: one job's outcome (done / retry / failed) and the job-claiming SQL."""

import asyncio
import json

import pytest

from app import db, jobs, worker
from app.jobs import Job
from app.llm import LLMError


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def statuses(monkeypatch):
    seen = []

    async def execute(query, *args):
        if "ai.jobs" in query:  # job status changes only; monitoring rows are tested separately
            seen.append(args[1] if len(args) > 1 else "done")
        return True

    monkeypatch.setattr(db, "execute", execute)
    return seen


def job(attempts=1, kind=jobs.MEMORY_INGEST) -> Job:
    return Job(id=1, kind=kind, payload={"text": "x"}, attempts=attempts)


def test_successful_job_is_done(statuses):
    async def ok(payload, job_id):
        return "add"

    assert run(worker.handle(job(), {jobs.MEMORY_INGEST: ok})) == "done"
    assert statuses == ["done"]


def test_outage_is_retried_then_given_up(statuses):
    async def down(payload, job_id):
        raise LLMError("ollama down")

    assert run(worker.handle(job(attempts=1), {jobs.MEMORY_INGEST: down})) == "queued"
    assert run(worker.handle(job(attempts=jobs.MAX_ATTEMPTS), {jobs.MEMORY_INGEST: down})) == "failed"


def test_unknown_kind_fails_immediately(statuses):
    assert run(worker.handle(job(kind="nonsense"), {})) == "failed"


def test_claim_parses_the_jsonb_payload(monkeypatch):
    captured = []

    async def fetch(query, *args):
        captured.append(query)
        return [{"id": 5, "kind": "memory.ingest", "payload": json.dumps({"text": "hi"}), "attempts": 1}]

    monkeypatch.setattr(db, "fetch", fetch)
    claimed = run(jobs.claim())
    assert claimed == Job(5, "memory.ingest", {"text": "hi"}, 1)
    assert "FOR UPDATE SKIP LOCKED" in captured[0]


def test_claim_with_empty_queue_or_no_database():
    assert db._pool is None
    assert run(jobs.claim()) is None


def test_consistency_check(monkeypatch):
    from app import memories

    class Vectors:
        def __init__(self, n):
            self.n = n

        async def count(self):
            return self.n

    async def three():
        return 3

    monkeypatch.setattr(memories, "count", three)
    assert run(worker.check_consistency(Vectors(3))) is True
    assert run(worker.check_consistency(Vectors(2))) is False


# ------------------------------------------------------------------ monitoring rows


@pytest.fixture
def writes(monkeypatch):
    seen = []

    async def execute(query, *args):
        seen.append((query, args))
        return True

    monkeypatch.setattr(db, "execute", execute)
    return seen


def test_memory_operation_is_recorded_with_its_source(writes):
    async def ok(payload, job_id):
        return "update"

    derived = Job(id=2, kind=jobs.MEMORY_INGEST, payload={"text": "x", "source": "derived"}, attempts=1)
    run(worker.handle(derived, {jobs.MEMORY_INGEST: ok}))
    [(query, args)] = [w for w in writes if "ai.memory_ops" in w[0]]
    assert args == ("update", "derived", 1)


def test_failed_job_records_no_memory_operation(writes):
    async def down(payload, job_id):
        raise LLMError("down")

    run(worker.handle(job(), {jobs.MEMORY_INGEST: down}))
    assert not [w for w in writes if "ai.memory_ops" in w[0]]


def test_heartbeat_is_written_on_start(writes, monkeypatch):
    async def no_job():
        return None

    async def nothing(vectors):
        return 0

    async def consistent(vectors):
        return True

    monkeypatch.setattr(jobs, "claim", no_job)
    monkeypatch.setattr(worker, "expire_memories", nothing)
    monkeypatch.setattr(worker, "check_consistency", consistent)

    async def one_loop():
        stop = asyncio.Event()
        task = asyncio.create_task(worker.run({}, None, stop))
        await asyncio.sleep(0.05)
        stop.set()
        await task

    run(one_loop())
    assert any("ai.heartbeats" in query and args == ("ai-worker",) for query, args in writes)
