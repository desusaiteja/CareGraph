"""Neo4j: every read the site makes, plus the daily rebuild of the demo graph.

Graph model:
  (:Senior)-[:TAKES]->(:Medication)
  (:Senior)-[:REPORTED]->(:Symptom)
  (:Senior)-[:NEEDS]->(:Service)
  (:Senior)-[:HAS_CONTACT]->(:FamilyMember)
  (:Senior)-[:CHECKED_IN]->(:CheckIn)-[:DETECTED]->(:Symptom)
  (:CheckIn)-[:TRIGGERED]->(:Alert)
  (:Medication)-[:INTERACTS_WITH]->(:Medication)
  (:Medication)-[:SIDE_EFFECT]->(:Symptom)
  (:Symptom)-[:SUGGESTS]->(:Condition)<-[:CAN_TREAT]-(:Doctor)-[:PRACTICES_AT]->(:Clinic)

Every demo node also carries the :CareGraph label. The daily rebuild deletes only those,
so it can never touch anything else stored in the same database.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime

from neo4j import GraphDatabase
from neo4j.exceptions import AuthError, ClientError, DriverError, Neo4jError

from app import demo_data
from app.config import settings
from app.vocabulary import SERVICES, SYMPTOMS

logger = logging.getLogger(__name__)

RETRY_AFTER_SECONDS = 60

_driver = None
_driver_lock = threading.Lock()
_down_until = 0.0


class GraphUnavailable(Exception):
    """Neo4j could not answer. Callers fall back to the saved copy."""


def _get_driver():
    global _driver
    with _driver_lock:
        if _driver is None:
            _driver = GraphDatabase.driver(
                settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password),
                # Give up quickly: the saved copy is ready, so a visitor should not wait for retries.
                connection_timeout=2.5, connection_acquisition_timeout=4, max_transaction_retry_time=0.5,
                max_connection_lifetime=300, liveness_check_timeout=30,
            )
        return _driver


def close_driver() -> None:
    global _driver
    with _driver_lock:
        if _driver:
            _driver.close()
            _driver = None


def _with_session(work, *, force: bool = False):
    """Run `work(session)`. After a failure, fail fast for a minute instead of making
    every visitor wait for the same timeout. `force` tries anyway."""
    global _down_until
    if not settings.neo4j_uri:
        raise GraphUnavailable("NEO4J_URI is not set")
    if not force and time.monotonic() < _down_until:
        raise GraphUnavailable("Neo4j was unreachable moments ago")
    try:
        with _get_driver().session(database=settings.neo4j_database) as session:
            result = work(session)
        _down_until = 0.0
        return result
    except (Neo4jError, DriverError, OSError, ValueError) as error:  # ValueError: DNS lookup failed
        # A rejected query says nothing about the next one. A failed connection or login does.
        if isinstance(error, AuthError) or not isinstance(error, ClientError):
            _down_until = time.monotonic() + RETRY_AFTER_SECONDS
        logger.error("Neo4j could not answer: %s: %s", type(error).__name__, error)
        raise GraphUnavailable(str(error)) from error


def run_query(query: str, **params) -> list[dict]:
    return _with_session(lambda s: s.execute_read(lambda tx: [r.data() for r in tx.run(query, **params)]))


# ── Seniors, check-ins, alerts ──

_SENIOR = """
    OPTIONAL MATCH (s)-[t:TAKES]->(m:Medication)
    WITH s, m ORDER BY t.position
    WITH s, collect(m.name) AS medications
    OPTIONAL MATCH (s)-[:HAS_CONTACT]->(f:FamilyMember)
    WITH s, medications, collect(f {.name, .phone, .relation}) AS emergency_contacts
    RETURN s.name AS name, s.phone AS phone, s.checkin_schedule AS checkin_schedule,
           s.notes AS notes, medications, emergency_contacts
    ORDER BY name
"""

_CHECKIN_FIELDS = """
    ci.key AS key, s.phone AS senior_phone, s.name AS senior_name, ci.timestamp AS timestamp,
    ci.transcript AS transcript, ci.mood AS mood, ci.wellness_score AS wellness_score,
    ci.medication_taken AS medication_taken, ci.summary AS summary
