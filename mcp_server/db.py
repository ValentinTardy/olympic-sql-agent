"""Accès DuckDB en lecture seule, avec limite de lignes et timeout."""

import os
import threading
from dataclasses import dataclass, field

import duckdb

from .guards import validate_select

DEFAULT_DB_PATH = os.environ.get("DUCKDB_PATH", "data/olympics.duckdb")
MAX_ROWS = int(os.environ.get("MAX_ROWS", "200"))
TIMEOUT_S = float(os.environ.get("QUERY_TIMEOUT_S", "10"))


class QueryTimeoutError(RuntimeError):
    pass


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[list]
    truncated: bool = False  # True si on a coupé à MAX_ROWS lignes
    row_count: int = field(init=False)

    def __post_init__(self):
        self.row_count = len(self.rows)


class ReadOnlyDB:
    def __init__(self, path: str = DEFAULT_DB_PATH, max_rows: int = MAX_ROWS,
                 timeout_s: float = TIMEOUT_S):
        # read_only : aucune écriture possible.
        # enable_external_access=False : pas de read_csv('/etc/passwd'), pas d'ATTACH.
        # lock_configuration=True : une requête ne peut pas réactiver ces options.
        self.con = duckdb.connect(
            path,
            read_only=True,
            config={"enable_external_access": False, "lock_configuration": True},
        )
        self.max_rows = max_rows
        self.timeout_s = timeout_s
        self._lock = threading.Lock()  # une connexion DuckDB = une requête à la fois

    def list_tables(self) -> list[str]:
        with self._lock:
            return [r[0] for r in self.con.execute("SHOW TABLES").fetchall()]

    def describe_table(self, table: str) -> list[dict]:
        if table.lower() not in {t.lower() for t in self.list_tables()}:
            raise ValueError(f"Table inconnue : {table}")
        with self._lock:
            rows = self.con.execute(f'DESCRIBE "{table}"').fetchall()
        return [{"column": r[0], "type": r[1]} for r in rows]

    def run_query(self, sql: str) -> QueryResult:
        tree = validate_select(sql, set(self.list_tables()))
        # On demande max_rows + 1 lignes pour savoir si le résultat a été coupé.
        limited = f"SELECT * FROM ({tree.sql(dialect='duckdb')}) AS q LIMIT {self.max_rows + 1}"

        with self._lock:
            # Timeout : si la requête dure trop, on l'interrompt depuis un autre thread.
            timer = threading.Timer(self.timeout_s, self.con.interrupt)
            timer.start()
            try:
                cur = self.con.execute(limited)
                rows = cur.fetchall()
                columns = [d[0] for d in cur.description]
            except duckdb.InterruptException as e:
                raise QueryTimeoutError(f"Requête trop longue (> {self.timeout_s}s).") from e
            finally:
                timer.cancel()

        truncated = len(rows) > self.max_rows
        return QueryResult(columns, [list(r) for r in rows[: self.max_rows]], truncated)
