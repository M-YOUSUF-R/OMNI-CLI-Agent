# syntax=docker/dockerfile:1

# ---------------------------------------------------------------------------
# Stage 1: build the React/Vite frontend
# ---------------------------------------------------------------------------
FROM node:22-alpine AS frontend

WORKDIR /app/web/frontend

# Install dependencies from the lockfile first so Docker can cache this layer.
COPY web/frontend/package.json web/frontend/package-lock.json ./
RUN npm ci

COPY web/frontend/ ./
RUN npm run build


# ---------------------------------------------------------------------------
# Stage 2: Python runtime serving the FastAPI backend + built frontend
# ---------------------------------------------------------------------------
FROM python:3.14-slim AS runtime

# Vercel deployments use *.vercel.app hosts. Add your custom domain (or
# override OMNI_ALLOWED_HOSTS) if you serve the app from one.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000 \
    OMNI_ALLOWED_HOSTS=localhost,127.0.0.1,testserver,*.vercel.app

# System libraries required by WeasyPrint (PDF export) and onnxruntime (Chroma).
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
        libharfbuzz-subset0 \
        libfontconfig1 \
        libjpeg62-turbo \
        libopenjp2-7 \
        libgomp1 \
        libtk8.6 \
        libtcl8.6 \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python dependencies (kept in their own layer for faster rebuilds).
COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

# Application source.
COPY . ./

# Built frontend from stage 1. web/backend/main.py serves web/frontend/dist.
COPY --from=frontend /app/web/frontend/dist ./web/frontend/dist

# Run as an unprivileged user; /app stays writable for the workspace tools,
# temporary uploads, and the local ChromaDB directory.
RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8000')+'/api/health/live', timeout=3)"

CMD ["sh", "-c", "exec uvicorn web.backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
