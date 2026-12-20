"""Native tool: control the user's computer through the Jhow Desktop Bridge.

The bridge is an outbound service installed on the user's machine. The tenant
holds a per-account bridge key and talks only to the portal's command endpoint;
the portal routes the task to the user's own paired bridge. Another account's
machines are never addressable.
"""
from __future__ import annotations

import base64
import json
import os
import uuid
from pathlib import Path
from typing import Any

import httpx

TOOLSET = "desktop"


def _bridge_url() -> str:
    return os.environ.get("JHOW_AGENT_BRIDGE_URL", "http://127.0.0.1:8081/agent/command").strip()


def _bridge_key() -> str:
    key = os.environ.get("JHOW_AGENT_BRIDGE_KEY", "").strip()
    if key:
        return key
    try:
        from companion.modules.paths import get_webui_dir

        path = get_webui_dir() / "agent_bridge.key"
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    except Exception:
        pass
    return ""


def _media_dir() -> Path:
    home = Path(os.environ.get("HOME") or str(Path.home()))
    path = home / "companion" / "media"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _call_bridge(payload: dict[str, Any], *, timeout_s: float = 120.0) -> Any:
    key = _bridge_key()
    if not key:
        raise RuntimeError("o Desktop Bridge não está configurado nesta conta")
    try:
        with httpx.Client(timeout=timeout_s, trust_env=False) as client:
            response = client.post(_bridge_url(), json=payload, headers={"x-jhow-agent-key": key})
    except Exception as exc:
        raise RuntimeError(f"o portal do Desktop Bridge está indisponível: {type(exc).__name__}") from exc
    if response.status_code != 200:
        try:
            detail = response.json().get("error")
        except Exception:
            detail = response.text[:300]
        raise RuntimeError(str(detail or f"HTTP {response.status_code}"))
    try:
        return response.json()
    except Exception as exc:
        raise RuntimeError("resposta inválida do portal do Desktop Bridge") from exc


def _save_image(data: str) -> Path:
    raw = base64.b64decode(data)
    path = _media_dir() / f"desktop-{uuid.uuid4().hex[:12]}.png"
    try:
        from companion.modules.storage_guard import check_write

        quota_error = check_write(path, len(raw))
    except Exception:
        quota_error = None
    if quota_error:
        raise RuntimeError(str(quota_error))
    path.write_bytes(raw)
    return path


def desktop_handler(args: dict[str, Any], **_: Any) -> str:
    action = str(args.get("action") or "").strip()
    if action not in {
        "machines", "info", "list_dir", "search_files", "read_file", "write_file",
        "run_command", "screenshot", "browser_open", "browser_text", "browser_screenshot",
        "browser_click", "browser_type", "browser_key", "browser_scroll",
    }:
        return json.dumps({"success": False, "error": "ação inválida para a ferramenta desktop"}, ensure_ascii=False)
    machine = str(args.get("machine") or "").strip()
    if action == "machines":
        try:
            result = _call_bridge({"action": "machines", "args": {}}, timeout_s=45.0)
            if not isinstance(result, dict) or not result.get("ok"):
                raise RuntimeError(str((result or {}).get("error") or "falha ao listar máquinas"))
            machines = (result.get("result") or {}).get("machines") or []
            return json.dumps({"success": True, "machines": machines}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"success": False, "error": str(exc)}, ensure_ascii=False)
    bridge_action = "desktop_screenshot" if action == "screenshot" else action
    forwarded = {key: value for key, value in args.items() if key not in {"action", "machine"}}
    timeout_s = 345.0 if action == "run_command" else 120.0
    payload = {"action": bridge_action, "args": forwarded, "machine": machine}
    try:
        result = _call_bridge(payload, timeout_s=timeout_s)
    except Exception as exc:
        return json.dumps({"success": False, "error": str(exc)}, ensure_ascii=False)
    if not isinstance(result, dict) or not result.get("ok"):
        error = str((result or {}).get("error") or "o Desktop Bridge não concluiu a tarefa") if isinstance(result, dict) else "resposta inválida do Desktop Bridge"
        return json.dumps({"success": False, "error": error}, ensure_ascii=False)
    value = result.get("result")
    if action in {"screenshot", "browser_screenshot"} and isinstance(value, str) and value:
        try:
            path = _save_image(value)
            label = "com a tela do computador" if action == "screenshot" else "com a tela do navegador"
            return f"MEDIA:{path}\n\nCaptura feita {label} pelo Desktop Bridge."
        except Exception as exc:
            return json.dumps({"success": False, "error": f"não consegui salvar a captura: {exc}"}, ensure_ascii=False)
    if isinstance(value, str):
        return value
    return json.dumps({"success": True, "result": value}, ensure_ascii=False)


def register_desktop_bridge(registry: Any) -> None:
    registry.register(
        "desktop",
        toolset=TOOLSET,
        schema={
            "name": "desktop",
            "description": (
                "Controla o computador do próprio usuário pelo Jhow Desktop Bridge (uma máquina conectada à conta). "
                "Use action='machines' primeiro para ver as máquinas e seus ids/nomes. "
                "Depois: list_dir e search_files para procurar arquivos (ex.: Downloads), read_file/write_file, "
                "run_command para executar um comando, screenshot para capturar a tela, e browser_* para controlar o "
                "Chrome gerenciado da máquina. Sempre informe machine quando houver mais de uma. "
                "O Desktop Bridge precisa estar instalado e conectado na máquina; não invente acesso a arquivos locais."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": [
                            "machines", "info", "list_dir", "search_files", "read_file", "write_file",
                            "run_command", "screenshot", "browser_open", "browser_text", "browser_screenshot",
                            "browser_click", "browser_type", "browser_key", "browser_scroll",
                        ],
                        "description": "Ação a executar no computador conectado.",
                    },
                    "machine": {"type": "string", "description": "Id ou nome da máquina (vem de action='machines'). Omita se houver só uma."},
                    "path": {"type": "string", "description": "Caminho de arquivo/pasta. Pode usar ~/Downloads."},
                    "pattern": {"type": "string", "description": "Padrão de nome para search_files, ex.: *.pdf."},
                    "depth": {"type": "integer", "description": "Profundidade máxima da busca (padrão 6)."},
                    "max_results": {"type": "integer", "description": "Máximo de resultados da busca (padrão 100)."},
                    "max_bytes": {"type": "integer", "description": "Máximo de bytes lidos por read_file."},
                    "content": {"type": "string", "description": "Conteúdo para write_file."},
                    "append": {"type": "boolean", "description": "Se true, acrescenta ao final em write_file."},
                    "command": {"type": "string", "description": "Comando para run_command."},
                    "timeout": {"type": "integer", "description": "Timeout em segundos para run_command (máx. 300)."},
                    "cwd": {"type": "string", "description": "Pasta de trabalho para run_command."},
                    "url": {"type": "string", "description": "URL para browser_open."},
                    "selector": {"type": "string", "description": "Seletor CSS para browser_click/browser_type."},
                    "text": {"type": "string", "description": "Texto para browser_click/browser_type."},
                    "key": {"type": "string", "description": "Tecla para browser_key: Enter/Tab/Escape/Backspace."},
                    "dy": {"type": "number", "description": "Pixels para browser_scroll."},
                },
                "required": ["action"],
            },
        },
        handler=desktop_handler,
        always_loaded=True,
    )


__all__ = ["desktop_handler", "register_desktop_bridge"]
