# BD Civic MCP — HTTP API + dashboard image.
# The MCP stdio server itself is zero-dependency; this image exists for the
# optional FastAPI playground/API (the `api` extra).

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8000 \
    DASHBOARD_DIR=/app/dashboard

WORKDIR /app

# Install the package (with the api extra) before copying the dashboard,
# so dashboard-only changes don't bust the dependency layer cache.
# README.md is copied because pyproject.toml may reference it as the
# package long-description; the build fails without it in that case.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[api]"

COPY dashboard ./dashboard

# Run as a non-root user.
RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# python:3.12-slim has no curl/wget, so probe with the stdlib.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8000') + '/healthz', timeout=4)"

# Shell form so ${PORT} (set by Render/Railway/etc.) is honoured.
CMD ["sh", "-c", "exec uvicorn bd_civic_mcp.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
