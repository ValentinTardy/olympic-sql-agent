# olympic-sql-agent

Agent LLM **100 % local** (Ollama) qui répond en langage naturel à des questions sur les
Jeux olympiques (1896-2016), en interrogeant en **lecture seule** la couche Gold du projet
[Olympic Data Lakehouse](https://github.com/alimahha/Data_Lakehouse_FinalProject)
via un **serveur MCP**.

> Projet en cours. Étape actuelle : serveur MCP + garde-fous.

## Architecture (cible)

```
Question ──> Agent (Ollama) ──MCP──> mcp_server ──read_only──> olympics.duckdb (Gold)
                 ^                     list_tables / describe_table / run_query
                 └── FastAPI /ask
```

## Garde-fous

| Couche | Protection |
|---|---|
| `sqlglot` (avant exécution) | une seule requête, `SELECT`/`WITH`/`UNION` uniquement, tables connues uniquement, pas de `read_csv()` & co |
| DuckDB (connexion) | `read_only`, `enable_external_access=false`, configuration verrouillée |
| Exécution | 200 lignes max (`truncated` signalé), timeout 10 s |

## Lancer en local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Copier la base Gold du lakehouse
cp ../Data_Lakehouse_FinalProject/data/olympics.duckdb data/

pytest                       # tests (base de test générée, pas besoin de la vraie)
python -m mcp_server.server  # serveur MCP en stdio
```

Variables d'environnement : `DUCKDB_PATH` (défaut `data/olympics.duckdb`), `MAX_ROWS` (200),
`QUERY_TIMEOUT_S` (10).
