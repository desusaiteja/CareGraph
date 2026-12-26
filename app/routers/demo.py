"""The demo call API."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.config import settings
from app.services import demo_call

router = APIRouter(prefix="/api/demo", tags=["demo call"])


class StartRequest(BaseModel):
    role: Annotated[str, StringConstraints(max_length=20)]
    voice: Annotated[str, StringConstraints(max_length=60)] | None = None  # local development only


class Turn(BaseModel):
    role: Literal["agent", "senior"]
    text: Annotated[str, StringConstraints(max_length=4000)]


class FinishRequest(BaseModel):
    ticket: Annotated[str, StringConstraints(max_length=400)]
    turns: Annotated[list[Turn], Field(max_length=demo_call.MAX_TURNS)]

    @model_validator(mode="after")
    def limit_total_length(self):
        if sum(len(t.text) for t in self.turns) > demo_call.MAX_TRANSCRIPT_CHARS:
            raise ValueError("Transcript is too long")
        return self


def _client_ip(request: Request) -> str:
    # Vercel overwrites this header, so a visitor cannot fake it.
    forwarded = request.headers.get("x-forwarded-for") if settings.on_vercel else None
    return (forwarded or (request.client.host if request.client else "unknown")).split(",")[0].strip()


def _reject_other_sites(request: Request) -> None:
    """Stop other websites from spending our free calls from their visitors' browsers."""
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        raise HTTPException(403, {"code": "origin", "message": "Please use the demo page."})


@router.get("/roles")
def roles(request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"  # the answer depends on the country
    live = demo_call.live_calls_allowed(request.headers.get("x-vercel-ip-country"))
    return {"roles": demo_call.ROLES, "max_seconds": settings.demo_call_seconds,
            "live": live and bool(settings.gemini_api_key),
            "reason": None if live else "region"}


@router.post("/call")
def start(request: Request, response: Response, body: StartRequest):
    _reject_other_sites(request)
    response.headers["Cache-Control"] = "no-store"
    try:
        return demo_call.start_call(body.role, _client_ip(request),
                                    request.headers.get("x-vercel-ip-country"), body.voice)
    except demo_call.CallRefused as error:
        raise HTTPException(error.status, {"code": error.code, "message": error.message}) from error


@router.post("/result")
def result(request: Request, response: Response, body: FinishRequest):
    _reject_other_sites(request)
    response.headers["Cache-Control"] = "no-store"
    try:
        return demo_call.finish_call(body.ticket, [t.model_dump() for t in body.turns])
    except demo_call.CallRefused as error:
        raise HTTPException(error.status, {"code": error.code, "message": error.message}) from error
