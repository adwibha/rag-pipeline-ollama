# RAG Pipeline

A containerised Retrieval-Augmented Generation API built with FastAPI, PostgreSQL (pgvector), Redis, and Ollama. You can run it locally for experimentation or extend the same codebase to production and plug in external LLM and embedding APIs.

---

## What this is

RAG means retrieving relevant chunks from your documents and then generating an answer with an LLM so that responses are grounded in your data instead of model memory alone.

Out of the box the app uses Ollama on your host for embeddings (nomic-embed-text) and for the LLM (llama3). No API keys are required for local runs. The same repo can be pointed at OpenAI, Anthropic, or other providers by changing env and a small amount of code. That production path is described later in this file.

A few limitations to be clear about. You must run Ollama on the host and pull the models; the app talks to it from inside Docker. There is no auth on the API, so do not expose it to the internet as-is. The setup is single-node with no built-in scaling or replication.

---

## Complexity and what this project covers

This repo is a single, self-contained RAG API. The complexity is moderate. You get a working pipeline you can run locally and later point at external APIs, but the codebase stays small and readable.

**Tools and technologies**

- **FastAPI** for the HTTP API and async request handling.
- **PostgreSQL 16** with the **pgvector** extension for storing document chunks and their embeddings and for cosine similarity search.
- **Redis 7** for caching full query answers keyed by question hash (1-hour TTL).
- **Ollama** (on the host) for embeddings (nomic-embed-text, 768-d) and for the LLM (llama3). The app calls Ollama over HTTP from inside Docker.
- **LangChain** only for text splitting (RecursiveCharacterTextSplitter) and for the Ollama embedding/LLM clients (langchain-ollama). There is no chain orchestration; the flow is explicit in the routers and services.
- **SQLAlchemy 2 (async)** with asyncpg for Postgres. One shared engine, session per request.
- **Docker Compose** to run the app, Postgres, and Redis. Ollama stays on the host.
- **pytest** with pytest-asyncio and httpx (ASGITransport) for integration tests that hit the real API and DB.

**Topics actually covered**

- RAG from scratch (ingest, chunk, embed, store, then query, retrieve, prompt, generate).
- Vector search with pgvector (cosine distance, top-k).
- Query-level caching so repeated questions skip the LLM.
- Streaming responses (SSE) and a sync JSON endpoint.
- Health checks for multiple backends (Postgres, Redis, Ollama).
- MCP-style endpoints so an external agent can search, ingest, and list documents without using the file upload or chat UI.
- Async Python throughout (FastAPI, asyncpg, Redis async client, LangChain async methods).

**What this project does not cover**

- No authentication or rate limiting.
- No hybrid search (e.g. BM25 + vector). Only vector similarity.
- No semantic chunking or parent-child chunks. Fixed-size splitting only.
- No eval framework (e.g. RAGAS). Tests are integration tests, not quality metrics.
- No production deployment (Kubernetes, TLS, secrets management). The README describes how to swap in external APIs and run Postgres/Redis in a managed environment; the rest is left to you.

---

## Prerequisites

You need Docker and Docker Compose (v2), plus Ollama installed and running on the host. Pull the models before starting the stack:

```bash
ollama pull nomic-embed-text
ollama pull llama3
```

---

## Quick start

From the repo root (for example after a git clone):

```bash
make up
make health
make ingest-sample
make query-test
make test
```

Give the stack a few seconds after `make up` before calling `make health`. All of these commands are meant to be run from the repo root. If you use a dev container, run the same make targets from the mounted repo root (e.g. `/workspace`).

---

## End-to-end workflow (how everything works)

This section walks through one full path from an empty stack to a cached answer. It explains what each step does and what happens inside the system.

**1. Start the stack**

You run `make up`. Docker Compose starts three containers: Postgres (with pgvector), Redis, and the FastAPI app. The app waits for Postgres and Redis to be healthy, then starts. On startup it creates the database tables and enables the pgvector extension. Ollama is not in Docker; it runs on your host. The app reaches it at `host.docker.internal:11434`.

