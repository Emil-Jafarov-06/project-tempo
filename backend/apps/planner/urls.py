from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.planner.views import CalendarEventViewSet, TaskViewSet

router = DefaultRouter()
router.register("tasks", TaskViewSet, basename="task")
router.register("calendar/events", CalendarEventViewSet, basename="calendar-event")

urlpatterns = [
    path("", include(router.urls)),
]
