"""Structured JSON logging (monitoring: Structured Logger).

One JSON object per line on stdout, always with request_id, user_id, component
and level. Privacy rule: message text, prompts, replies and memory text are
never logged at INFO. To make that hard to get wrong, extra fields go through an
allowlist: a field that is not in ALLOWED_FIELDS is silently dropped.

Usage:
    log.info("request.done", extra=fields(status=200, duration_ms=12))
"""

import contextvars
import json
import logging
import re
import sys
import time
import uuid

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
user_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("user_id", default="-")

# Numbers, enums and IDs only. Never add a field that can hold user text.
ALLOWED_FIELDS = frozenset(
    {"method", "path", "status", "duration_ms", "component", "model", "ok", "json_valid",
     "tokens", "error_type", "count", "outcome", "check", "route", "job"}
)  # fmt: skip

_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def accept_request_id(value: str | None) -> str:
    """Reuse the caller's X-Request-ID if it is a short, plain token; otherwise make a new one.

    Anything else (spaces, newlines, very long values) could forge or break log lines.
    """
    return value if value and _REQUEST_ID.match(value) else uuid.uuid4().hex


def fields(**values) -> dict:
    """Build the `extra=` argument for a log call."""
    return {"fields": values}


class JsonFormatter(logging.Formatter):
    def __init__(self, component: str) -> None:
        super().__init__()
        self.component = component

    def format(self, record: logging.LogRecord) -> str:
        doc = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created))
            + f".{int(record.msecs):03d}Z",
            "level": record.levelname,
            "service": self.component,
            "logger": record.name,
            "request_id": request_id_var.get(),
            "user_id": user_id_var.get(),
            "message": record.getMessage(),
        }
        for key, value in getattr(record, "fields", {}).items():
            if key in ALLOWED_FIELDS:
                doc[key] = value
        if record.exc_info and record.exc_info[0] is not None:
            doc["error_type"] = record.exc_info[0].__name__  # type only; Sentry gets the stack
        return json.dumps(doc, default=str)


def configure_logging(component: str, level: str = "INFO") -> None:
    """Replace logging.basicConfig: every log line becomes JSON on stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(component))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    # httpx logs every request URL at INFO; our own request line already covers it.
<<<<<<< HEAD
    logging.getLogger("httpx").setLevel(logging.WARNING)
=======
    logging.getLogger("httpx").setLevel(logging.WARNING)
>>>>>>> main
