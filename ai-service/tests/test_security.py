"""X-Internal-Token and X-Request-ID behaviour of the HTTP layer."""


def test_missing_token_is_401(client, base_request):
    assert client.post("/v1/messages", json=base_request).status_code == 401


def test_wrong_token_is_401(client, base_request):
    r = client.post("/v1/messages", json=base_request, headers={"X-Internal-Token": "nope"})
    assert r.status_code == 401


def test_non_ascii_token_is_401_not_500(client, base_request):
    r = client.post(
        "/v1/messages", json=base_request, headers={"X-Internal-Token": "tökén".encode("latin-1")}
    )
    assert r.status_code == 401


def test_health_needs_no_token(client):
    assert client.get("/health/live").status_code == 200


def test_unsafe_request_id_is_replaced(client):
    r = client.get("/health/live", headers={"X-Request-ID": '{"forged": "yes"}'})
    assert r.headers["X-Request-ID"] != '{"forged": "yes"}'
    assert len(r.headers["X-Request-ID"]) == 32
