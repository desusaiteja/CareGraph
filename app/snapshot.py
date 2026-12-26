"""The saved copy: every dashboard response, captured from Neo4j by scripts/build_snapshot.py.

It keeps the site working if the free database is paused. Responses are stored by
request path, so there is no second implementation of the queries to keep in step.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from app import demo_data
from app.graph_db import build_trace

SNAPSHOT_FILE = Path(__file__).parent / "saved" / "snapshot.json"


@lru_cache
def _load() -> dict:
    return json.loads(SNAPSHOT_FILE.read_text())


def _shift_dates(value, days: int):
    """Move timestamps forward so a saved week still reads as the past week."""
    if isinstance(value, list):
        return [_shift_dates(item, days) for item in value]
    if isinstance(value, dict):
        return {k: (datetime.fromisoformat(v) + timedelta(days=days)).isoformat()
                if k == "timestamp" and v else _shift_dates(v, days) for k, v in value.items()}
    return value


def get(path: str):
    """The saved response for a request path. Raises KeyError if there is none."""
    snapshot = _load()
    days = (datetime.now(UTC).date() - date.fromisoformat(snapshot["built_on"])).days
    return _shift_dates(snapshot["responses"][path], days)


def search_seniors(label: str, text: str) -> list[dict]:
    matches = []
    for senior in get("/api/seniors"):
        network = get(f"/api/graph/care-network/{senior['phone']}")
        names = [n["label"] for n in network["nodes"]
                 if n["type"] == label and text.lower() in n["label"].lower()]
        if names:
            matches.append({"name": senior["name"], "phone": senior["phone"], "matched": names})
    return matches


def trace_symptoms(phone: str, symptoms: list[str]) -> dict:
    """graph_db.trace_symptoms, answered from the seed data."""
    medications = next(s["medications"] for s in demo_data.SENIORS if s["phone"] == phone)
    return build_trace([{
        "symptom": symptom,
        "medications": [m for m, effect in demo_data.SIDE_EFFECTS if effect == symptom and m in medications],
        "conditions": [{"name": condition, "doctors": [
            {"name": name, "specialty": specialty, "rating": rating, "senior_care": senior_care}
            for name, specialty, _, rating, senior_care, treats in demo_data.DOCTORS if condition in treats
        ]} for name, condition in demo_data.SYMPTOM_CONDITIONS if name == symptom],
    } for symptom in symptoms])
