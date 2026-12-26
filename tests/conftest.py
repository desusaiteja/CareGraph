"""No test here may reach a real database or Google.

Set CAREGRAPH_TEST_NEO4J_URI to an empty, throwaway Neo4j to also run test_graph.py.
"""

import os

import pytest

# Environment variables win over .env, so these keep a developer's real keys out of the tests.
os.environ.update(NEO4J_URI="bolt://127.0.0.1:1", NEO4J_PASSWORD="unused", GEMINI_API_KEY="unset",
                  CRON_SECRET="test-secret", VERCEL="")

from app import graph_db
from app.config import settings
from app.services import demo_call, gemini


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    def blocked(*args, **kwargs):
        raise gemini.GeminiUnavailable("blocked in tests")

    monkeypatch.setattr(gemini, "_post", blocked)
    monkeypatch.setattr(graph_db, "_with_session", _database_down)
    demo_call._local_calls.clear()


def _database_down(*args, **kwargs):
    raise graph_db.GraphUnavailable("down in tests")


@pytest.fixture
def on_vercel(monkeypatch):
    monkeypatch.setattr(settings, "vercel", "1")


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from main import app
    return TestClient(app)
