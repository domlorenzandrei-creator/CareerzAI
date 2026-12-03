#!/bin/sh
# Start-up for the API container: migrate, optionally load the sample catalogue, then serve.
set -eu

alembic -c alembic.ini upgrade head

if [ "${SEED_SAMPLE_DATA:-false}" = "true" ]; then
    # Idempotent: skills + 62 sample jobs; never deletes or overwrites admin changes.
    python -m app.scripts.seed_jobs --no-embed
fi

# --proxy-headers: trust X-Forwarded-For from the web container, so rate limits see real client
# addresses. The API port is not published in docker-compose.prod.yml; only nginx can reach it.
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 \
    --proxy-headers --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-*}"
