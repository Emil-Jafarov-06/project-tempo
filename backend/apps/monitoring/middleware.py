"""Request ID, user_id in logs, and API latency / error metrics.

Put it FIRST in MIDDLEWARE. The backend is the origin of the request ID: any ID sent by the
browser is ignored. The ID is passed on to the AI service and to background jobs.
"""

import logging
import time

from apps.monitoring.logging_setup import accept_request_id, fields, request_id_var, user_id_var
from apps.monitoring.metrics import record
from apps.monitoring.sentry_setup import tag_request

log = logging.getLogger("monitoring.http")


class MonitoringMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = accept_request_id(None)  # always a fresh ID
        request.request_id = request_id
        rid_token, uid_token = request_id_var.set(request_id), user_id_var.set("-")
        tag_request(request_id)
        started, status = time.perf_counter(), 500
        try:
            response = self.get_response(request)
            status = response.status_code
            response["X-Request-ID"] = request_id
            return response
        finally:
            duration = time.perf_counter() - started
            if not request.path.startswith(
                "/health/"
            ):  # probes would skew latency and flood the table
                match = getattr(request, "resolver_match", None)
                route = (
                    match.view_name if match and match.view_name else "unmatched"
                )  # a name, never a raw path
                record("api.latency_s", duration, route=route, method=request.method, status=status)
                if status >= 500:  # also works when DRF turns an exception into a 500 response
                    record("api.unhandled_error", 1, route=route, status=status)
                log.info(
                    "request.done",
                    extra=fields(
                        method=request.method,
                        route=route,
                        status=status,
                        duration_ms=int(duration * 1000),
                    ),
                )
            request_id_var.reset(rid_token)
            user_id_var.reset(uid_token)

    def process_view(self, request, view_func, view_args, view_kwargs):
        # Runs after AuthenticationMiddleware, so the user is known here.
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            user_id_var.set(str(user.pk))
