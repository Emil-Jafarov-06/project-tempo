"""OllamaClient tests with a fake Ollama (no Docker needed)."""

import asyncio
import json

import httpx
import pytest
from pydantic import BaseModel

from app.llm import LLMError, OllamaClient
from app.metrics import LLMCall


class Capital(BaseModel):
    country: str
    capital: str


def make_client(handler, recorded: list | None = None) -> OllamaClient:
    """An OllamaClient whose HTTP requests are answered by `handler` instead of a real Ollama."""

    async def recorder(call: LLMCall) -> None:
        if recorded is not None:
            recorded.append(call)

    return OllamaClient(
        base_url="http://ollama.test",
        chat_model="qwen3:8b",
        embed_model="bge-m3",
        recorder=recorder,
        transport=httpx.MockTransport(handler),
    )


def run(coro):
    return asyncio.run(coro)


def chat_reply(content: dict | str, **extra) -> httpx.Response:
    text = content if isinstance(content, str) else json.dumps(content)
    return httpx.Response(200, json={"message": {"content": text}, **extra})


def test_chat_json_sends_schema_and_parses_answer():
    sent = {}

    def handler(request):
        sent.update(json.loads(request.content))
        return chat_reply({"country": "Azerbaijan", "capital": "Baku"})

    result = run(make_client(handler).chat_json("test", [{"role": "user", "content": "?"}], Capital))

    assert result == Capital(country="Azerbaijan", capital="Baku")
    assert sent["format"] == Capital.model_json_schema()
    assert sent["think"] is False
    assert sent["stream"] is False
    assert sent["options"]["num_ctx"] == 6144
    assert (
        sent["options"]["num_predict"] == 1536
    )  # a runaway answer is cut off instead of hitting the timeout


def test_successful_call_is_recorded():
    recorded = []
    handler = lambda r: chat_reply({"country": "A", "capital": "B"}, prompt_eval_count=40, eval_count=9)  # noqa: E731
    run(make_client(handler, recorded).chat_json("planner", [], Capital))

    [call] = recorded
    assert (call.component, call.model, call.ok, call.json_valid, call.tokens) == (
        "planner",
        "qwen3:8b",
        True,
        True,
        49,
    )
    assert call.latency_ms >= 0


def test_answer_that_breaks_schema_raises_and_is_recorded_as_invalid():
    recorded = []
    client = make_client(lambda r: chat_reply({"country": "Azerbaijan"}), recorded)
    with pytest.raises(LLMError, match="did not match the schema"):
        run(client.chat_json("router", [], Capital))
    assert recorded[0].ok is False and recorded[0].json_valid is False


def test_server_error_raises_llm_error():
    client = make_client(lambda r: httpx.Response(500, json={"error": "out of memory"}))
    with pytest.raises(LLMError, match="ollama call failed"):
        run(client.chat_json("test", [], Capital))


def test_connection_error_is_retried_once():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectError("refused")
        return chat_reply({"country": "A", "capital": "B"})

    assert run(make_client(handler).chat_json("test", [], Capital)).capital == "B"
    assert len(calls) == 2


def test_second_connection_error_gives_up():
    def handler(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(LLMError):
        run(make_client(handler).chat_json("test", [], Capital))


def test_embed_returns_vectors_and_records_without_json_flag():
    recorded = []
    vectors = {"embeddings": [[0.1, 0.2], [0.3, 0.4]]}
    client = make_client(lambda r: httpx.Response(200, json=vectors), recorded)
    assert run(client.embed(["a", "b"])) == [[0.1, 0.2], [0.3, 0.4]]
    assert recorded[0].component == "embed" and recorded[0].json_valid is None


def test_missing_models():
    tags = {"models": [{"name": "qwen3:8b"}, {"name": "bge-m3:latest"}]}
    assert run(make_client(lambda r: httpx.Response(200, json=tags)).missing_models()) == []

    only_chat = {"models": [{"name": "qwen3:8b"}]}
    assert run(make_client(lambda r: httpx.Response(200, json=only_chat)).missing_models()) == ["bge-m3"]


def test_works_without_a_recorder():
    client = OllamaClient(
        "http://ollama.test",
        "qwen3:8b",
        "bge-m3",
        transport=httpx.MockTransport(lambda r: chat_reply({"country": "A", "capital": "B"})),
    )
    assert run(client.chat_json("test", [], Capital)).country == "A"
