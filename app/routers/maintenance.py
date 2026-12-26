"""The daily reset, and a health check that tells the truth."""

import secrets

from fastapi import APIRouter, HTTPException, Request, Response

from app import graph_db
from app.config import settings

router = APIRouter(prefix="/api", tags=["maintenance"])


@router.get("/cron/reset")
def daily_reset(request: Request, response: Response):
    """Rebuild the demo graph. Also keeps the free database from being paused as idle."""
    response.headers["Cache-Control"] = "no-store"
    expected = f"Bearer {settings.cron_secret}".encode()
    given = request.headers.get("authorization", "").encode()
    if not settings.cron_secret or not secrets.compare_digest(given, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")
    try:
        return {"status": "reset", **graph_db.reset_demo_graph()}
    except graph_db.GraphUnavailable as error:
        raise HTTPException(status_code=503, detail="Neo4j is unavailable") from error


@router.get("/health")
def health(response: Response):
    """"ok" only when the live graph answers. The site still works when it is "degraded"."""
    response.headers["Cache-Control"] = "public, max-age=0, s-maxage=30"
    try:
        seniors = graph_db.get_stats()["seniors"]
        graph = "live" if seniors else "empty"
    except graph_db.GraphUnavailable:
        graph = "saved-copy"
    ok = graph == "live" and bool(settings.gemini_api_key and settings.cron_secret)
    return {"status": "ok" if ok else "degraded", "graph": graph,
            "voice": "on" if settings.gemini_api_key else "off",
            "daily_reset": "on" if settings.cron_secret else "off"}
