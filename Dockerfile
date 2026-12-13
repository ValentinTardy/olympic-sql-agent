FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# Dépendances d'abord : cette couche reste en cache tant que pyproject.toml ne change pas.
COPY pyproject.toml README.md ./
COPY agent/ agent/
COPY mcp_server/ mcp_server/
COPY eval/ eval/
COPY api/ api/
RUN pip install --no-cache-dir .

# Pas de root dans le conteneur.
RUN useradd --create-home appuser
USER appuser

ENV DUCKDB_PATH=/data/olympics.duckdb \
    OLLAMA_HOST=http://ollama:11434
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=4)"

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
