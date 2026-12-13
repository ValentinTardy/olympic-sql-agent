"""Crée une mini base DuckDB de test (même schéma que le lakehouse, 3 lignes)."""

import duckdb
import pytest

from mcp_server.db import ReadOnlyDB


@pytest.fixture(scope="session")
def db_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("data") / "test.duckdb"
    con = duckdb.connect(str(path))
    con.execute("""
        CREATE TABLE FactParticipation AS SELECT * FROM (VALUES
            (1, 'Judo', 'FRA', '2016 Summer', 'Gold'),
            (2, 'Judo', 'FRA', '2016 Summer', NULL),
            (3, 'Rowing', 'USA', '2012 Summer', 'Silver')
        ) t(athlete_id, Sport, NOC, Games, Medal)
    """)
    con.execute("""
        CREATE TABLE DimSport AS SELECT * FROM (VALUES ('Judo'), ('Rowing')) t(Sport)
    """)
    con.close()
    return str(path)


@pytest.fixture
def db(db_path):
    return ReadOnlyDB(db_path, max_rows=2, timeout_s=1)
