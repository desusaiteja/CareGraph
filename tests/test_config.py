from app.config import Settings


def test_aura_credentials_file_names_work(monkeypatch):
    monkeypatch.setenv("NEO4J_URI", "neo4j+s://abc12345.databases.neo4j.io")
    monkeypatch.setenv("NEO4J_USERNAME", "abc12345")
    settings = Settings(_env_file=None)
    assert settings.neo4j_uri == "neo4j+s://abc12345.databases.neo4j.io"
    assert settings.neo4j_user == "abc12345"


def test_no_database_is_assumed(monkeypatch):
    """The daily reset deletes data, so a missing address must not fall back to localhost."""
    monkeypatch.delenv("NEO4J_URI")
    assert Settings(_env_file=None).neo4j_uri == ""


def test_blank_values_use_defaults(monkeypatch):
    monkeypatch.setenv("DEMO_CALL_SECONDS", "")
    assert Settings(_env_file=None).demo_call_seconds == 240
