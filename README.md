# ResolvePilot

ResolvePilot is a customer support API for a fictional electronics store. A customer can ask where an order is, then ask what to do if it arrives late. The agent looks up the shipment in PostgreSQL and searches the store's written policies for the follow-up.

This is a local demo with synthetic records. The API accepts a customer ID from the caller. Add authentication before exposing it publicly.

## Try a delayed delivery

On macOS, start Docker Desktop and Ollama. Copy `.env.example` to `.env` if needed and set `PGPASSWORD`. From the project root, run

```sh
ollama pull qwen3:4b
ollama pull all-minilm
docker compose up --build
```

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

## How a request works

- [Ticket validation](resolvepilot/app/routes/chat.py) checks that the ticket belongs to the supplied customer and is open for messages. The [session](resolvepilot/new_agent/session.py) loads the last three exchanges.
- [LangGraph](resolvepilot/new_agent/agent_graph.py) handles malformed or ambiguous order numbers before the model can request a lookup. The [lookup tool](resolvepilot/new_agent/tools.py) takes the customer ID from application state.
- [Policy retrieval](resolvepilot/rag/pipeline.py) combines BM25 and cosine rankings with reciprocal rank fusion. A cross-encoder reranks the candidates. A score threshold and margin can discard weak matches.
- [History storage](resolvepilot/db/history.py) writes the question, final reply and verified order reference in one transaction. Tool output and progress events stay out of the conversation history.

The policy collection is small enough to search in memory. PostgreSQL stores the chunks and vectors so startup can reuse them. After syncing policy edits, restart the API to refresh its snapshot. The [retrieval evaluation](resolvepilot/rag/evaluation.py) compares filter settings against labeled questions.

## Tests

With the [Python environment](docs/setup.md#setup-without-docker) installed, run the offline suite.

```sh
python -m unittest discover -s tests
```

The live test needs Ollama and a seeded PostgreSQL database accessible from the test process. It exercises chat history, order lookup and policy search, then rolls back its records.

```sh
RUN_CHAT_LIVE=1 python -m unittest discover -s tests -p test_chat_live.py
```
