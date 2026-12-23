from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.accounts.views import (
    AccountView,
    AvatarView,
    ChangePasswordView,
    DemoLoginView,
    MeView,
    ProfileView,
    RegisterView,
)

urlpatterns = [
    path("auth/register/", RegisterView.as_view(), name="auth-register"),
    path("auth/login/", TokenObtainPairView.as_view(), name="auth-login"),
    path("auth/demo/", DemoLoginView.as_view(), name="auth-demo"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="auth-refresh"),
    path("auth/me/", MeView.as_view(), name="auth-me"),
    path("account/", AccountView.as_view(), name="account"),
    path("account/password/", ChangePasswordView.as_view(), name="account-password"),
    path("account/avatar/", AvatarView.as_view(), name="account-avatar"),
    path("profile/", ProfileView.as_view(), name="profile"),
]
