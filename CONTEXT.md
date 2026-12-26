# CareGraph

CareGraph talks with older adults, connects what they say to what is known about their care, and flags what
their family should know. This version is a public demo in which every senior is fictional.

## Language

**Senior**:
An older adult whose wellbeing CareGraph follows.
_Avoid_: Patient, user, elder

**Visitor**:
A person trying the public demo. During a demo call they play a senior.
_Avoid_: User, caller

**Agent**:
The AI care companion who holds the conversation. Her name is Grace.
_Avoid_: Bot, assistant, nurse

**Family contact**:
A relative who would be told about an alert.
_Avoid_: Caregiver, emergency contact

**Demo call**:
A live conversation between a visitor, playing a senior, and the agent. Nothing from it is kept.
_Avoid_: Simulation, session

**Sample call**:
A recorded demo call, shown when a live one isn't possible. Always labelled as recorded.
_Avoid_: Fake call, fallback

**Check-in**:
What one conversation revealed: mood, wellness, medications, symptoms and service requests.
_Avoid_: Call log, report

**Symptom**:
Something a senior says they feel or that happened to them, named from a fixed list. Loneliness and a fall count.
_Avoid_: Concern, issue

**Condition**:
Something a symptom could point to. Never a diagnosis.
_Avoid_: Diagnosis, disease

**Service request**:
Practical help a senior asks for, such as meals or a ride.
_Avoid_: Need, task

**Alert**:
Something in a check-in that the family should know, with a severity that decides who would be told.
_Avoid_: Notification, warning

**Care network**:
A senior with their medications, symptoms, conditions, services and family contacts, as a graph.
_Avoid_: Profile

**Saved copy**:
The dashboard's answers as last captured from the live graph, shown when the graph is unavailable.
_Avoid_: Cache, snapshot, backup
