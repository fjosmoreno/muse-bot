"""Small MCP bridge for the Speek/Spekee REST API (API key in SPEEK_API_KEY).

The Speek API is REST (``/api/v1/...``), not MCP. This process exposes a few
read tools plus a bounded generic request tool so JHOW can use the account
without the user pasting the key into the chat.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer

BASE = os.environ.get("SPEEK_API_BASE", "https://www.spekee.com.br").rstrip("/")
KEY = os.environ.get("SPEEK_API_KEY", "").strip()
_PATH = re.compile(r"^/api/v1/[A-Za-z0-9_./{}\-]*$")
_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}

server = MCPServer(
    "speek",
    instructions=(
        "Acesso à conta Speek (spekee.com.br). Comece por speek_me para verificar a chave e os "
        "escopos. Use speek_recordings e speek_identity para os dados mais comuns."
    ),
)


def _call(method: str, path: str, *, query: dict[str, Any] | None = None, body: dict[str, Any] | None = None) -> str:
    method = str(method or "GET").upper()
    path = str(path or "").strip()
    if method not in _METHODS:
        return json.dumps({"ok": False, "error": "Método HTTP não permitido."}, ensure_ascii=False)
    if ".." in path or not _PATH.match(path):
        return json.dumps({"ok": False, "error": "Use um caminho /api/v1/... do Speek."}, ensure_ascii=False)
    if not KEY:
        return json.dumps({"ok": False, "error": "SPEEK_API_KEY não configurada. Conecte o Speek em Conectar."}, ensure_ascii=False)
    try:
        response = httpx.request(
            method,
            BASE + path,
            params=query or None,
            json=body if body is not None else None,
            headers={"Authorization": f"Bearer {KEY}", "Accept": "application/json"},
            timeout=45.0,
            follow_redirects=False,
        )
        try:
            data: Any = response.json()
        except ValueError:
            data = response.text[:4000]
        return json.dumps(
            {"ok": response.status_code < 400, "status": response.status_code, "data": data},
            ensure_ascii=False,
        )[:12000]
    except Exception as exc:
        return json.dumps({"ok": False, "error": type(exc).__name__}, ensure_ascii=False)


@server.tool(description="Verifica a chave do Speek: retorna a conta e os escopos permitidos.")
def speek_me() -> str:
    return _call("GET", "/api/v1/me")


@server.tool(description="Retorna a identidade/perfil do usuário no Speek.")
def speek_identity() -> str:
    return _call("GET", "/api/v1/identity")


@server.tool(description="Lista as gravações/conversas recentes do Speek (até o limite informado).")
def speek_recordings(limit: int = 20) -> str:
    return _call("GET", "/api/v1/recordings", query={"limit": max(1, min(int(limit), 100))})


@server.tool(description="Retorna os detalhes de uma gravação do Speek pelo id.")
def speek_recording(recording_id: str) -> str:
    ident = str(recording_id or "").strip()
    if not re.match(r"^[A-Za-z0-9_-]{1,100}$", ident):
        return json.dumps({"ok": False, "error": "ID de gravação inválido."}, ensure_ascii=False)
    return _call("GET", f"/api/v1/recordings/{ident}")


@server.tool(
    description=(
        "Chama um endpoint /api/v1 do Speek com a chave conectada. Métodos: GET, POST, PUT, "
        "PATCH, DELETE. Use para endpoints ainda não cobertos pelas outras ferramentas."
    )
)
def speek_request(method: str = "GET", path: str = "/api/v1/me", query: dict[str, Any] | None = None, body: dict[str, Any] | None = None) -> str:
    return _call(method, path, query=query, body=body)


if __name__ == "__main__":
    server.run()
