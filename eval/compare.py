"""Compare le résultat SQL de l'agent au résultat de la requête de référence.

Métrique « execution accuracy » : on ne compare pas le texte SQL (il y a mille façons
d'écrire la même requête), mais les LIGNES renvoyées.

Règles (volontairement un peu tolérantes) :
- l'ordre des lignes ne compte pas ;
- les noms de colonnes ne comptent pas ;
- l'agent peut renvoyer des colonnes en plus (ex. le nom ET le code du pays) ;
- les nombres sont arrondis à 1 décimale, les textes comparés sans casse ni espaces ;
- il faut le même nombre de lignes.

Conséquence pour écrire une référence : pour une question « quel X... ? », la référence
ne renvoie QUE X. Le compte qui sert au tri n'est pas demandé, et il peut varier selon la
définition choisie (ex. « participation » = ligne, athlète distinct...).
"""

from collections import Counter


def normalize(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return round(float(value), 1)
    try:  # Decimal, numpy, etc.
        return round(float(value), 1)
    except (TypeError, ValueError):
        return str(value).strip().lower()


def row_contains(agent_row, expected_row) -> bool:
    """Toutes les valeurs attendues sont présentes dans la ligne de l'agent."""
    have = Counter(normalize(v) for v in agent_row)
    need = Counter(normalize(v) for v in expected_row)
    return all(have[v] >= n for v, n in need.items())


def results_match(agent_rows: list | None, expected_rows: list) -> bool:
    if agent_rows is None or len(agent_rows) != len(expected_rows):
        return False
    remaining = list(agent_rows)
    for expected in expected_rows:
        for i, row in enumerate(remaining):
            if row_contains(row, expected):
                del remaining[i]  # chaque ligne de l'agent ne sert qu'une fois
                break
        else:
            return False
    return True