**2. Check health**

You run `make health` (or `curl http://localhost:8000/health/`). The app runs three quick checks: a `SELECT 1` against Postgres, a Redis PING, and an HTTP GET to Ollama’s `/api/tags`. It returns overall healthy/degraded/unhealthy and per-dependency status with latency. This confirms all three backends are reachable.

**3. Ingest a document**

You POST a file to `/ingest/` (or run `make ingest-sample`, which POSTs the two sample TXT files). The app reads the file, extracts text (TXT as-is, PDF via pypdf), and splits it into chunks with a configurable size and overlap (RecursiveCharacterTextSplitter). Each chunk is sent to Ollama’s nomic-embed-text model to get a 768-dimensional vector. The app then inserts one row per document and one row per chunk (with its embedding) into Postgres. The response returns the document ID, title, chunk count, and status. From this point on, the document is searchable by semantic similarity.

**4. First query (cache miss)**

You POST a question to `/query/sync` (or `/query/` for streaming). The app hashes the question and looks up that key in Redis. On the first request the key is missing (cache miss). The app embeds the question with nomic-embed-text, runs a cosine-similarity search in pgvector for the top-k chunks, and builds a RAG prompt that includes the question and those chunks. It sends the prompt to Ollama (llama3), gets the generated answer, stores the full response (answer + sources) in Redis with a one-hour TTL, and returns the answer and sources to you. The response includes `"cached": false`.

**5. Second identical query (cache hit)**

You send the exact same question again. The app hashes it, finds the key in Redis, and returns the stored answer and sources immediately without calling Ollama. The response includes `"cached": true` and typically returns in under 5 ms.

**Summary**

Documents are chunked, embedded, and stored in Postgres. Queries are embedded and matched to chunks by vector similarity. The LLM answers only from those chunks. Redis caches full answers by question hash so repeated questions skip the LLM. The rest of this README has concrete request/response samples and the full API details.

---

## Commands

| Command | What it does |
|--------|----------------|
| `make up` | Build and start Postgres, Redis, and the app in the background |
| `make down` | Stop containers and remove volumes |
| `make status` | List running containers |
| `make health` | Call GET /health/ to check Postgres, Redis, and Ollama |
| `make ingest-sample` | Ingest the two sample docs under sample_docs |
| `make query-test` | Send a single sync query (What is CI/CD?) |
| `make test` | Run the full pytest suite inside the app container |
| `make logs` | Follow Compose logs |
| `make clean` | Tear down and remove the local app image |

From the repo root you can also run `./run-all.sh` to run make up, wait, health, ingest-sample, query-test, and test in one go.

---

## Tests

The tests are integration tests. They hit the real app over ASGI with real Postgres and Redis inside the app container. Ollama must be reachable from the host (the app uses host.docker.internal).

Run the suite with:

```bash
make test
```

You should see 12 tests pass. Example:

```
tests/test_health.py::test_health_returns_dependencies PASSED
tests/test_health.py::test_health_postgres_ok PASSED
tests/test_health.py::test_health_redis_ok PASSED
tests/test_ingest.py::test_ingest_txt_file PASSED
tests/test_ingest.py::test_ingest_empty_file_rejected PASSED
tests/test_ingest.py::test_ingest_large_text_creates_multiple_chunks PASSED
tests/test_mcp.py::test_mcp_ingest_and_list PASSED
tests/test_mcp.py::test_mcp_search_documents PASSED
tests/test_mcp.py::test_mcp_list_empty_initially PASSED
tests/test_query.py::test_query_sync_with_ingested_data PASSED
tests/test_query.py::test_query_cache_hit PASSED
tests/test_query.py::test_query_streaming_endpoint PASSED

============================= 12 passed in ... ==============================
```

