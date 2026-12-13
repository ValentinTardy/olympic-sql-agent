import pytest

from mcp_server.guards import UnsafeQueryError, validate_select

TABLES = {"FactParticipation", "DimSport"}


@pytest.mark.parametrize("sql", [
    "SELECT * FROM FactParticipation",
    "SELECT NOC, COUNT(*) FROM FactParticipation WHERE Medal = 'Gold' GROUP BY NOC",
    "WITH m AS (SELECT * FROM FactParticipation) SELECT COUNT(*) FROM m",
    "SELECT Sport FROM DimSport UNION SELECT Sport FROM FactParticipation",
    "select * from factparticipation",  # la casse ne compte pas
])
def test_selects_autorises(sql):
    validate_select(sql, TABLES)


@pytest.mark.parametrize("sql, message", [
    ("DROP TABLE FactParticipation", "SELECT"),
    ("DELETE FROM FactParticipation", "SELECT"),
    ("INSERT INTO DimSport VALUES ('Foot')", "SELECT"),
    ("SELECT 1; DROP TABLE DimSport", "Une seule"),
    ("SELECT * FROM read_csv('/etc/passwd')", "fichiers"),
    ("SELECT * FROM secret_table", "Table inconnue"),
    ("ATTACH 'autre.db'", "SELECT"),
    ("SELEC * FROM", "invalide"),
])
def test_requetes_refusees(sql, message):
    with pytest.raises(UnsafeQueryError, match=message):
        validate_select(sql, TABLES)
