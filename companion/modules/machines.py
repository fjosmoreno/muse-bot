"""Nomes próprios das máquinas conectadas (mac, desktop, lovon)."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

from .paths import get_webui_dir

IDS = ("mac", "desktop", "lovon")
DEFAULTS = {"mac": "Mac", "desktop": "Desktop", "lovon": "Lovon"}


def _path() -> Path:
    return get_webui_dir() / "machines.json"


def _norm(value: str) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(text.casefold().split())


def registry() -> dict[str, str]:
    data = dict(DEFAULTS)
    path = _path()
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for mid in IDS:
                    name = str(raw.get(mid) or "").strip()
                    if name:
                        data[mid] = name
        except Exception:
            pass
    return data


def display(machine: str) -> str:
    names = registry()
    return names.get(str(machine), str(machine))


def resolve(value: str) -> str | None:
    wanted = _norm(value)
    if not wanted:
        return None
    for mid, name in registry().items():
        if wanted in (_norm(mid), _norm(name)):
            return mid
    return None


def rename(target: str, new_name: str) -> dict[str, str]:
    mid = resolve(target)
    if mid is None:
        raise ValueError("máquina não encontrada")
    name = " ".join(str(new_name or "").strip().split())
    if not name or len(name) > 40:
        raise ValueError("nome inválido")
    names = registry()
    for other, current in names.items():
        if other != mid and _norm(current) == _norm(name):
            raise ValueError(f"o nome {name!r} já é usado por {current!r}")
    names[mid] = name
    path = _path()
    path.write_text(json.dumps(names, ensure_ascii=False, indent=2), encoding="utf-8")
    return names
