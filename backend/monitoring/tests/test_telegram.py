"""Telegram alert delivery tests with a local HTTP server.

Verifies primary send, 3 retry attempts, fallback behavior, and token redaction.
"""

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from monitoring import telegram


@pytest.fixture
def server():
    received, status = [], {"code": 200}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append(
                (self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            )
            self.send_response(status["code"])
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield received, status, f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


@pytest.fixture(autouse=True)
def env(monkeypatch, server):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "SECRET-TOKEN")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "-100")
    monkeypatch.setenv("TELEGRAM_API_BASE", server[2])


def test_message_goes_to_the_bot_api(server):
    received, _, _ = server
    assert telegram.notify("[ALERT] x", sleep=lambda s: None) == "telegram"
    assert received == [("/botSECRET-TOKEN/sendMessage", {"chat_id": "-100", "text": "[ALERT] x"})]


def test_three_failures_use_the_fallback_and_never_log_the_token(server, caplog):
    received, status, _ = server
    status["code"] = 500
    fallback = []
    with caplog.at_level(logging.DEBUG):
        result = telegram.notify("[ALERT] x", sleep=lambda s: None, fallback=fallback.append)
    assert result == "fallback" and len(received) == 3
    assert fallback == [
        "[ALERT] Tempo monitoring could not deliver Telegram alerts after 3 attempts.\n[ALERT] x"
    ]
    assert "SECRET-TOKEN" not in caplog.text


def test_without_a_token_the_alert_is_only_logged(monkeypatch, caplog):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN")
    with caplog.at_level(logging.WARNING):
        assert telegram.notify("[ALERT] dev") == "telegram"
    assert "alert.dry_run" in caplog.text
