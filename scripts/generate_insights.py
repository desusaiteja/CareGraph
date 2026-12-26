"""Write the AI explanations and care plans for the demo seniors to app/saved/insights.json.

The demo data is fixed, so this runs once and costs visitors no AI quota. Read the
output before committing it, then rebuild the saved copy:
    uv run python scripts/generate_insights.py && uv run python scripts/build_snapshot.py
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app import graph_db
from app.routers.dashboard import INSIGHTS_FILE
from app.services import gemini

INSTRUCTIONS = """You write short notes for the family of an older adult, from facts in a care graph.
The person is fictional. Use only the facts given. Plain, warm words, no jargon.
- Never diagnose, and never suggest starting, stopping, skipping or changing a medicine or dose.
- Say "may" where the facts show a possible link, not a proven one.
- interactions: one entry per interaction given, in the same order. Two sentences on what it can mean and
  what to watch for.
- summary: two sentences on how they are doing and what stands out.
- steps: three or four small things the family can do this week. Start each with a verb.
- ask_the_doctor: one question to bring to the doctor or pharmacist."""

SCHEMA = {
    "type": "object",
    "properties": {
        "interactions": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
        "steps": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 4},
        "ask_the_doctor": {"type": "string"},
    },
    "required": ["interactions", "summary", "steps", "ask_the_doctor"],
}


def write_for(senior: dict) -> tuple[str, dict]:
    phone = senior["phone"]
    interactions = graph_db.find_drug_interactions(phone)
    facts = {
        "name": senior["name"], "about": senior["notes"], "medications": senior["medications"],
        "family": [f"{c['name']} ({c['relation']})" for c in senior["emergency_contacts"]],
        "said_this_week": [c["transcript"] for c in graph_db.get_checkins(phone)],
        "interactions": interactions,
        "possible_side_effects": graph_db.find_side_effects(phone),
        "symptoms_could_point_to": graph_db.find_conditions(phone),
    }
    answer = json.loads(gemini.generate(json.dumps(facts, default=str), instructions=INSTRUCTIONS,
                                        schema=SCHEMA, timeout=60))
    if len(answer["interactions"]) != len(interactions):
        raise ValueError(f"{senior['name']}: expected {len(interactions)} interaction notes")
    return phone, {
        "interactions": {f"{row['drug1']} + {row['drug2']}": text
                         for row, text in zip(interactions, answer["interactions"], strict=True)},
        "care_plan": {key: answer[key] for key in ("summary", "steps", "ask_the_doctor")},
    }


def main() -> None:
    with ThreadPoolExecutor(3) as pool:
        insights = dict(pool.map(write_for, graph_db.list_seniors()))
    INSIGHTS_FILE.write_text(json.dumps(insights, indent=1, ensure_ascii=False) + "\n")
    print(f"Wrote notes for {len(insights)} seniors to {INSIGHTS_FILE}")
    graph_db.close_driver()


if __name__ == "__main__":
    main()
