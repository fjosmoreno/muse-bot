"""Side-effect-free path resolution and ContextVar home isolation for JHOW BOT.

O app nasceu como Muse Bot: uma instalação antiga ainda tem ``muse-home/``, ``MUSE_HOME`` e
``muse.db``. Aqui os nomes novos mandam, os antigos continuam valendo como reserva, e o primeiro
uso renomeia a pasta e o banco no lugar (mesmo volume, sem cópia e sem perder dados).
"""

from __future__ import annotations

import contextlib
import os
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from pathlib import Path
from typing import Literal

EngineName = Literal["native"]
_UNSET = object()
_JHOW_HOME_CTX: ContextVar[Path | object] = ContextVar("_JHOW_HOME_CTX", default=_UNSET)
# Nomes da época em que o produto se chamava Muse Bot: aceitos, nunca preferidos.
_LEGACY_HOME_ENVS = ("MUSE_HOME", "HERMES_HOME")
_LEGACY_HOME_DIRS = ("muse-home", "hermes-home")
_LEGACY_DB_NAME = "muse.db"


def _expand_home_path(raw: Path | str) -> Path:
    return Path(os.path.expanduser(os.path.expandvars(str(raw).strip())))


def get_repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def has_jhow_home_override() -> bool:
    return _JHOW_HOME_CTX.get() is not _UNSET


def bind_jhow_home(path: Path | str | None) -> Token:
    if path is None or (isinstance(path, str) and not path.strip()):
        return _JHOW_HOME_CTX.set(_UNSET)
    return _JHOW_HOME_CTX.set(_expand_home_path(path))


def reset_jhow_home(token: Token) -> None:
    _JHOW_HOME_CTX.reset(token)


@contextmanager
def jhow_home_override(path: Path | str) -> Iterator[Path]:
    token = bind_jhow_home(path)
    try:
        yield get_jhow_home()
    finally:
        reset_jhow_home(token)


def get_jhow_home() -> Path:
    """Resolve the active JHOW BOT home directory with NO filesystem write side effects."""
    ctx_val = _JHOW_HOME_CTX.get()
    if isinstance(ctx_val, Path):
        return ctx_val
    for env_key in ("JHOW_HOME", *_LEGACY_HOME_ENVS):
        if env_val := os.environ.get(env_key, "").strip():
            return _expand_home_path(env_val)
    repo = get_repo_root()
    for name in ("jhow-home", *_LEGACY_HOME_DIRS):
        candidate = repo / name
        if candidate.exists():
            return candidate
    return repo / "jhow-home"


def _rename_legacy_home() -> None:
    """``muse-home/`` → ``jhow-home/``, once, when the new folder does not exist yet."""
    repo = get_repo_root()
    legacy, target = repo / _LEGACY_HOME_DIRS[0], repo / "jhow-home"
    if target.exists() or not legacy.is_dir():
        return
    with contextlib.suppress(OSError):
        legacy.rename(target)


def _rename_legacy_db(home: Path) -> None:
    """``muse.db`` → ``jhow.db`` (with its WAL/SHM), once, when the new file does not exist yet."""
    legacy, target = home / _LEGACY_DB_NAME, home / "jhow.db"
    if target.exists() or not legacy.is_file():
        return
    with contextlib.suppress(OSError):
        legacy.rename(target)
    for suffix in ("-wal", "-shm", "-journal"):
        old, new = home / f"{_LEGACY_DB_NAME}{suffix}", home / f"jhow.db{suffix}"
        if old.is_file() and not new.exists():
            with contextlib.suppress(OSError):
                old.rename(new)


def ensure_jhow_home() -> Path:
    if not has_jhow_home_override() and not any(os.environ.get(key) for key in ("JHOW_HOME", *_LEGACY_HOME_ENVS)):
        _rename_legacy_home()
    home = get_jhow_home()
    _rename_legacy_db(home)
    created = not home.exists()
    home.mkdir(parents=True, exist_ok=True)
    if created and os.name == "posix":
        with contextlib.suppress(OSError):
            os.chmod(home, 0o700)
    return home


def get_jhow_db_path(home: Path | None = None) -> Path:
    return (_expand_home_path(home) if home is not None else get_jhow_home()) / "jhow.db"


def get_legacy_state_db_path(home: Path | None = None) -> Path:
    return (_expand_home_path(home) if home is not None else get_jhow_home()) / "state.db"


def get_config_path(home: Path | None = None) -> Path:
    return (_expand_home_path(home) if home is not None else get_jhow_home()) / "config.yaml"


def get_env_path(home: Path | None = None) -> Path:
    return (_expand_home_path(home) if home is not None else get_jhow_home()) / ".env"


def active_engine_name() -> EngineName:
    return "native"


__all__ = [
    "EngineName", "_JHOW_HOME_CTX", "active_engine_name", "bind_jhow_home", "ensure_jhow_home",
    "get_config_path", "get_env_path", "get_legacy_state_db_path", "get_jhow_db_path",
    "get_jhow_home", "get_repo_root", "has_jhow_home_override", "jhow_home_override", "reset_jhow_home",
]
