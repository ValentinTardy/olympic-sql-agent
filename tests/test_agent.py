"""Teste la boucle agent avec un faux LLM scénarisé (pas besoin d'Ollama)."""

import pytest

from agent.loop import ask
from mcp_server import server
from mcp_server.db import ReadOnlyDB


@pytest.fixture(autouse=True)
def use_test_db(db_path, monkeypatch):
    monkeypatch.setattr(server, "_db", ReadOnlyDB(db_path))


def fake_llm(*replies):
    """Renvoie les réponses prévues dans l'ordre et mémorise ce que le LLM a reçu."""
    queue = list(replies)
    seen = []

    async def chat(messages, tools):
        seen.append({"messages": list(messages), "tools": tools})
        return queue.pop(0)

    chat.seen = seen
    return chat


def tool_call(sql):
    return {"role": "assistant", "content": "",
            "tool_calls": [{"function": {"name": "run_query", "arguments": {"sql": sql}}}]}


def answer(text):
    return {"role": "assistant", "content": text, "tool_calls": []}


@pytest.mark.anyio
async def test_question_simple():
    chat = fake_llm(
        tool_call("SELECT COUNT(*) AS n FROM FactParticipation WHERE Medal = 'Gold'"),
        answer("Il y a 1 médaille d'or."),
    )
    res = await ask("Combien de médailles d'or ?", chat=chat, server=server.mcp)

    assert res.answer == "Il y a 1 médaille d'or."
    assert res.steps == 2
    assert res.last_result["rows"] == [[1]]
    # Le schéma et ses notes sont bien dans le prompt système
    system = chat.seen[0]["messages"][0]["content"]
    assert "FactParticipation(" in system and "Medal VARCHAR" in system
    # Seul run_query est proposé au LLM
    assert [t["function"]["name"] for t in chat.seen[0]["tools"]] == ["run_query"]


@pytest.mark.anyio
async def test_le_llm_corrige_apres_une_erreur():
    chat = fake_llm(
        tool_call("DELETE FROM FactParticipation"),          # refusé par les garde-fous
        tool_call("SELECT COUNT(*) FROM FactParticipation"),  # corrigé
        answer("3 participations."),
    )
    res = await ask("Combien de participations ?", chat=chat, server=server.mcp)

    assert res.answer == "3 participations."
    assert len(res.sql) == 2
    # Le message d'erreur a bien été renvoyé au LLM
    tool_msg = chat.seen[1]["messages"][-1]
    assert tool_msg["role"] == "tool" and "Requête refusée" in tool_msg["content"]


@pytest.mark.anyio
async def test_limite_d_etapes():
    chat = fake_llm(*[tool_call("SELECT 1 FROM DimSport")] * 3)
    res = await ask("Boucle infinie ?", chat=chat, server=server.mcp, max_steps=3)

    assert res.steps == 3
    assert "Pas de réponse" in res.answer


@pytest.mark.anyio
async def test_relance_si_le_llm_repond_apres_une_erreur():
    chat = fake_llm(
        tool_call('SELECT COUNT(*) FROM FactParticipation WHERE Medal = "Gold"'),  # colonne "Gold" inconnue
        answer("La France a 499 médailles d'or."),                                # réponse inventée
        tool_call("SELECT COUNT(*) FROM FactParticipation WHERE Medal = 'Gold'"),
        answer("1 médaille d'or."),
    )
    res = await ask("Combien de médailles d'or ?", chat=chat, server=server.mcp)

    assert res.answer == "1 médaille d'or."
    assert res.last_result["rows"] == [[1]]
    assert len(res.errors) == 1
    # Le LLM a reçu le message de relance après sa réponse inventée
    relance = chat.seen[2]["messages"][-1]
    assert relance["role"] == "user" and "a échoué" in relance["content"]


@pytest.mark.anyio
async def test_pas_de_reponse_inventee_si_echec_persistant():
    chat = fake_llm(
        tool_call("SELECT Season FROM FactParticipation"),  # colonne inexistante
        answer("Réponse inventée."),
        tool_call("SELECT Year FROM FactParticipation"),     # encore faux
        answer("Autre réponse inventée."),
    )
    res = await ask("Question ?", chat=chat, server=server.mcp)

    assert res.answer.startswith("Je n'ai pas réussi")
    assert res.last_result is None and len(res.errors) == 2
