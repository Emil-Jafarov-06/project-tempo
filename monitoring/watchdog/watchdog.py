"""Tempo Health Watchdog.

A tiny standalone program (Python standard library only, no Django, no database)
that runs in its own container. That is the point: it must still be able to raise
an alert when the backend, the database or the worker is down.

Every 30 seconds it:
  1. calls GET /health/live on each service (backend, AI service),
  2. if a service is live, calls GET /health/ready and reads the dependency checks
     (postgres, qdrant, ollama) and any heartbeat ages (worker, alert_manager),
  3. checks free disk space,
and sends alerts straight to Telegram. It never touches the Alert Manager.

Alert rules (from the proposal / design doc section 9.2):
  - a health check must fail 3 times in a row before an ALERT is sent
  - one message per outage; a reminder every 15 minutes while it lasts
  - a [RESOLVED] message when the check passes again
  - disk space below 10% is a WARNING and is sent at once

Run:   python watchdog.py          (loop)      python watchdog.py --once   (one pass, for debugging)
Test:  pytest test_watchdog.py
Config: environment variables, see Config.from_env().
"""

import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

DEFAULT_TELEGRAM_API = "https://api.telegram.org"

# How each dependency is announced. Wording follows the proposal's alert messages.
DEPENDENCY_ALERTS = {
    "postgres": "Tempo database is unavailable. Check PostgreSQL connectivity.",
    "qdrant": "Tempo vector database is unavailable. Semantic memory retrieval may be affected.",
    "ollama": "Tempo LLM service is unavailable. Check Ollama and model availability.",
}
HEARTBEAT_ALERTS = {
    "worker": "Tempo background worker stalled. No heartbeat for 2 minutes.",
    "alert_manager": "Tempo Alert Manager is not running, so rule alerts are silent.",
    "ai_worker": "Tempo AI worker stalled. Chat facts are not being turned into memories.",
}
SERVICE_NAMES = {"backend": "Tempo backend", "ai-service": "Tempo AI service"}


def log(event: str, **values) -> None:
    """One JSON line on stdout. Only our own fields are passed in: never user data."""
    print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "service": "watchdog",
                      "event": event, **values}), flush=True)  # fmt: skip


@dataclass
class Config:
    targets: dict = field(default_factory=dict)  # service name -> base URL
    interval: float = 30
    fails_to_alert: int = 3
    remind_every: float = 900  # 15-minute cooldown between repeats
    stale_heartbeat_s: int = 120
    disk_path: str = "/"
    disk_min_free: float = 0.10
    telegram_token: str = ""
    telegram_chat_id: str = ""
    telegram_api: str = DEFAULT_TELEGRAM_API

    @classmethod
    def from_env(cls) -> "Config":
        targets = {"ai-service": os.getenv("AI_URL", "http://ai-service:8001")}
        if os.getenv("BACKEND_URL"):  # the backend joins when it exists
            targets["backend"] = os.environ["BACKEND_URL"]
        return cls(
            targets={name: url.rstrip("/") for name, url in targets.items()},
            interval=float(os.getenv("WATCHDOG_INTERVAL_S", "30")),
            disk_path=os.getenv("DISK_PATH", "/"),
            disk_min_free=float(os.getenv("DISK_MIN_FREE_PCT", "10")) / 100,
            telegram_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
            telegram_api=os.getenv("TELEGRAM_API_BASE", DEFAULT_TELEGRAM_API),
        )


# ---------------------------------------------------------------- HTTP helpers


