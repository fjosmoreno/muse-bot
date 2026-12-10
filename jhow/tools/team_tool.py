"""Ferramentas nativas das tarefas de equipe entre máquinas."""

from __future__ import annotations

import base64
import json
from typing import Any

TOOLSET = "team"

CREATE_SCHEMA = {
    "name": "team_task_create",
    "description": "Cria uma tarefa de equipe com uma fase para cada máquina (mac, desktop, lovon).",
    "parameters": {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "brief": {"type": "string", "description": "Objetivo e critérios de entrega."},
            "phases": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "machine": {"type": "string", "description": "id ou nome próprio da máquina."},
                        "title": {"type": "string"},
                        "instruction": {"type": "string"},
                    },
                    "required": ["machine", "title", "instruction"],
                },
            },
        },
        "required": ["title", "brief", "phases"],
    },
}

UPDATE_SCHEMA = {
    "name": "team_task_update",
    "description": "Atualiza o status e os achados de uma fase da tarefa de equipe.",
    "parameters": {
        "type": "object",
        "properties": {
            "task_id": {"type": "string"},
            "phase": {"type": "integer", "description": "Índice da fase (0 = primeira)."},
            "status": {"type": "string", "enum": ["pending", "running", "done", "error"]},
            "findings": {"type": "array", "items": {"type": "string"}},
            "source": {"type": "string"},
        },
        "required": ["task_id", "phase", "status"],
    },
}

READ_SCHEMA = {
    "name": "team_task_read",
    "description": "Lê uma tarefa de equipe pelo id ou a mais recente, com fases e status.",
    "parameters": {
        "type": "object",
        "properties": {"task_id": {"type": "string"}},
    },
}

FINISH_SCHEMA = {
    "name": "team_task_finish",
    "description": "Fecha a tarefa com o relatório final e entrega o arquivo no Desktop das máquinas.",
    "parameters": {
        "type": "object",
        "properties": {
            "task_id": {"type": "string"},
            "final_report": {"type": "string"},
        },
        "required": ["task_id", "final_report"],
    },
}


def create_handler(args: dict[str, Any], **_: Any) -> str:
    from companion.modules import team_tasks

    task = team_tasks.create(
        str(args.get("title") or ""),
        str(args.get("brief") or ""),
        args.get("phases") or [],
    )
    return json.dumps({"ok": True, "task": task}, ensure_ascii=False)


def update_handler(args: dict[str, Any], **_: Any) -> str:
    from companion.modules import team_tasks

    task = team_tasks.update(
        str(args.get("task_id") or ""),
        int(args.get("phase") or 0),
        str(args.get("status") or "done"),
        args.get("findings"),
        str(args.get("source") or ""),
    )
    return json.dumps({"ok": True, "task": task}, ensure_ascii=False)


def read_handler(args: dict[str, Any], **_: Any) -> str:
    from companion.modules import team_tasks

    task = team_tasks.get(str(args.get("task_id") or ""))
    return json.dumps({"ok": bool(task), "task": task}, ensure_ascii=False)


def finish_handler(args: dict[str, Any], **_: Any) -> str:
    from companion.modules import team_tasks
    from jhow.tools.remote_shell_tool import remote_shell_handler

    task_id = str(args.get("task_id") or "")
    report = str(args.get("final_report") or "")
    task = team_tasks.finish(task_id, report)
    path = team_tasks.report_path(task_id)
    path.write_text(report, encoding="utf-8")
    delivered = [str(path)]
    payload = base64.b64encode(report.encode("utf-8")).decode()
    for machine in ("desktop", "lovon"):
        cmd = (
            "$p = Join-Path ([Environment]::GetFolderPath('Desktop')) f'relatorio-equipe-{task_id}.md'; "
            f"[IO.File]::WriteAllBytes($p, [Convert]::FromBase64String('{payload}')); "
            "Write-Output $p"
        )
        try:
            raw = remote_shell_handler({"machine": machine, "command": cmd})
            data = json.loads(raw)
            if data.get("success"):
                delivered.append(data.get("stdout", "").strip())
        except Exception:
            continue
    team_tasks.set_delivered(task_id, delivered)
    return json.dumps({"ok": True, "task": task, "delivered": delivered}, ensure_ascii=False)


def register_team_tools(registry) -> None:
    for name, schema, handler in (
        ("team_task_create", CREATE_SCHEMA, create_handler),
        ("team_task_update", UPDATE_SCHEMA, update_handler),
        ("team_task_read", READ_SCHEMA, read_handler),
        ("team_task_finish", FINISH_SCHEMA, finish_handler),
    ):
        registry.register(
            name,
            toolset=TOOLSET,
            schema=schema,
            handler=handler,
            always_loaded=True,
        )


__all__ = ["register_team_tools"]
