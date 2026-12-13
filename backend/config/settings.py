"""Django settings for Project Tempo backend."""

import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

from apps.monitoring.logging_setup import configure_logging
from apps.monitoring.sentry_setup import init as init_sentry

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY", "dev-insecure-secret-key-change-me-in-production-32bytes"
)
DEBUG = os.environ.get("DJANGO_DEBUG", "true").lower() == "true"

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "django_q",
    # Local apps
    "apps.core",
    "apps.accounts",
    "apps.monitoring",
]

MIDDLEWARE = [
    "apps.monitoring.middleware.MonitoringMiddleware",  # FIRST: request ID, latency metrics, user_id in logs
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# Database: uses PostgreSQL via DATABASE_URL when set (Docker/prod),
# falls back to local SQLite for quick dev/test without Docker.
DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(DATABASE_URL, conn_max_age=60),
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

# CORS
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("CORS_ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]

# Django REST Framework
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=60),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Tempo Backend API",
    "DESCRIPTION": (
        "Django + DRF API for Project Tempo "
        "(auth, tasks, calendar, chat, plan review, insights)."
    ),
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# AI Service integration
AI_SERVICE_URL = os.environ.get("AI_SERVICE_URL", "http://localhost:8001").rstrip("/")
AI_INTERNAL_TOKEN = os.environ.get("AI_INTERNAL_TOKEN", "change-me")
AI_SERVICE_TIMEOUT_SECONDS = float(os.environ.get("AI_SERVICE_TIMEOUT_SECONDS", "65"))

# ---------------------------------------------------------------- Monitoring (apps.monitoring)
# JSON logs with request_id on every line, and Sentry with a PII scrubber (off without SENTRY_DSN).
configure_logging(os.environ.get("TEMPO_COMPONENT", "backend"), os.environ.get("LOG_LEVEL", "INFO"))
init_sentry(
    os.environ.get("SENTRY_DSN", ""),
    os.environ.get("TEMPO_ENV", "dev"),
    component=os.environ.get("TEMPO_COMPONENT", "backend"),
)

QDRANT_URL = os.environ.get("QDRANT_URL", "http://qdrant:6333")
ALERT_EMAIL = os.environ.get("ALERT_EMAIL", "")  # last-resort fallback when Telegram fails

# Background jobs (heartbeat, Alert Manager). The queue lives in PostgreSQL, so there is no Redis to run.
# Start the worker with: python manage.py qcluster   (the `backend-worker` service in docker-compose.yml)
Q_CLUSTER = {
    "name": "tempo",
    "orm": "default",
    "workers": 2,
    "timeout": 60,
    "retry": 120,
    "queue_limit": 50,
    "catch_up": False,  # after downtime, run each schedule once instead of replaying every missed minute
}

# Cookies. The CSRF cookie must stay readable by JS; the session cookie must not.
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SAMESITE = "Lax"
