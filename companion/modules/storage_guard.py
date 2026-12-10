"""Per-tenant storage accounting and soft quota guards.

Generated content (HTML, images, videos, projects) is counted separately from
runtime caches and browser profiles.  Quotas are deliberately generous and can
be set per tenant with ``JHOW_STORAGE_QUOTA_MB``; ``0`` disables the guard.
Nothing here deletes user files.
"""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path
from typing import Any

CONTENT_DIRS = (
    "media", "companion/media", "companion/创意", "companion/creations",
    "companion/projects", "projects", "outputs", "artifacts", "cron/output",
)
CACHE_DIRS = (".cache", "companion/mcp", "companion/transcripts")
_CACHE: dict[str, tuple[float, int, int]] = {}
_TTL = 20.0


def data_home() -> Path:
    raw = os.environ.get("JHOW_DATA_HOME") or os.environ.get("JHOW_HOME") or os.environ.get("HOME") or "."
    return Path(raw)


def quota_bytes() -> int:
    try:
        mb = int(os.environ.get("JHOW_STORAGE_QUOTA_MB", "4096"))
    except ValueError:
        mb = 4096
    return max(0, mb) * 1024 * 1024


def _tree_bytes(root: Path) -> int:
    total = 0
    if not root.is_dir():
        return 0
    for dirpath, _, files in os.walk(root):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(dirpath, name))
            except OSError:
                pass
    return total


def usage(home: Path | None = None, *, refresh: bool = False) -> dict[str, Any]:
    home = (home or data_home()).resolve()
    key = str(home)
    now = time.monotonic()
    if not refresh and key in _CACHE and now - _CACHE[key][0] < _TTL:
        content, cache = _CACHE[key][1], _CACHE[key][2]
    else:
        content = sum(_tree_bytes(home / rel) for rel in CONTENT_DIRS)
        cache = sum(_tree_bytes(home / rel) for rel in CACHE_DIRS)
        _CACHE[key] = (now, content, cache)
    quota = quota_bytes()
    return {
        "home": str(home),
        "content_bytes": content,
        "cache_bytes": cache,
        "quota_bytes": quota,
        "content_mb": round(content / 1024 / 1024, 2),
        "cache_mb": round(cache / 1024 / 1024, 2),
        "quota_mb": round(quota / 1024 / 1024, 2) if quota else 0,
        "used_pct": round((content / quota) * 100, 1) if quota else 0,
    }


def check_write(path: Path, extra_bytes: int) -> str | None:
    """Return a friendly error when a generated file would exceed the quota."""
    quota = quota_bytes()
    if quota <= 0:
        return None
    home = data_home().resolve()
    try:
        path.resolve().relative_to(home)
    except ValueError:
        return None  # tool may write outside the tenant home; not our quota
    info = usage(home)
    try:
        free = shutil.disk_usage(str(home)).free
    except OSError:
        free = 0
    if free and free - max(0, int(extra_bytes)) < 2 * 1024 * 1024 * 1024:
        return "O servidor está com menos de 2 GB livres; a gravação foi bloqueada para não derrubar o JHOW."
    if info["content_bytes"] + max(0, int(extra_bytes)) <= quota:
        return None
    return (
        f"Limite de armazenamento do usuário atingido: "
        f"{info['content_mb']:.1f} MB usados de {info['quota_mb']:.0f} MB. "
        "Apague arquivos antigos ou peça aumento de quota."
    )
