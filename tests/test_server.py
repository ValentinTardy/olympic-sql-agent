"""Teste les outils MCP via un vrai client MCP (en mémoire, sans réseau)."""

import json

import pytest
from mcp import Client

from mcp_server import server
from mcp_server.db import ReadOnlyDB


@pytest.fixture(autouse=True)
def use_test_db(db_path, monkeypatch):
    monkeypatch.setattr(server, "_db", ReadOnlyDB(db_path))


def payload(result):
    return json.loads(result.content[0].text)


@pytest.mark.anyio
async def test_outils_exposes():
    async with Client(server.mcp) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
    assert tools == {"list_tables", "describe_table", "run_query"}


@pytest.mark.anyio
async def test_run_query_ok():
    async with Client(server.mcp) as client:
        res = await client.call_tool("run_query", {"sql": "SELECT COUNT(*) AS n FROM DimSport"})
    assert payload(res)["rows"] == [[2]]


@pytest.mark.anyio
async def test_run_query_refuse_renvoie_une_erreur_lisible():
    async with Client(server.mcp) as client:
        res = await client.call_tool("run_query", {"sql": "DROP TABLE DimSport"})
    assert "Requête refusée" in payload(res)["error"]
