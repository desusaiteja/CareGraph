"""Save every dashboard response from Neo4j to app/saved/snapshot.json.

Run after changing the demo data, the queries or the AI insights:
    uv run python scripts/reset_graph.py && uv run python scripts/build_snapshot.py
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi.testclient import TestClient

from app.demo_data import SENIORS
from app.snapshot import SNAPSHOT_FILE
from main import app

SHARED = ["/api/seniors", "/api/checkins/latest", "/api/alerts", "/api/graph/stats"]
PER_SENIOR = ["/api/seniors/{}", "/api/checkins/{}", "/api/graph/care-network/{}",
              "/api/graph/doctors-network/{}", "/api/graph/drug-interactions/{}",
              "/api/graph/side-effects/{}", "/api/graph/similar-symptoms/{}", "/api/graph/conditions/{}",
              "/api/graph/doctors/{}", "/api/graph/care-plan/{}"]


def main() -> None:
    responses = {}
    with TestClient(app) as client:
        for path in SHARED + [p.format(s["phone"]) for s in SENIORS for p in PER_SENIOR]:
            response = client.get(path)
            if response.status_code != 200 or response.headers["x-caregraph-source"] != "neo4j":
                sys.exit(f"{path} was not answered by Neo4j ({response.status_code}). Nothing saved.")
            responses[path] = response.json()
    SNAPSHOT_FILE.write_text(json.dumps(
        {"built_on": datetime.now(UTC).date().isoformat(), "responses": responses},
        indent=1, ensure_ascii=False) + "\n")
    print(f"Saved {len(responses)} responses to {SNAPSHOT_FILE}")


if __name__ == "__main__":
    main()
