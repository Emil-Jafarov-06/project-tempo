from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.planner.views import (
    ActionHistoryListView,
    ActionHistoryRevertView,
    CalendarEventViewSet,
    NotificationListView,
    NotificationReadAllView,
    NotificationReadView,
    TaskViewSet,
)

router = DefaultRouter()
router.register("tasks", TaskViewSet, basename="task")
router.register("calendar/events", CalendarEventViewSet, basename="calendar-event")

urlpatterns = [
    path("", include(router.urls)),
    path("history/", ActionHistoryListView.as_view(), name="history-list"),
    path(
        "history/<uuid:action_id>/revert/",
        ActionHistoryRevertView.as_view(),
        name="history-revert",
    ),
    path("notifications/", NotificationListView.as_view(), name="notifications-list"),
    path(
        "notifications/read-all/",
        NotificationReadAllView.as_view(),
        name="notifications-read-all",
    ),
    path(
        "notifications/<uuid:notification_id>/read/",
        NotificationReadView.as_view(),
        name="notifications-read",
    ),
]