def fetch(url: str, timeout: float = 5) -> tuple:
    """GET a URL. Returns (status code or None if unreachable, parsed JSON object or {}).

    A 503 from /health/ready still has a useful JSON body, so HTTP errors are read too.
    """
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 (internal URL)
            return response.status, _json_object(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, _json_object(exc.read())
    except (urllib.error.URLError, OSError, ValueError):  # refused, DNS, timeout, bad response
        return None, {}


def _json_object(raw: bytes) -> dict:
    try:
        value = json.loads(raw)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def is_ok(check) -> bool:
    """A readiness check is "ok" (AI service style) or {"ok": true, ...} (backend style)."""
    return check == "ok" or (isinstance(check, dict) and check.get("ok") is True)


def failure_detail(check) -> str:
    """A short reason to show in the alert, e.g. "missing model: bge-m3". Empty if there is none."""
    text = check.get("error") if isinstance(check, dict) else check
    if isinstance(text, str) and text not in ("", "down", "ok"):
        return text[:80]
    return ""


# ------------------------------------------------------------------- notifier


class Notifier:
    """Sends a message to the Telegram group. 3 attempts, then the fallback.

    Without a bot token (local development) alerts are only printed.
    The bot token is part of the URL, so no error text or URL is ever logged.
    """

    def __init__(self, config: Config, sleep=time.sleep, fallback=None) -> None:
        self.config = config
        self._sleep = sleep
        self._fallback = fallback or (lambda text: None)  # main() sets this to a Sentry message

    def send(self, text: str) -> bool:
        if not self.config.telegram_token:
            log("alert.dry_run", text=text)
            return True
        url = f"{self.config.telegram_api}/bot{self.config.telegram_token}/sendMessage"
        body = json.dumps({"chat_id": self.config.telegram_chat_id, "text": text}).encode()
        request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
                    if response.status == 200:
                        log("alert.sent", text=text)
                        return True
            except (urllib.error.URLError, OSError):
                pass
            if attempt < 2:
                self._sleep(2**attempt)
        log("alert.telegram_failed", text=text)
        self._fallback("[ALERT] Tempo monitoring could not deliver Telegram alerts after 3 attempts. " + text)
        return False


# ------------------------------------------------------------------- watchdog


class Watchdog:
    def __init__(self, config: Config, notify, fetch_fn=fetch, free_fraction=None, clock=time.monotonic) -> None:
        self.config = config
        self.notify = notify  # callable(text) -> bool
        self.fetch = fetch_fn
        self.free_fraction = free_fraction or self._disk_free_fraction
        self.clock = clock
        self.state: dict = {}

    def _disk_free_fraction(self) -> float:
        usage = shutil.disk_usage(self.config.disk_path)
        return usage.free / usage.total

    def observe(self, check: str, ok: bool, severity: str, down_text: str, up_text: str, after=None,
                show_threshold: bool = False) -> None:
        """Count consecutive failures per check and send ALERT / reminder / RESOLVED messages."""
        after = after or self.config.fails_to_alert
        s = self.state.setdefault(check, {"fails": 0, "last_sent": None, "alerting": False})
        if ok:
            if s["alerting"]:
                self.notify(f"[RESOLVED] {up_text}")
            s.update(fails=0, last_sent=None, alerting=False)
            return
        s["fails"] += 1
        now = self.clock()
        first = s["last_sent"] is None
        if s["fails"] >= after and (first or now - s["last_sent"] >= self.config.remind_every):
            prefix = f"[{severity}] " + ("" if first else "(still failing) ")
            note = f" Failed {s['fails']} consecutive checks (threshold: {after})." if show_threshold else ""
            if self.notify(prefix + down_text + note):  # if delivery failed, try again on the next pass
                s.update(last_sent=now, alerting=True)

    def tick(self) -> None:
        cfg = self.config
        readings = []  # parsed /health/ready bodies of the services that are live
        for name, url in cfg.targets.items():
            label = SERVICE_NAMES.get(name, name)
            code, _ = self.fetch(url + "/health/live")
            live = code == 200
            self.observe(f"{name}.live", live, "ALERT",
                         f"{label} is DOWN. Health checks failed {cfg.fails_to_alert} times consecutively (threshold: {cfg.fails_to_alert}).",
                         f"{label} is back up.")  # fmt: skip
            if live:
                _, body = self.fetch(url + "/health/ready")
                # An empty body means /health/ready itself timed out: say nothing rather than guess.
                if isinstance(body.get("checks"), dict) and body["checks"]:
                    readings.append(body)
            # A service that is not live tells us nothing about its dependencies, so one outage = one alert.

        postgres_ok = True
        for dependency, message in DEPENDENCY_ALERTS.items():
            # In mock mode the AI service answers with canned replies and needs no Qdrant or Ollama,
            # so only PostgreSQL is required there (otherwise every dev run without a GPU would alert).
            results = [
                r["checks"][dependency] for r in readings
                if dependency in r["checks"] and not (r.get("mode") == "mock" and dependency != "postgres")
            ]  # fmt: skip
            if not results:
                continue
            bad = [r for r in results if not is_ok(r)]
            if dependency == "postgres":
                postgres_ok = not bad
            detail = next((d for d in map(failure_detail, bad) if d), "")
            self.observe(f"dep.{dependency}", not bad, "ALERT",
                         message + (f" ({detail})" if detail else ""),
                         f"{dependency} is reachable again.", show_threshold=True)  # fmt: skip

        if postgres_ok:  # heartbeat ages are read from PostgreSQL by the backend; unknown while it is down
            ages = {}
            for r in readings:
                for key, value in (r.get("info") or {}).items():
                    if key.endswith("_age_s") and isinstance(value, (int, float)):
                        ages[key[: -len("_age_s")]] = value
            for component, message in HEARTBEAT_ALERTS.items():
                if component in ages:
                    self.observe(f"heartbeat.{component}", ages[component] < cfg.stale_heartbeat_s, "ALERT",
                                 message, f"{component} is alive again.")  # fmt: skip

        percent = int(cfg.disk_min_free * 100)
        self.observe("disk", self.free_fraction() >= cfg.disk_min_free, "WARNING",
                     f"Tempo server disk space is low. Less than {percent}% remains.",
                     f"Disk space is back above {percent}%.", after=1)  # fmt: skip


# ----------------------------------------------------------------------- main


def _sentry_fallback():
    """Send undeliverable alerts to Sentry as a message, if SENTRY_DSN is set and the SDK is installed."""
    dsn = os.getenv("SENTRY_DSN")
    if not dsn:
        return None
    try:
        import sentry_sdk
    except ImportError:
        return None
    sentry_sdk.init(dsn=dsn, send_default_pii=False, include_local_variables=False)
    return lambda text: sentry_sdk.capture_message(text, level="error")


def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    config = Config.from_env()
    notifier = Notifier(config, fallback=_sentry_fallback())
    watchdog = Watchdog(config, notifier.send)
    log("watchdog.started", targets=sorted(config.targets), telegram=bool(config.telegram_token))
    while True:
        started = time.monotonic()
        try:
            watchdog.tick()
        except Exception as exc:  # the Watchdog must never stop
            log("watchdog.tick_failed", error_type=type(exc).__name__)
        if "--once" in argv:
            return
        time.sleep(max(0.0, config.interval - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
