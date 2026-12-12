from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.chat.views import (
    ChatMessagesView,
    ConversationViewSet,
    InsightsView,
    MemoriesView,
    MemoryDetailView,
    OutcomeLogCreateView,
    OutcomeLogDeleteView,
    PlanProposalListView,
    PlanProposalResolveView,
)

router = DefaultRouter()
router.register("chat/conversations", ConversationViewSet, basename="conversation")

urlpatterns = [
    path("", include(router.urls)),
    path("chat/messages/", ChatMessagesView.as_view(), name="chat-messages"),
    path("plans/", PlanProposalListView.as_view(), name="plans-list"),
    path("plans/<uuid:plan_id>/resolve/", PlanProposalResolveView.as_view(), name="plans-resolve"),
    path("insights/", InsightsView.as_view(), name="insights"),
    path("insights/outcomes/", OutcomeLogCreateView.as_view(), name="insights-outcomes-create"),
    path(
        "insights/outcomes/<uuid:outcome_id>/",
        OutcomeLogDeleteView.as_view(),
        name="insights-outcomes-delete",
    ),
    path("memories/", MemoriesView.as_view(), name="memories-list"),
    path("memories/<str:memory_id>/", MemoryDetailView.as_view(), name="memories-detail"),
]
