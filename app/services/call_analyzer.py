"""Rule-based check-in analysis.

Used to build the demo data, and as the fallback when the AI model is unavailable, so a
demo call always ends with a result.
"""

from __future__ import annotations

import re

from app.vocabulary import EMERGENCY_SYMPTOMS, SERVICES, SYMPTOMS

POSITIVE_WORDS = {"good", "great", "fine", "wonderful", "happy", "well", "better", "fantastic",
                  "lovely", "okay", "ok", "excellent", "nice"}
# Physical symptoms are scored separately, so they are not counted as low mood here.
NEGATIVE_WORDS = {"bad", "terrible", "awful", "sick", "lonely", "sad", "depressed", "worried",
                  "confused", "worse", "struggling", "scared", "miserable", "anxious"}
NEGATIONS = {"no", "not", "never", "without", "haven't", "hasn't", "hadn't", "didn't", "don't",
             "doesn't", "isn't", "wasn't", "aren't"}

_MEDS = r"(?:pills?|medications?|medicines?|meds|tablets?|insulin|inhaler|dose)"
_MISSED = re.compile(
    rf"\b(?:forgot|missed|skipped|haven't taken|haven't had|didn't take|did not take|have not taken)\b"
    rf"[^.!?]*\b{_MEDS}\b"
    rf"|\bran out of\b[^.!?]*\b{_MEDS}\b"
)
_TAKEN = re.compile(
    rf"\b(?:took|taken|used|had)\b[^.!?]*\b(?:{_MEDS}|everything|them all|all of them)\b"
)
_YES = re.compile(r"^\W*(?:yes|yeah|yep|yup|i did|i have|sure did|of course|already)\b")
_NO = re.compile(r"^\W*(?:no|nope|not yet|not today|i forgot|i didn't|i haven't)\b")
_ASKS_MEDS = re.compile(rf"\b{_MEDS}\b[^?]*\?|\?[^?]*\b{_MEDS}\b")


def _normalize(text: str) -> str:
    return text.lower().replace("\u2019", "'").replace("\u2018", "'")


def _clauses(text: str) -> list[str]:
    return [c for c in re.split(r"[.,;!?\n]|\bbut\b", text) if c.strip()]


def _is_negated(clause: str, start: int) -> bool:
    """True for "no pain" and "I'm not really dizzy"; looks back three words."""
    return any(word in NEGATIONS for word in re.findall(r"[\w']+", clause[:start])[-3:])


def _find_symptoms(text: str) -> list[str]:
    found: list[str] = []
    for clause in _clauses(text):
        for name, phrases in SYMPTOMS.items():
            for phrase in sorted(phrases, key=len, reverse=True):
                match = re.search(rf"\b{re.escape(phrase)}\b", clause)
                if not match:
                    continue
                if not _is_negated(clause, match.start()) and name not in found:
                    found.append(name)
                # Blank the phrase so "chest pain" is not also counted as "pain".
                clause = clause[:match.start()] + " " * len(phrase) + clause[match.end():]
    return found


# One of these is enough on its own; "fine" or "good" is not.
_DELIGHTED = re.compile(r"\b(great|wonderful|happy|fantastic|excellent|delighted)\b")


def _count_moods(text: str) -> tuple[int, int]:
    positive = negative = 0
    for clause in _clauses(text):
        for match in re.finditer(r"[\w']+", clause):
            word = match.group()
            if word in POSITIVE_WORDS:
                if _is_negated(clause, match.start()):
                    negative += 1
                else:
                    positive += 1
            elif word in NEGATIVE_WORDS and not _is_negated(clause, match.start()):
                negative += 1
    return positive, negative


def detect_service_requests(text: str) -> list[dict]:
    text = _normalize(text)
    return [
        {"type": kind, "label": label}
        for kind, (label, phrases) in SERVICES.items()
        if any(re.search(rf"\b{re.escape(p)}\b", text) for p in phrases)
    ]


def _medication_taken(turns: list[dict]) -> bool | None:
    """The senior's latest clear statement wins, so "no... oh wait, I took them" is a yes."""
    answer: bool | None = None
    agent_asked = False
    for turn in turns:
        text = _normalize(turn["text"])
        if turn["role"] == "agent":
            agent_asked = bool(_ASKS_MEDS.search(text))
            continue
        if _MISSED.search(text):
            answer = False
        elif _TAKEN.search(text):
            answer = True
        elif agent_asked and _NO.search(text):
            answer = False
        elif agent_asked and _YES.search(text):
            answer = True
        agent_asked = False
    return answer


def summarize(mood: str, medication_taken: bool | None, symptoms: list[str],
              service_requests: list[dict]) -> str:
    parts = [f"Mood: {mood}"]
    if medication_taken is not None:
        parts.append("Medications taken" if medication_taken else "Medications not taken")
    if symptoms:
        parts.append(f"Symptoms: {', '.join(symptoms)}")
    if service_requests:
        parts.append(f"Needs: {', '.join(r['label'] for r in service_requests)}")
    return ". ".join(parts) + "."


def analyze_turns(turns: list[dict]) -> dict:
    """Turn a conversation into a check-in. Only the senior's own words are evidence."""
    said = _normalize("\n".join(t["text"] for t in turns if t["role"] == "senior"))
    if not said.strip():
        return {"mood": "unknown", "wellness_score": 5, "medication_taken": None, "symptoms": [],
                "service_requests": [], "summary": "No transcript available."}

    positive, negative = _count_moods(said)
    if negative > positive + 1:
        mood = "concerning"
    elif negative > positive:
        mood = "sad"
    elif positive > negative + 1 or (positive > negative and _DELIGHTED.search(said)):
        mood = "happy"
    else:
        mood = "neutral"

    symptoms = _find_symptoms(said)
    score = 6 + positive - 2 * negative - len(symptoms)
    if EMERGENCY_SYMPTOMS & set(symptoms):
        score = min(score, 3)
        mood = "concerning"
    score = max(1, min(10, score))

    medication_taken = _medication_taken(turns)
    service_requests = detect_service_requests(said)
    return {"mood": mood, "wellness_score": score, "medication_taken": medication_taken,
            "symptoms": symptoms, "service_requests": service_requests,
            "summary": summarize(mood, medication_taken, symptoms, service_requests)}


def analyze_transcript(transcript: str) -> dict:
    """Analyze something the senior said, with no agent turns."""
    return analyze_turns([{"role": "senior", "text": transcript}])
