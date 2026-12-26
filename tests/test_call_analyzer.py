"""The backup rules that read a transcript when the AI is unavailable."""

import pytest

from app.services.call_analyzer import analyze_transcript, analyze_turns


def services(text):
    return [s["type"] for s in analyze_transcript(text)["service_requests"]]


def test_good_day():
    result = analyze_transcript("I'm feeling great today and I took all my pills.")
    assert result["mood"] == "happy"
    assert result["medication_taken"] is True
    assert result["wellness_score"] >= 7
    assert result["symptoms"] == []


@pytest.mark.parametrize(("said", "symptom"), [
    ("I've been dizzy all day", "dizziness"),
    ("I fell in the kitchen last night", "fall"),
    ("I feel so lonely this week", "loneliness"),
])
def test_finds_symptoms(said, symptom):
    assert symptom in analyze_transcript(said)["symptoms"]


@pytest.mark.parametrize("said", [
    "I'm not dizzy at all", "No chest pain", "I haven't fallen", "I love the fall colors",
])
def test_ignores_what_they_deny(said):
    assert analyze_transcript(said)["symptoms"] == []


@pytest.mark.parametrize("said", ["I forgot my pills", "I haven't taken my pills yet", "I didn't take my medication"])
def test_missed_medication(said):
    assert analyze_transcript(said)["medication_taken"] is False


def test_medication_not_mentioned_is_unknown():
    assert analyze_transcript("The garden looks lovely.")["medication_taken"] is None


def test_everyday_words_are_not_requests():
    assert services("I walked to the mailbox after getting out of the bath") == []


def test_ride_request():
    assert services("I need a ride to the doctor on Friday") == ["transportation"]


def test_only_the_senior_counts():
    result = analyze_turns([
        {"role": "agent", "text": "Any chest pain, or feeling dizzy?"},
        {"role": "senior", "text": "No, I feel fine."},
    ])
    assert result["symptoms"] == []
