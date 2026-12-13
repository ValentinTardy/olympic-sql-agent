"""Garde-fous SQL : on n'exécute que des SELECT sur les tables connues.

Deux couches de protection :
1. ici, une analyse statique de la requête avec sqlglot (avant exécution) ;
2. dans db.py, la connexion DuckDB est en read_only et sans accès fichiers.
Même si une couche rate un cas, l'autre bloque.
"""

import sqlglot
from sqlglot import exp


class UnsafeQueryError(ValueError):
    """Requête refusée par les garde-fous. Le message est renvoyé au LLM."""


# Noeuds qui écrivent ou changent l'état de la base : interdits partout.
FORBIDDEN_NODES = (
    exp.Insert, exp.Update, exp.Delete, exp.Merge,
    exp.Create, exp.Drop, exp.Alter, exp.Command,
    exp.Set, exp.Pragma, exp.Copy, exp.Use, exp.Attach, exp.Detach,
)


def validate_select(sql: str, allowed_tables: set[str]) -> exp.Query:
    """Vérifie que `sql` est UN seul SELECT sur des tables autorisées.

    Renvoie l'arbre syntaxique si tout va bien, sinon lève UnsafeQueryError.
    """
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except sqlglot.errors.ParseError as e:
        raise UnsafeQueryError(f"SQL invalide : {e}") from e

    if len(statements) != 1:
        raise UnsafeQueryError("Une seule requête à la fois.")
    tree = statements[0]

    # Racine : SELECT, UNION, WITH ... SELECT (tous des exp.Query).
    if not isinstance(tree, exp.Query):
        raise UnsafeQueryError("Seules les requêtes SELECT sont autorisées.")

    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise UnsafeQueryError(f"Opération interdite : {node.key.upper()}.")

    # Les CTE (WITH x AS ...) sont des noms valides dans la requête.
    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    allowed = {t.lower() for t in allowed_tables} | cte_names

    for table in tree.find_all(exp.Table):
        # read_csv(...), read_parquet(...), etc. : lecture de fichiers, interdit.
        if not isinstance(table.this, exp.Identifier):
            raise UnsafeQueryError("Les fonctions de lecture de fichiers sont interdites.")
        if table.name.lower() not in allowed:
            raise UnsafeQueryError(
                f"Table inconnue : {table.name}. Tables disponibles : "
                + ", ".join(sorted(allowed_tables))
            )

    return tree
