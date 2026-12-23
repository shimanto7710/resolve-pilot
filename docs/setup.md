# Running ResolvePilot

Existing installations should keep the current database name in `PGDATABASE` and reinstall the editable package with `python -m pip install -e ".[db]"`. Restart notebook kernels after upgrading. If you have existing Compose volumes, set `COMPOSE_PROJECT_NAME` to the original project name to reuse them.

## Docker Compose on macOS

Start Docker Desktop and Ollama on the Mac. Pull the models once.

```sh
ollama pull qwen3:4b
ollama pull all-minilm
```

Keep your existing `.env` or copy `.env.example` and set a nonempty `PGPASSWORD`. Compose connects to its own PostgreSQL container on the internal network. It ignores the host's `PGHOST` and `PGPORT`. Leave `OLLAMA_BASE_URL` unset to use `http://host.docker.internal:11434`.

```sh
docker compose up --build
```

The database enables pgvector on first initialization. Once healthy, the setup container runs `setup_db.py` to create tables, seed demo data and sync policies. Exit code 0 is expected. FastAPI starts after setup succeeds. The first launch downloads the reranker into a persistent cache. Open [Swagger UI](http://127.0.0.1:8000/docs) once [health](http://127.0.0.1:8000/health) returns OK. Set `API_PORT=8080` if port 8000 is occupied.

Use `docker compose logs -f setup app` to inspect startup and `docker compose down` to stop. Named volumes keep database records and model files. Your host database records are separate. Changing the password in the environment does not update an initialized database.

## Setup without Docker

Use Python 3.11+ and activate the project virtual environment. Create a PostgreSQL database with pgvector enabled and copy `.env.example` to `.env` if needed. Set connection details there and start Ollama.

```sh
python -m pip install -e '.[db]'
ollama pull qwen3:4b
ollama pull all-minilm
python setup_db.py
```

Start the API with `python -m uvicorn resolvepilot.app.main:app --reload` or open the [agent notebook](../resolvepilot/new_agent/agent_notebook.ipynb) with the project environment. Run setup once and create a session for a demo customer. Rerun the message cell for each turn. To resume a conversation, use the same customer and ticket IDs.

## Stream chat progress

Send the same body to `POST /chat/stream` as `/chat`. Use one endpoint per message to avoid duplicate turns.

```sh
curl -N http://127.0.0.1:8000/chat/stream -H 'Content-Type: application/json' \
  -d '{"customer_id":"CUS-001","ticket_id":"YOUR_TICKET_ID","message":"Where is ORD-1001?"}'
```

In a browser, use POST with `fetch` and an SSE parser. Read the response stream as it arrives. Ignore heartbeat comments and handle these events.

| Event | UI behavior |
|---|---|
| `status` | Replace the progress label with `message`. The stage is `analyzing`, `checking_order`, `checking_policy` or `reviewing`. Tool stages depend on the actual calls and can repeat. |
| `final` | Clear the label and display the complete saved `reply` for `ticket_id`. |
| `error` | Clear the label and show the safe error `message` and `code`. |

Validation and ticket errors use normal HTTP responses before streaming starts. Once streaming starts, check the terminal event even when HTTP status is 200. A disconnected request may still complete and save a turn.

## PostgreSQL setup

| Command | Effect |
|---|---|
| `python setup_db.py` | Create store, history and policy tables, insert missing demo customers and orders, and sync policies |
| `python setup_db.py --schema-only` | Create the tables and indexes without inserting data |
| `python setup_db.py --seed-only` | Create store tables and seed demo records without pgvector or Ollama |
| `python setup_db.py --policies-only` | Create policy tables and sync Markdown without touching customers or orders |

The flags are mutually exclusive. Each run uses one transaction. Failures roll back the entire run. Existing store records are preserved. For production use `--schema-only` then `--policies-only` to avoid demo data.

For local development copy `.env.example` to `.env` in the project root if it does not exist. Set `PGPASSWORD` there and keep the file private. The notebook and setup command read it at initialization. Environment variables take precedence. With a blank password the commands prompt in an interactive terminal. Defaults are localhost, port 5432, database resolvepilot and user postgres. Override with PGHOST, PGPORT, PGDATABASE and PGUSER. For unattended runs use a protected PGPASSFILE and a dedicated database role. The sync job needs schema and data write access. The API reads orders and policies and writes customers, tickets and conversation turns. Keep passwords out of source control.

- After syncing policy edits, recreate the RAG object to refresh the in-memory BM25 corpus and stored embeddings. The separate directory demo embeds Markdown files at startup.
- Sync creates missing tables and upserts the full Markdown body and metadata, then writes both vectors for new or changed sections in a single batch transaction. Existing tables must match `resolvepilot/db/schema.py`. Use stable policy IDs and section headings like `## DT-DEL-02 | Delay`.
- Only the sections missing from a submitted policy are deleted. Omitting an entire file keeps its policy searchable. Review and retire obsolete policies explicitly.
- The cache compares content hash, heading and RAG_MODEL. Use a distinct model tag for new weights. Use the same model for sync and search. Changing vector dimension requires a migration.
- PostgreSQL stores the vectors. Cosine search, BM25 and reranking run locally from the startup snapshot. No document embedding calls are needed at startup in postgres mode. Query embedding still requires Ollama.

For a direct Python query after syncing:

```python
from resolvepilot.db.connection import database_from_env
from resolvepilot.rag import PolicyRAG, PolicyRetriever

rag = PolicyRAG.from_postgres(database_from_env())
documents = PolicyRetriever(rag=rag).invoke("Why is my order delayed?")
```

To test writes, set PGDATABASE to a disposable database with vector enabled, then run
`RUN_PG_TESTS=1 python -m unittest discover -s tests -p test_policy_ingestion.py`.
