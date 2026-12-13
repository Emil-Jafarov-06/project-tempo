"""Failed-login metric for the brute-force alert (django-axes locks accounts out; this counts attempts)."""

import hashlib

from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_login_failed
from django.dispatch import receiver

from apps.monitoring.metrics import record


@receiver(user_login_failed)
def on_login_failed(sender, credentials, request=None, **kwargs):
    """Store the internal user ID, or a short hash for unknown accounts. Never the typed email or username."""
    User = get_user_model()
    typed = (credentials.get(User.USERNAME_FIELD) or credentials.get("username") or "").lower()
    user_id = (
        User.objects.filter(**{User.USERNAME_FIELD: typed}).values_list("pk", flat=True).first()
        if typed
        else None
    )
    user_ref = str(user_id) if user_id else "h:" + hashlib.sha256(typed.encode()).hexdigest()[:10]
    record("auth.login_failed", 1, user_ref=user_ref)
