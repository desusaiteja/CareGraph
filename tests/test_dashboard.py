"""The dashboard with the database down: every page must still answer."""

import re
from pathlib import Path

import pytest

from app.demo_data import SENIORS

DOROTHY = "+14155550103"
PER_SENIOR = ["seniors", "checkins", "graph/care-network", "graph/doctors-network", "graph/drug-interactions",
              "graph/side-effects", "graph/similar-symptoms", "graph/conditions", "graph/doctors",
              "graph/care-plan"]


@pytest.mark.parametrize("path", ["seniors", "checkins/latest", "alerts", "graph/stats"])
def test_overview_uses_the_saved_copy(client, path):
    response = client.get(f"/api/{path}")
    assert response.status_code == 200
    assert response.headers["x-caregraph-source"] == "saved-copy"
    assert response.json()


@pytest.mark.parametrize("path", PER_SENIOR)
def test_every_senior_is_in_the_saved_copy(client, path):
    for senior in SENIORS:
        assert client.get(f"/api/{path}/{senior['phone']}").status_code == 200, senior["name"]


def test_unknown_senior_is_404(client):
    assert client.get("/api/graph/care-network/+19999999999").status_code == 404


def test_search_matches_part_of_a_word(client):
    names = [m["name"] for m in client.get("/api/search/medication/lisin").json()]
    assert "Dorothy Williams" in names


def test_visitors_cannot_change_anything(client):
    for path, operations in client.app.openapi()["paths"].items():
        if not path.startswith("/api/demo/"):
            assert set(operations) == {"get"}, path


def test_health_admits_the_database_is_down(client):
    assert client.get("/api/health").json()["status"] == "degraded"


@pytest.mark.parametrize("header", [None, "Bearer wrong", "Bearer "])
def test_reset_needs_the_secret(client, header):
    headers = {"Authorization": header} if header else {}
    assert client.get("/api/cron/reset", headers=headers).status_code == 401


def test_reset_is_closed_when_no_secret_is_set(client, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "cron_secret", "")
    assert client.get("/api/cron/reset", headers={"Authorization": "Bearer "}).status_code == 401


def test_pages_have_no_inline_scripts():
    """The security policy blocks them, so one would silently break a page."""
    for page in Path("public").rglob("*.html"):
        html = page.read_text()
        assert not re.search(r"<script(?![^>]*\bsrc=)", html), page
        assert not re.search(r"\son\w+=", html), page
