# Tempo Backend

Django + Django REST Framework API for Project Tempo (auth, tasks, calendar, chat, plan review, insights, monitoring).

## Run locally

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python manage.py migrate
python manage.py runserver 8000
```

- Health check: http://localhost:8000/api/health/
- OpenAPI docs: http://localhost:8000/api/docs/
- OpenAPI schema JSON: http://localhost:8000/api/schema/

## Tests & Lint

```bash
pytest
ruff check .
```
