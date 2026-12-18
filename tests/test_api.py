"""Teste l'API sans Ollama : on remplace l'agent par une fausse fonction."""

import pytest
from fastapi.testclient import TestClient

from agent.loop import AgentResult
from api import main


@pytest.fixture
def client():
    return TestClient(main.app)


def test_ask_renvoie_reponse_sql_et_donnees(client, monkeypatch):
    async def fake_ask(question):
        return AgentResult(
            answer="Il y a 51 éditions.",
            sql=["SELECT COUNT(DISTINCT Games) FROM DimOlympics"],
            last_result={"columns": ["n"], "rows": [[51]]},
            steps=2,
        )
    monkeypatch.setattr(main.loop, "ask", fake_ask)

    r = client.post("/ask", json={"question": "Combien d'éditions ?"})

    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "Il y a 51 éditions."
    assert body["rows"] == [[51]] and body["columns"] == ["n"]
    assert body["steps"] == 2


def test_question_trop_longue_refusee(client):
    r = client.post("/ask", json={"question": "x" * 501})
    assert r.status_code == 422  # validation Pydantic, l'agent n'est même pas appelé


def test_agent_en_panne_renvoie_503(client, monkeypatch):
    async def broken_ask(question):
        raise ConnectionError("Ollama ne répond pas")
    monkeypatch.setattr(main.loop, "ask", broken_ask)

    r = client.post("/ask", json={"question": "Combien d'éditions ?"})
    assert r.status_code == 503
    assert "ConnectionError: Ollama ne répond pas" in r.json()["detail"]


def test_erreur_emballee_deballee(client, monkeypatch):
    async def broken_ask(question):
        raise ExceptionGroup("unhandled errors in a TaskGroup", [FileNotFoundError("olympics.duckdb")])
    monkeypatch.setattr(main.loop, "ask", broken_ask)

    r = client.post("/ask", json={"question": "Combien d'éditions ?"})
    assert r.json()["detail"] == "Agent indisponible : FileNotFoundError: olympics.duckdb"


def test_health_signale_ollama_absent(client, monkeypatch, db_path):
    monkeypatch.setattr(main, "DEFAULT_DB_PATH", db_path)
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")  # port fermé
    r = client.get("/health")
    assert r.status_code == 503
    assert r.json()["detail"]["database"] == "ok"
    assert r.json()["detail"]["ollama"].startswith("erreur")
