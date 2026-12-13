"""Send an alert to the Telegram group. Standard library only; no Django imports.

notify(): 3 attempts, then the fallback (Sentry message + email). Returns "telegram" or "fallback".
The bot token is part of the URL, so errors and URLs are never logged.
"""

import json
import logging
import os
import time
import urllib.error
import urllib.request

log = logging.getLogger("apps.monitoring.telegram")


def send_telegram(text: str) -> bool:
    """One attempt. Without TELEGRAM_BOT_TOKEN (local development) the alert is only logged."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    if not token:
        log.warning("alert.dry_run: %s", text)
        return True
    api = os.getenv("TELEGRAM_API_BASE", "https://api.telegram.org")
    body = json.dumps({"chat_id": os.getenv("TELEGRAM_CHAT_ID", ""), "text": text}).encode()
    request = urllib.request.Request(
        f"{api}/bot{token}/sendMessage", data=body, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
            return response.status == 200
    except (urllib.error.URLError, OSError):
        return False


def _default_fallback(text: str) -> None:
    """Sentry message and email, used when Telegram is unreachable."""
    try:
        import sentry_sdk

        sentry_sdk.capture_message(text, level="error")
    except ImportError:
        pass
    from django.conf import settings
    from django.core.mail import send_mail

    if getattr(settings, "ALERT_EMAIL", ""):
        send_mail(
            "Tempo alert (Telegram failed)", text, None, [settings.ALERT_EMAIL], fail_silently=True
        )


def notify(text: str, send=send_telegram, sleep=time.sleep, fallback=_default_fallback) -> str:
    for attempt in range(3):
        if send(text):
            return "telegram"
        if attempt < 2:
            sleep(1)
    fallback(
        "[ALERT] Tempo monitoring could not deliver Telegram alerts after 3 attempts.\n" + text
    )
    return "fallback"
