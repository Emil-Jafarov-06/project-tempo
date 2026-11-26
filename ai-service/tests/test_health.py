def test_live_needs_no_auth(client):
    r = client.get("/health/live")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_ready_reports_mode(client):
    r = client.get("/health/ready")
    assert r.status_code == 200
    assert r.json()["mode"] == "mock"


def test_request_id_is_echoed(client):
    r = client.get("/health/live", headers={"X-Request-ID": "abc123"})
    assert r.headers["X-Request-ID"] == "abc123"


def test_request_id_is_generated_when_missing(client):
    r = client.get("/health/live")
    assert r.headers["X-Request-ID"]
