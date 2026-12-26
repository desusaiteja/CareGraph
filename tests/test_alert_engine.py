from app.demo_data import SENIORS
from app.services.alert_engine import evaluate_checkin

DOROTHY = next(s for s in SENIORS if s["name"] == "Dorothy Williams")


def alerts(side_effects=(), **changes):
    checkin = {"mood": "neutral", "wellness_score": 7, "medication_taken": True, "symptoms": [],
               "service_requests": [], "summary": ""} | changes
    return evaluate_checkin(checkin, DOROTHY, source_key="test", side_effects=side_effects)


def by_type(found):
    return {a["alert_type"]: a for a in found}


def test_a_good_day_raises_nothing():
    assert alerts() == []


def test_emergency_is_critical_and_goes_to_family():
    alert = by_type(alerts(symptoms=["chest pain"], wellness_score=2, mood="concerning"))["emergency"]
    assert alert["severity"] == "critical"
    assert "chest pain" in alert["message"]
    assert len(alert["notify"]) == len(DOROTHY["emergency_contacts"])


def test_missed_medication():
    assert "missed_medication" in by_type(alerts(medication_taken=False))


def test_unclear_medication_is_not_missed():
    assert alerts(medication_taken=None) == []


def test_side_effect_names_the_medication():
    found = alerts(symptoms=["dizziness"],
                   side_effects=[{"symptom": "dizziness", "medication": "Lisinopril 10mg"}])
    assert any(a["alert_type"].startswith("side_effect") and "Lisinopril" in a["message"] for a in found)


def test_request_for_help():
    found = alerts(service_requests=[{"type": "transportation", "label": "Transportation"}])
    assert "request_transportation" in by_type(found)


def test_ids_are_stable():
    """The same check-in gives the same ids, so rebuilding never duplicates an alert."""
    assert [a["id"] for a in alerts(medication_taken=False)] == [a["id"] for a in alerts(medication_taken=False)]
