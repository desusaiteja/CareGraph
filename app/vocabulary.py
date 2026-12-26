"""The words CareGraph understands.

One canonical name per symptom and service request. The graph, the transcript
analyzer, the alert rules and the AI model all use these names, so a symptom heard on
a call always lands on the same node in the graph.
"""

# canonical name -> phrases a senior might use. Specific symptoms come before general
# ones ("chest pain" before "pain") because each phrase is consumed once matched.
SYMPTOMS: dict[str, tuple[str, ...]] = {
    "chest pain": ("chest pain", "chest pains", "chest hurts", "tight chest", "chest is tight",
                   "chest tightness", "pain in my chest", "pressure in my chest"),
    "shortness of breath": ("can't breathe", "cannot breathe", "short of breath", "shortness of breath",
                            "hard to breathe", "trouble breathing", "out of breath", "breathless"),
    "stroke signs": ("slurred", "slurring", "face is drooping", "face drooping",
                     "can't move my arm", "having a stroke"),
    "heavy bleeding": ("bleeding badly", "bleeding a lot", "won't stop bleeding"),
    "fall": ("fell", "fallen", "had a fall", "took a fall", "took a tumble"),
    "muscle pain": ("muscle pain", "muscles ache", "muscles hurt", "sore muscles"),
    "headache": ("headache", "headaches", "head hurts", "head is pounding"),
    "dizziness": ("dizzy", "dizziness", "lightheaded", "light-headed", "light headed",
                  "room spins", "room is spinning", "woozy"),
    "confusion": ("confused", "confusion", "mixed up", "muddled"),
    "loneliness": ("lonely", "loneliness", "alone", "nobody visits", "no one visits", "isolated"),
    "nausea": ("nausea", "nauseous", "queasy", "sick to my stomach", "upset stomach", "threw up"),
    "insomnia": ("insomnia", "can't sleep", "couldn't sleep", "didn't sleep", "trouble sleeping",
                 "terrible sleep", "barely slept", "up all night"),
    "bruising": ("bruise", "bruises", "bruised", "bruising"),
    "swelling": ("swollen", "swelling", "puffy ankles"),
    "tremor": ("tremor", "tremors", "shaky", "shaking"),
    "cough": ("cough", "coughing"),
    "hoarseness": ("hoarse", "hoarseness", "raspy"),
    "drowsiness": ("drowsy", "drowsiness", "groggy", "sleepy"),
    "fatigue": ("tired", "exhausted", "fatigue", "fatigued", "no energy", "worn out"),
    "weakness": ("weak", "weakness"),
    "thirst": ("thirsty", "very thirsty"),
    "pain": ("pain", "painful", "hurt", "hurts", "hurting", "aches", "aching", "sore"),
}

# Symptoms that always need attention right away.
EMERGENCY_SYMPTOMS = frozenset(
    {"chest pain", "shortness of breath", "stroke signs", "heavy bleeding", "fall"}
)

# type -> (label shown to families, phrases)
SERVICES: dict[str, tuple[str, tuple[str, ...]]] = {
    "shower_help": ("Shower / bathing help",
                    ("help with the shower", "help with my shower", "help showering", "help with a bath",
                     "help with my bath", "help bathing", "help washing")),
    "medicine_need": ("Medicine / prescription",
                      ("need medicine", "ran out of my", "ran out of pills", "run out of", "refill",
                       "prescription")),
    "food_order": ("Food / meal help",
                   ("hungry", "need food", "groceries", "can't cook", "food delivery", "meals")),
    "mail_help": ("Mail / package help", ("help with mail", "help with the mail", "help with my mail",
                                             "get the mail", "get my mail", "packages", "post office")),
    "transportation": ("Transportation",
                       ("need a ride", "a ride to", "drive me", "a lift to", "can't drive")),
    "companionship": ("Companionship",
                      ("lonely", "nobody visits", "no one visits", "visit me", "someone to talk to")),
    "doctor_appointment": ("Doctor appointment",
                           ("see a doctor", "see my doctor", "need a doctor", "doctor appointment",
                            "doctor's appointment", "doctor visit", "specialist", "checkup", "check-up",
                            "second opinion")),
}

MOODS = ("happy", "neutral", "sad", "concerning")
