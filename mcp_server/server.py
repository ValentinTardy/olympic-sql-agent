"""Serveur MCP qui expose le lakehouse olympique en lecture seule.

Lancement (transport stdio, utilisé par l'agent) :
    python -m mcp_server.server
"""

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from .db import ReadOnlyDB
from .guards import UnsafeQueryError
from .schema_notes import TABLE_NOTES

mcp = MCPServer(
    name="olympic-lakehouse",
    instructions="Données des JO 1896-2016 (modèle en étoile). Lecture seule.",
)
READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True)

_db: ReadOnlyDB | None = None


def db() -> ReadOnlyDB:
    # Connexion ouverte au premier appel (pratique pour les tests).
    global _db
    if _db is None:
        _db = ReadOnlyDB()
    return _db


@mcp.tool(annotations=READ_ONLY)
def list_tables() -> list[dict]:
    """Liste les tables disponibles, avec une note métier pour chacune."""
    return [{"table": t, "note": TABLE_NOTES.get(t, "")} for t in db().list_tables()]


@mcp.tool(annotations=READ_ONLY)
def describe_table(table: str) -> dict:
    """Donne les colonnes et types d'une table, plus 3 lignes d'exemple."""
    columns = db().describe_table(table)
    sample = db().run_query(f'SELECT * FROM "{table}" LIMIT 3')
    return {
        "table": table,
        "note": TABLE_NOTES.get(table, ""),
        "columns": columns,
        "sample_rows": sample.rows,
    }


@mcp.tool(annotations=READ_ONLY)
def run_query(sql: str) -> dict:
    """Exécute UNE requête SELECT DuckDB (lecture seule, 200 lignes max, 10 s max)."""
    try:
        res = db().run_query(sql)
    except UnsafeQueryError as e:
        # On renvoie l'erreur au LLM plutôt que de planter : il peut corriger sa requête.
        return {"error": f"Requête refusée : {e}"}
    except Exception as e:  # erreur SQL (colonne inconnue, timeout...)
        return {"error": f"{type(e).__name__}: {e}"}
    return {
        "columns": res.columns,
        "rows": res.rows,
        "row_count": res.row_count,
        "truncated": res.truncated,
    }


if __name__ == "__main__":
    mcp.run()  # stdio par défaut
