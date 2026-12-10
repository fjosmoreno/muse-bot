"""Ferramentas para listar e renomear as máquinas."""

from __future__ import annotations

import json
from typing import Any

TOOLSET = "team"

MACHINES_SCHEMA = {
    "name": "machine_list",
    "description": "Lista as máquinas conectadas com seus nomes próprios.",
    "parameters": {"type": "object", "properties": {}},
}

RENAME_SCHEMA = {
    "name": "machine_rename",
    "description": "Dá um nome próprio a uma máquina (mac, desktop ou lovon, ou o nome atual).",
    "parameters": {
        "type": "object",
        "properties": {
            "machine": {"type": "string", "description": "id ou nome atual da máquina."},
            "name": {"type": "string", "description": "novo nome próprio."},
        },
        "required": ["machine", "name"],
    },
}


def machines_handler(args: dict[str, Any], **_: Any) -> str:
    from companion.modules import machines

    return json.dumps({"ok": True, "machines": machines.registry()}, ensure_ascii=False)


def rename_handler(args: dict[str, Any], **_: Any) -> str:
    from companion.modules import machines

    try:
        names = machines.rename(str(args.get("machine") or ""), str(args.get("name") or ""))
        return json.dumps({"ok": True, "machines": names}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)


def register_machine_tools(registry) -> None:
    registry.register("machine_list", toolset=TOOLSET, schema=MACHINES_SCHEMA, handler=machines_handler, always_loaded=True)
    registry.register("machine_rename", toolset=TOOLSET, schema=RENAME_SCHEMA, handler=rename_handler, always_loaded=True)


__all__ = ["register_machine_tools"]
