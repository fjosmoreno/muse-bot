"""Tarefas de equipe: fases por máquina, status e entrega final."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

from .machines import display, resolve
from .paths import get_webui_dir

MACHINES = ("mac", "desktop", "lovon")


def _dir() -> Path:
    path = get_webui_dir() / "team"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _path() -> Path:
    return _dir() / "tasks.json"


def _read() -> list[dict[str, Any]]:
    path = _path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    return data if isinstance(data, list) else []


def _write(items: list[dict[str, Any]]) -> None:
    path = _path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def create(title: str, brief: str, phases: list[dict[str, Any]]) -> dict[str, Any]:
    items = _read()
    clean = []
    for i, phase in enumerate(phases or []):
        raw_machine = str(phase.get("machine") or "").strip()
        machine = resolve(raw_machine) or (raw_machine.lower() if raw_machine.lower() in MACHINES else "mac")
        clean.append(
            {
                "id": f"p{i + 1}",
                "machine": machine,
                "machine_name": display(machine),
                "title": str(phase.get("title") or f"Fase {i + 1}")[:200],
                "instruction": str(phase.get("instruction") or "")[:2000],
                "status": "pending",
                "findings": [],
                "source": "",
                "updated_at": None,
            }
        )
    if not clean:
        raise ValueError("a tarefa precisa de pelo menos uma fase")
    task = {
        "id": uuid.uuid4().hex[:10],
        "title": str(title or "Tarefa de equipe")[:200],
        "brief": str(brief or "")[:4000],
        "status": "running",
        "created_at": time.time(),
        "updated_at": time.time(),
        "phases": clean,
        "final_report": "",
        "delivered": [],
    }
    items.append(task)
    _write(items)
    return task


def get(task_id: str = "") -> dict[str, Any] | None:
    items = _read()
    if not task_id:
        return items[-1] if items else None
    for task in items:
        if task.get("id") == task_id:
            return task
    return None


def list_all() -> list[dict[str, Any]]:
    return _read()


def update(
    task_id: str,
    phase: int,
    status: str = "done",
    findings: Any = None,
    source: str = "",
) -> dict[str, Any]:
    items = _read()
    for task in items:
        if task.get("id") != task_id:
            continue
        phases = task.get("phases") or []
        if phase < 0 or phase >= len(phases):
            raise ValueError(f"fase inválida: {phase}")
        item = phases[phase]
        item["status"] = status if status in ("pending", "running", "done", "error") else "done"
        if findings is not None:
            item["findings"] = findings if isinstance(findings, (list, dict)) else str(findings)[:4000]
        if source:
            item["source"] = str(source)[:500]
        item["updated_at"] = time.time()
        task["updated_at"] = time.time()
        task["status"] = "done" if all(p.get("status") == "done" for p in phases) else "running"
        _write(items)
        return task
    raise ValueError("tarefa não encontrada")


def finish(task_id: str, final_report: str) -> dict[str, Any]:
    items = _read()
    for task in items:
        if task.get("id") == task_id:
            task["final_report"] = str(final_report or "")[:20000]
            task["status"] = "done"
            task["updated_at"] = time.time()
            _write(items)
            return task
    raise ValueError("tarefa não encontrada")


def report_path(task_id: str) -> Path:
    folder = _dir() / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{task_id}.md"


def set_delivered(task_id: str, paths: list[str]) -> None:
    items = _read()
    for task in items:
        if task.get("id") == task_id:
            task["delivered"] = paths
            task["updated_at"] = time.time()
            _write(items)
            return
