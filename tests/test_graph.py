"""The real queries, against a throwaway Neo4j.

    CAREGRAPH_TEST_NEO4J_URI=bolt://127.0.0.1:17687 uv run pytest tests/test_graph.py

The database is rebuilt from scratch, so never point this at one you care about.
"""

import os

import pytest

from app import graph_db, snapshot
from app.config import settings

URI = os.environ.get("CAREGRAPH_TEST_NEO4J_URI")
pytestmark = pytest.mark.skipif(not URI, reason="CAREGRAPH_TEST_NEO4J_URI is not set")

MARGARET, ROBERT, DOROTHY = "+14155550101", "+14155550102", "+14155550103"
real_session = graph_db._with_session


@pytest.fixture(scope="module", autouse=True)
def database():
    settings.neo4j_uri = URI
    settings.neo4j_password = os.environ.get("CAREGRAPH_TEST_NEO4J_PASSWORD", "unused")
    graph_db.close_driver()
    graph_db._with_session, blocked = real_session, graph_db._with_session
    graph_db.reset_demo_graph()
    yield
    graph_db.close_driver()
    graph_db._with_session = blocked


@pytest.fixture(autouse=True)
def isolated():
    """Replaces the fixture in conftest.py that blocks the database."""


def test_reset_can_run_again():
    before = graph_db.get_stats()
    graph_db.reset_demo_graph()
    assert graph_db.get_stats() == before
    assert before["seniors"] == 13


def write(query):
    graph_db._with_session(lambda session: session.run(query).consume())


def test_reset_leaves_other_data_alone():
    write("MERGE (:SomeoneElse {name: 'keep me'})")
    try:
        graph_db.reset_demo_graph()
        assert graph_db.run_query("MATCH (n:SomeoneElse) RETURN count(n) AS n") == [{"n": 1}]
    finally:
        write("MATCH (n:SomeoneElse) DELETE n")


def test_one_bad_query_does_not_mark_the_database_as_down():
    with pytest.raises(graph_db.GraphUnavailable):
        graph_db.run_query("THIS IS NOT CYPHER")
    assert graph_db.get_stats()["seniors"] == 13


def test_dizziness_leads_to_the_medication_and_a_doctor():
    assert {"medication": "Lisinopril 10mg", "symptom": "dizziness"} in graph_db.find_side_effects(DOROTHY)
    assert "Low blood pressure" in [c["condition"] for c in graph_db.find_conditions(DOROTHY)]
    assert graph_db.find_doctors(DOROTHY)


def test_each_interaction_is_listed_once():
    for senior in graph_db.list_seniors():
        pairs = [frozenset((i["drug1"], i["drug2"])) for i in graph_db.find_drug_interactions(senior["phone"])]
        assert len(pairs) == len(set(pairs)), senior["name"]


def test_saved_copy_reasons_like_the_graph():
    for senior in graph_db.list_seniors():
        for symptom in ("dizziness", "fatigue", "fall"):
            live = graph_db.trace_symptoms(senior["phone"], [symptom])
            saved = snapshot.trace_symptoms(senior["phone"], [symptom])
            for key in live:
                assert sorted(map(str, live[key])) == sorted(map(str, saved[key])), (senior["name"], symptom, key)


def test_counters():
    assert graph_db.count_demo_call("2020-01-01", "someone") == {"today": 1, "visitor": 1}
    assert graph_db.count_demo_call("2020-01-01", "another") == {"today": 2, "visitor": 1}
    assert [graph_db.count_result_request("t1"), graph_db.count_result_request("t1")] == [1, 2]
    graph_db.reset_demo_graph()
    assert graph_db.run_query("MATCH (n:DemoUsage) RETURN count(n) AS n") == [{"n": 0}]
