"""Watchdog tests. No Docker, no internet: services are faked, Telegram is a local HTTP server."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import watchdog as w

OK_READY = {"status": "ok", "checks": {"postgres": "ok", "qdrant": "ok", "ollama": "ok"}}


class FakeWorld:
    """Stands in for the network: maps URL -> (status, body). Remove a URL to make it unreachable."""

    def __init__(self):
        self.responses = {
            "http://ai/health/live": (200, {"status": "ok"}),
            "http://ai/health/ready": (200, OK_READY),
        }

    def fetch(self, url, timeout=5):
        return self.responses.get(url, (None, {}))


class Harness:
    def __init__(self, targets=None):
        self.world = FakeWorld()
        self.sent = []
        self.now = 0.0
        self.disk_free = 0.5
        config = w.Config(targets=targets or {"ai-service": "http://ai"})
        self.dog = w.Watchdog(config, notify=self._notify, fetch_fn=self.world.fetch,
                              free_fraction=lambda: self.disk_free, clock=lambda: self.now)  # fmt: skip

    def _notify(self, text):
        self.sent.append(text)
        return True

    def tick(self, times=1, seconds=30):
        for _ in range(times):
            self.dog.tick()
            self.now += seconds


@pytest.fixture
def h():
    return Harness()


def test_healthy_system_sends_nothing(h):
    h.tick(5)
    assert h.sent == []


def test_service_down_alerts_on_third_failure_only_once(h):
    del h.world.responses["http://ai/health/live"]
    h.tick(2)
    assert h.sent == []  # 2 failures are not enough
    h.tick(1)
    assert h.sent == ["[ALERT] Tempo AI service is DOWN. Health checks failed 3 times consecutively (threshold: 3)."]
    h.tick(5)
    assert len(h.sent) == 1  # no repeat inside the 15-minute cooldown


def test_reminder_after_15_minutes_then_resolved(h):
    del h.world.responses["http://ai/health/live"]
    h.tick(3)
    h.tick(29)  # 29 more passes of 30 s = 14.5 minutes
    assert len(h.sent) == 1
    h.tick(2)
    assert len(h.sent) == 2 and h.sent[1].startswith("[ALERT] (still failing)")
    h.world.responses["http://ai/health/live"] = (200, {"status": "ok"})
    h.tick()
    assert h.sent[-1] == "[RESOLVED] Tempo AI service is back up."
    h.tick(3)
    assert h.sent[-1].startswith("[RESOLVED]") and len(h.sent) == 3  # resolved is sent once


def test_a_single_blip_is_ignored(h):
    live = h.world.responses.pop("http://ai/health/live")
    h.tick(2)
    h.world.responses["http://ai/health/live"] = live
    h.tick(2)
    del h.world.responses["http://ai/health/live"]
    h.tick(2)
    assert h.sent == []  # the counter restarts after a success


def test_dependency_down_uses_the_ready_body(h):
    h.world.responses["http://ai/health/ready"] = (
        503, {"status": "degraded", "checks": {"postgres": "ok", "qdrant": "down", "ollama": "ok"}})  # fmt: skip
    h.tick(3)
    assert h.sent == ["[ALERT] Tempo vector database is unavailable. Semantic memory retrieval may be affected. Failed 3 consecutive checks (threshold: 3)."]
    h.world.responses["http://ai/health/ready"] = (200, OK_READY)
    h.tick()
    assert h.sent[-1] == "[RESOLVED] qdrant is reachable again."


def test_mock_mode_does_not_require_qdrant_or_ollama(h):
    h.world.responses["http://ai/health/ready"] = (
        503, {"mode": "mock", "checks": {"postgres": "ok", "qdrant": "down", "ollama": "down"}})  # fmt: skip
    h.tick(5)
    assert h.sent == []


def test_mock_mode_still_requires_postgres(h):
    h.world.responses["http://ai/health/ready"] = (
        503, {"mode": "mock", "checks": {"postgres": "down", "qdrant": "down", "ollama": "down"}})  # fmt: skip
    h.tick(3)
    assert h.sent == ["[ALERT] Tempo database is unavailable. Check PostgreSQL connectivity. Failed 3 consecutive checks (threshold: 3)."]


def test_missing_model_reason_is_included(h):
    h.world.responses["http://ai/health/ready"] = (
        503, {"checks": {"postgres": "ok", "qdrant": "ok", "ollama": "missing model: bge-m3"}})  # fmt: skip
    h.tick(3)
    assert "Check Ollama and model availability. (missing model: bge-m3)" in h.sent[0] and "threshold: 3" in h.sent[0]


def test_dict_style_checks_from_the_backend_are_understood():
    h = Harness(targets={"backend": "http://be"})
    h.world.responses["http://be/health/live"] = (200, {"status": "ok"})
    h.world.responses["http://be/health/ready"] = (
        503, {"checks": {"postgres": {"ok": False, "error": "OperationalError"},
                         "qdrant": {"ok": True}, "ollama": {"ok": True}}})  # fmt: skip
    h.tick(3)
    assert h.sent == ["[ALERT] Tempo database is unavailable. Check PostgreSQL connectivity. (OperationalError) Failed 3 consecutive checks (threshold: 3)."]


def test_unreachable_ready_endpoint_does_not_cause_false_dependency_alerts(h):
    del h.world.responses["http://ai/health/ready"]  # live works, ready times out
    h.tick(5)
    assert h.sent == []


def test_dependencies_are_not_checked_when_the_service_is_down(h):
    del h.world.responses["http://ai/health/live"]
    h.world.responses["http://ai/health/ready"] = (503, {"checks": {"postgres": "down", "qdrant": "down", "ollama": "down"}})  # fmt: skip
    h.tick(3)
    assert len(h.sent) == 1 and "AI service is DOWN" in h.sent[0]  # one outage, one alert


def test_stale_worker_heartbeat_alerts_but_only_while_postgres_is_up():
    h = Harness(targets={"backend": "http://be"})
    h.world.responses["http://be/health/live"] = (200, {"status": "ok"})
    ready = {"checks": {"postgres": {"ok": True}, "qdrant": {"ok": True}, "ollama": {"ok": True}},
             "info": {"worker_age_s": 300, "alert_manager_age_s": 20}}  # fmt: skip
    h.world.responses["http://be/health/ready"] = (200, ready)
    h.tick(3)
    assert h.sent == ["[ALERT] Tempo background worker stalled. No heartbeat for 2 minutes."]
    # PostgreSQL goes down: heartbeat ages are unknown, so no new heartbeat alert is made for them.
    ready["checks"]["postgres"] = {"ok": False}
    h.tick(5)
    assert not any("Alert Manager" in m for m in h.sent)


def test_stale_ai_worker_heartbeat_alerts():
    h = Harness(targets={"backend": "http://be"})
    h.world.responses["http://be/health/live"] = (200, {"status": "ok"})
    ready = {"checks": {"postgres": {"ok": True}},
             "info": {"worker_age_s": 20, "alert_manager_age_s": 20, "ai_worker_age_s": 400}}  # fmt: skip
    h.world.responses["http://be/health/ready"] = (200, ready)
    h.tick(3)
    assert h.sent == ["[ALERT] Tempo AI worker stalled. Chat facts are not being turned into memories."]


def test_low_disk_is_a_warning_sent_immediately_and_resolves(h):
    h.disk_free = 0.04
    h.tick()
    assert h.sent == ["[WARNING] Tempo server disk space is low. Less than 10% remains."]
    h.disk_free = 0.30
    h.tick()
    assert h.sent[-1] == "[RESOLVED] Disk space is back above 10%."


def test_failed_delivery_is_retried_on_the_next_pass():
    h = Harness()
    results = iter([False, True])
    h.dog.notify = lambda text: (h.sent.append(text), next(results))[1]
    del h.world.responses["http://ai/health/live"]
    h.tick(3)  # third failure: delivery fails
    h.tick(1)  # next pass: sent again, this time delivered
    h.tick(3)
    assert len(h.sent) == 2


# ---------------------------------------------------------------- Telegram


class FakeTelegram:
    """A local HTTP server that records requests and answers with a chosen status."""

    def __init__(self, status=200):
        self.status, self.requests = status, []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers["Content-Length"])
                outer.requests.append((self.path, json.loads(self.rfile.read(length))))
                self.send_response(outer.status)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()


@pytest.fixture
def telegram():
    servers = []

    def make(status=200):
        servers.append(FakeTelegram(status))
        return servers[-1]

    yield make
    for server in servers:
        server.close()


def notifier_for(server, fallback=None):
    config = w.Config(telegram_token="SECRET-TOKEN", telegram_chat_id="-100", telegram_api=server.url)
    return w.Notifier(config, sleep=lambda s: None, fallback=fallback)


def test_telegram_message_is_posted_to_the_bot_api(telegram):
    server = telegram(200)
    assert notifier_for(server).send("[ALERT] test") is True
    assert server.requests == [("/botSECRET-TOKEN/sendMessage", {"chat_id": "-100", "text": "[ALERT] test"})]


def test_three_failed_attempts_use_the_fallback_and_never_log_the_token(telegram, capsys):
    server = telegram(500)
    fallback_messages = []
    assert notifier_for(server, fallback_messages.append).send("[ALERT] test") is False
    assert len(server.requests) == 3
    assert fallback_messages == [
        "[ALERT] Tempo monitoring could not deliver Telegram alerts after 3 attempts. [ALERT] test"
    ]
    assert "SECRET-TOKEN" not in capsys.readouterr().out


def test_without_a_token_alerts_are_only_printed(capsys):
    assert w.Notifier(w.Config()).send("[ALERT] dev") is True
    assert "alert.dry_run" in capsys.readouterr().out


def test_fetch_reads_the_json_body_of_a_503(telegram):
    server = telegram(503)  # the fake answers POST only, so use a tiny GET server instead
    server.close()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(503)
            self.end_headers()
            self.wfile.write(b'{"status": "degraded"}')

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        assert w.fetch(f"http://127.0.0.1:{httpd.server_port}/health/ready") == (503, {"status": "degraded"})
    finally:
        httpd.shutdown()
    assert w.fetch("http://127.0.0.1:1/health/live", timeout=1) == (None, {})
