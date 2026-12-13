"""Boucle agent : le LLM (Ollama) appelle les outils MCP jusqu'à pouvoir répondre.

Principe (pattern « ReAct ») :
    1. on envoie la question + la liste des outils au LLM ;
    2. si le LLM demande un outil (tool_call), on l'exécute via MCP
       et on lui renvoie le résultat ;
    3. on recommence jusqu'à ce qu'il réponde en texte, ou MAX_STEPS atteint.
"""

import json
import os
import sys
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from mcp import Client, StdioServerParameters

from .prompts import RETRY_PROMPT, SYSTEM_PROMPT

MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
MAX_STEPS = int(os.environ.get("AGENT_MAX_STEPS", "5"))
FAILED_ANSWER = "Je n'ai pas réussi à obtenir un résultat fiable pour cette question."

# Une fonction « chat » : (messages, tools) -> message de réponse du LLM.
# En prod c'est Ollama ; dans les tests on la remplace par un faux LLM.
ChatFn = Callable[[list[dict], list[dict]], Awaitable[dict]]


@dataclass
class AgentResult:
    answer: str
    sql: list[str] = field(default_factory=list)  # requêtes tentées par le LLM
    last_result: dict | None = None               # dernier résultat réussi (sert à l'éval)
    errors: list[str] = field(default_factory=list)  # erreurs renvoyées par run_query
    steps: int = 0                                 # nombre d'appels au LLM
    trace: list[dict] = field(default_factory=list)


def _ollama_options() -> dict:
    options = {"temperature": 0}  # réponses reproductibles pour l'éval
    # Moins de threads CPU = moins de chauffe (mais plus lent). Ex. OLLAMA_NUM_THREAD=4
    if threads := os.environ.get("OLLAMA_NUM_THREAD"):
        options["num_thread"] = int(threads)
    return options


def ollama_chat(model: str = MODEL) -> ChatFn:
    import ollama  # import ici : les tests n'ont pas besoin d'Ollama

    client = ollama.AsyncClient(host=os.environ.get("OLLAMA_HOST", "http://localhost:11434"))

    async def chat(messages: list[dict], tools: list[dict]) -> dict:
        resp = await client.chat(
            model=model, messages=messages, tools=tools,
            options=_ollama_options(),
        )
        msg = resp.message
        return {
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {"function": {"name": c.function.name, "arguments": dict(c.function.arguments)}}
                for c in (msg.tool_calls or [])
            ],
        }

    return chat


def server_params() -> StdioServerParameters:
    """Le client MCP lance le serveur comme sous-processus et lui parle en stdio."""
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server.server"],
        env={**os.environ},
    )


def mcp_tool_to_ollama(tool) -> dict:
    """Traduit la description d'un outil MCP au format « function calling » d'Ollama."""
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.input_schema,
        },
    }


async def _call(client: Client, name: str, args: dict) -> dict:
    res = await client.call_tool(name, args)
    if res.structured_content is not None:
        data = res.structured_content
        # MCP emballe les types non-objets (ex. une liste) dans {"result": ...}
        return data.get("result", data) if isinstance(data, dict) and len(data) == 1 else data
    return json.loads(res.content[0].text)


async def build_schema(client: Client) -> str:
    """Récupère le schéma une fois au début, pour l'injecter dans le prompt.

    Ça évite au LLM de dépenser 2-3 tours à explorer les tables.
    """
    lines = []
    for t in await _call(client, "list_tables", {}):
        desc = await _call(client, "describe_table", {"table": t["table"]})
        cols = ", ".join(f"{c['column']} {c['type']}" for c in desc["columns"])
        lines.append(f"- {t['table']}({cols})")
        if t["note"]:
            lines.append(f"  Note : {t['note']}")
    return "\n".join(lines)


async def ask(question: str, chat: ChatFn | None = None, server=None,
              max_steps: int = MAX_STEPS) -> AgentResult:
    chat = chat or ollama_chat()
    async with Client(server or server_params()) as client:
        tools = [mcp_tool_to_ollama(t) for t in (await client.list_tools()).tools]
        # On ne donne au LLM que run_query : le schéma est déjà dans le prompt.
        tools = [t for t in tools if t["function"]["name"] == "run_query"]

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT.format(schema=await build_schema(client))},
            {"role": "user", "content": question},
        ]
        result = AgentResult(answer="")
        last_query_failed = False  # la dernière requête tentée a-t-elle échoué ?
        retried = False

        for step in range(1, max_steps + 1):
            result.steps = step
            reply = await chat(messages, tools)
            messages.append(reply)
            result.trace.append(reply)

            if not reply.get("tool_calls"):
                # Garde-fou : le LLM veut répondre alors que sa requête a échoué.
                # On le relance UNE fois pour qu'il corrige, au lieu d'accepter
                # une réponse inventée.
                if last_query_failed and not retried and step < max_steps:
                    retried = True
                    nudge = {"role": "user", "content": RETRY_PROMPT.format(error=result.errors[-1])}
                    messages.append(nudge)
                    result.trace.append(nudge)
                    continue
                if last_query_failed:
                    # Toujours en échec après la relance : on refuse de renvoyer
                    # une réponse que le LLM aurait pu inventer.
                    result.answer = FAILED_ANSWER
                else:
                    result.answer = reply["content"].strip()  # réponse finale
                return result

            for call in reply["tool_calls"]:
                name = call["function"]["name"]
                args = call["function"]["arguments"]
                if name == "run_query":
                    result.sql.append(args.get("sql", ""))
                output = await _call(client, name, args)
                if name == "run_query":
                    last_query_failed = "error" in output
                    if last_query_failed:
                        result.errors.append(output["error"])
                    else:
                        result.last_result = output
                tool_msg = {"role": "tool", "tool_name": name,
                            "content": json.dumps(output, ensure_ascii=False, default=str)}
                messages.append(tool_msg)
                result.trace.append(tool_msg)

        result.answer = f"Pas de réponse après {max_steps} étapes."
        return result
