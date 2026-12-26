# CareGraph

An AI care companion for older adults. It talks with them, maps what they say in a Neo4j graph, and flags what
their family should know.

**Try it:** take a check-in call as a fictional senior, then watch your words turn into alerts and graph links.

## Based on the original CareGraph

This is a rebuild of [CareGraph](https://github.com/SankarSubbayya/CareGraph), which
[Sankar](https://github.com/SankarSubbayya), [Sai Teja Desu](https://github.com/desusaiteja) and
[Mithilesh](https://github.com/mithileshgau) built at HackWithBay 2.0. The idea, the graph model and the
dashboard come from that project. This version makes it a demo anyone can open and use at any time:

- The voice call runs in the browser, so there's no phone number to give.
- Pages load at once from Vercel's network, with no server to wake up.
- The dashboard is read-only and resets every day.
- If the database is resting, a saved copy takes over.

The hackathon documents are in [docs/hackathon](docs/hackathon).

## How it works

```mermaid
flowchart LR
    V[Visitor's browser] <-->|live audio| G[Gemini Live]
    V -->|transcript, once| A[FastAPI on Vercel]
    A -->|reads the transcript| T[Gemini text model]
    A <-->|Cypher| N[(Neo4j Aura)]
    A -->|check-in, alerts, graph| V
    A -.->|if Neo4j is down| S[Saved copy]
```

1. **The call.** The server creates a single-use pass with the agent's instructions, voice and time limit locked
   in. The browser uses it to talk to Gemini Live directly.
2. **The check-in.** A text model picks out mood, medications, symptoms and requests, using a fixed list of
   names. If it's unavailable, simple rules do the job.
3. **The graph.** Cypher queries link symptoms to medication side effects, possible conditions and doctors:

   ```cypher
   MATCH (s:Senior)-[:TAKES]->(m:Medication)-[:SIDE_EFFECT]->(sym:Symptom)<-[:REPORTED]-(s)
   RETURN m.name, sym.name
   ```
4. **The alerts.** Plain rules decide what matters and who would be told. Nobody is contacted in the demo.

## Keeping the demo safe

- Nothing from a call is stored. The result lives in the browser tab and is gone on reload.
- Calls are limited per visitor and per day, and each one has a time limit.
- Visitors can't change the agent's instructions, and the API key never reaches the browser.
- The agent says she's an AI, gives no medical advice, and points to 911 or 988 when it matters.
- Every person, doctor, clinic and phone number is fictional.

Live calls aren't offered in the EEA, the UK or Switzerland, because Google's free tier can't be used for
visitors there.

## Run it yourself

You need [uv](https://docs.astral.sh/uv/), a free [Neo4j Aura](https://console.neo4j.io) database and a free
[Google AI Studio](https://aistudio.google.com/apikey) key.

```bash
cp .env.example .env                       # then fill it in
uv run python scripts/reset_graph.py       # load the demo data
uv run uvicorn main:app --reload           # http://localhost:8000
```

`reset_graph.py` replaces CareGraph's own data in that database and leaves everything else alone. Without any
keys, the site still runs from the saved copy, with live calls switched off.

```bash
uv run pytest                              # needs no keys or database
uv run ruff check .
```

To also test the real queries, point `CAREGRAPH_TEST_NEO4J_URI` at an empty, throwaway Neo4j.

### Deploy to Vercel

Import the repository, add the variables from `.env.example` to Production, and deploy. `vercel.json` sets up the
daily reset and the security headers. `/api/health` says `ok` only when the live graph, voice and reset are all
set up.

## Where things are

| Path | What it does |
| --- | --- |
| `public/` | Pages, styles and browser code. No build step. |
| `app/graph_db.py` | Every Cypher query |
| `app/services/demo_call.py` | The agent's instructions, limits and results |
| `app/services/alert_engine.py` | Alert rules |
| `app/demo_data.py` | The fictional seniors, doctors and check-ins |
| `CONTEXT.md` | What the words in this project mean |

CareGraph is a demo, not a medical service.
