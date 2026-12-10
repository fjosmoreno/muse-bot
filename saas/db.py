"""Contas, sessões e clientes (tenants) em SQLite — o banco da porta de entrada, não das conversas."""

from __future__ import annotations

import contextlib
import hashlib
import secrets
import sqlite3
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL DEFAULT '',
  picture TEXT NOT NULL DEFAULT '',
  google_sub TEXT UNIQUE,
  plan TEXT NOT NULL DEFAULT 'free',
  created_at REAL NOT NULL,
  last_login_at REAL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at REAL NOT NULL,
  expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS oauth_states (
  state TEXT PRIMARY KEY,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tenants (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  slug TEXT NOT NULL UNIQUE,
  owner_email TEXT NOT NULL,
  plan TEXT NOT NULL DEFAULT 'creator',
  status TEXT NOT NULL DEFAULT 'pending',
  url TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  notes TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS google_links (
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  scopes TEXT NOT NULL DEFAULT '',
  connected_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at REAL NOT NULL,
  kind TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_tenants_email ON tenants(owner_email);
"""


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Store:
    """Database handles are per call: the server is small and this keeps threads simple."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._open() as conn:
            conn.executescript(SCHEMA)

    @contextlib.contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        """One connection per operation, always closed: the file is shared by several threads."""
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------------ users

    def upsert_user(self, *, email: str, name: str, picture: str, google_sub: str) -> dict[str, Any]:
        email = email.strip().lower()
        now = time.time()
        with self._lock, self._open() as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if row is None:
                cur = conn.execute(
                    "INSERT INTO users (email, name, picture, google_sub, created_at, last_login_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (email, name, picture, google_sub, now, now),
                )
                user_id = int(cur.lastrowid)
            else:
                user_id = int(row["id"])
                conn.execute(
                    "UPDATE users SET name = ?, picture = ?, google_sub = COALESCE(google_sub, ?), "
                    "last_login_at = ? WHERE id = ?",
                    (name or row["name"], picture or row["picture"], google_sub, now, user_id),
                )
            return dict(conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())

    def user_by_email(self, email: str) -> Optional[dict[str, Any]]:
        with self._open() as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
        return dict(row) if row else None

    def set_plan(self, user_id: int, plan: str) -> None:
        with self._lock, self._open() as conn:
            conn.execute("UPDATE users SET plan = ? WHERE id = ?", (plan, user_id))

    def list_users(self) -> list[dict[str, Any]]:
        with self._open() as conn:
            rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
        return [dict(row) for row in rows]

    # --------------------------------------------------------------- sessions

    def create_session(self, user_id: int, days: int) -> str:
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock, self._open() as conn:
            conn.execute(
                "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (_hash(token), user_id, now, now + days * 86400),
            )
        return token

    def session_user(self, token: str) -> Optional[dict[str, Any]]:
        if not token:
            return None
        with self._open() as conn:
            row = conn.execute(
                "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
                "WHERE s.token_hash = ? AND s.expires_at > ?",
                (_hash(token), time.time()),
            ).fetchone()
        return dict(row) if row else None

    def delete_session(self, token: str) -> None:
        with self._lock, self._open() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash(token),))

    # ----------------------------------------------------------- oauth state

    def new_oauth_state(self) -> str:
        state = secrets.token_urlsafe(24)
        with self._lock, self._open() as conn:
            conn.execute("DELETE FROM oauth_states WHERE created_at < ?", (time.time() - 3600,))
            conn.execute("INSERT INTO oauth_states (state, created_at) VALUES (?, ?)", (state, time.time()))
        return state

    def consume_oauth_state(self, state: str, ttl_s: int) -> bool:
        if not state:
            return False
        with self._lock, self._open() as conn:
            cur = conn.execute("DELETE FROM oauth_states WHERE state = ?", (state,))
            return cur.rowcount == 1

    # --------------------------------------------------------------- tenants

    def create_tenant(self, *, slug: str, owner_email: str, plan: str, url: str, notes: str = "") -> dict[str, Any]:
        now = time.time()
        with self._lock, self._open() as conn:
            cur = conn.execute(
                "INSERT INTO tenants (slug, owner_email, plan, status, url, created_at, updated_at, notes) "
                "VALUES (?, ?, ?, 'pending', ?, ?, ?, ?)",
                (slug, owner_email.strip().lower(), plan, url, now, now, notes),
            )
            row = conn.execute("SELECT * FROM tenants WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)

    def tenants(self) -> list[dict[str, Any]]:
        with self._open() as conn:
            rows = conn.execute("SELECT * FROM tenants ORDER BY created_at DESC").fetchall()
        return [dict(row) for row in rows]

    def tenant_for_email(self, email: str) -> Optional[dict[str, Any]]:
        with self._open() as conn:
            row = conn.execute(
                "SELECT * FROM tenants WHERE lower(owner_email) = ? ORDER BY created_at DESC LIMIT 1",
                (email.strip().lower(),),
            ).fetchone()
        return dict(row) if row else None

    def set_tenant_status(self, tenant_id: int, status: str) -> None:
        with self._lock, self._open() as conn:
            conn.execute("UPDATE tenants SET status = ?, updated_at = ? WHERE id = ?", (status, time.time(), tenant_id))

    def slug_taken(self, slug: str) -> bool:
        with self._open() as conn:
            return conn.execute("SELECT 1 FROM tenants WHERE slug = ?", (slug,)).fetchone() is not None

    # ---------------------------------------------------------------- events

    def log(self, kind: str, detail: str = "") -> None:
        with self._lock, self._open() as conn:
            conn.execute("INSERT INTO events (at, kind, detail) VALUES (?, ?, ?)", (time.time(), kind, detail))

    def recent_events(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._open() as conn:
            rows = conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(row) for row in rows]
