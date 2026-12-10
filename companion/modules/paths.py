"""Where the companion keeps its own data: ``<JHOW_HOME>/companion``."""

from __future__ import annotations

from pathlib import Path


def get_webui_dir() -> Path:
    """Same name as nanobot's helper so ported modules keep their code unchanged."""
    from jhow.paths import get_jhow_home

    root = get_jhow_home() / "companion"
    root.mkdir(parents=True, exist_ok=True)
    return root
