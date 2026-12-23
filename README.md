# ResolvePilot

ResolvePilot is a customer support API for a fictional electronics store. It uses
a LangGraph agent to look up orders, search store policies and answer follow-up
questions on the same ticket.

**Deployment status** — Docker Compose runs locally. AWS deployment is in progress.

## What it does

A customer asks, “Where is ORD-1001?” The agent checks the order against the
customer's account and finds a delayed Wireless Keyboard. When the customer asks,
“What happens if it’s overdue?”, the agent can look up the store’s delivery policy.
The order record tells the customer what happened. The policy explains what
support can do next.

- Creates customer records and tickets, then keeps conversation history per ticket.
- Requests clarification for ambiguous order numbers before running a lookup.
- Streams progress during order and policy checks, followed by the saved reply.
- Reuses stored embeddings when a policy section hasn't changed.

## How it works

```mermaid
flowchart LR
    A[FastAPI] --> B[Validate ticket and load history]
    B --> C[LangGraph agent]
    C -->|Check order| D[Customer-scoped SQL lookup]
    C -->|Search policy| E[Hybrid retrieval and reranking]
    D -->|Order facts| C
    E -->|Policy sections| C
    C -->|Final answer| F[Save turn in PostgreSQL]
    F --> G[Chat response]
```

The [policy pipeline](resolvepilot/rag/pipeline.py) combines BM25 and cosine
rankings using reciprocal rank fusion. A cross-encoder reranks the candidates
before a relevance filter selects the evidence. The policy collection is small
enough to search in memory. PostgreSQL stores the chunks and vectors so the
API can reload them without embedding every document on startup.

## Tech stack

| Area | Tools |
|---|---|
| API | Python, FastAPI, Pydantic, Server-Sent Events |
| Agent | LangGraph, LangChain, Qwen3 4B via Ollama |
| Storage | PostgreSQL, pgvector |
| Retrieval | all-minilm, BM25, reciprocal rank fusion |
| Reranking | Cross-encoder (ms-marco-MiniLM-L-6-v2) |
| Deployment | Docker Compose locally, AWS in progress |

## Run locally

On macOS, start Docker Desktop and Ollama. Copy `.env.example` to `.env` if needed and set `PGPASSWORD`. From the project root, run

```sh
ollama pull qwen3:4b
ollama pull all-minilm
docker compose up --build
```

## Example request

Once [the API is ready](http://127.0.0.1:8000/health), run this example in another terminal with Python 3. It uses the seeded customer who owns order `ORD-1001`.

```python
import json
from urllib.request import Request, urlopen

def post(path, **body):
    request = Request(
        f"http://127.0.0.1:8000{path}",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request) as response:
        return json.load(response)

ticket = post("/tickets", customer_id="CUS-001")
for question in ["Where is ORD-1001?", "What does your policy say about overdue deliveries?"]:
    result = post("/chat", customer_id=ticket["customer_id"],
                  ticket_id=ticket["ticket_id"], message=question)
    print(result["reply"])
```

The first answer should identify a delayed Wireless Keyboard. The second question tests whether the agent can use policy evidence on the same ticket. For live progress, send the same request to `POST /chat/stream`. It emits status events during tool calls and one final reply after the conversation is saved.

[Explore the API](http://127.0.0.1:8000/docs) · [Setup and streaming guide](docs/setup.md) · [Agent notebook](resolvepilot/new_agent/agent_notebook.ipynb)

## AWS deployment

The current Compose stack runs FastAPI and PostgreSQL in containers and connects
to Ollama on the host. A setup container creates the schema, seeds the demo store
and indexes six policy documents before the API starts.

The AWS plan is to publish the application image to Amazon ECR, run the API on
EC2 and move PostgreSQL to Amazon RDS with pgvector. Model hosting is still
open. The API needs access to both a chat model and an embedding model.

## Project structure

| Path | Responsibility |
|---|---|
| [resolvepilot/app](resolvepilot/app/) | REST endpoints and streaming callbacks |
| [resolvepilot/new_agent](resolvepilot/new_agent/) | Agent graph, tool calls and conversation history |
| [resolvepilot/rag](resolvepilot/rag/) | Policy ingestion, retrieval and evaluation |
| [resolvepilot/db](resolvepilot/db/) | Schema and PostgreSQL repositories |
| [data/evaluation](data/evaluation/) | Labeled policy queries, negative examples and a holdout set |
| [tests](tests/) | API, agent, retrieval and database tests |

## Tests

With the [Python environment](docs/setup.md#setup-without-docker) installed, run the offline suite.

```sh
python -m unittest discover -s tests
```

The live test needs Ollama and a seeded PostgreSQL database accessible from the test process. It exercises chat history, order lookup and policy search, then rolls back its records.

```sh
RUN_CHAT_LIVE=1 python -m unittest discover -s tests -p test_chat_live.py
```

Use the [retrieval evaluation](resolvepilot/rag/evaluation.py) to compare filter
settings and inspect which relevant sections drop out after reranking.

## Current limitations

- The demo uses synthetic records and caller-supplied customer IDs. Authentication
  is required before public access.
- The agent can explain policies but cannot issue refunds or change orders.
- After syncing policy edits, restart the API to refresh the in-memory index.
