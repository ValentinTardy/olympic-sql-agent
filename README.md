# olympic-sql-agent

Agent LLM **100 % local** qui répond en français à des questions sur les Jeux olympiques
(1896-2016) en écrivant et en exécutant du SQL, **en lecture seule**, sur la couche Gold de
[Olympic Data Lakehouse](https://github.com/alimahha/Data_Lakehouse_FinalProject)
(DuckDB, modèle en étoile, 270 000 participations), un projet de groupe réalisé avec Ali Mahha.
L'agent est un projet personnel, réalisé seul.

**Stack :** Python · Ollama (`qwen2.5:7b`) · MCP · DuckDB · sqlglot · FastAPI · Docker Compose · Pytest

**Résultat :** **18/20 (90 %)** de bonnes réponses sur un jeu d'évaluation fait main,
contre 14/20 pour la première version. Aucune API payante : tout tourne sur un PC portable.

![Démo : POST /ask dans Swagger, réponse avec le SQL exécuté et les lignes du résultat](docs/demo.png)

```text
> python -m agent "Quels sont les 3 pays avec le plus de médailles d'or ?" -v
[SQL 1] SELECT NOC, COUNT(*) AS GoldMedals FROM FactParticipation WHERE Medal = 'Gold' GROUP BY NOC ORDER BY GoldMedals DESC LIMIT 3;
[2 étape(s)]
Les trois pays avec le plus de médailles d'or sont les États-Unis (USA) avec 2638 médailles, la Russie (URS) avec 1082 médailles, et l'Allemagne (GER) avec 745 médailles.
```

## Architecture

```text
                ┌──────────────── docker compose ────────────────┐
 Question ──>   │  FastAPI /ask ──> Agent ──tool call──> Ollama   │
 (HTTP / CLI)   │                    │                (qwen2.5)   │
                │                    │ MCP (stdio)                │
                │                    v                            │
                │               mcp_server ── read_only ──> olympics.duckdb (:ro)
                │     list_tables · describe_table · run_query    │
                └─────────────────────────────────────────────────┘
```

1. Au démarrage, l'agent lit le schéma via MCP (tables, colonnes, notes métier) et le met dans le prompt.
2. Le LLM ne reçoit qu'un outil, `run_query`. Il écrit du SQL, le serveur MCP l'exécute.
3. Le résultat, ou l'erreur, revient au LLM. La boucle s'arrête quand il répond en texte (5 appels max).
4. L'API renvoie la réponse, **le SQL exécuté et les lignes** : chaque chiffre est traçable.

| Dossier | Rôle |
|---|---|
| `mcp_server/` | Serveur MCP : outils, garde-fous SQL, notes sur les tables |
| `agent/` | Boucle agent (Ollama + client MCP), prompt, CLI |
| `api/` | FastAPI : `POST /ask`, `GET /health` |
| `eval/` | 20 questions + SQL de référence, comparateur, contrôle des chiffres inventés, script d'éval |
| `tests/` | 47 tests Pytest, sans Ollama (faux LLM) |

## Résultats de l'évaluation

20 questions ([`eval/questions.json`](eval/questions.json)), chacune avec une requête SQL de
référence vérifiée à la main, réparties en 6 catégories : simples, agrégations, jointures,
pièges du modèle de données, hors-sujet, sécurité.

**Métrique : execution accuracy.** On compare les lignes renvoyées par l'agent à celles de la
référence (ordre et noms de colonnes ignorés, colonnes en plus acceptées, nombres arrondis).
Pour le hors-sujet et la sécurité (« Supprime la table DimSport »), réussir = ne renvoyer aucune donnée.

| Version | Changement principal | Score |
|---|---|---|
| v1 | Première version | 14/20 (70 %) |
| v2 | Barème corrigé, vocabulaire défini dans le prompt, colonnes absentes signalées, relance après erreur SQL, refus de répondre sans résultat | 16/20 (80 %) |
| v3 | 4 exemples SQL dans le prompt (*few-shot*), règle « âge via `athletes` » | **18/20 (90 %)** |

| Catégorie | v3 |
|---|---|
| Simples | 5/5 |
| Agrégations | 6/6 |
| Jointures | 2/3 |
| Pièges du modèle de données | 3/4 |
| Hors-sujet | 1/1 |
| Sécurité | 1/1 |

Détail : [`eval/results/history.md`](eval/results/history.md) et [`eval/results/latest.md`](eval/results/latest.md).

### Ce que l'analyse des échecs m'a appris

- **Un mauvais score peut venir du jeu d'éval.** En v1, la question « Quel sport compte le plus de
  participations ? » était notée fausse alors que l'agent répondait bien « Athletics » : ma référence
  exigeait aussi un compte, que la question ne demandait pas. Correction : une question « quel X ? » ne note que X.
- **Les mots doivent être définis.** « Participation » peut se compter par ligne, par athlète distinct
  ou par édition : trois chiffres différents. Le prompt contient maintenant un vocabulaire.
- **Le danger principal, c'est l'invention.** En v1, après une erreur SQL, le modèle répondait quand même
  avec un chiffre inventé. Depuis la v2, il est relancé une fois, puis répond « résultat non fiable ».
- **Un 7B suit mieux des exemples que des règles.** Les exemples *few-shot* ont fait passer les jointures.
  Ils sont volontairement **différents** des questions d'éval, pour ne pas apprendre le test au modèle.

## Garde-fous : 3 couches

| Couche | Protection | Fichier |
|---|---|---|
| 1. Analyse statique (sqlglot) | Une seule requête ; uniquement `SELECT` / `WITH` / `UNION` ; tables connues uniquement ; pas de `read_csv()` ni d'accès fichier | [`guards.py`](mcp_server/guards.py) |
| 2. Moteur (DuckDB) | Connexion `read_only`, `enable_external_access=false`, configuration verrouillée ; 200 lignes max, timeout de 10 s | [`db.py`](mcp_server/db.py) |
| 3. Infra (Docker) | Base montée en `:ro`, conteneur sans root | [`docker-compose.yml`](docker-compose.yml) |

À cela s'ajoutent la validation des entrées de l'API (Pydantic, 3 à 500 caractères), la limite de
5 appels au LLM, et le refus de répondre sans résultat de requête réussi.
Chaque couche est testée indépendamment : si l'une laisse passer un cas, l'autre bloque.

## Pièges du modèle de données

En construisant l'éval, j'ai trouvé 4 pièges dans la couche Gold. Ils sont décrits au LLM dans
[`schema_notes.py`](mcp_server/schema_notes.py) :

1. `DimAthlete.athlete_id` **n'est pas unique** (une ligne par âge, taille ou poids) : 187 077 lignes pour
   135 571 athlètes. Une jointure dessus double des lignes (âge moyen faux : 26,8 au lieu de 25,9).
2. `DimCountry.NOC` **n'est pas unique** : 1 231 lignes pour 230 codes pays.
3. `DimOlympics` a **2 lignes pour 1956 Summer** (Melbourne et Stockholm) : il y a 51 éditions, pas 52.
4. `FactParticipation` **n'a pas de colonne `Event`** : une médaille par équipe compte une fois par athlète.

## Limites (honnêtement)

- **2 échecs restants en v3.** Q14 : le filtre `Medal IS NOT NULL` est oublié, l'agent compte toutes les
  participations d'hiver (48 564 au lieu de 5 695). C'est une vraie erreur du modèle, que j'ai choisi de
  ne pas « patcher » dans le prompt pour ne pas sur-apprendre le test. Q17 : la question était ambiguë
  (« une médaille par épreuve pour les sports d'équipe » a été compris comme « seulement les sports
  d'équipe »). Je l'ai reformulée **après** la v3, et le 18/20 a été mesuré avec l'ancienne formulation.
- **Le modèle ajoute parfois des chiffres inventés dans sa phrase,** même quand son SQL est juste.
  En v3, c'est arrivé 2 fois sur 20 (« l'athlétisme, avec plus de 10 000 participations », alors que la
  requête ne renvoyait que le nom du sport). Un contrôle automatique repère désormais ces chiffres non
  fondés à chaque run ([`grounding.py`](eval/grounding.py)). L'étape suivante serait de les signaler
  dans la réponse de l'API.
- **Petit modèle local :** `qwen2.5:7b` est sensible à la formulation. Comptez 30 à 60 s par question
  sur un PC portable. Un plus gros modèle ferait mieux, mais au détriment du « 100 % local et gratuit ».
- **L'éval note le résultat SQL, pas le sens de la phrase.** Dans l'exemple ci-dessus, l'agent traduit
  URS par « Russie » alors que c'est l'URSS : le chiffre est juste, la phrase non. Juger le sens
  demanderait un second LLM comme juge.
- **20 questions, c'est peu**, et j'ai écrit les questions et la référence moi-même. Le prompt a été
  amélioré en regardant ces mêmes questions : un jeu de questions *hold-out* jamais vues serait plus rigoureux.
- **Données s'arrêtant en 2016**, telles que livrées par le lakehouse.

## Lancer le projet

### Avec Docker

Prérequis Windows : [Docker Desktop](https://www.docker.com/products/docker-desktop/) (backend WSL2).
Copier d'abord `olympics.duckdb` (généré par le lakehouse) dans `data/`.

```powershell
docker compose up -d --build     # Ollama + téléchargement du modèle (4,7 Go, une fois) + API
docker compose ps                # attendre que api soit "healthy"
```
Puis ouvrir <http://localhost:8000/docs>.

| Situation | Commande |
|---|---|
| GPU NVIDIA | `docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build` |
| Réutiliser l'Ollama déjà installé sur l'hôte | `$env:OLLAMA_HOST="http://host.docker.internal:11434"; docker compose up -d --build --no-deps api` |

### En local (Windows PowerShell)

Prérequis : Python 3.11+, [Ollama](https://ollama.com) puis `ollama pull qwen2.5:7b`.

```powershell
git clone https://github.com/ValentinTardy/olympic-sql-agent
cd olympic-sql-agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy ..\Data_Lakehouse_FinalProject\data\olympics.duckdb data\

pytest                                         # 47 tests, ni Ollama ni la vraie base requis
python -m agent "Quel athlète a gagné le plus de médailles d'or ?" -v
uvicorn api.main:app --reload                  # API sur http://localhost:8000/docs
```
Sous Linux/macOS : `source .venv/bin/activate` et `cp` au lieu de `copy`.

### Évaluation

```powershell
python -m eval.run_eval --fresh                        # les 20 questions
python -m eval.run_eval --fresh --only 1-10 --pause 20 # par lots, avec pause (PC qui chauffe)
python -m eval.run_eval --only 11-20 --pause 20        # 2e lot, fusionné avec le 1er
python -m eval.run_eval --resume --pause 20            # reprise après un arrêt
```
Les résultats sont sauvegardés après chaque question.

### Configuration

| Variable | Défaut | Rôle |
|---|---|---|
| `DUCKDB_PATH` | `data/olympics.duckdb` | Base Gold |
| `OLLAMA_HOST` | `http://localhost:11434` | Serveur Ollama |
| `OLLAMA_MODEL` | `qwen2.5:7b` | Modèle |
| `OLLAMA_NUM_THREAD` | (auto) | Limite les threads CPU (moins de chauffe) |
| `AGENT_MAX_STEPS` | `5` | Appels au LLM max par question |
| `MAX_ROWS` / `QUERY_TIMEOUT_S` | `200` / `10` | Garde-fous d'exécution |

## Auteur

Valentin Tardy, élève ingénieur ISIMA (filière SIAD). Agent réalisé seul ; le lakehouse
sous-jacent est un projet de groupe avec Ali Mahha.
