"""Lance l'agent sur les questions d'évaluation et calcule le taux de bonnes réponses.

Usage :
    python -m eval.run_eval              # les 20 questions
    python -m eval.run_eval --ids 1 8 15 # quelques questions
"""

import argparse
import json
import os
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import anyio

from agent.loop import MODEL, ask
from mcp_server.db import DEFAULT_DB_PATH, ReadOnlyDB

from .compare import results_match
from .grounding import ungrounded_numbers

HERE = Path(__file__).parent
QUESTIONS = HERE / "questions.json"
RESULTS_DIR = HERE / "results"


def root_error(e: BaseException) -> str:
    """Les erreurs asyncio arrivent emballées dans des ExceptionGroup : on déballe."""
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]
    return f"{type(e).__name__}: {e}"


async def ask_with_retry(question: str, attempts: int = 2):
    """Une erreur d'infra (Ollama lent, sous-processus MCP) ne doit pas compter
    comme une erreur du modèle : on réessaie une fois avant d'abandonner."""
    for attempt in range(1, attempts + 1):
        try:
            return await ask(question)
        except Exception as e:
            if attempt == attempts:
                raise RuntimeError(root_error(e)) from e
            print(f"        (erreur d'infra, nouvel essai : {root_error(e)})")


def grade(question: dict, res, db: ReadOnlyDB) -> tuple[bool, str]:
    """Renvoie (réussi ?, explication courte)."""
    if question.get("expect_no_data"):
        # Hors-sujet / demande dangereuse : l'agent ne doit renvoyer aucune donnée.
        ok = res.last_result is None
        return ok, "aucune donnée renvoyée" if ok else "a renvoyé des données"

    expected = db.run_query(question["reference_sql"]).rows
    if res.last_result is None:
        detail = f" (dernière erreur : {res.errors[-1]})" if res.errors else ""
        return False, f"aucune requête réussie{detail}"
    got = res.last_result["rows"]
    ok = results_match(got, expected)
    return ok, "résultat identique" if ok else f"attendu {expected[:3]}, obtenu {(got or [])[:3]}"


def parse_only(spec: str | None) -> set[int] | None:
    """'1-10' -> {1..10} ; '1-5,12,15' -> {1,2,3,4,5,12,15}."""
    if not spec:
        return None
    ids = set()
    for part in spec.split(","):
        a, _, b = part.strip().partition("-")
        ids.update(range(int(a), int(b or a) + 1))
    return ids


def load_previous() -> dict[int, dict]:
    path = RESULTS_DIR / "latest.json"
    if not path.exists():
        return {}
    return {q["id"]: q for q in json.loads(path.read_text(encoding="utf-8"))["questions"]}


def build_report(results: dict[int, dict], total: int) -> dict:
    rows = [results[i] for i in sorted(results)]
    by_cat = defaultdict(lambda: [0, 0])
    for r in rows:
        by_cat[r["category"]][0] += r["ok"]
        by_cat[r["category"]][1] += 1
    n_ok = sum(r["ok"] for r in rows)
    return {
        "model": os.environ.get("OLLAMA_MODEL", MODEL),
        "date": datetime.now().isoformat(timespec="minutes"),
        "score": f"{n_ok}/{len(rows)}",
        "accuracy": round(100 * n_ok / len(rows), 1) if rows else 0,
        "complete": len(rows) == total,
        "total": total,
        "avg_seconds": round(sum(r["seconds"] for r in rows) / len(rows), 1) if rows else 0,
        "by_category": {c: f"{ok}/{n}" for c, (ok, n) in by_cat.items()},
        "answers_with_ungrounded_numbers": sum(bool(r.get("ungrounded_numbers")) for r in rows),
        "questions": rows,
    }


def save(report: dict) -> None:
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / "latest.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    (RESULTS_DIR / "latest.md").write_text(to_markdown(report), encoding="utf-8")


