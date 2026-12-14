"""Vérifie que les chiffres de la réponse en français viennent bien du résultat SQL.

Le score principal note le résultat SQL. Mais le LLM peut ajouter dans sa phrase
un chiffre qu'il n'a pas obtenu (ex. « avec plus de 10 000 participations » alors
que la requête ne renvoyait que le nom du sport). Ce contrôle, sans second LLM,
repère ces chiffres « non fondés ».
"""

import re

# 135,571 · 33 981 · 25.9 · 2016 · 1 082
NUMBER = re.compile(r"\d{1,3}(?:[   ,]\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?")


def _to_float(token: str) -> float | None:
    t = token.replace(" ", " ").replace(" ", " ")
    if re.fullmatch(r"\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?", t):  # séparateur de milliers
        t = t.replace(" ", "").replace(",", "")
    else:
        t = t.replace(",", ".")
    try:
        return round(float(t), 1)
    except ValueError:
        return None


def numbers_in(text: str) -> set[float]:
    return {n for n in (_to_float(m) for m in NUMBER.findall(text or "")) if n is not None}


def ungrounded_numbers(answer: str, question: str, rows: list | None) -> list[float]:
    """Chiffres de la réponse absents du résultat SQL et de la question."""
    allowed = numbers_in(question)
    for row in rows or []:
        for value in row:
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                allowed.add(round(float(value), 1))
            else:
                allowed |= numbers_in(str(value))  # ex. '2000 Summer'
    allowed |= {float(i) for i in range(11)}  # petits nombres : listes « 1. 2. 3. »
    return sorted(n for n in numbers_in(answer) if n not in allowed)
