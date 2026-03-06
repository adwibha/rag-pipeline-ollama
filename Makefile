# RAG pipeline. Run from repo root. Targets exec into app container where needed.
.PHONY: up down test ingest-sample query-test logs status health clean

up:
	docker compose up -d --build

down:
	docker compose down -v

test:
	docker compose exec app sh -c "cd /project && PYTHONPATH=/project/app pytest tests/ -v --tb=short"

ingest-sample:
	@echo "==> Ingesting infrastructure-overview.txt"
	docker compose exec app sh -c '\
		curl -s -X POST http://localhost:8000/ingest/ \
		-F "file=@/project/sample_docs/infrastructure-overview.txt;type=text/plain"'
	@echo ""
	@echo "==> Ingesting devops-guide.txt"
	docker compose exec app sh -c '\
		curl -s -X POST http://localhost:8000/ingest/ \
		-F "file=@/project/sample_docs/devops-guide.txt;type=text/plain"'

query-test:
	@echo "==> Querying: What is CI/CD?"
	docker compose exec app sh -c '\
		curl -s -X POST http://localhost:8000/query/sync \
		-H "Content-Type: application/json" \
		-d "{\"question\": \"What is CI/CD?\", \"top_k\": 5}"'

logs:
	docker compose logs -f

status:
	docker compose ps

health:
	docker compose exec app sh -c 'curl -s http://localhost:8000/health/'

clean:
	docker compose down -v --rmi local