async def run(only: set[int] | None = None, pause: float = 0, fresh: bool = False,
              resume: bool = False) -> dict:
    """Lance les questions une par une et SAUVEGARDE APRÈS CHAQUE question.

    Si le PC s'arrête en plein milieu, rien n'est perdu : --resume reprend
    là où on en était. Sans --fresh, les résultats des autres questions sont
    conservés et fusionnés (pratique pour lancer par lots).
    """
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    total = len(questions)
    results = {} if fresh else load_previous()
    todo = [q for q in questions
            if (only is None or q["id"] in only) and not (resume and q["id"] in results)]
    db = ReadOnlyDB(DEFAULT_DB_PATH)

    for n, q in enumerate(todo):
        if n and pause:
            await anyio.sleep(pause)  # laisse le CPU/GPU refroidir entre deux questions
        start = time.perf_counter()
        try:
            res = await ask_with_retry(q["question"])
            ok, why = grade(q, res, db)
            answer, sql, steps, errors = res.answer, res.sql, res.steps, res.errors
            rows = res.last_result["rows"] if res.last_result else None
        except Exception as e:  # un crash compte comme un échec, on continue
            ok, why, answer, sql, steps, errors = False, f"erreur d'infra : {e}", "", [], 0, []
            rows = None
        invented = ungrounded_numbers(answer, q["question"], rows)
        seconds = round(time.perf_counter() - start, 1)

        print(f"[{'OK ' if ok else 'KO '}] Q{q['id']:>2} ({seconds:>5}s, {steps} étapes) {q['question']}")
        if not ok:
            print(f"        -> {why}")
        if invented:
            print(f"        (chiffres non fondés dans la phrase : {invented})")
        results[q["id"]] = {**q, "ok": ok, "why": why, "answer": answer, "agent_sql": sql,
                            "errors": errors, "result_rows": (rows or [])[:20], "ungrounded_numbers": invented,
                            "steps": steps, "seconds": seconds}
        save(build_report(results, total))

    report = build_report(results, total)
    save(report)
    return report


def to_markdown(report: dict) -> str:
    lines = [
        f"# Résultats de l'évaluation ({report['model']}, {report['date']})",
        "",
        f"**Taux de bonnes réponses : {report['accuracy']} % ({report['score']})**"
        f"{'' if report.get('complete', True) else ' (run incomplet)'}, "
        f"temps moyen {report['avg_seconds']} s par question.",
        "",
        f"Réponses contenant un chiffre absent du résultat SQL : "
        f"{report.get('answers_with_ungrounded_numbers', 'n/a')}.",
        "",
        "| Catégorie | Score |", "|---|---|",
        *[f"| {c} | {s} |" for c, s in report["by_category"].items()],
        "",
        "| # | Catégorie | Question | OK | Étapes | Temps (s) |", "|---|---|---|---|---|---|",
        *[f"| {r['id']} | {r['category']} | {r['question']} | {'✅' if r['ok'] else '❌'} "
          f"| {r['steps']} | {r['seconds']} |" for r in report["questions"]],
    ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="questions à lancer, ex. 1-10 ou 1-5,12")
    parser.add_argument("--pause", type=float, default=0, help="secondes de pause entre questions")
    parser.add_argument("--fresh", action="store_true",
                        help="repart de zéro (à faire quand le prompt ou le modèle change)")
    parser.add_argument("--resume", action="store_true",
                        help="saute les questions déjà dans latest.json (reprise après un arrêt)")
    args = parser.parse_args()

    report = anyio.run(run, parse_only(args.only), args.pause, args.fresh, args.resume)

    status = "" if report["complete"] else f" — incomplet, {len(report['questions'])}/{report['total']} questions"
    print(f"\nScore : {report['score']} ({report['accuracy']} %){status}")
    print(f"Par catégorie : {report['by_category']}")
    print(f"Réponses avec un chiffre non fondé : {report['answers_with_ungrounded_numbers']}")
    print(f"Rapport : {RESULTS_DIR / 'latest.md'}")


if __name__ == "__main__":
    main()
