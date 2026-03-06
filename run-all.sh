#!/bin/bash
# Run full RAG workflow from repo root (e.g. in dev container: /workspace): ./run-all.sh
set -e
echo "==> Starting stack (make up)..."
make up
echo "==> Waiting for services..."
sleep 10
echo "==> Health check..."
make health
echo ""
echo "==> Ingest sample docs..."
make ingest-sample
echo ""
echo "==> Query test..."
make query-test
echo ""
echo "==> Running test suite..."
make test
echo ""
echo "==> Done. Stack is up; run 'make logs' to follow logs, 'make down' to tear down."
