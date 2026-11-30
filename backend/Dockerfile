# Imagen del backend (API FastAPI + CLI de ETL). Multi-etapa, usuario sin privilegios.
# Contexto de construccion = RAIZ del repositorio (incluye docs/ para la pagina de documentacion):
#   docker build -f backend/Dockerfile .
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
WORKDIR /app

FROM base AS deps
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --python 3.12

FROM base AS runtime
RUN useradd --create-home --uid 10001 fri
COPY --from=deps /app/.venv /app/.venv
COPY --chown=fri:fri backend/ /app/
COPY --chown=fri:fri docs/ /docs/
ENV PATH="/app/.venv/bin:$PATH" PORT=8000
USER fri
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://localhost:{os.environ.get(\"PORT\",\"8000\")}/api/health')"
# Migraciones idempotentes al arrancar y luego el servidor.
CMD ["sh", "-c", "alembic upgrade head && python -m app.cli seed && uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
