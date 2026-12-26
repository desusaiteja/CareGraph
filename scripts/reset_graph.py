"""Rebuild the demo graph in the Neo4j database named in .env. Safe to run any time."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.graph_db import close_driver, reset_demo_graph

if __name__ == "__main__":
    print(reset_demo_graph())
    close_driver()
