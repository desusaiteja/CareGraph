"""The demo world. Every person, clinic and phone number here is fictional.

Phone numbers use the 555-01xx range, which is reserved for fiction.
The data is fixed, so the saved AI insights always match what is in the graph.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.services.alert_engine import evaluate_checkin
from app.services.call_analyzer import analyze_transcript


def _senior(n: int, name: str, medications: list[str], schedule: str, notes: str,
            contact: tuple[str, str], said: list[str]) -> dict:
    return {
        "name": name, "phone": f"+1415555{100 + n:04d}", "medications": medications,
        "checkin_schedule": schedule, "notes": notes,
        "emergency_contacts": [
            {"name": contact[0], "relation": contact[1], "phone": f"+1415555{150 + n:04d}"}],
        "said": said,  # what they said on their three most recent check-ins, newest last
    }


SENIORS = [
    _senior(1, "Margaret Johnson", ["Metformin 500mg", "Lisinopril 10mg", "Aspirin 81mg"], "09:00",
            "Lives alone. Daughter Sarah visits at weekends. Loves crosswords.", ("Sarah Johnson", "daughter"),
            ["Pretty good. Yes, I took my pills.",
             "A bit tired, but okay. I took my medications.",
             "I fell getting out of the bath yesterday and my hip hurts. I forgot my pills this morning."]),
    _senior(2, "Robert Chen", ["Amlodipine 5mg", "Atorvastatin 20mg"], "10:00",
            "Recently widowed. Enjoys gardening; proud of his tomatoes.", ("David Chen", "son"),
            ["Fine, thanks. I took my pills and watered the tomatoes.",
             "It's quiet here. I took my medications.",
             "I'm hungry, I can't cook much lately. I need help with the shower too. I took my pills."]),
    _senior(3, "Dorothy Williams", ["Levothyroxine 50mcg", "Omeprazole 20mg", "Lisinopril 10mg"], "08:30",
            "Mild mobility issues, uses a walker. Retired piano teacher.", ("James Williams", "son"),
            ["Good morning! I feel great and I took all my pills.",
             "I'm okay. I took my medications.",
             "I've been dizzy all day, mostly when I stand up. Yes, I took my pills."]),
    _senior(4, "James O'Connor", ["Warfarin 5mg", "Metoprolol 25mg"], "08:00",
            "Atrial fibrillation. INR checked monthly at the clinic. Follows baseball.", ("Moira O'Connor", "daughter"),
            ["Good. I took my pills with breakfast.",
             "Feeling fine. I took my medications.",
             "I'm okay, but I keep finding bruises on my arms. I took my pills."]),
    _senior(5, "Linda Park", ["Albuterol HFA 90mcg", "Fluticasone 250mcg", "Tiotropium 18mcg"], "09:30",
            "COPD, uses a rescue inhaler. Pulmonary rehab on Tuesdays.", ("Kevin Park", "son"),
            ["Rehab went well. I used my inhaler.",
             "My voice is a little hoarse, but I'm fine. I used my inhaler.",
             "I get short of breath when I walk to the mailbox. I used my inhaler and took my meds."]),
    _senior(6, "Harold Mills", ["Digoxin 0.125mg", "Furosemide 40mg", "Spironolactone 25mg"], "07:45",
            "Heart failure. Keeps a daily weight chart on the fridge.", ("Peter Mills", "son"),
            ["Good. My weight is steady and I took my pills.",
             "I'm fine. I took my medications.",
             "My ankles are swollen again and I'm a bit dizzy. I took my pills."]),
    _senior(7, "Anne Patel", ["Insulin glargine 24 units", "Metformin 500mg", "Empagliflozin 10mg"], "08:15",
            "Type 2 diabetes. Finished glucose monitor training last month.", ("Sanjay Patel", "husband"),
            ["Feeling good. I took my insulin.",
             "I'm very thirsty today, but otherwise fine. I took my insulin.",
             "Good, thank you! My numbers are better and I took everything."]),
    _senior(8, "George Foster", ["Levodopa/Carbidopa 25/100mg", "Rasagiline 1mg"], "10:15",
            "Parkinson's, with freezing episodes. Lives with his wife Helen.", ("Helen Foster", "wife"),
            ["Not bad. I took my pills on time.",
             "I'm a little queasy after breakfast. I took my medications.",
             "My hands are more shaky than usual. Helen made sure I took my pills."]),
    _senior(9, "Ruth Okonkwo", ["Sertraline 50mg", "Trazodone 50mg", "Buspirone 10mg"], "11:00",
            "Anxiety and insomnia. Sees a therapist every other week.", ("Chioma Okonkwo", "niece"),
            ["I'm okay. I took my medications.",
             "I couldn't sleep again last night. I took my pills though.",
             "It's been a lonely week. I took my pills, but I miss having someone to talk to."]),
    _senior(10, "Walter Kim", ["Ibuprofen 400mg PRN", "Omeprazole 20mg", "Lisinopril 10mg"], "09:45",
            "Osteoarthritis, uses a cane. Plays chess on Thursdays.", ("Min-Ji Kim", "daughter"),
            ["Good. I took my pills.",
             "My knee aches, but I'm okay. I took my medications.",
             "Won my chess game, feeling great! I took my pills."]),
    _senior(11, "Patricia Nguyen", ["Aspirin 81mg", "Clopidogrel 75mg", "Atorvastatin 40mg"], "08:45",
            "Recovering from a stroke last year. Speech therapy is going well.", ("Linh Nguyen", "daughter"),
            ["Speech therapy was good. I took my pills.",
             "I'm fine. I took my medications.",
             "I'm good, but I need a ride to my doctor visit on Friday. I took my pills."]),
    _senior(12, "Eleanor Price", ["Gabapentin 300mg", "Acetaminophen 500mg PRN"], "10:30",
            "Diabetic neuropathy. Prefers morning calls.", ("Marcus Price", "son"),
            ["Okay today. I took my pills.",
             "My feet hurt a little. I took my medications.",
             "I'm so groggy this morning. I haven't taken my pills yet."]),
    _senior(13, "Samuel Rivera", ["Prednisone 10mg", "Montelukast 10mg", "Albuterol HFA 90mcg"], "07:30",
            "Asthma. Sulfa allergy noted in his chart.", ("Elena Rivera", "wife"),
            ["Breathing is good. I used my inhaler.",
             "I was up all night. I took my medications.",
             "Slept better, feeling good. I took my pills and used my inhaler."]),
]

# Older, uneventful days that fill in the rest of the week.
ROUTINE_DAYS = [
    "I'm feeling good today. I took all my medications this morning.",
    "I'm okay, nothing special. I took my pills.",
    "Doing fine. I took my meds and had a nice phone call yesterday.",
    "Good day. I took my pills and went for a short walk.",
]

DRUG_INTERACTIONS = [
    ("Metformin 500mg", "Lisinopril 10mg",
     "Lisinopril can slightly strengthen metformin's effect on blood sugar. Kidney function matters for both."),
    ("Amlodipine 5mg", "Atorvastatin 20mg",
     "Amlodipine may raise statin levels a little. New muscle pain is worth reporting."),
    ("Aspirin 81mg", "Lisinopril 10mg",
     "Aspirin can blunt lisinopril's effect, mostly at higher doses. Blood pressure is the thing to watch."),
    ("Warfarin 5mg", "Aspirin 81mg", "Taken together they raise bleeding risk."),
    ("Ibuprofen 400mg PRN", "Lisinopril 10mg",
     "Ibuprofen can raise blood pressure and strain the kidneys when taken with lisinopril."),
    ("Aspirin 81mg", "Clopidogrel 75mg",
     "Often prescribed together after a stroke, but the pair raises bleeding risk."),
    ("Metformin 500mg", "Insulin glargine 24 units",
     "Low blood sugar is more likely when both are used."),
    ("Digoxin 0.125mg", "Furosemide 40mg",
     "Furosemide can lower potassium, which makes digoxin side effects more likely."),
    ("Sertraline 50mg", "Trazodone 50mg",
     "Both raise serotonin, so agitation, sweating or tremor should be reported."),
    ("Prednisone 10mg", "Ibuprofen 400mg PRN", "The combination is hard on the stomach lining."),
]

SIDE_EFFECTS = [
    ("Lisinopril 10mg", "dizziness"), ("Lisinopril 10mg", "cough"),
    ("Metformin 500mg", "nausea"), ("Amlodipine 5mg", "dizziness"), ("Amlodipine 5mg", "swelling"),
    ("Atorvastatin 20mg", "muscle pain"), ("Atorvastatin 40mg", "muscle pain"),
    ("Omeprazole 20mg", "headache"), ("Warfarin 5mg", "bruising"), ("Clopidogrel 75mg", "bruising"),
    ("Aspirin 81mg", "bruising"), ("Fluticasone 250mcg", "hoarseness"), ("Furosemide 40mg", "dizziness"),
    ("Furosemide 40mg", "weakness"), ("Insulin glargine 24 units", "weakness"),
    ("Levodopa/Carbidopa 25/100mg", "nausea"), ("Sertraline 50mg", "nausea"),
    ("Sertraline 50mg", "insomnia"), ("Gabapentin 300mg", "drowsiness"), ("Trazodone 50mg", "drowsiness"),
    ("Prednisone 10mg", "insomnia"), ("Metoprolol 25mg", "fatigue"), ("Metoprolol 25mg", "dizziness"),
    ("Empagliflozin 10mg", "thirst"), ("Albuterol HFA 90mcg", "tremor"),
]

SYMPTOM_CONDITIONS = [
    ("dizziness", "Low blood pressure"), ("dizziness", "Dehydration"), ("fall", "Balance problems"),
    ("chest pain", "Cardiac event"), ("stroke signs", "Stroke"), ("heavy bleeding", "Bleeding risk"),
    ("confusion", "Cognitive decline"), ("loneliness", "Depression risk"), ("insomnia", "Depression risk"),
    ("shortness of breath", "COPD flare-up"), ("cough", "COPD flare-up"), ("weakness", "Low blood sugar"),
    ("tremor", "Parkinson's progression"), ("swelling", "Fluid retention"), ("pain", "Chronic pain"),
    ("headache", "Dehydration"), ("nausea", "Stomach upset"), ("thirst", "High blood sugar"),
    ("bruising", "Bleeding risk"), ("fatigue", "Low blood sugar"), ("muscle pain", "Chronic pain"),
]

CLINICS = {
    "Lantern Hill Clinic": "Marrowbrook", "Quiet Harbor Health": "Port Ellery",
    "Fern & Finch Family Practice": "Marrowbrook", "Copperleaf Heart Center": "Port Ellery",
    "Willow Lane Neurology": "Eastmere", "Saltmarsh Lung Clinic": "Eastmere",
}

# (name, specialty, clinic, rating, senior care, conditions they can treat)
DOCTORS = [
    ("Dr. Juniper Vale", "Geriatrics", "Lantern Hill Clinic", 4.9, True,
     ["Balance problems", "Low blood pressure", "Dehydration", "Cognitive decline"]),
    ("Dr. Orson Whitlow", "Geriatrics", "Quiet Harbor Health", 4.8, True,
     ["Balance problems", "Depression risk", "Chronic pain"]),
    ("Dr. Marigold Thackeray", "Primary care", "Fern & Finch Family Practice", 4.8, True,
     ["Low blood pressure", "Dehydration", "Stomach upset", "Low blood sugar"]),
    ("Dr. Caspian Rook", "Primary care", "Lantern Hill Clinic", 4.7, False,
     ["Stomach upset", "Dehydration", "Chronic pain"]),
    ("Dr. Ottoline Frost", "Cardiology", "Copperleaf Heart Center", 4.9, True,
     ["Cardiac event", "Fluid retention", "Low blood pressure"]),
    ("Dr. Barnaby Quill", "Cardiology", "Copperleaf Heart Center", 4.7, False,
     ["Cardiac event", "Fluid retention", "Bleeding risk"]),
    ("Dr. Saffron Lindqvist", "Hematology", "Quiet Harbor Health", 4.8, False, ["Bleeding risk"]),
    ("Dr. Percival Moss", "Neurology", "Willow Lane Neurology", 4.8, True,
     ["Stroke", "Parkinson's progression", "Cognitive decline"]),
    ("Dr. Isolde Bramble", "Neurology", "Willow Lane Neurology", 4.9, False,
     ["Stroke", "Parkinson's progression"]),
    ("Dr. Fennimore Teague", "Pulmonology", "Saltmarsh Lung Clinic", 4.8, True, ["COPD flare-up"]),
    ("Dr. Wren Halloway", "Endocrinology", "Fern & Finch Family Practice", 4.9, False,
     ["Low blood sugar", "High blood sugar"]),
    ("Dr. Clementine Ashdown", "Psychiatry", "Quiet Harbor Health", 4.8, True, ["Depression risk"]),
]


def build_checkins(now: datetime | None = None) -> list[dict]:
    """A week of check-ins per senior, ending today, with the alerts today's raised."""
    now = now or datetime.now(UTC)
    checkins = []
    for index, senior in enumerate(SENIORS):
        week = [ROUTINE_DAYS[(index + day) % len(ROUTINE_DAYS)] for day in range(4)] + senior["said"]
        for position, transcript in enumerate(week):
            days_ago = len(week) - 1 - position
            timestamp = (now - timedelta(days=days_ago, hours=1, minutes=7 * index)).isoformat()
            key = f"{senior['phone']}:day-{days_ago}"
            checkin = {"key": key, "senior_phone": senior["phone"], "timestamp": timestamp,
                       "transcript": transcript, **analyze_transcript(transcript)}
            side_effects = [{"medication": m, "symptom": sy} for m, sy in SIDE_EFFECTS
                            if m in senior["medications"] and sy in checkin["symptoms"]]
            checkin["alerts"] = (
                evaluate_checkin(checkin, senior, source_key=key, side_effects=side_effects,
                                 timestamp=timestamp)
                if days_ago == 0 else [])
            checkins.append(checkin)
    return checkins
