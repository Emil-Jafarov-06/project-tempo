FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
# Standard library only: nothing to install. sentry-sdk is optional (see README).
COPY watchdog.py .

CMD ["python", "watchdog.py"]
