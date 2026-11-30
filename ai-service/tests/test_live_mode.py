"""/v1/messages in live mode, with a scripted LLM instead of Ollama."""

import pytest

from app import main
from app.llm import LLMError
from tests.fakes import ScriptedLLM

GOOD = {
    "reply": "Moved to Friday.",
    "operations": [
        {
            "op": "move",
            "event": "E1",
            "start": "2026-11-27 09:00",
            "end": "2026-11-27 10:57",
            "reason": "Morning.",
        }
    ],
}


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setattr(main.settings, "mode", "live")

    def use(llm):
        monkeypatch.setattr(main.app.state, "llm", llm, raising=False)

    return use


def test_live_plan(client, auth, base_request, live):
    live(ScriptedLLM(GOOD))
    r = client.post("/v1/messages", json=base_request, headers=auth)
    assert r.status_code == 200
    data = r.json()
    assert data["plan"]["operations"][0]["event_id"] == "22222222-2222-4222-8222-222222222222"
    assert data["plan"]["operations"][0]["start"] == "2026-11-27T09:00:00+04:00"
    assert data["model_version"] == "qwen3:8b+planner-v1"


def test_live_outage_returns_503(client, auth, base_request, live):
    live(ScriptedLLM(LLMError("down")))
    r = client.post("/v1/messages", json=base_request, headers=auth)
    assert r.status_code == 503
