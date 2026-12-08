"""Sentry for the AI service, with user data removed before anything leaves the process.

Sentry is optional: with no DSN (local development, tests) or without the
sentry-sdk package installed, every function here does nothing.

What the scrubber removes (see scrub_event): request bodies, cookies, query
strings, local variables, breadcrumbs, and the message of any exception that is
not a known infrastructure error (validation errors often echo the input).
"""

try:
    import sentry_sdk
except ImportError:  # the SDK is optional in development
    sentry_sdk = None

# Header and field names whose values are never sent.
SENSITIVE = frozenset(
    {"message", "prompt", "system_prompt", "text", "reply", "memory", "memories", "recent_turns",
     "content", "note", "authorization", "cookie", "set-cookie", "x-internal-token"}
)  # fmt: skip

# Exception types whose message is safe (it describes the network, not the user).
SAFE_EXCEPTIONS = frozenset(
    {"ConnectError", "ConnectTimeout", "ReadTimeout", "TimeoutError", "ConnectionError",
     "OSError", "LLMError", "PostgresError", "InterfaceError"}
)  # fmt: skip


def _scrub(value, depth: int = 0):
    if depth > 6:
        return "[Filtered]"
    if isinstance(value, dict):
        return {
            k: "[Filtered]" if str(k).lower() in SENSITIVE else _scrub(v, depth + 1)
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_scrub(v, depth + 1) for v in value]
    return value


def scrub_event(event: dict, hint=None) -> dict:
    """Sentry before_send hook. Also used for transactions."""
    request = event.get("request") or {}
    for key in ("data", "cookies", "query_string"):
        request.pop(key, None)
    if "headers" in request:
        request["headers"] = _scrub(request["headers"])
    if request:
        event["request"] = request

    if "user" in event:
        event["user"] = {"id": (event["user"] or {}).get("id")}  # internal ID only, no IP or email
    if "extra" in event:
        event["extra"] = _scrub(event["extra"])

    for exc in (event.get("exception") or {}).get("values", []):
        if exc.get("type") not in SAFE_EXCEPTIONS:
            exc["value"] = "[Filtered]"
        for frame in (exc.get("stacktrace") or {}).get("frames", []):
            frame.pop("vars", None)

    event.pop("breadcrumbs", None)
    return event


def init(dsn: str, environment: str, component: str = "ai-service") -> bool:
    """Start Sentry. Returns False (and does nothing) when it is not configured."""
    if not dsn or sentry_sdk is None:
        return False
    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        send_default_pii=False,
        max_request_body_size="never",
        include_local_variables=False,
        traces_sample_rate=0.1,
        before_send=scrub_event,
        before_send_transaction=scrub_event,
    )
    sentry_sdk.set_tag("component", component)
    return True


def tag_request(request_id: str) -> None:
    """Attach the request ID to any error reported during this request."""
    if sentry_sdk is not None:
        sentry_sdk.set_tag("request_id", request_id)
