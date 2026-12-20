"""Native tool: command the tester's Windows browser through the local Jhow Agent.

The agent connects outbound to the portal; the tenant's JHOW only holds a per-tenant
bridge key and can command its own agent. No tenant can address another user's PC.
"""
from __future__ import annotations

import base64
import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

TOOLSET = "browser"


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


def local_browser_handler(args: dict[str, Any], **_: Any) -> str:
    action = str(args.get("action") or "").strip().lower()
    if action not in {"open", "text", "screenshot", "click", "type", "key", "scroll"}:
        return json.dumps({"success": False, "error": "ação inválida"}, ensure_ascii=False)
    key = _bridge_key()
    if not key:
        return json.dumps({"success": False, "error": "agente do PC não configurado neste tenant"}, ensure_ascii=False)
    payload = {"action": action, "args": {k: v for k, v in args.items() if k != "action"}}
    try:
        with httpx.Client(timeout=65, trust_env=False) as client:
            resp = client.post(_bridge_url(), json=payload, headers={"x-jhow-agent-key": key})
    except Exception as exc:
        return json.dumps({"success": False, "error": f"agente indisponível: {type(exc).__name__}"}, ensure_ascii=False)
    if resp.status_code != 200:
        try:
            detail = resp.json().get("error")
        except Exception:
            detail = resp.text[:200]
        return json.dumps({"success": False, "error": str(detail or resp.status_code)}, ensure_ascii=False)
    try:
        result = resp.json()
    except Exception:
        return json.dumps({"success": False, "error": "resposta inválida do agente"}, ensure_ascii=False)
    if not result.get("ok", False):
        return json.dumps({"success": False, "error": str(result.get("error") or "falha no agente")}, ensure_ascii=False)
    value = result.get("result")
    if action == "screenshot" and isinstance(value, str) and value:
        try:
            data = base64.b64decode(value)
            path = _media_dir() / f"agent-{uuid.uuid4().hex[:12]}.png"
            try:
                from companion.modules.storage_guard import check_write
                quota_error = check_write(path, len(data))
            except Exception:
                quota_error = None
            if quota_error:
                return json.dumps({"success": False, "error": quota_error}, ensure_ascii=False)
            path.write_bytes(data)
            return f"MEDIA:{path}\n\nScreenshot do navegador do PC."
        except Exception as exc:
            return json.dumps({"success": False, "error": f"não consegui salvar o screenshot: {exc}"}, ensure_ascii=False)
    if isinstance(value, str):
        return value
    return json.dumps({"success": True, "result": value}, ensure_ascii=False)


def register_local_browser(registry: Any) -> None:
    registry.register(
        "local_browser",
        toolset=TOOLSET,
        schema={
            "name": "local_browser",
            "description": (
                "Controla o navegador do PC do próprio usuário pelo Jhow Agent instalado nele. "
                "Use para abrir/ler/clicar/digitar/rolar; screenshot devolve a imagem da página."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["open", "text", "screenshot", "click", "type", "key", "scroll"],
                        "description": "open/text/screenshot/click/type/key/scroll.",
                    },
                    "url": {"type": "string", "description": "URL para open."},
                    "selector": {"type": "string", "description": "Seletor CSS para click/type."},
                    "text": {"type": "string", "description": "Texto para click/type."},
                    "key": {"type": "string", "description": "Enter/Tab/Escape/Backspace para key."},
                    "dy": {"type": "number", "description": "Pixels para scroll."},
                },
                "required": ["action"],
            },
        },
        handler=local_browser_handler,
        always_loaded=True,
    )


__all__ = ["register_local_browser", "local_browser_handler"]