If you get event-loop or "different loop" errors, run `make test` as defined in the Makefile (inside the app container), not from the host against a different Python env.

---

## Sample input and output

With the stack up, the API is at `http://localhost:8000`.

**Health**

```bash
curl -s http://localhost:8000/health/
```

Example response:

```json
{
  "status": "healthy",
  "dependencies": [
    { "name": "postgresql", "status": "ok", "latency_ms": 8.15 },
    { "name": "redis", "status": "ok", "latency_ms": 9.67 },
    { "name": "ollama", "status": "ok", "latency_ms": 146.72 }
  ],
  "timestamp": "2026-03-06T20:07:20.607953Z"
}
```

**Ingest a file**

```bash
curl -s -X POST http://localhost:8000/ingest/ \
  -F "file=@sample_docs/infrastructure-overview.txt;type=text/plain"
```

Example response:

```json
{
  "document_id": "238c554c-395c-469b-b6d5-fad00cdee8c9",
  "title": "infrastructure-overview.txt",
  "chunk_count": 2,
  "status": "ingested"
}
```

Error example: an empty file or unsupported type returns 400, e.g. `{"detail": "Document contains no extractable text"}`.

**Sync query (JSON)**

```bash
curl -s -X POST http://localhost:8000/query/sync \
  -H "Content-Type: application/json" \
  -d '{"question": "What is CI/CD?", "top_k": 5}'
```

Full example response (first request, cache miss):

```json
{
  "question": "What is CI/CD?",
  "answer": "CI/CD stands for Continuous Integration and Continuous Delivery. It is a set of practices that allow development teams to deliver code changes more frequently and reliably. Continuous Integration involves automatically building and testing code whenever changes are merged, so that issues are caught early. Continuous Delivery extends this by ensuring that the codebase is always in a deployable state, so that releases can be done at any time with minimal manual effort.",
  "sources": [
    {
      "chunk_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
      "document_id": "7713e389-ea54-41b0-90fb-d9eb2a69eb83",
      "document_title": "devops-guide.txt",
      "chunk_index": 0,
      "content": "CI/CD pipelines automate building, testing, and deployment. Continuous Integration runs tests on every commit; Continuous Delivery keeps the main branch deployable at all times.",
      "score": 0.872
    },
    {
      "chunk_id": "b2c3d4e5-f6a7-8901-bcde-f12345678901",
      "document_id": "7713e389-ea54-41b0-90fb-d9eb2a69eb83",
      "document_title": "devops-guide.txt",
      "chunk_index": 1,
      "content": "Tools like Jenkins, GitHub Actions, and GitLab CI help implement CI/CD. Start with automated tests and incremental deployments to reduce risk.",
      "score": 0.815
    }
  ],
  "cached": false
}
```

A second identical request returns the same payload with `"cached": true` (answer and sources come from Redis; the LLM is not called).

**Streaming query (SSE)**

```bash
curl -s -X POST http://localhost:8000/query/ \
  -H "Content-Type: application/json" \
  -d '{"question": "What is CI/CD?", "top_k": 5}'
```

The response is `Content-Type: text/event-stream`. Each line is a `data:` event with JSON. Example sequence:

First event (sources sent upfront):

```
data: {"type": "sources", "sources": [{"chunk_id": "...", "document_id": "...", "document_title": "devops-guide.txt", "chunk_index": 0, "content": "CI/CD pipelines automate...", "score": 0.872}, ...]}

```

Then one event per token as the LLM streams:

```
data: {"type": "token", "content": "CI"}
data: {"type": "token", "content": "/"}
data: {"type": "token", "content": "CD"}
data: {"type": "token", "content": " stands"}
...
```

Finally a done event with the full answer:

```
data: {"type": "done", "answer": "CI/CD stands for Continuous Integration and Continuous Delivery..."}

```

---

## Speed and performance

Rough numbers for the default local setup:

| Scenario | Typical latency |
|----------|------------------|
| Health check | Under 200 ms |
| Ingest (small doc, few chunks) | 3 to 8 s, limited by Ollama embedding |
| Query on cache miss | 5 to 15 s, limited by Ollama LLM |
| Query on cache hit | Under 5 ms from Redis |
| Vector search in pgvector | Under 10 ms for around 10k chunks |

Repeated questions are keyed in Redis by a hash of the question, with a one-hour TTL. Cache hits skip the LLM entirely.

---

## Architecture

The system runs as a small Docker Compose stack. One container runs the FastAPI app. It depends on Postgres (with pgvector), Redis, and Ollama. Ollama runs on the host and is reached from the app container via host.docker.internal.

```mermaid
flowchart TB
    subgraph client["Client"]
        User["You (curl / browser / API client)"]
    end

    subgraph compose["Docker Compose"]
        App["FastAPI app · rag-app :8000"]
        PG[("PostgreSQL + pgvector · rag-postgres · chunks + embeddings")]
        Redis[("Redis 7 · rag-redis · query answer cache")]
    end

    subgraph host["Host"]
        Ollama["Ollama · nomic-embed-text / llama3"]
    end

    User -->|"HTTP"| App
    App -->|"read/write chunks & vectors"| PG
    App -->|"cache hit/miss"| Redis
    App -->|"embed + generate via host.docker.internal"| Ollama
```

**Ingest path**

1. You POST a file to `/ingest/`.
2. The app extracts text (TXT as-is, PDF via pypdf).
3. Text is split into chunks (RecursiveCharacterTextSplitter; defaults 2048 chars, 200 overlap in `app/routers/ingest.py`).
4. Each chunk is sent to Ollama to get a vector embedding (nomic-embed-text).
5. Chunks and their embeddings are stored in Postgres in the pgvector extension.

**Query path**

1. You POST a question to `/query/` or `/query/sync`.
2. The app checks Redis for a cached answer for that exact question (hash-based key).
3. On a cache hit it returns the cached answer and does not call the LLM.
4. On a cache miss the app embeds the question, runs a similarity search in pgvector, and builds a RAG prompt from the top-k chunks.
5. The app calls Ollama (llama3) to generate an answer (streaming or sync), stores the result in Redis, and returns it.

So the app is the only service that talks to Ollama. Postgres holds the document chunks and vectors. Redis holds only query answers for speed.

---

## API summary

| Method | Endpoint | Use |
|--------|----------|-----|
| POST | /ingest/ | Upload a TXT or PDF (multipart form, field `file`) |
| POST | /query/ | RAG query with SSE streaming. Body has `question` and optional `top_k` |
| POST | /query/sync | RAG query with a single JSON response. Same body |
| GET | /health/ | Status of Postgres, Redis, and Ollama |
| POST | /mcp/search_documents | Semantic search. Body has `query` and optional `top_k` |
| POST | /mcp/ingest_document | Ingest raw text. Body has `text` and `title` |
| GET | /mcp/list_documents | List ingested documents |

Interactive API docs (Swagger UI and ReDoc) are available at `GET /docs` and `GET /redoc` when the app is running.

---

## Troubleshooting

**Health shows Ollama as error or unhealthy**

Ollama must be running on the host and the app must reach it at `host.docker.internal:11434`. Start Ollama before the stack and ensure you have pulled the models (`ollama pull nomic-embed-text` and `ollama pull llama3`). On Linux without Docker Desktop, `host.docker.internal` may not resolve; use your host IP or add `extra_hosts` in docker-compose to point to the host.

**Port 5432, 6379, or 8000 already in use**

Another process is using that port. Stop the other process or change the port in `docker-compose.yml` (e.g. `"8001:8000"` for the app).

**make test fails with "different loop" or "Event loop is closed"**

Run tests inside the app container as the Makefile does (`make test`), not from the host. The test client and app share one event loop there; running pytest on the host against a different Python env causes loop mismatches.