"""


def list_seniors() -> list[dict]:
    return run_query("MATCH (s:Senior)" + _SENIOR)


def get_senior(phone: str) -> dict | None:
    rows = run_query("MATCH (s:Senior {phone: $phone})" + _SENIOR, phone=phone)
    return rows[0] if rows else None


def get_checkins(phone: str) -> list[dict]:
    return run_query(f"""
        MATCH (s:Senior {{phone: $phone}})-[:CHECKED_IN]->(ci:CheckIn)
        OPTIONAL MATCH (ci)-[:DETECTED]->(sy:Symptom)
        WITH s, ci, collect(sy.name) AS symptoms
        RETURN {_CHECKIN_FIELDS}, symptoms ORDER BY timestamp DESC
    """, phone=phone)


def get_latest_checkins() -> list[dict]:
    return run_query(f"""
        MATCH (s:Senior)-[:CHECKED_IN]->(each:CheckIn)
        WITH s, each ORDER BY each.timestamp DESC
        WITH s, head(collect(each)) AS ci
        RETURN {_CHECKIN_FIELDS} ORDER BY senior_name
    """)


def get_alerts() -> list[dict]:
    return run_query("""
        MATCH (s:Senior)-[:CHECKED_IN]->(:CheckIn)-[:TRIGGERED]->(a:Alert)
        RETURN a.id AS id, s.phone AS senior_phone, s.name AS senior_name, a.timestamp AS timestamp,
               a.alert_type AS alert_type, a.severity AS severity, a.message AS message
        ORDER BY CASE a.severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 ELSE 2 END, senior_name, id
    """)


def get_stats() -> dict:
    return run_query("""
        MATCH (n:CareGraph)
        WITH count(n) AS nodes, sum(CASE WHEN n:Senior THEN 1 ELSE 0 END) AS seniors,
             sum(CASE WHEN n:Doctor THEN 1 ELSE 0 END) AS doctors,
             sum(CASE WHEN n:Medication THEN 1 ELSE 0 END) AS medications,
             sum(CASE WHEN n:Clinic THEN 1 ELSE 0 END) AS clinics,
             sum(CASE WHEN n:Alert THEN 1 ELSE 0 END) AS alerts
        CALL () { MATCH (:CareGraph)-[r]->(:CareGraph) RETURN count(r) AS edges }
        RETURN nodes, edges, seniors, doctors, medications, clinics, alerts
    """)[0]


# ── Graph intelligence ──

def find_drug_interactions(phone: str) -> list[dict]:
    return run_query("""
        MATCH (s:Senior {phone: $phone})-[:TAKES]->(a:Medication)-[i:INTERACTS_WITH]->(b:Medication)
        WHERE (s)-[:TAKES]->(b)
        RETURN a.name AS drug1, b.name AS drug2, i.description AS note ORDER BY drug1, drug2
    """, phone=phone)


def find_side_effects(phone: str) -> list[dict]:
    return run_query("""
        MATCH (s:Senior {phone: $phone})-[:TAKES]->(m:Medication)-[:SIDE_EFFECT]->(sy:Symptom)
        WHERE (s)-[:REPORTED]->(sy)
        RETURN m.name AS medication, sy.name AS symptom ORDER BY symptom, medication
    """, phone=phone)


def find_similar_symptoms(phone: str) -> list[dict]:
    return run_query("""
        MATCH (:Senior {phone: $phone})-[:REPORTED]->(sy:Symptom)<-[:REPORTED]-(other:Senior)
        RETURN sy.name AS symptom, other.name AS other_senior, other.phone AS other_phone
        ORDER BY symptom, other_senior
    """, phone=phone)


def find_conditions(phone: str) -> list[dict]:
    return run_query("""
        MATCH (:Senior {phone: $phone})-[:REPORTED]->(sy:Symptom)-[:SUGGESTS]->(c:Condition)
        RETURN c.name AS condition, collect(DISTINCT sy.name) AS symptoms ORDER BY condition
    """, phone=phone)


def find_doctors(phone: str) -> list[dict]:
    return run_query("""
        MATCH (:Senior {phone: $phone})-[:REPORTED]->(:Symptom)-[:SUGGESTS]->(c:Condition)
              <-[:CAN_TREAT]-(d:Doctor)-[:PRACTICES_AT]->(cl:Clinic)
        RETURN d.name AS name, d.specialty AS specialty, d.phone AS phone, d.rating AS rating,
               d.senior_care AS senior_care, cl.name AS clinic, cl.city AS city,
               collect(DISTINCT c.name) AS conditions
        ORDER BY senior_care DESC, rating DESC, name LIMIT 10
    """, phone=phone)


def trace_symptoms(phone: str, symptoms: list[str]) -> dict:
    """What the graph knows about these symptoms for this senior. Reads only."""
    rows = run_query("""
        MATCH (s:Senior {phone: $phone})
        UNWIND $symptoms AS name
        MATCH (sy:Symptom {name: name})
        RETURN name AS symptom,
               [(s)-[:TAKES]->(m:Medication)-[:SIDE_EFFECT]->(sy) | m.name] AS medications,
               [(sy)-[:SUGGESTS]->(c:Condition) | {name: c.name, doctors:
                   [(c)<-[:CAN_TREAT]-(d:Doctor) | d {.name, .specialty, .rating, .senior_care}]
               }] AS conditions
    """, phone=phone, symptoms=symptoms)
    return build_trace(rows)


def build_trace(rows: list[dict]) -> dict:
    """Shape symptom rows into matches, keeping the best two doctors per condition."""
    side_effects, conditions, doctors = [], [], []
    for row in rows:
        symptom = row["symptom"]
        side_effects += [{"medication": m, "symptom": symptom} for m in sorted(row["medications"])]
        for condition in sorted(row["conditions"], key=lambda c: c["name"]):
            conditions.append({"symptom": symptom, "condition": condition["name"]})
            best = sorted(condition["doctors"],
                          key=lambda d: (not d["senior_care"], -d["rating"], d["name"]))[:2]
            doctors += [{"name": d["name"], "specialty": d["specialty"], "condition": condition["name"]}
                        for d in best]
    unique = {(d["name"], d["condition"]): d for d in doctors}
    return {"side_effects": side_effects, "conditions": conditions, "doctors": list(unique.values())}


def search_seniors(label: str, text: str) -> list[dict]:
    """Seniors linked to a Symptom or Medication whose name contains `text`."""
    relation = {"Symptom": "REPORTED", "Medication": "TAKES"}[label]
    return run_query(f"""
        MATCH (s:Senior)-[:{relation}]->(n:{label}) WHERE toLower(n.name) CONTAINS toLower($text)
        RETURN s.name AS name, s.phone AS phone, collect(DISTINCT n.name) AS matched ORDER BY name
    """, text=text)


# ── Graphs to draw ──

def _node(kind: str, name: str, label: str | None = None) -> dict:
    return {"id": f"{kind}:{name}", "label": label or name, "type": kind}


def _edge(source: dict, target: dict, label: str) -> dict:
    return {"from": source["id"], "to": target["id"], "label": label}


def _graph(edges: list[tuple[dict, dict, str]], root: dict) -> dict:
    nodes = {root["id"]: root}
    unique = {}
    for source, target, label in edges:
        nodes[source["id"]], nodes[target["id"]] = source, target
        edge = _edge(source, target, label)
        unique[(edge["from"], edge["to"], label)] = edge
    return {"nodes": list(nodes.values()), "edges": list(unique.values())}


def get_care_network(phone: str) -> dict | None:
    """The senior, what they take, what they reported, and how the two connect."""
    rows = run_query("""
        MATCH (s:Senior {phone: $phone})
        RETURN s.name AS name,
               [(s)-[:TAKES]->(m:Medication) | m.name] AS medications,
               [(s)-[:HAS_CONTACT]->(f:FamilyMember) | f.name] AS contacts,
               [(s)-[:REPORTED]->(sy:Symptom) | sy.name] AS symptoms,
               [(s)-[:NEEDS]->(sv:Service) | sv.label] AS services,
               [(s)-[:TAKES]->(m)-[:SIDE_EFFECT]->(sy) WHERE (s)-[:REPORTED]->(sy) | [m.name, sy.name]]
                   AS side_effects,
               [(s)-[:TAKES]->(a)-[:INTERACTS_WITH]->(b) WHERE (s)-[:TAKES]->(b) | [a.name, b.name]]
                   AS interactions,
               [(s)-[:REPORTED]->(sy)-[:SUGGESTS]->(c) | [sy.name, c.name]] AS conditions
    """, phone=phone)
    if not rows:
        return None
    row = rows[0]
    senior = _node("Senior", phone, row["name"])
    edges = [(senior, _node(kind, name), relation)
             for kind, relation, key in (("Medication", "TAKES", "medications"),
                                         ("FamilyMember", "HAS_CONTACT", "contacts"),
                                         ("Symptom", "REPORTED", "symptoms"),
                                         ("Service", "NEEDS", "services"))
             for name in sorted(row[key])]
    edges += [(_node(kind_a, a), _node(kind_b, b), relation)
              for kind_a, relation, kind_b, key in (
                  ("Medication", "SIDE_EFFECT", "Symptom", "side_effects"),
                  ("Medication", "INTERACTS_WITH", "Medication", "interactions"),
                  ("Symptom", "SUGGESTS", "Condition", "conditions"))
              for a, b in sorted(row[key])]
    return _graph(edges, senior)


def get_doctors_network(phone: str) -> dict | None:
    """Senior → symptoms → conditions → doctors → clinics."""
    senior = get_senior(phone)
    if not senior:
        return None
    rows = run_query("""
        MATCH (:Senior {phone: $phone})-[:REPORTED]->(sy:Symptom)-[:SUGGESTS]->(c:Condition)
              <-[:CAN_TREAT]-(d:Doctor)-[:PRACTICES_AT]->(cl:Clinic)
        RETURN sy.name AS symptom, c.name AS condition, d.name AS doctor, cl.name AS clinic
        ORDER BY symptom, condition, doctor
    """, phone=phone)
    root = _node("Senior", phone, senior["name"])
    edges = []
    for row in rows:
        symptom, condition = _node("Symptom", row["symptom"]), _node("Condition", row["condition"])
        doctor, clinic = _node("Doctor", row["doctor"]), _node("Clinic", row["clinic"])
        edges += [(root, symptom, "REPORTED"), (symptom, condition, "SUGGESTS"),
                  (doctor, condition, "CAN_TREAT"), (doctor, clinic, "PRACTICES_AT")]
    return _graph(edges, root)


# ── Demo call limits ──

def count_demo_call(day: str, visitor: str) -> dict:
    """Count one demo call for this visitor and for the day. Atomic across servers."""
    def work(tx):
        return tx.run("""
            MERGE (total:DemoUsage {key: $day}) ON CREATE SET total.calls = 0
            MERGE (mine:DemoUsage {key: $day + ':' + $visitor}) ON CREATE SET mine.calls = 0
            SET total.calls = total.calls + 1, mine.calls = mine.calls + 1
            RETURN total.calls AS today, mine.calls AS visitor
        """, day=day, visitor=visitor).single().data()
    return _with_session(lambda s: s.execute_write(work))


def count_result_request(ticket_id: str) -> int:
    """How many times this call's result has been asked for, including now."""
    def work(tx):
        return tx.run("""
            MERGE (ticket:DemoUsage {key: 'ticket:' + $id}) ON CREATE SET ticket.calls = 0
            SET ticket.calls = ticket.calls + 1
            RETURN ticket.calls AS used
        """, id=ticket_id).single()["used"]
    return _with_session(lambda s: s.execute_write(work))


