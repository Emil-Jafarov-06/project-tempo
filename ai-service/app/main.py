"""Tempo AI service: HTTP layer and wiring.

This file only (1) creates the shared objects at startup and connects them,
and (2) turns HTTP requests into calls to the modules that do the work.

Run:  uvicorn app.main:app --reload --port 8001
Docs: http://localhost:8001/docs
"""

import logging
import secrets
import time
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from app import db, health, jobs, memory_access, metrics, pipeline, sentry_setup
from app.config import Settings, get_settings
from app.llm import LLMError, OllamaClient
from app.logging_setup import accept_request_id, configure_logging, fields, request_id_var, user_id_var
from app.memory_access import MemoryUnavailable
from app.mock import mock_respond
from app.router import Fact
from app.schemas import (
    DerivedMemoriesRequest,
    DerivedMemoriesResponse,
    MemoryOut,
    MessageRequest,
    MessageResponse,
)
from app.vectors import QdrantStore, VectorStoreError

settings = get_settings()
configure_logging("ai-service", settings.log_level)  # JSON lines with request_id on every log line
sentry_setup.init(settings.sentry_dsn, settings.environment)  # no-op without AI_SENTRY_DSN
log = logging.getLogger("ai")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: open connections and build the LLM client. Shutdown: close them."""
    if settings.internal_token == "change-me":
        log.warning("AI_INTERNAL_TOKEN is still the default; set a real secret before deploying")
    await db.connect(settings.database_url)
    app.state.llm = OllamaClient(
        base_url=settings.ollama_url,
        chat_model=settings.chat_model,
        embed_model=settings.embed_model,
        timeout_seconds=settings.llm_timeout_seconds,
        context_tokens=settings.llm_context_tokens,
        max_output_tokens=settings.llm_max_output_tokens,
        recorder=metrics.record_llm_call,
    )
    app.state.vectors = QdrantStore(
        settings.qdrant_url, settings.qdrant_collection, settings.embed_dimensions
    )
    try:
        await app.state.vectors.ensure_collection()
    except VectorStoreError as exc:  # like Postgres: start anyway, /health/ready reports it
        log.warning("qdrant unavailable at startup: %s", exc)
    yield
    await app.state.vectors.close()
    await app.state.llm.close()
    await db.close()


app = FastAPI(title="Tempo AI Service", version="0.2.0", lifespan=lifespan)


@app.middleware("http")
async def request_id_and_logging(request: Request, call_next):
    """Give every request an ID (from the backend or new) and log one JSON line per request.

    The ID is stored in a context variable, so every log line written while handling
    this request (including from llm.py and pipeline.py) carries it automatically.
    Never log message text or prompts - only IDs, status and timing.
    """
    request_id = accept_request_id(request.headers.get("X-Request-ID"))
    request.state.request_id = request_id
    token = request_id_var.set(request_id)
    sentry_setup.tag_request(request_id)
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        log.info(
            "request.done",
            extra=fields(
                method=request.method,
                path=request.url.path,
                status=status,
                duration_ms=int((time.perf_counter() - started) * 1000),
            ),
        )
        request_id_var.reset(token)


def check_token(
    x_internal_token: str = Header(default=""),
    settings: Settings = Depends(get_settings),
) -> None:
    """Only our backend may call /v1 endpoints."""
    # compare_digest takes the same time whether the token is right or wrong (prevents timing attacks).
    # Compared as bytes: with str, a non-ASCII header value would raise TypeError and return 500, not 401.
    if not secrets.compare_digest(x_internal_token.encode(), settings.internal_token.encode()):
        log.warning("auth.internal_token_rejected")  # never log the value; the backend alerts on repeats
        raise HTTPException(status_code=401, detail="invalid internal token")


@app.get("/health/live")
def health_live() -> dict:
    """The process is running."""
    return {"status": "ok"}


@app.get("/health/ready")
async def health_ready(request: Request):
    """Every dependency is reachable. 503 with the failing checks if not."""
    checks = await health.readiness(request.app.state.llm, settings.qdrant_url)
    ready = all(value == "ok" for value in checks.values())
    body = {"status": "ok" if ready else "degraded", "mode": settings.mode, "checks": checks}
    return JSONResponse(body, status_code=200 if ready else 503)


@app.post("/v1/messages", response_model=MessageResponse, dependencies=[Depends(check_token)])
async def post_message(body: MessageRequest, request: Request) -> MessageResponse:
    request_id = request.state.request_id
    user_id_var.set(str(body.user_id))  # internal UUID: lets every log line of this request carry user_id
    if settings.mode == "mock":
        return mock_respond(body, request_id)
    try:
        return await pipeline.respond(
            body, request_id, request.app.state.llm, settings.chat_model, vectors=request.app.state.vectors
        )
    except LLMError as exc:
        log.error("ai.unavailable", extra=fields(error_type=type(exc).__name__))
        raise HTTPException(status_code=503, detail="AI temporarily unavailable") from exc


# ------------------------------------------------------------------ memories


@app.post(
    "/v1/memories/derived",
    status_code=202,
    response_model=DerivedMemoriesResponse,
    dependencies=[Depends(check_token)],
)
async def post_derived_memories(body: DerivedMemoriesRequest) -> DerivedMemoriesResponse:
    """Strong patterns from the Analyzer, as sentences. The Memory Manager stores them in the background.

    A matching candidate memory is promoted to active; an already known one gains evidence.
    """
    if settings.mode == "mock":  # nothing is stored in mock mode
        return DerivedMemoriesResponse(queued=len(body.facts))
    facts = [Fact(f.text, f.type, f.importance, f.expires_at) for f in body.facts]
    queued = await jobs.enqueue_facts(body.user_id, facts, source="derived")
    if queued == 0:
        raise HTTPException(status_code=503, detail="memory temporarily unavailable")
    return DerivedMemoriesResponse(queued=queued)


@app.get("/v1/users/{user_id}/memories", response_model=list[MemoryOut], dependencies=[Depends(check_token)])
async def get_memories(user_id: UUID, include_inactive: bool = False) -> list[MemoryOut]:
    """What Tempo has learned about a user. By default only candidate and active memories."""
    try:
        found = await memory_access.list_memories(user_id, include_inactive)
    except MemoryUnavailable as exc:
        raise HTTPException(status_code=503, detail="memory temporarily unavailable") from exc
    return [MemoryOut.model_validate(m, from_attributes=True) for m in found]


@app.delete("/v1/users/{user_id}/memories/{memory_id}", status_code=204, dependencies=[Depends(check_token)])
async def delete_memory(user_id: UUID, memory_id: UUID, request: Request) -> Response:
    """The user removed one memory ("that's not true anymore")."""
    try:
        found = await memory_access.forget_memory(user_id, memory_id, request.app.state.vectors)
    except MemoryUnavailable as exc:
        raise HTTPException(status_code=503, detail="memory temporarily unavailable") from exc
    if not found:
        raise HTTPException(status_code=404, detail="memory not found")
    return Response(status_code=204)


@app.delete("/v1/users/{user_id}", status_code=204, dependencies=[Depends(check_token)])
async def delete_user(user_id: UUID, request: Request) -> Response:
    """The account was deleted: remove every memory, vector and queued fact of this user."""
    try:
        await memory_access.forget_user(user_id, request.app.state.vectors)
    except MemoryUnavailable as exc:
        raise HTTPException(status_code=503, detail="memory temporarily unavailable") from exc
    return Response(status_code=204)
