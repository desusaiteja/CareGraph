"""Alert rules: decide what a check-in means for the family.

Pure functions. Nothing is stored and nobody is contacted: `notify` lists who a real
deployment would tell.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.vocabulary import EMERGENCY_SYMPTOMS

SEVERITIES = ("critical", "high", "medium")


def evaluate_checkin(checkin: dict, senior: dict, *, source_key: str, side_effects: list[dict] = (),
                     timestamp: str | None = None) -> list[dict]:
    """Return the alerts a check-in raises, most severe first.

    `side_effects` are the graph's matches between the senior's medications and the
    symptoms they reported: [{"medication": ..., "symptom": ...}].
    """
    who, phone = senior["name"], senior["phone"]
    contacts = senior.get("emergency_contacts", [])
    timestamp = timestamp or datetime.now(UTC).isoformat()
    symptoms = checkin.get("symptoms", [])
    alerts: list[dict] = []

    def add(alert_type: str, severity: str, message: str) -> None:
        # Everyone for an emergency, the first contact for "high", dashboard only otherwise.
        notify = {"critical": contacts, "high": contacts[:1]}.get(severity, [])
        alerts.append({"id": f"{source_key}:{alert_type}", "senior_phone": phone, "senior_name": who,
                       "timestamp": timestamp, "alert_type": alert_type, "severity": severity,
                       "message": message, "notify": notify})

    emergencies = [s for s in symptoms if s in EMERGENCY_SYMPTOMS]
    if emergencies:
        described = " and ".join("a fall" if s == "fall" else s for s in emergencies)
        add("emergency", "critical", f"{who} reported {described}. Check on them now.")
    if checkin.get("mood") == "concerning" or checkin.get("wellness_score", 10) < 4:
        add("low_wellness", "high", f"{who} is not doing well (wellness {checkin.get('wellness_score', 0)}/10).")
    if checkin.get("medication_taken") is False:
        add("missed_medication", "medium", f"{who} has not taken their medications today.")
    for symptom in dict.fromkeys(match["symptom"] for match in side_effects):
        medications = " or ".join(m["medication"] for m in side_effects if m["symptom"] == symptom)
        add(f"side_effect_{symptom.replace(' ', '_')}", "medium",
            f"{who}'s {symptom} may be linked to {medications}. Worth raising with their doctor.")
    if "loneliness" in symptoms:
        add("loneliness", "medium", f"{who} said they feel lonely.")
    for request in checkin.get("service_requests", []):
        if request["type"] == "companionship" and "loneliness" in symptoms:
            continue  # already covered by the loneliness alert
        add(f"request_{request['type']}", "medium", f"{who} could use help: {request['label'].lower()}.")

    return sorted(alerts, key=lambda a: SEVERITIES.index(a["severity"]))
