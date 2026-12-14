"""Root URL configuration for Project Tempo backend."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.monitoring import admin_views, health

urlpatterns = [
    path("health/live", health.live),  # for the Watchdog; /api/health/ stays as is
    path("health/ready", health.ready),
    path("admin/ops/", admin.site.admin_view(admin_views.ops_dashboard), name="ops-dashboard"),
    path("admin/", admin.site.urls),
    path("api/", include("apps.core.urls")),
    path("api/", include("apps.accounts.urls")),
    path("api/", include("apps.planner.urls")),
    path("api/", include("apps.chat.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