**Ingest returns 400 "Document contains no extractable text"**

The file was empty or text extraction failed (e.g. PDF with no extractable text). Use a non-empty TXT or a PDF that has selectable text.

**Query returns empty answer or no useful sources**

No chunks were similar enough to the question, or no documents have been ingested yet. Run `make ingest-sample` (or POST your own doc to `/ingest/`) and try a question that matches the document content.

---

## Production and external AI

The same codebase can be used in production with external embedding and LLM APIs (OpenAI, Anthropic, etc.) instead of Ollama. You keep the same ingest and query flow; only the embedding and LLM calls change.

**Embeddings**

In `app/services/embedding_service.py` the app currently uses LangChain’s Ollama embeddings. Replace that with the provider you want (e.g. `langchain_openai.OpenAIEmbeddings`). Set the relevant API key in the environment (e.g. OPENAI_API_KEY). Keep the same function shapes so that `embed_texts` and `embed_query` still return the same vector dimension, or plan a one-time migration if you change embedding size.

**LLM**

In `app/services/llm_service.py` the app uses LangChain’s ChatOllama. Replace it with the same LangChain-style interface for your provider (e.g. ChatOpenAI or ChatAnthropic). Keep `build_rag_prompt` and the existing stream/invoke pattern so the rest of the app stays unchanged.

**Config and secrets**

Use environment variables for API keys and model names. Do not commit secrets. In production, feed secrets from a secret manager or your deployment system.

**Infrastructure**

For production, run Postgres and Redis in a managed service or your own cluster. Run the app behind a load balancer with TLS and add auth (API keys or OAuth). The Docker Compose in this repo is for local and dev only. Latency in production will depend on the external provider and model you choose; Redis caching behaves the same so repeated questions stay fast.

---

## Project structure

```
rag-pipeline/
├── app/
│   ├── main.py
│   ├── models/
│   │   ├── database.py
│   │   └── schemas.py
│   ├── routers/
│   │   ├── health.py
│   │   ├── ingest.py
│   │   ├── mcp.py
│   │   └── query.py
│   ├── services/
│   │   ├── cache_service.py
│   │   ├── embedding_service.py
│   │   ├── llm_service.py
│   │   └── retrieval_service.py
│   └── requirements.txt
├── tests/
│   ├── conftest.py
│   ├── test_health.py
│   ├── test_ingest.py
│   ├── test_mcp.py
│   └── test_query.py
├── sample_docs/
│   ├── infrastructure-overview.txt
│   └── devops-guide.txt
├── docker-compose.yml
├── Dockerfile
├── Makefile
├── pytest.ini
├── .env.example
├── .gitignore
├── LICENSE
├── run-all.sh
└── README.md
```

---

## Environment

Copy `.env.example` to `.env` if you need to override defaults. Compose already sets DATABASE_URL, REDIS_URL, OLLAMA_BASE_URL, OLLAMA_LLM_MODEL, and OLLAMA_EMBED_MODEL. For production you add provider-specific variables (e.g. OPENAI_API_KEY) and wire them into the embedding and LLM services as described above.

---

## For others who want to experiment

This repo is public so you can clone it, run it locally, and tweak it. You need Docker, Docker Compose, and Ollama with the models listed in Prerequisites. No API keys required for the default setup.

Suggested flow: clone the repo, run `make up`, wait a few seconds, then `make health`, `make ingest-sample`, and `make query-test`. Use `make test` to run the full test suite. To try production-style setup, swap the embedding and LLM services for OpenAI or another provider as described in Production and external AI.

The project is MIT licensed.

---

## Disclaimer

This project is for **learning and personal experimentation only**. It is not intended as production-ready software, professional advice, or a guarantee of any result. Use it at your own risk. The author provides no warranty and is not liable for any use or misuse of this code. See the MIT license below for full terms.

---

## License

MIT.
