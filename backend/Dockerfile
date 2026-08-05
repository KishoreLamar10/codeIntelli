FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY alembic/ ./alembic/
COPY alembic.ini .
COPY tests/ ./tests/
COPY pytest.ini .

EXPOSE 8000

# docker-compose overrides this with its own `command:` (migrations gated
# behind healthchecks) — this default only takes effect when the image runs
# standalone, e.g. as Railway's backend service, where $PORT is assigned
# dynamically and there's no separate step to run migrations first.
# UVICORN_WORKERS defaults to 1 (no behavior change unless set) — safe to
# raise because no request-path state lives in process memory; auth,
# sessions, rate limits/quotas, and caches are all in Postgres/Redis/Neo4j.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${UVICORN_WORKERS:-1}"]
