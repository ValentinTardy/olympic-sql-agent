"""API HTTP de l'agent.

Lancement :
    uvicorn api.main:app --reload
Puis ouvrir http://localhost:8000/docs (documentation Swagger générée automatiquement).
"""

import asyncio
import logging
import os
import time

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent import loop
from mcp_server.db import DEFAULT_DB_PATH, ReadOnlyDB

app = FastAPI(
    title="Olympic SQL Agent",
    description="Pose une question en français sur les JO (1896-2016). "
                "Un LLM local interroge le lakehouse en lecture seule via MCP.",
    version="0.1.0",
)

log = logging.getLogger("uvicorn.error")


def root_error(e: BaseException) -> str:
    """Les erreurs asyncio arrivent emballées dans des ExceptionGroup : on déballe."""
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]
    return f"{type(e).__name__}: {e}"


# Ollama traite une requête à la fois sur un PC : on fait la queue
# plutôt que de surcharger le modèle avec des appels simultanés.
_llm_slot = asyncio.Semaphore(int(os.environ.get("MAX_CONCURRENT_QUESTIONS", "1")))


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=500,
                          examples=["Quels sont les 3 pays avec le plus de médailles d'or ?"])


class AskResponse(BaseModel):
    answer: str
    sql: list[str] = Field(description="requêtes SQL tentées par l'agent")
    columns: list[str] | None = None
    rows: list[list] | None = Field(None, description="dernier résultat SQL réussi")
    steps: int
    seconds: float


@app.post("/ask", response_model=AskResponse)
async def ask(req: AskRequest) -> AskResponse:
    start = time.perf_counter()
    async with _llm_slot:
        try:
            res = await loop.ask(req.question)
        except Exception as e:
            # 503 : le service dont on dépend (Ollama, serveur MCP) ne répond pas.
            log.exception("Erreur de l'agent")  # trace complète dans le terminal d'uvicorn
            raise HTTPException(status_code=503, detail=f"Agent indisponible : {root_error(e)}")
    data = res.last_result or {}
    return AskResponse(
        answer=res.answer,
        sql=res.sql,
        columns=data.get("columns"),
        rows=data.get("rows"),
        steps=res.steps,
        seconds=round(time.perf_counter() - start, 1),
    )


@app.get("/health")
async def health() -> dict:
    """Vérifie que la base et Ollama sont joignables (utile pour Docker)."""
    status = {"database": "ok", "ollama": "ok"}
    try:
        ReadOnlyDB(DEFAULT_DB_PATH).list_tables()
    except Exception as e:
        status["database"] = f"erreur : {type(e).__name__}"
    try:
        host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        async with httpx.AsyncClient(timeout=2) as client:
            (await client.get(f"{host}/api/tags")).raise_for_status()
    except Exception as e:
        status["ollama"] = f"erreur : {type(e).__name__}"
    if any(v != "ok" for v in status.values()):
        raise HTTPException(status_code=503, detail=status)
    return status
