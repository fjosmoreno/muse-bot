"""Dossiê e watchlist do cuidado proativo do Jhow.

O ciclo proativo precisa de mais do que memória e boas intenções: ele deve ver
quais projetos e compromissos estão ativos, verificar o estado real deles, comparar
com a última checagem e decidir se há algo novo que mereça interromper o usuário.
Este módulo entrega duas ferramentas para esse ciclo:

- ``proactive_context``: retrato compacto de agora — metas ativas, conversas
  recentes (com últimos trechos), arquivos recentes, jobs próximos e a watchlist.
- ``proactive_watch``: mantém a watchlist persistente (nome, o que verificar,
  fonte, última checagem/resultado, próxima checagem e anotações).

Os dados ficam em ``<companion>/proactive.json``; nada sai do servidor.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .companion_state import read_companion_state
from .fs_atomic import atomic_write_json
from .paths import get_webui_dir

WATCH_LIMIT = 30
LOG_LIMIT = 100
TOOLSET = "companion"
_LOCK = threading.RLock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _state_path() -> Path:
    return get_webui_dir() / "proactive.json"


def _empty_state() -> dict[str, Any]:
    return {"version": 1, "watches": [], "log": [], "last_message": None}


def _normalise_state(raw: Any) -> dict[str, Any]:
    state = _empty_state()
    if not isinstance(raw, dict):
        return state
    watches = raw.get("watches")
    if isinstance(watches, list):
        state["watches"] = [w for w in watches if isinstance(w, dict)][:WATCH_LIMIT]
    log = raw.get("log")
    if isinstance(log, list):
        state["log"] = [entry for entry in log if isinstance(entry, dict)][-LOG_LIMIT:]
    last = raw.get("last_message")
    state["last_message"] = last if isinstance(last, dict) else None
    return state


def read_state() -> dict[str, Any]:
    path = _state_path()
    try:
        return _normalise_state(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return _empty_state()


def _write_state(state: dict[str, Any]) -> None:
    atomic_write_json(_state_path(), _normalise_state(state))


def _zone() -> Any:
    name = str(read_companion_state().get("timezone") or "").strip()
    try:
        return ZoneInfo(name) if name else timezone.utc
    except Exception:
        return timezone.utc


def _clip(value: Any, limit: int) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


# ── recent context ─────────────────────────────────────────────────────────────

def _recent_messages(db_path: Path, chat_id: str, *, limit: int = 4) -> list[dict[str, str]]:
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2) as conn:
            conn.row_factory = sqlite3.Row
            rows = list(conn.execute(
                "SELECT role, content FROM messages WHERE chat_id=? "
                "AND role IN ('user','assistant') AND content IS NOT NULL "
                "AND TRIM(content) != '' AND content != '[SILENT]' "
                "ORDER BY id DESC LIMIT ?",
                (chat_id, limit),
            ))
    except (sqlite3.Error, OSError, ValueError):
        return []
    out: list[dict[str, str]] = []
    for row in reversed(rows):
        text = str(row["content"] or "").strip()
        if not text or text.startswith("[Mensagem interna"):
            continue
        out.append({"role": str(row["role"]), "text": _clip(text, 460)})
    return out


def _recent_chats(main_chat: str) -> list[dict[str, Any]]:
    try:
        meta = json.loads((get_webui_dir() / "chats.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        meta = {}
    if not isinstance(meta, dict):
        meta = {}
    rows: list[tuple[str, str, dict[str, Any]]] = []
    for chat_id, chat in meta.items():
        if not isinstance(chat, dict) or str(chat_id).startswith("cron:") or chat.get("cron"):
            continue
        rows.append((str(chat.get("updated_at") or ""), str(chat_id), chat))
    rows.sort(reverse=True)
    chosen: list[tuple[str, dict[str, Any]]] = []
    if main_chat:
        main_meta = meta.get(main_chat) if isinstance(meta.get(main_chat), dict) else {}
        chosen.append((main_chat, main_meta))
    for _, chat_id, chat in rows:
        if chat_id == main_chat:
            continue
        chosen.append((chat_id, chat))
        if len(chosen) >= 6:
            break
    db = Path(get_webui_dir()).parent / "jhow.db"
    try:
        from jhow.paths import get_jhow_db_path

        db = get_jhow_db_path()
    except Exception:
        pass
    out: list[dict[str, Any]] = []
    for chat_id, chat in chosen[:6]:
        recent = _recent_messages(db, chat_id) if db.is_file() else []
        title = _clip(chat.get("title") or "", 140)
        preview = _clip(chat.get("preview") or "", 260)
        if not title and not preview and not recent:
            continue
        item: dict[str, Any] = {
            "chat_id": chat_id,
            "title": title or "Conversa",
            "updated_at": str(chat.get("updated_at") or ""),
            "preview": preview,
            "recent": recent,
        }
        if chat.get("helper"):
            item["helper"] = str(chat.get("helper"))
        out.append(item)
    return out


def _active_goals() -> list[dict[str, Any]]:
    try:
        from . import plans

        goals = plans._read()
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for goal in goals:
        if not isinstance(goal, dict) or goal.get("done") or goal.get("paused"):
            continue
        steps = []
        for step in (goal.get("steps") or [])[:10]:
            if not isinstance(step, dict) or not step.get("text"):
                continue
            steps.append({
                "text": _clip(step.get("text"), 160),
                "status": str(step.get("status") or "pending"),
                "note": _clip(step.get("note") or "", 200),
            })
        out.append({
            "id": str(goal.get("id") or ""),
            "title": _clip(goal.get("title"), 180),
            "due": goal.get("due"),
            "checkin": goal.get("checkin"),
            "steps": steps,
        })
    return out[:8]


def _upcoming_jobs() -> list[dict[str, Any]]:
    try:
        from jhow.cron.jobs import list_jobs

        jobs = list_jobs(include_disabled=False)
    except Exception:
        return []
    now = datetime.now(timezone.utc)
    horizon = now + timedelta(hours=48)
    out: list[tuple[datetime, dict[str, Any]]] = []
    for job in jobs:
        raw = job.get("next_run_at")
        if not raw:
            continue
        try:
            when = datetime.fromisoformat(str(raw))
        except ValueError:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if now <= when <= horizon:
            out.append((when, {
                "id": str(job.get("id") or ""),
                "name": _clip(job.get("name") or "", 140),
                "next_run_at": when.isoformat(timespec="seconds"),
            }))
    out.sort(key=lambda item: item[0])
    return [item for _, item in out[:8]]


def _recent_files() -> list[dict[str, Any]]:
    root = get_webui_dir() / "criacoes"
    if not root.is_dir():
        return []
    candidates: list[tuple[float, str, int]] = []
    seen = 0
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in {".history", "__pycache__", "node_modules"}]
        for name in files:
            seen += 1
            if seen > 5000:
                break
            path = Path(folder) / name
            try:
                stat = path.stat()
            except OSError:
                continue
            candidates.append((stat.st_mtime, path.relative_to(root).as_posix(), stat.st_size))
        if seen > 5000:
            break
    candidates.sort(reverse=True)
    return [
        {"name": _clip(name, 180), "modified_at": datetime.fromtimestamp(mtime, timezone.utc).isoformat(timespec="seconds"),
         "bytes": size}
        for mtime, name, size in candidates[:10]
    ]


def _context() -> dict[str, Any]:
    state = read_state()
    companion = read_companion_state()
    tz = _zone()
    now = datetime.now(tz)
    return {
        "now": now.isoformat(timespec="seconds"),
        "timezone": str(tz),
        "main_chat": str(companion.get("chat_id") or ""),
        "goals": _active_goals(),
        "recent_chats": _recent_chats(str(companion.get("chat_id") or "")),
        "upcoming_jobs": _upcoming_jobs(),
        "recent_files": _recent_files(),
        "watches": state["watches"],
        "recent_log": state["log"][-8:],
        "last_message": state.get("last_message"),
    }


# ── watchlist ──────────────────────────────────────────────────────────────────

def _find_watch(state: dict[str, Any], watch_id: str) -> dict[str, Any] | None:
    return next((w for w in state["watches"] if str(w.get("id")) == watch_id), None)


def _watch_tool(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action") or "list").strip().lower()
    if action in ("list", "get"):
        state = read_state()
        return {"success": True, "watches": state["watches"], "log": state["log"][-20:],
                "last_message": state.get("last_message")}
    if action == "record":
        text = _clip(args.get("summary") or args.get("text") or "", 2000)
        if not text:
            return {"success": False, "error": "summary is required"}
        at = _now_iso()
        with _LOCK:
            state = read_state()
            state["log"] = [*(state.get("log") or []), {"at": at, "kind": "record", "text": text}][-LOG_LIMIT:]
            if args.get("message"):
                state["last_message"] = {"at": at, "text": text}
            _write_state(state)
        return {"success": True, "at": at}
    if action == "add":
        name = _clip(args.get("name"), 180)
        check = _clip(args.get("check"), 1500)
        if not name or not check:
            return {"success": False, "error": "name and check are required"}
        with _LOCK:
            state = read_state()
            if len(state["watches"]) >= WATCH_LIMIT:
                return {"success": False, "error": "watchlist full"}
            watch = {
                "id": "w_" + uuid.uuid4().hex[:10],
                "name": name,
                "check": check,
                "source": _clip(args.get("source") or "", 1000),
                "cadence": _clip(args.get("cadence") or "every_check", 120),
                "next_check": _clip(args.get("next_check") or "", 80) or None,
                "last_checked": _clip(args.get("last_checked") or "", 80) or None,
                "last_result": _clip(args.get("last_result") or "", 2500) or None,
                "status": str(args.get("status") or "active"),
                "notes": _clip(args.get("notes") or "", 1000),
                "created_at": _now_iso(),
                "updated_at": _now_iso(),
            }
            state["watches"].append(watch)
            _write_state(state)
        return {"success": True, "watch": watch}
    watch_id = str(args.get("id") or "").strip()
    if not watch_id:
        return {"success": False, "error": "id is required"}
    with _LOCK:
        state = read_state()
        watch = _find_watch(state, watch_id)
        if action == "remove":
            if watch is None:
                return {"success": False, "error": "watch not found"}
            state["watches"] = [w for w in state["watches"] if str(w.get("id")) != watch_id]
            _write_state(state)
            return {"success": True, "removed": watch_id}
        if action != "update":
            return {"success": False, "error": f"unsupported action: {action}"}
        if watch is None:
            return {"success": False, "error": "watch not found"}
        fields = {
            "name": 180, "check": 1500, "source": 1000, "cadence": 120, "next_check": 80,
            "last_checked": 80, "last_result": 2500, "notes": 1000,
        }
        for key, limit in fields.items():
            if key in args:
                watch[key] = _clip(args[key], limit) or None
        if "status" in args:
            status = str(args.get("status") or "active").strip().lower()
            if status not in {"active", "paused", "done"}:
                return {"success": False, "error": "status must be active, paused or done"}
            watch["status"] = status
        if "last_result" in args and "last_checked" not in args:
            watch["last_checked"] = _now_iso()
        watch["updated_at"] = _now_iso()
        _write_state(state)
        return {"success": True, "watch": watch}


# ── tool handlers/schemas ──────────────────────────────────────────────────────

def handle_proactive_context(args: dict[str, Any], **_: Any) -> str:
    return json.dumps(_context(), ensure_ascii=False)


def handle_proactive_watch(args: dict[str, Any], **_: Any) -> str:
    return json.dumps(_watch_tool(args), ensure_ascii=False)


PROACTIVE_CONTEXT_SCHEMA = {
    "name": "proactive_context",
    "description": (
        "Retrato do que importa para o cuidado proativo agora: metas ativas, conversas recentes com "
        "últimos trechos, arquivos recentes, jobs próximos e a watchlist. Chame primeiro em cada "
        "checagem proativa e quando precisar decidir o que acompanhar."
    ),
    "parameters": {"type": "object", "properties": {}, "required": []},
}

PROACTIVE_WATCH_SCHEMA = {
    "name": "proactive_watch",
    "description": (
        "Mantém a watchlist proativa do usuário: projetos, páginas, preços, entregas e compromissos "
        "que o Jhow deve reconferir. Ações: list, add (name/check/source), update (id + last_result/"
        "last_checked/next_check/status/notes), remove e record (summary). Registre o que foi "
        "verificado para comparar na próxima checagem e evitar repetição."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["list", "add", "update", "remove", "record"]},
            "id": {"type": "string", "description": "id do watch para update/remove"},
            "name": {"type": "string", "description": "nome curto do acompanhamento"},
            "check": {"type": "string", "description": "o que verificar e por que importa"},
            "source": {"type": "string", "description": "URL, caminho, consulta de e-mail ou outra fonte"},
            "cadence": {"type": "string", "description": "quando reconferir (ex.: every_check, daily, before_deadline)"},
            "next_check": {"type": "string", "description": "próxima data/hora ISO, se houver"},
            "last_result": {"type": "string", "description": "resultado concreto da última verificação"},
            "last_checked": {"type": "string", "description": "data/hora ISO da verificação"},
            "status": {"type": "string", "enum": ["active", "paused", "done"]},
            "notes": {"type": "string"},
            "summary": {"type": "string", "description": "anotação para action=record"},
            "message": {"type": "boolean", "description": "em record, marcar como última mensagem proativa"},
        },
        "required": ["action"],
    },
}


def register_tools(ctx: Any) -> None:
    ctx.register_tool(
        name="proactive_context", toolset=TOOLSET, schema=PROACTIVE_CONTEXT_SCHEMA,
        handler=handle_proactive_context, description=PROACTIVE_CONTEXT_SCHEMA["description"], emoji="🧭",
        always_loaded=True,
    )
    ctx.register_tool(
        name="proactive_watch", toolset=TOOLSET, schema=PROACTIVE_WATCH_SCHEMA,
        handler=handle_proactive_watch, description=PROACTIVE_WATCH_SCHEMA["description"], emoji="👀",
        always_loaded=True,
    )


__all__ = [
    "read_state", "handle_proactive_context", "handle_proactive_watch", "register_tools",
]
