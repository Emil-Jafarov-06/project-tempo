"""The only code that talks to Ollama.

Every LLM call goes through OllamaClient.chat_json() or .embed(), so
timeouts, retries and measurement are handled in one place:
- JSON answers are forced into a Pydantic schema (Ollama's `format` field).
- Qwen3's "thinking" is turned off: we want fast, structured answers.
- Each call is reported to an optional recorder (numbers only, never text).
"""

import logging
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.metrics import LLMCall, Recorder

log = logging.getLogger("ai.llm")

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """The model was unreachable, too slow, or returned something unusable."""


class LLMOutputError(LLMError):
    """Ollama answered, but the answer did not match the requested schema.

    A separate type because callers treat it differently from an outage:
    asking again can help, while a 503 is right when Ollama is down.
    """


class OllamaClient:
    """A small client for the three Ollama endpoints we use: /api/chat, /api/embed, /api/tags."""

    def __init__(
        self,
        base_url: str,
        chat_model: str,
        embed_model: str,
        timeout_seconds: float = 60,
        context_tokens: int = 6144,
        max_output_tokens: int = 1536,
        recorder: Recorder | None = None,
        transport: httpx.AsyncBaseTransport | None = None,  # tests pass a fake Ollama here
    ) -> None:
        self.chat_model = chat_model
        self.embed_model = embed_model
        self.context_tokens = context_tokens
        self.max_output_tokens = max_output_tokens
        self._recorder = recorder
        self._http = httpx.AsyncClient(base_url=base_url, timeout=timeout_seconds, transport=transport)

    async def close(self) -> None:
        await self._http.aclose()

    async def chat_json(
        self, component: str, messages: list[dict], schema: type[T], temperature: float = 0.2
    ) -> T:
        """Ask the chat model for an answer that must match `schema`.

        messages:  [{"role": "system" | "user" | "assistant", "content": "..."}]
        component: who is calling ("router", "planner", ...), used in metrics.
        """
        payload = {
            "model": self.chat_model,
            "messages": messages,
            "format": schema.model_json_schema(),
            "stream": False,
            "think": False,
            "options": {
                "temperature": temperature,
                "num_ctx": self.context_tokens,
                "num_predict": self.max_output_tokens,  # cut-off JSON fails validation -> retry/fallback
            },
        }
        started = time.perf_counter()
        ok, json_valid, tokens = False, False, None
        try:
            data = await self._post("/api/chat", payload)
            tokens = data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
            result = schema.model_validate_json(data["message"]["content"])
            ok, json_valid = True, True
            return result
        except ValidationError as exc:
            raise LLMOutputError(f"{component}: model output did not match the schema") from exc
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise LLMError(f"{component}: ollama call failed ({type(exc).__name__})") from exc
        finally:
            await self._record(component, self.chat_model, started, ok, json_valid, tokens)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Turn texts into vectors with the embedding model (bge-m3: 1024 numbers each)."""
        started = time.perf_counter()
        ok, tokens = False, None
        try:
            data = await self._post("/api/embed", {"model": self.embed_model, "input": texts})
            tokens = data.get("prompt_eval_count")
            vectors = data["embeddings"]
            ok = True
            return vectors
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise LLMError(f"embed: ollama call failed ({type(exc).__name__})") from exc
        finally:
            await self._record("embed", self.embed_model, started, ok, None, tokens)

    async def missing_models(self) -> list[str]:
        """Configured models that Ollama hasn't downloaded. Raises httpx.HTTPError if Ollama is down."""
        response = await self._http.get("/api/tags", timeout=3)
        response.raise_for_status()
        installed = {m["name"] for m in response.json().get("models", [])}
        installed |= {name.removesuffix(":latest") for name in installed}  # "bge-m3:latest" == "bge-m3"
        return [m for m in (self.chat_model, self.embed_model) if m not in installed]

    async def _post(self, path: str, payload: dict) -> dict:
        """POST to Ollama, retrying once if the connection itself fails (e.g. Ollama restarting)."""
        try:
            response = await self._http.post(path, json=payload)
        except httpx.ConnectError:
            log.warning("ollama connection failed, retrying once")
            response = await self._http.post(path, json=payload)
        response.raise_for_status()
        return response.json()

    async def _record(
        self, component: str, model: str, started: float, ok: bool, json_valid: bool | None, tokens
    ) -> None:
        if self._recorder is None:
            return
        latency_ms = int((time.perf_counter() - started) * 1000)
        await self._recorder(LLMCall(component, model, latency_ms, ok, json_valid, tokens))
