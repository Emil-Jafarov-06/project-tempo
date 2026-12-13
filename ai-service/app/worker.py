"""Background worker: processes jobs from ai.jobs outside the request path.

Run:  python -m app.worker      (docker compose runs it as the ai-worker service)

The user never waits for this. A failed job is retried up to jobs.MAX_ATTEMPTS
times, then marked failed. Every few minutes the worker also expires memories
whose expires_at has passed ("sick this week" stops affecting plans), and every
hour it checks that PostgreSQL and Qdrant hold the same number of memories.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import replace

from app import db, jobs, memories, metrics, sentry_setup
from app.config import get_settings
from app.jobs import Job
from app.llm import LLMError, OllamaClient
from app.logging_setup import configure_logging
from app.memory_manager import MemoryManager, MemoryStoreError
from app.vectors import QdrantStore, VectorStoreError

log = logging.getLogger("ai.worker")

POLL_SECONDS = 2  # how long to wait when the queue is empty
EXPIRE_EVERY_SECONDS = 300
CONSISTENCY_EVERY_SECONDS = 3600
HEARTBEAT_EVERY_SECONDS = 30
RETRYABLE = (LLMError, VectorStoreError, MemoryStoreError)
Handler = Callable[[dict, int], Awaitable[str]]


async def handle(job: Job, handlers: dict[str, Handler]) -> str:
    """Run one job and record the outcome. Returns "done", "queued" (will retry) or "failed"."""
    handler = handlers.get(job.kind)
    if handler is None:
        log.error("job %s: unknown kind %s", job.id, job.kind)
        await jobs.fail(replace(job, attempts=jobs.MAX_ATTEMPTS))  # no retry: it can never succeed
        return "failed"
    try:
        outcome = await handler(job.payload, job.id)
    except RETRYABLE as exc:
        status = await jobs.fail(job)
        log.warning("job %s (%s) attempt %d failed: %s -> %s", job.id, job.kind, job.attempts, exc, status)
        return status
    await jobs.finish(job)
    if job.kind == jobs.MEMORY_INGEST:
        await metrics.record_memory_op(outcome, job.payload.get("source", "user"))
    log.info("job %s (%s) done: %s", job.id, job.kind, outcome)
    return "done"


async def expire_memories(vectors: QdrantStore) -> int:
    expired = await memories.expire_due()
    for memory_id in expired or []:
        try:
            await vectors.set_status(memory_id, "expired")
        except VectorStoreError as exc:  # Postgres is the truth; Qdrant catches up on the next rebuild
            log.warning("could not mark memory expired in qdrant: %s", exc)
    await metrics.record_memory_op("expire", "system", len(expired or []))
    return len(expired or [])


async def check_consistency(vectors: QdrantStore) -> bool:
    """Every memory row should have exactly one vector. A mismatch feeds the "Memory consistency" alert."""
    rows = await memories.count()
    try:
        points = await vectors.count()
    except VectorStoreError as exc:
        log.warning("consistency check skipped: %s", exc)
        return True
    if rows is not None and rows != points:
        log.warning("memory_consistency mismatch: %d rows in postgres, %d points in qdrant", rows, points)
        return False
    return True


async def run(handlers: dict[str, Handler], vectors: QdrantStore, stop: asyncio.Event) -> None:
    """Main loop: take a job, process it, repeat. Sleeps briefly when there's nothing to do."""
    next_expiry = next_check = next_beat = 0.0
    while not stop.is_set():
        if time.monotonic() >= next_beat:
            await metrics.heartbeat("ai-worker")
            next_beat = time.monotonic() + HEARTBEAT_EVERY_SECONDS
        if time.monotonic() >= next_check:
            await check_consistency(vectors)
            next_check = time.monotonic() + CONSISTENCY_EVERY_SECONDS
        if time.monotonic() >= next_expiry:
            count = await expire_memories(vectors)
            if count:
                log.info("expired %d memories", count)
            next_expiry = time.monotonic() + EXPIRE_EVERY_SECONDS
        job = await jobs.claim()
        if job is None:
            try:
                await asyncio.wait_for(stop.wait(), timeout=POLL_SECONDS)
            except asyncio.TimeoutError:  # not the builtin TimeoutError on Python 3.10
                pass
            continue
        await handle(job, handlers)


async def main() -> None:
    settings = get_settings()
    configure_logging("ai-worker", settings.log_level)  # JSON lines, same format as the service
    sentry_setup.init(settings.sentry_dsn, settings.environment, component="ai-worker")
    await db.connect(settings.database_url)
    llm = OllamaClient(
        base_url=settings.ollama_url,
        chat_model=settings.chat_model,
        embed_model=settings.embed_model,
        timeout_seconds=settings.llm_timeout_seconds,
        context_tokens=settings.llm_context_tokens,
        max_output_tokens=settings.llm_max_output_tokens,
        recorder=metrics.record_llm_call,
    )
    vectors = QdrantStore(settings.qdrant_url, settings.qdrant_collection, settings.embed_dimensions)
    try:
        await vectors.ensure_collection()
    except VectorStoreError as exc:
        log.warning("qdrant unavailable at startup: %s", exc)
    manager = MemoryManager(llm, vectors)
    log.info("worker started")
    try:
        await run({jobs.MEMORY_INGEST: manager.ingest}, vectors, asyncio.Event())
    finally:
        await vectors.close()
        await llm.close()
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
