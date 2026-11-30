"""The readiness checks themselves, with fake dependencies."""

import asyncio

import httpx

from app import db, health
from app.llm import OllamaClient


def run(coro):
    return asyncio.run(coro)


def ollama_with(handler) -> OllamaClient:
    return OllamaClient("http://ollama.test", "qwen3:8b", "bge-m3", transport=httpx.MockTransport(handler))


def test_ollama_ok_when_both_models_present():
    tags = {"models": [{"name": "qwen3:8b"}, {"name": "bge-m3:latest"}]}
    assert run(health.check_ollama(ollama_with(lambda r: httpx.Response(200, json=tags)))) == "ok"


def test_ollama_reports_missing_model():
    tags = {"models": [{"name": "qwen3:8b"}]}
    assert run(health.check_ollama(ollama_with(lambda r: httpx.Response(200, json=tags)))) == (
        "missing model: bge-m3"
    )


def test_ollama_down():
    def refuse(request):
        raise httpx.ConnectError("refused")

    assert run(health.check_ollama(ollama_with(refuse))) == "down"


def test_postgres_down_when_not_connected():
    assert db._pool is None
    assert run(health.check_postgres()) == "down"


def test_qdrant_down_when_unreachable():
    assert run(health.check_qdrant("http://127.0.0.1:1")) == "down"
