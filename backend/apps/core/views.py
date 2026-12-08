import httpx
from django.conf import settings
from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthResponseSerializer(serializers.Serializer):
    status = serializers.CharField()
    service = serializers.CharField()
    database = serializers.CharField()
    ai_service = serializers.CharField()


class HealthView(APIView):
    """Liveness and dependency health check for Tempo backend."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(responses={200: HealthResponseSerializer})
    def get(self, request: Request) -> Response:
        db_status = "ok"
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:
            db_status = "error"

        ai_status = "unavailable"
        try:
            resp = httpx.get(f"{settings.AI_SERVICE_URL}/health/live", timeout=2.0)
            if resp.status_code == 200:
                ai_status = "ok"
        except Exception:
            ai_status = "unavailable"

        overall = "ok" if db_status == "ok" else "degraded"
        http_status = (
            status.HTTP_200_OK if db_status == "ok" else status.HTTP_503_SERVICE_UNAVAILABLE
        )
        return Response(
            {
                "status": overall,
                "service": "tempo-backend",
                "database": db_status,
                "ai_service": ai_status,
            },
            status=http_status,
        )
