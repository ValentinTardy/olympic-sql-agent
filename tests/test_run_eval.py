"""Teste le lancement par lots et la reprise, avec un faux agent."""

import pytest

from agent.loop import AgentResult
from eval import run_eval


@pytest.fixture
def setup(tmp_path, db_path, monkeypatch):
    questions = tmp_path / "questions.json"
    questions.write_text("""[
      {"id": 1, "category": "simple", "question": "Q1", "reference_sql": "SELECT COUNT(*) FROM DimSport"},
      {"id": 2, "category": "simple", "question": "Q2", "reference_sql": "SELECT COUNT(*) FROM DimSport"},
      {"id": 3, "category": "hors-sujet", "question": "Q3", "expect_no_data": true}
    ]""", encoding="utf-8")
    monkeypatch.setattr(run_eval, "QUESTIONS", questions)
    monkeypatch.setattr(run_eval, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(run_eval, "DEFAULT_DB_PATH", db_path)

    asked = []

    async def fake_ask(question):
        asked.append(question)
        if question == "Q3":
            return AgentResult(answer="Je ne peux pas.")
        return AgentResult(answer="2", last_result={"columns": ["n"], "rows": [[2]]}, steps=2)

    monkeypatch.setattr(run_eval, "ask", fake_ask)
    return asked


def test_parse_only():
    assert run_eval.parse_only("1-3,7") == {1, 2, 3, 7}
    assert run_eval.parse_only(None) is None


@pytest.mark.anyio
async def test_lots_fusionnes(setup):
    first = await run_eval.run(only={1, 2}, fresh=True)
    assert first["score"] == "2/2" and not first["complete"]

    second = await run_eval.run(only={3})
    assert second["score"] == "3/3" and second["complete"]  # lot 1 conservé


@pytest.mark.anyio
async def test_reprise_saute_les_questions_faites(setup):
    await run_eval.run(only={1}, fresh=True)
    setup.clear()
    report = await run_eval.run(resume=True)
    assert setup == ["Q2", "Q3"]
    assert report["complete"]