# ── Daily rebuild ──

_CONSTRAINTS = [
    f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:{label}) REQUIRE n.{key} IS UNIQUE"
    for label, key in (("Senior", "phone"), ("Medication", "name"), ("Symptom", "name"),
                       ("Condition", "name"), ("Service", "type"), ("CheckIn", "key"), ("Alert", "id"),
                       ("Doctor", "name"), ("Clinic", "name"), ("DemoUsage", "key"))
]


def reset_demo_graph(now: datetime | None = None) -> dict:
    """Rebuild the demo graph from scratch in one transaction, so visitors never see it
    half built. Also clears the demo-call counters."""
    seniors = [{**{k: v for k, v in s.items() if k != "said"}} for s in demo_data.SENIORS]
    checkins = demo_data.build_checkins(now)
    alerts = [{**{k: v for k, v in a.items() if k != "notify"}, "checkin": c["key"]}
              for c in checkins for a in c["alerts"]]
    doctors = [{"name": name, "specialty": specialty, "clinic": clinic, "rating": rating,
                "senior_care": senior_care, "conditions": conditions, "phone": f"+1415555{170 + i:04d}"}
               for i, (name, specialty, clinic, rating, senior_care, conditions)
               in enumerate(demo_data.DOCTORS)]
    medications = sorted({m for s in seniors for m in s["medications"]})
    conditions = sorted({c for _, c in demo_data.SYMPTOM_CONDITIONS})

    steps: list[tuple[str, list]] = [
        ("UNWIND $rows AS name CREATE (:CareGraph:Medication {name: name})", medications),
        ("UNWIND $rows AS name CREATE (:CareGraph:Symptom {name: name})", list(SYMPTOMS)),
        ("UNWIND $rows AS name CREATE (:CareGraph:Condition {name: name})", conditions),
        ("UNWIND $rows AS r CREATE (:CareGraph:Service {type: r[0], label: r[1]})",
         [[kind, label] for kind, (label, _) in SERVICES.items()]),
        ("UNWIND $rows AS r CREATE (:CareGraph:Clinic {name: r[0], city: r[1]})",
         [list(item) for item in demo_data.CLINICS.items()]),
        ("""UNWIND $rows AS r MATCH (a:Medication {name: r[0]}), (b:Medication {name: r[1]})
            CREATE (a)-[:INTERACTS_WITH {description: r[2]}]->(b)""",
         [list(r) for r in demo_data.DRUG_INTERACTIONS]),
        ("""UNWIND $rows AS r MATCH (m:Medication {name: r[0]}), (sy:Symptom {name: r[1]})
            CREATE (m)-[:SIDE_EFFECT]->(sy)""", [list(r) for r in demo_data.SIDE_EFFECTS]),
        ("""UNWIND $rows AS r MATCH (sy:Symptom {name: r[0]}), (c:Condition {name: r[1]})
            CREATE (sy)-[:SUGGESTS]->(c)""", [list(r) for r in demo_data.SYMPTOM_CONDITIONS]),
        ("""UNWIND $rows AS r MATCH (cl:Clinic {name: r.clinic})
            CREATE (d:CareGraph:Doctor {name: r.name, specialty: r.specialty, rating: r.rating,
                                        senior_care: r.senior_care, phone: r.phone})-[:PRACTICES_AT]->(cl)
            WITH d, r UNWIND r.conditions AS condition
            MATCH (c:Condition {name: condition}) CREATE (d)-[:CAN_TREAT]->(c)""", doctors),
        ("""UNWIND $rows AS r
            CREATE (s:CareGraph:Senior {name: r.name, phone: r.phone, notes: r.notes,
                                        checkin_schedule: r.checkin_schedule})
            FOREACH (f IN r.emergency_contacts | CREATE (s)-[:HAS_CONTACT]->
                (:CareGraph:FamilyMember {name: f.name, phone: f.phone, relation: f.relation}))
            WITH s, r UNWIND range(0, size(r.medications) - 1) AS i
            MATCH (m:Medication {name: r.medications[i]}) CREATE (s)-[:TAKES {position: i}]->(m)""", seniors),
        ("""UNWIND $rows AS r MATCH (s:Senior {phone: r.senior_phone})
            CREATE (s)-[:CHECKED_IN]->(ci:CareGraph:CheckIn {
                key: r.key, timestamp: r.timestamp, transcript: r.transcript, mood: r.mood,
                wellness_score: r.wellness_score, medication_taken: r.medication_taken, summary: r.summary})
            WITH s, ci, r
            CALL (s, ci, r) {
                UNWIND r.symptoms AS name MATCH (sy:Symptom {name: name})
                CREATE (ci)-[:DETECTED]->(sy) MERGE (s)-[:REPORTED]->(sy)
            }
            CALL (s, ci, r) {
                UNWIND r.service_requests AS request MATCH (sv:Service {type: request.type})
                CREATE (ci)-[:REQUESTED]->(sv) MERGE (s)-[:NEEDS]->(sv)
            }""", [{k: v for k, v in c.items() if k != "alerts"} for c in checkins]),
        ("""UNWIND $rows AS r MATCH (ci:CheckIn {key: r.checkin})
            CREATE (ci)-[:TRIGGERED]->(:CareGraph:Alert {
                id: r.id, timestamp: r.timestamp, alert_type: r.alert_type,
                severity: r.severity, message: r.message})""", alerts),
    ]

    def rebuild(tx):
        tx.run("MATCH (n:CareGraph) DETACH DELETE n").consume()
        tx.run("MATCH (n:DemoUsage) DELETE n").consume()
        for query, rows in steps:
            tx.run(query, rows=rows).consume()

    def work(session):
        for constraint in _CONSTRAINTS:
            session.run(constraint).consume()
        session.execute_write(rebuild)

    _with_session(work, force=True)
    return {"seniors": len(seniors), "checkins": len(checkins), "alerts": len(alerts),
            "doctors": len(doctors)}
