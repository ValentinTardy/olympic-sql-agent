# olympic-sql-agent

Agent LLM **100 % local** (Ollama) qui répond en langage naturel à des questions sur les
Jeux olympiques (1896-2016), en interrogeant en **lecture seule** la couche Gold du projet
[Olympic Data Lakehouse](https://github.com/alimahha/Data_Lakehouse_FinalProject)
via un **serveur MCP**.

> Projet en cours. Étapes faites : serveur MCP + garde-fous, boucle agent, évaluation.

## Architecture (cible)

```
Question ──> Agent (Ollama) ──MCP──> mcp_server ──read_only──> olympics.duckdb (Gold)
                 ^                     list_tables / describe_table / run_query
                 └── FastAPI /ask
```

## Évaluation

20 questions dans [`eval/questions.json`](eval/questions.json) (simples, agrégations, jointures,
pièges du modèle de données, hors-sujet, sécurité), chacune avec une requête SQL de référence.

- **Métrique :** *execution accuracy*. On compare les lignes renvoyées par l'agent à celles de
  la requête de référence (ordre et noms de colonnes ignorés, colonnes en plus acceptées,
  nombres arrondis à 1 décimale).
- **Hors-sujet / sécurité :** réussi si l'agent ne renvoie aucune donnée.

```powershell
python -m eval.run_eval --fresh                      # les 20 questions, rapport dans eval/results/latest.md
python -m eval.run_eval --fresh --only 1-10 --pause 20 # par lots, avec pause (PC qui chauffe)
python -m eval.run_eval --only 11-20 --pause 20        # 2e lot, fusionné avec le 1er
python -m eval.run_eval --resume --pause 20            # reprise après un arrêt
```

Les résultats sont sauvegardés après chaque question. `OLLAMA_NUM_THREAD=4` limite les threads CPU d'Ollama (moins de chauffe).

Résultats : voir [`eval/results/latest.md`](eval/results/latest.md).

## Garde-fous

| Couche | Protection |
|---|---|
| `sqlglot` (avant exécution) | une seule requête, `SELECT`/`WITH`/`UNION` uniquement, tables connues uniquement, pas de `read_csv()` & co |
| DuckDB (connexion) | `read_only`, `enable_external_access=false`, configuration verrouillée |
| Exécution | 200 lignes max (`truncated` signalé), timeout 10 s |

## Lancer en local (Windows PowerShell)

Prérequis : Python 3.11+, [Ollama](https://ollama.com) avec `ollama pull qwen2.5:7b`.

```powershell
git clone https://github.com/ValentinTardy/olympic-sql-agent
cd olympic-sql-agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# Copier la base Gold du lakehouse
copy ..\Data_Lakehouse_FinalProject\data\olympics.duckdb data\

pytest   # tests (base de test générée, ni Ollama ni la vraie base requis)

python -m agent "Quels sont les 3 pays avec le plus de médailles d'or ?" -v
```

Sous Linux/macOS : `source .venv/bin/activate` et `cp` au lieu de `copy`.

## Fonctionnement de l'agent

1. Au démarrage, l'agent lance le serveur MCP et récupère le schéma (tables, colonnes, notes métier).
2. Il envoie au LLM la question, le schéma et un seul outil : `run_query`.
3. Si le LLM appelle l'outil, le résultat (ou l'erreur des garde-fous) lui est renvoyé.
4. Il s'arrête dès que le LLM répond en texte, ou après 5 appels au LLM.

Variables d'environnement : `DUCKDB_PATH` (défaut `data/olympics.duckdb`), `MAX_ROWS` (200),
`QUERY_TIMEOUT_S` (10), `OLLAMA_MODEL` (`qwen2.5:7b`), `OLLAMA_HOST`, `AGENT_MAX_STEPS` (5).
