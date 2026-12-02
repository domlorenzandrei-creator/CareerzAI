# CareerMatch API image (see docker-compose.prod.yml).
#
# Build args:
#   INSTALL_SEMANTIC=true  also install sentence-transformers + CPU-only torch (adds ~1 GB).
#                          Without it the API runs rules-only (semantic status "disabled"/"unavailable").
FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    RESUME_STORAGE_DIR=/data/resumes \
    HF_HOME=/models

ARG INSTALL_SEMANTIC=false

# The code is run from source (/srv/backend), so data files and alembic/ resolve as in development.
WORKDIR /srv/backend
COPY pyproject.toml ./
COPY app ./app
RUN if [ "$INSTALL_SEMANTIC" = "true" ]; then \
        pip install -e ".[semantic]" --extra-index-url https://download.pytorch.org/whl/cpu; \
    else \
        pip install -e .; \
    fi
COPY alembic.ini ./
COPY alembic ./alembic
COPY data ./data
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

# Run as an unprivileged user; it only needs to write resume files and the model cache.
RUN useradd --create-home --uid 10001 careermatch \
    && mkdir -p /data/resumes /models \
    && chown -R careermatch /data /models \
    && chmod +x /usr/local/bin/docker-entrypoint.sh
USER careermatch

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/db', timeout=4)"

ENTRYPOINT ["docker-entrypoint.sh"]
