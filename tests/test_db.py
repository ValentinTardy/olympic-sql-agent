import pytest

from mcp_server.guards import UnsafeQueryError


def test_list_tables(db):
    assert set(db.list_tables()) == {"FactParticipation", "DimSport"}


def test_describe_table(db):
    cols = [c["column"] for c in db.describe_table("DimSport")]
    assert cols == ["Sport"]


def test_run_query(db):
    res = db.run_query("SELECT NOC, COUNT(*) AS n FROM FactParticipation GROUP BY NOC ORDER BY NOC")
    assert res.columns == ["NOC", "n"]
    assert res.rows == [["FRA", 2], ["USA", 1]]
    assert not res.truncated


def test_limite_de_lignes(db):
    res = db.run_query("SELECT * FROM FactParticipation")  # 3 lignes, max_rows=2
    assert res.row_count == 2
    assert res.truncated


def test_ecriture_refusee(db):
    with pytest.raises(UnsafeQueryError):
        db.run_query("DELETE FROM FactParticipation")


def test_acces_fichier_bloque_par_duckdb(db):
    # Même en contournant sqlglot, DuckDB refuse de lire un fichier.
    with pytest.raises(Exception, match="Permission"):
        db.con.execute("SELECT * FROM read_csv('/etc/passwd')")
