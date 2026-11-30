import copy
import json
import os
from pathlib import Path

import pytest

os.environ["AI_INTERNAL_TOKEN"] = "test-token"
os.environ["AI_MODE"] = "mock"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
AUTH = {"X-Internal-Token": "test-token"}


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def base_request() -> dict:
    return copy.deepcopy(json.loads((FIXTURES / "base_request.json").read_text(encoding="utf-8")))


@pytest.fixture
def auth() -> dict:
    return dict(AUTH)
