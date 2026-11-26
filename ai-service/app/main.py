"""Tempo AI service.

Run:  uvicorn app.main:app --reload --port 8001
Docs: http://localhost:8001/docs
"""

import logging
import secrets
import time
import uuid

from fastapi import Depends, FastAPI, Header, HTTPException, Request

from app.config import Settings, get_settings
from app.mock import mock_respond
from app.schemas import MessageRequest, MessageResponse

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ai")

app = FastAPI(title="Tempo AI Service", version="0.1.0")


@app.middleware("http")
async def request_id_and_logging(request: Request, call_next):
    """Give every request an ID (from the backend or new) and log one line per request.

    Never log message text or prompts - only IDs, status and timing.
    """
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    request.state.request_id = request_id
    started = time.perf_counter()

    response = await call_next(request)

    response.headers["X-Request-ID"] = request_id
    ms = (time.perf_counter() - started) * 1000
    log.info(
        "request_id=%s %s %s -> %s (%.0f ms)",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        ms,
    )
    return response


def check_token(
    x_internal_token: str = Header(default=""),
    settings: Settings = Depends(get_settings),
) -> None:
    """Only our backend may call /v1 endpoints."""
    # compare_digest takes the same time whether the token is right or wrong (prevents timing attacks)
    if not secrets.compare_digest(x_internal_token, settings.internal_token):
        raise HTTPException(status_code=401, detail="invalid internal token")


@app.get("/health/live")
def health_live() -> dict:
    return {"status": "ok"}


@app.get("/health/ready")
def health_ready() -> dict:
    # Step 1 adds real checks for PostgreSQL, Qdrant and Ollama.
    return {"status": "ok", "mode": settings.mode}


@app.post("/v1/messages", response_model=MessageResponse, dependencies=[Depends(check_token)])
def post_message(body: MessageRequest, request: Request) -> MessageResponse:
    if settings.mode == "mock":
        return mock_respond(body, request.state.request_id)
    raise HTTPException(status_code=503, detail="live mode not implemented yet")
