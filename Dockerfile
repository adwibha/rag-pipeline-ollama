# RAG pipeline app image. Builds from repo root and app runs as uvicorn in /project/app.
FROM python:3.12-slim-bookworm

WORKDIR /project

# Update and upgrade base image to address OS-level CVEs, then install build deps
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Upgrade pip and wheel to address CVE-2026-24049 (wheel) and pip CVEs, then install app deps
COPY app/requirements.txt /project/app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip wheel \
    && pip install --no-cache-dir -r /project/app/requirements.txt

# Copy all project files
COPY app/ /project/app/
COPY tests/ /project/tests/
COPY sample_docs/ /project/sample_docs/
COPY pytest.ini /project/pytest.ini

WORKDIR /project/app

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
