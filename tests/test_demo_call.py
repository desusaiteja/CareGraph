import time

import pytest

from app.config import settings
from app.services import demo_call, gemini

SAID = [{"role": "agent", "text": "Hi Dorothy, how are you?"},
        {"role": "senior", "text": "I'm dizzy when I stand up. I took my pills."}]


@pytest.fixture
def voice_on(monkeypatch):
    """Record what the browser's pass would have been locked to."""
    passes = []

    def create(instructions, voice, seconds):
        passes.append({"instructions": instructions, "voice": voice, "seconds": seconds})
        return "auth_tokens/fake"

    monkeypatch.setattr(gemini, "create_call_pass", create)
    return passes


def start(client, **headers):
    return client.post("/api/demo/call", json={"role": "dizzy"}, headers=headers)


def test_call_then_result(client, voice_on):
    call = start(client).json()
    assert call["url"].endswith("access_token=auth_tokens/fake")
    assert "Dorothy" in voice_on[0]["instructions"]

    result = client.post("/api/demo/result", json={"ticket": call["ticket"], "turns": SAID}).json()
    assert result["read_by"] == "rules"  # the AI is blocked in tests, so the backup reads it
    assert result["checkin"]["symptoms"] == ["dizziness"]
    assert result["trace"]["side_effects"][0]["medication"] == "Lisinopril 10mg"
    assert any(edge.get("new") and edge["label"] == "REPORTED" for edge in result["graph"]["edges"])


def test_the_key_never_reaches_the_browser(client, voice_on, monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "super-secret-key")
    assert "super-secret-key" not in start(client).text


# ── Safeguards ──

def test_visitor_limit(client, voice_on):
    codes = [start(client).status_code for _ in range(settings.demo_calls_per_visitor + 1)]
    assert codes[-2:] == [200, 429]


def test_daily_limit(client, voice_on, monkeypatch):
    monkeypatch.setattr(settings, "demo_calls_per_day", 1)
    start(client)
    assert start(client).json()["detail"]["code"] == "daily_limit"


def test_one_call_cannot_be_read_forever(client, voice_on):
    ticket = start(client).json()["ticket"]
    body = {"ticket": ticket, "turns": SAID}
    codes = [client.post("/api/demo/result", json=body).status_code
             for _ in range(demo_call.RESULTS_PER_TICKET + 1)]
    assert codes[-2:] == [200, 429]


@pytest.mark.parametrize(("country", "allowed"), [("US", True), ("IN", True), ("DE", False), ("gb", False),
                                                  ("CH", False), (None, False)])
def test_regions(on_vercel, country, allowed):
    assert demo_call.live_calls_allowed(country) is allowed


def test_restricted_region_cannot_start_a_call(client, voice_on, on_vercel):
    response = start(client, **{"x-vercel-ip-country": "FR"})
    assert response.json()["detail"]["code"] == "region"
    assert voice_on == []


def test_no_calls_on_vercel_without_the_shared_secret(client, voice_on, on_vercel, monkeypatch):
    monkeypatch.setattr(settings, "cron_secret", "")
    assert start(client, **{"x-vercel-ip-country": "US"}).json()["detail"]["code"] == "voice_off"


def test_other_websites_are_refused(client, voice_on):
    assert start(client, **{"sec-fetch-site": "cross-site"}).status_code == 403


def test_voice_choice_is_for_local_use_only(client, voice_on, on_vercel):
    client.post("/api/demo/call", json={"role": "dizzy", "voice": "Puck"}, headers={"x-vercel-ip-country": "US"})
    assert voice_on[0]["voice"] == settings.demo_voice


def test_ticket_expires():
    ticket = demo_call.create_ticket("dizzy", now=time.time() - 3600)
    with pytest.raises(demo_call.CallRefused):
        demo_call.read_ticket(ticket)


@pytest.mark.parametrize("ticket", ["", "a.b", "nonsense", "é.é"])
def test_forged_ticket(client, ticket):
    response = client.post("/api/demo/result", json={"ticket": ticket, "turns": SAID})
    assert response.status_code == 403


def test_changed_ticket_is_refused():
    _, signature = demo_call.create_ticket("dizzy").split(".")
    other, _ = demo_call.create_ticket("fall").split(".")
    with pytest.raises(demo_call.CallRefused):
        demo_call.read_ticket(f"{other}.{signature}")


def test_silence_has_no_result(client, voice_on):
    ticket = start(client).json()["ticket"]
    response = client.post("/api/demo/result", json={"ticket": ticket, "turns": SAID[:1]})
    assert response.json()["detail"]["code"] == "silent"


def test_oversized_transcript_is_refused(client, voice_on):
    turns = [{"role": "senior", "text": "a" * 3900}] * 4
    response = client.post("/api/demo/result", json={"ticket": start(client).json()["ticket"], "turns": turns})
    assert response.status_code == 422


def test_ai_answers_are_checked(monkeypatch):
    """A transcript cannot talk the model into names we don't know."""
    monkeypatch.setattr(gemini, "generate", lambda *a, **k: (
        '{"mood": "ecstatic", "wellness_score": 99, "medication_taken": "yes",'
        ' "symptoms": ["dizziness", "<script>"], "service_requests": ["free money"], "summary": "ok"}'))
    checkin = gemini.read_checkin(SAID)
    assert checkin["mood"] == "neutral"
    assert checkin["wellness_score"] == 10
    assert checkin["symptoms"] == ["dizziness"]
    assert checkin["service_requests"] == []


def test_every_role_has_a_senior():
    for role in demo_call.ROLES:
        assert role["senior"].split()[0] in demo_call.build_instructions(demo_call._SENIORS[role["senior"]])
