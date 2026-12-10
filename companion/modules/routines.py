"""Things the companion does on its own: the daily brief and check-ins (ported from nanobot).

Both are ordinary Hermes scheduled jobs delivered into the companion chat, so
they also show in the 任务 page with every other scheduled task. The brief runs
once a day at the user's chosen time; check-ins run a few times during the day
(never at night) and stay silent unless something is worth saying — Hermes
drops a job's reply when it is ``[SILENT]``.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any, Optional

from .companion_state import read_companion_state
from .fs_atomic import atomic_write_json
from .paths import get_webui_dir

BRIEF_JOB_NAME = "Resumo diário"
# Nomes usados antes da tradução: jobs antigos são adotados, não duplicados.
_LEGACY_BRIEF_NAMES = ("每日早报",)
BRIEF_PROMPT = (
    "Envie ao usuário o resumo de hoje, em algumas mensagens curtas: a agenda do dia "
    "(se houver calendário conectado, consulte), os e-mails novos que merecem atenção "
    "(se houver e-mail conectado, veja e escolha só os importantes) e o que vale lembrar ou "
    "acompanhar hoje (busque na memória e nas conversas recentes: aniversários, prazos, "
    "compromissos). Se algum item não tiver conteúdo, pule; não invente. No fim, pode "
    "perguntar por onde o usuário quer começar hoje."
)
CHECKIN_JOB_NAME = "Acompanhamento diário"
_LEGACY_CHECKIN_NAMES = ("主动关心",)
DEFAULT_QUIET_START = 22
DEFAULT_QUIET_END = 9
DEFAULT_CHECKIN_INTERVAL_H = 3
ALLOWED_CHECKIN_INTERVALS = (2, 3, 4, 6)
# Every three hours from 9:00 to 21:00 in the user's timezone: quiet at night.
CHECKIN_SCHEDULE = "0 9,12,15,18,21 * * *"
_LOCK = threading.Lock()
SILENT = "[SILENT]"
CHECKIN_PROMPT = (
    "[Esta mensagem não vai direto para o usuário. Você está fazendo a checagem periódica de acompanhamento.]\n\n"
    "Relembre primeiro a sua memória sobre o usuário e, se precisar, use a busca de conversas para ver o que vocês falaram recentemente. "
    "Depois pense se há algo que valha a pena procurar o usuário agora, por exemplo:\n"
    "- aniversários, datas comemorativas, prazos, compromissos ou viagens nas próximas 24 horas\n"
    "- algo que o usuário disse querer fazer e ficou sem sequência, e que agora faz sentido retomar\n"
    "- algo que você prometeu ao usuário e ainda não concluiu\n\n"
    "Se houver, escreva direto a mensagem que será enviada ao usuário: no seu tom de sempre, curta, só o assunto mais importante, "
    "podendo perguntar se ele quer ajuda.\n"
    f"Se não houver nada realmente relevante, responda apenas {SILENT}.\n"
    "Não envie e-mails, não altere a agenda e não faça nenhuma ação externa; se precisar, apenas consulte calendário ou e-mail."
)
_TIME = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _deliver(chat_id: str) -> str:
    return f"companion:{chat_id}"


def _ours(name: str, chat_id: str, legacy: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    from jhow.cron.jobs import list_jobs

    names = {name, *legacy}
    return [job for job in list_jobs(include_disabled=True)
            if job.get("name") in names and job.get("deliver") == _deliver(chat_id)]


def _brief_time(job: Optional[dict[str, Any]]) -> Optional[str]:
    if job is None or job.get("enabled") is False:
        return None
    schedule = job.get("schedule")
    expr = schedule.get("expr") if isinstance(schedule, dict) else None
    parts = str(expr or "").split()
    if len(parts) != 5 or not (parts[0].isdigit() and parts[1].isdigit()):
        return None
    return f"{int(parts[1]):02d}:{int(parts[0]):02d}"


def _prefs_path() -> Path:
    return get_webui_dir() / "routines.json"


def _is_valid_hour(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, int) and 0 <= value <= 23


def _is_valid_interval(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, int) and value in ALLOWED_CHECKIN_INTERVALS


def _read_prefs() -> dict[str, int]:
    try:
        raw = json.loads(_prefs_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    qs = raw.get("quiet_start", DEFAULT_QUIET_START)
    qe = raw.get("quiet_end", DEFAULT_QUIET_END)
    iv = raw.get("checkin_interval_h", DEFAULT_CHECKIN_INTERVAL_H)
    return {
        "quiet_start": qs if _is_valid_hour(qs) else DEFAULT_QUIET_START,
        "quiet_end": qe if _is_valid_hour(qe) else DEFAULT_QUIET_END,
        "checkin_interval_h": iv if _is_valid_interval(iv) else DEFAULT_CHECKIN_INTERVAL_H,
    }


def _write_prefs(prefs: dict[str, int]) -> None:
    atomic_write_json(_prefs_path(), prefs)


def checkin_hours(quiet_start: int, quiet_end: int, interval_h: int) -> list[int]:
    """Compute sorted active hours (`0..23`) outside `[quiet_start, quiet_end)`, with daytime fallback."""
    if not _is_valid_hour(quiet_start) or not _is_valid_hour(quiet_end):
        raise ValueError("O horário de silêncio deve ficar entre 0 e 23")
    if not _is_valid_interval(interval_h):
        raise ValueError("O intervalo do acompanhamento só pode ser 2, 3, 4 ou 6 horas")
    if quiet_start == quiet_end:
        return [12]
    active_span = (quiet_start - quiet_end) % 24
    hours = sorted({(quiet_end + offset) % 24 for offset in range(0, active_span, interval_h)})
    return hours or [12]


def checkin_schedule(quiet_start: int, quiet_end: int, interval_h: int) -> str:
    """Build a valid 5-field cron expression for active check-in hours."""
    hours = checkin_hours(quiet_start, quiet_end, interval_h)
    return f"0 {','.join(str(h) for h in hours)} * * *"


def read_routines() -> dict[str, Any]:
    """``{"brief_time": "08:00" | None, "checkins": bool, "quiet_start": int, "quiet_end": int, "checkin_interval_h": int}``."""
    with _LOCK:
        prefs = _read_prefs()
    chat_id = read_companion_state().get("chat_id")
    if not chat_id:
        return {"brief_time": None, "checkins": False, **prefs}
    briefs = _ours(BRIEF_JOB_NAME, chat_id, _LEGACY_BRIEF_NAMES)
    checkins = _ours(CHECKIN_JOB_NAME, chat_id, _LEGACY_CHECKIN_NAMES)
    return {
        "brief_time": _brief_time(briefs[0] if briefs else None),
        "checkins": any(j.get("enabled", True) is not False for j in checkins),
        **prefs,
    }


def update_routines(changes: dict[str, Any]) -> dict[str, Any]:
    """Apply ``brief_time``, ``checkins``, ``quiet_start``, ``quiet_end``, and/or ``checkin_interval_h``."""
    allowed = {"brief_time", "checkins", "quiet_start", "quiet_end", "checkin_interval_h"}
    unknown = set(changes) - allowed
    if unknown:
        raise ValueError(f"Campo de rotina não suportado: {', '.join(sorted(unknown))}")
    chat_id = read_companion_state().get("chat_id")
    if not chat_id:
        raise ValueError("A conversa principal ainda não está pronta")
    if "brief_time" in changes:
        at = changes["brief_time"]
        if at is not None and (not isinstance(at, str) or not _TIME.match(at)):
            raise ValueError("Horário do resumo diário inválido (use HH:MM)")
    if "checkins" in changes and not isinstance(changes["checkins"], bool):
        raise ValueError("Formato do switch de acompanhamento inválido")
    if "quiet_start" in changes and not _is_valid_hour(changes["quiet_start"]):
        raise ValueError("O início do silêncio deve estar entre 0 e 23")
    if "quiet_end" in changes and not _is_valid_hour(changes["quiet_end"]):
        raise ValueError("O fim do silêncio deve estar entre 0 e 23")
    if "checkin_interval_h" in changes and not _is_valid_interval(changes["checkin_interval_h"]):
        raise ValueError("O intervalo do acompanhamento só pode ser 2, 3, 4 ou 6 horas")

    with _LOCK:
        prefs = _read_prefs()
        prefs_changed = False
        for key in ("quiet_start", "quiet_end", "checkin_interval_h"):
            if key in changes and changes[key] != prefs[key]:
                prefs[key] = int(changes[key])
                prefs_changed = True
        if prefs_changed:
            _write_prefs(prefs)

    if "brief_time" in changes:
        at = changes["brief_time"]
        _replace(BRIEF_JOB_NAME, chat_id, None if at is None else _daily(at), BRIEF_PROMPT, _LEGACY_BRIEF_NAMES)

    existing_checkins = _ours(CHECKIN_JOB_NAME, chat_id, _LEGACY_CHECKIN_NAMES)
    was_on = any(j.get("enabled", True) is not False for j in existing_checkins)
    want_on = changes["checkins"] if "checkins" in changes else was_on
    schedule = checkin_schedule(prefs["quiet_start"], prefs["quiet_end"], prefs["checkin_interval_h"])
    raw_sched = existing_checkins[0].get("schedule") if len(existing_checkins) == 1 else None
    current_expr = (
        raw_sched.get("expr")
        if isinstance(raw_sched, dict)
        else (raw_sched if isinstance(raw_sched, str) else None)
    )
    if want_on and (not was_on or current_expr != schedule):
        _replace(CHECKIN_JOB_NAME, chat_id, schedule, CHECKIN_PROMPT, _LEGACY_CHECKIN_NAMES)
    elif not want_on and existing_checkins:
        _replace(CHECKIN_JOB_NAME, chat_id, None, CHECKIN_PROMPT, _LEGACY_CHECKIN_NAMES)
    return read_routines()


def _daily(at: str) -> str:
    hour, minute = (int(part) for part in at.split(":"))
    return f"{minute} {hour} * * *"


def _replace(name: str, chat_id: str, schedule: Optional[str], prompt: str,
             legacy: tuple[str, ...] = ()) -> None:
    from jhow.cron.jobs import create_job, remove_job, update_job

    existing = _ours(name, chat_id, legacy)
    if schedule is None:
        for job in existing:
            remove_job(job["id"])
        return
    if len(existing) == 1:
        update_job(existing[0]["id"], {"schedule": schedule, "prompt": prompt, "enabled": True, "name": name})
        return
    for job in existing:
        remove_job(job["id"])
    # attach_to_session: the reply also lands in the chat's history, so the companion
    # remembers what it said when the user answers.
    create_job(prompt=prompt, schedule=schedule, name=name, deliver=_deliver(chat_id), attach_to_session=True,
               failure_deliver="local")


def source_for_job(job_id: Optional[str]) -> Optional[dict[str, str]]:
    """How the app labels a message a scheduled job sent (动态 and push use it)."""
    if not job_id:
        return None
    try:
        from jhow.cron.jobs import get_job

        job = get_job(str(job_id)) or {}
    except Exception:
        job = {}
    name = str(job.get("name") or "定时任务")
    return {"kind": "checkin" if name == CHECKIN_JOB_NAME else "cron", "label": name}
