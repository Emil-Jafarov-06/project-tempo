def test_live_needs_no_auth(client):
    r = client.get("/health/live")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def _fake_checks(monkeypatch, postgres="ok", qdrant="ok", ollama="ok"):
    """Replace the three real checks so the tests don't need Docker."""
    from app import health
    from app.main import app

    async def fixed(value):
        return value

    monkeypatch.setattr(health, "check_postgres", lambda: fixed(postgres))
    monkeypatch.setattr(health, "check_qdrant", lambda url: fixed(qdrant))
    monkeypatch.setattr(health, "check_ollama", lambda llm: fixed(ollama))
    monkeypatch.setattr(app.state, "llm", None, raising=False)


def test_ready_when_everything_is_up(client, monkeypatch):
    _fake_checks(monkeypatch)
    r = client.get("/health/ready")
    assert r.status_code == 200
    assert r.json() == {
        "status": "ok",
        "mode": "mock",
        "checks": {"postgres": "ok", "qdrant": "ok", "ollama": "ok"},
    }


def test_ready_returns_503_when_something_is_down(client, monkeypatch):
    _fake_checks(monkeypatch, qdrant="down", ollama="missing model: bge-m3")
    r = client.get("/health/ready")
    assert r.status_code == 503
    assert r.json()["status"] == "degraded"
    assert r.json()["checks"]["ollama"] == "missing model: bge-m3"


def test_request_id_is_echoed(client):
    r = client.get("/health/live", headers={"X-Request-ID": "abc123"})
    assert r.headers["X-Request-ID"] == "abc123"


def test_request_id_is_generated_when_missing(client):
    r = client.get("/health/live")
    assert r.headers["X-Request-ID"]
