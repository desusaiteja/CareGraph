"""The read-only dashboard API. Visitors cannot change anything here."""

from __future__ import annotations

import json
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse

from app import graph_db, snapshot

router = APIRouter(prefix="/api", tags=["dashboard"])

INSIGHTS_FILE = Path(__file__).parent.parent / "saved" / "insights.json"

Phone = Annotated[str, PathParam(pattern=r"^\+\d{8,15}$")]
SearchText = Annotated[str, PathParam(min_length=2, max_length=60)]


@lru_cache
def saved_insights() -> dict:
    """AI text written once for the fixed demo data by scripts/generate_insights.py."""
    return json.loads(INSIGHTS_FILE.read_text()) if INSIGHTS_FILE.exists() else {}


def respond(request: Request, live: Callable, saved: Callable | None = None) -> JSONResponse:
    """Answer from Neo4j, or from the saved copy when Neo4j is down.

    The CDN keeps answers for ten minutes, so most visits never wait for the database.
    """
    try:
        data, source, max_age = live(), "neo4j", 600
    except graph_db.GraphUnavailable:
        try:
            data = saved() if saved else snapshot.get(request.url.path)
        except KeyError:
            data = None
        source, max_age = "saved-copy", 60
    if data is None:
        raise HTTPException(status_code=404, detail="Not found")
    return JSONResponse(data, headers={
        "Cache-Control": f"public, max-age=0, s-maxage={max_age}, stale-while-revalidate=86400",
        "X-CareGraph-Source": source,
    })


def _for_senior(phone: str, query: Callable[[str], object]):
    """None (a 404) for an unknown senior, instead of an empty answer."""
    return query(phone) if graph_db.get_senior(phone) else None


@router.get("/seniors")
def seniors(request: Request):
    return respond(request, graph_db.list_seniors)


@router.get("/seniors/{phone}")
def senior(request: Request, phone: Phone):
    return respond(request, lambda: graph_db.get_senior(phone))


@router.get("/checkins/latest")
def latest_checkins(request: Request):
    return respond(request, graph_db.get_latest_checkins)


@router.get("/checkins/{phone}")
def checkins(request: Request, phone: Phone):
    return respond(request, lambda: _for_senior(phone, graph_db.get_checkins))


@router.get("/alerts")
def alerts(request: Request):
    return respond(request, graph_db.get_alerts)


@router.get("/graph/stats")
def stats(request: Request):
    return respond(request, graph_db.get_stats)


@router.get("/graph/care-network/{phone}")
def care_network(request: Request, phone: Phone):
    return respond(request, lambda: graph_db.get_care_network(phone))


@router.get("/graph/doctors-network/{phone}")
def doctors_network(request: Request, phone: Phone):
    return respond(request, lambda: graph_db.get_doctors_network(phone))


@router.get("/graph/drug-interactions/{phone}")
def drug_interactions(request: Request, phone: Phone):
    def query(phone: str) -> list[dict]:
        explanations = saved_insights().get(phone, {}).get("interactions", {})
        return [{**row, "ai_explanation": explanations.get(f"{row['drug1']} + {row['drug2']}")}
                for row in graph_db.find_drug_interactions(phone)]
    return respond(request, lambda: _for_senior(phone, query))


@router.get("/graph/side-effects/{phone}")
def side_effects(request: Request, phone: Phone):
    return respond(request, lambda: _for_senior(phone, graph_db.find_side_effects))


@router.get("/graph/similar-symptoms/{phone}")
def similar_symptoms(request: Request, phone: Phone):
    return respond(request, lambda: _for_senior(phone, graph_db.find_similar_symptoms))


@router.get("/graph/conditions/{phone}")
def conditions(request: Request, phone: Phone):
    return respond(request, lambda: _for_senior(phone, graph_db.find_conditions))


@router.get("/graph/doctors/{phone}")
def doctors(request: Request, phone: Phone):
    return respond(request, lambda: _for_senior(phone, graph_db.find_doctors))


@router.get("/graph/care-plan/{phone}")
def care_plan(request: Request, phone: Phone):
    def query(phone: str) -> dict:
        return {"care_plan": saved_insights().get(phone, {}).get("care_plan"),
                "evidence": {"interactions": graph_db.find_drug_interactions(phone),
                             "side_effects": graph_db.find_side_effects(phone),
                             "conditions": graph_db.find_conditions(phone)}}
    return respond(request, lambda: _for_senior(phone, query))


@router.get("/search/symptom/{text}")
def search_symptom(request: Request, text: SearchText):
    return respond(request, lambda: graph_db.search_seniors("Symptom", text),
                   lambda: snapshot.search_seniors("Symptom", text))


@router.get("/search/medication/{text}")
def search_medication(request: Request, text: SearchText):
    return respond(request, lambda: graph_db.search_seniors("Medication", text),
                   lambda: snapshot.search_seniors("Medication", text))
