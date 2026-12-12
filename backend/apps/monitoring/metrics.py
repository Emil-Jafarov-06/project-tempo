"""record(): write one metric row. Never raises, so a metrics problem cannot break a request."""

import logging

from apps.monitoring.logging_setup import fields
from apps.monitoring.models import Metric

log = logging.getLogger("monitoring")


def record(name: str, value: float = 1, **labels) -> None:
    try:
        Metric.objects.create(name=name, value=value, labels=labels)
    except Exception as exc:  # database down, etc.
        log.warning("metrics.write_failed", extra=fields(error_type=type(exc).__name__))
