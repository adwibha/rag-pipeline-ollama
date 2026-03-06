# Screenshots Documentation

The following screenshots should be captured to document the working state of the RAG pipeline:

## Required Screenshots

1. **docker-compose-status.png**
   - Command: `docker compose ps`
   - Shows all three services (app, postgres, redis) in a healthy/running state

2. **ingest-response.png**
   - Command: `make ingest-sample`
   - Shows the POST /ingest response with `document_id`, `chunk_count`, and `status: "ingested"`

3. **query-streaming.png**
   - Command: `curl -N -X POST http://localhost:8000/query/ -H "Content-Type: application/json" -d '{"question": "What is CI/CD?", "top_k": 5}'`
   - Shows the SSE streaming response with `data:` prefixed JSON events in the terminal

4. **health-check.png**
   - Command: `make health`
   - Shows the GET /health response with all three dependencies (postgresql, redis, ollama) reporting `status: "ok"`

5. **cache-comparison.png**
   - Run the same query twice via `make query-test`
   - First response: `"cached": false`
   - Second response: `"cached": true`
   - Capture both outputs side by side showing the caching behavior
