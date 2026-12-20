"""JHOW beta portal: one public URL, private tenant per account."""
from __future__ import annotations

import asyncio
import json
import hashlib
import html
import os
import pathlib
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlencode, urlparse

import httpx
import uvicorn
import websockets
from ruamel.yaml import YAML
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket

APP_DIR = Path(os.environ.get("JHOW_APP_DIR", "/opt/jhow/app"))
PORTAL_DIR = Path(os.environ.get("JHOW_PORTAL_DIR", "/opt/jhow/portal"))
DB_PATH = Path(os.environ.get("JHOW_PORTAL_DB", str(PORTAL_DIR / "portal.db")))
COOKIE = "jhow_session"
SESSION_DAYS = 30
PAIR_RE = re.compile(r"([A-Z0-9]{4}-[A-Z0-9]{4})")
GOOGLE_OAUTH_FILE = PORTAL_DIR / "google-oauth.json"
GOOGLE_REDIRECT_URI = "https://jhowbot.com.br/auth/google/callback"
GOOGLE_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.labels",
    "https://www.googleapis.com/auth/gmail.settings.basic",
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/tasks",
    "https://www.googleapis.com/auth/tasks.readonly",
]
sys.path.insert(0, str(APP_DIR))
try:
    from companion.modules import model_catalog
except Exception:  # pragma: no cover - portal still usable for custom providers
    model_catalog = None


def _secure_db_files() -> None:
    for suffix in ("", "-wal", "-shm"):
        try:
            os.chmod(Path(str(DB_PATH) + suffix), 0o600)
        except OSError:
            pass


class _PortalDB(sqlite3.Connection):
    """Commit/rollback on ``with`` and close the connection immediately after."""

    def __exit__(self, exc_type, exc, tb):  # type: ignore[no-untyped-def]
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            self.close()


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10, factory=_PortalDB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    _secure_db_files()
    return conn


def init_db() -> None:
    PORTAL_DIR.mkdir(parents=True, exist_ok=True)
    with _db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                email TEXT PRIMARY KEY,
                tenant TEXT NOT NULL,
                port INTEGER NOT NULL,
                home TEXT NOT NULL,
                salt TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                expires_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS invites (
                token TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                tenant TEXT NOT NULL,
                port INTEGER NOT NULL,
                home TEXT NOT NULL,
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                used_at REAL
            );
            CREATE TABLE IF NOT EXISTS login_tokens (
                token TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                expires_at REAL NOT NULL,
                used_at REAL
            );
            CREATE TABLE IF NOT EXISTS oauth_states (
                token TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                expires_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS agent_pairs (
                code TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                expires_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS agents (
                token TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                name TEXT NOT NULL DEFAULT 'Computador',
                created_at REAL NOT NULL,
                last_seen REAL NOT NULL,
                id TEXT,
                platform TEXT NOT NULL DEFAULT '',
                capabilities TEXT NOT NULL DEFAULT '[]',
                version TEXT NOT NULL DEFAULT ''
            );
            """
        )
        cols = {r[1] for r in conn.execute("PRAGMA table_info(users)")}
        if "role" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
        if "agent_bridge_key" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN agent_bridge_key TEXT")
        # Desktop Bridge: one user may own several paired machines. Older agents
        # keep their token and receive an id so they remain addressable.
        agent_cols = {r[1] for r in conn.execute("PRAGMA table_info(agents)")}
        for col, ddl in (
            ("id", "TEXT"),
            ("platform", "TEXT NOT NULL DEFAULT ''"),
            ("capabilities", "TEXT NOT NULL DEFAULT '[]'"),
            ("version", "TEXT NOT NULL DEFAULT ''"),
        ):
            if col not in agent_cols:
                conn.execute(f"ALTER TABLE agents ADD COLUMN {col} {ddl}")
        for agent_row in list(conn.execute("SELECT rowid, id FROM agents WHERE id IS NULL OR id=''")):
            conn.execute("UPDATE agents SET id=? WHERE rowid=?", (secrets.token_hex(8), agent_row[0]))
        # A per-tenant key lets that tenant's JHOW call the loopback bridge.
        for row in conn.execute("SELECT * FROM users"):
            key = row["agent_bridge_key"]
            if not key:
                key = secrets.token_urlsafe(32)
                conn.execute("UPDATE users SET agent_bridge_key=? WHERE email=?", (key, row["email"]))
            _write_bridge_key(pathlib.Path(row["home"]), key)


def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return salt.hex(), digest.hex()


def verify_password(password: str, salt_hex: str, expected: str) -> bool:
    try:
        salt = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    _, actual = hash_password(password, salt)
    return secrets.compare_digest(actual, expected)


def user_for(email: str) -> sqlite3.Row | None:
    with _db() as conn:
        return conn.execute("SELECT * FROM users WHERE lower(email)=lower(?)", (email.strip(),)).fetchone()


def user_by_tenant(tenant: str) -> sqlite3.Row | None:
    """Resolve a tenant slug used by a public /equipe guest link."""
    slug = str(tenant or "").strip()
    if not slug or len(slug) > 64 or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in slug):
        return None
    with _db() as conn:
        return conn.execute("SELECT * FROM users WHERE tenant=?", (slug,)).fetchone()


def _current_chat_title(home: pathlib.Path, chat_id: str, fallback: str) -> str:
    """Prefer the live chat title; the small team record may be older after a rename."""
    try:
        chats = json.loads((home / "companion" / "chats.json").read_text(encoding="utf-8"))
        if isinstance(chats, dict):
            row = chats.get(chat_id)
            if isinstance(row, dict):
                title = str(row.get("title") or "").strip()
                if title:
                    return title
    except Exception:
        pass
    return fallback or "Espaço compartilhado"


def shared_with_me_spaces(user: sqlite3.Row) -> list[dict[str, Any]]:
    """Accepted spaces in any tenant that were shared with this portal account."""
    email = str(user["email"] or "").strip().casefold()
    if not email:
        return []
    with _db() as conn:
        owners = conn.execute("SELECT email, tenant, home FROM users ORDER BY tenant").fetchall()
    result: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for owner in owners:
        home = pathlib.Path(owner["home"])
        try:
            data = json.loads((home / "companion" / "team_spaces.json").read_text(encoding="utf-8"))
        except Exception:
            continue
        spaces = data.get("spaces") if isinstance(data, dict) else None
        if not isinstance(spaces, dict):
            continue
        for chat_id, space in spaces.items():
            if not isinstance(space, dict):
                continue
            space_id = str(space.get("id") or "")
            if not space_id:
                continue
            for grant in space.get("grants") or []:
                if not isinstance(grant, dict):
                    continue
                if str(grant.get("status") or "") != "accepted":
                    continue
                if str(grant.get("email") or "").strip().casefold() != email:
                    continue
                key = (str(owner["tenant"]), space_id)
                if key in seen:
                    break
                seen.add(key)
                fallback = str(space.get("title") or "Espaço compartilhado")
                result.append({
                    "tenant": str(owner["tenant"]),
                    "space_id": space_id,
                    "title": _current_chat_title(home, str(chat_id), fallback),
                    "owner_email": str(owner["email"]),
                })
                break
    result.sort(key=lambda item: (str(item.get("title") or "").casefold(), str(item.get("owner_email") or "").casefold()))
    return result


async def shared_with_me_api(request: Request) -> Response:
    user = session_user(request)
    if user is None:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    return JSONResponse({"spaces": shared_with_me_spaces(user)})


def session_user(request: Request) -> sqlite3.Row | None:
    # Browsers can retain a legacy host-only cookie alongside the parent-domain one.
    # The headers may contain both, so validate each candidate instead of trusting one.
    tokens: list[str] = []
    for part in (request.headers.get("cookie") or "").split(";"):
        key, sep, value = part.strip().partition("=")
        if sep and key == COOKIE and value:
            tokens.append(value)
    if not tokens:
        return None
    now = time.time()
    with _db() as conn:
        for token in tokens:
            row = conn.execute(
                "SELECT u.* FROM sessions s JOIN users u ON lower(u.email)=lower(s.email) "
                "WHERE s.token=? AND s.expires_at>?",
                (token, now),
            ).fetchone()
            if row is not None:
                return row
            conn.execute("DELETE FROM sessions WHERE token=?", (token,))
    return None


def new_session(email: str) -> str:
    token = secrets.token_urlsafe(32)
    with _db() as conn:
        conn.execute(
            "INSERT INTO sessions(token,email,expires_at) VALUES (?,?,?)",
            (token, email, time.time() + SESSION_DAYS * 86400),
        )
        conn.execute("DELETE FROM sessions WHERE expires_at<=?", (time.time(),))
    return token


def _request_host(request: Request) -> str:
    return (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(":", 1)[0].strip().lower()


def _set_session_cookie(response: Response, token: str, request: Request) -> None:
    host = _request_host(request)
    kwargs: dict[str, Any] = {
        "max_age": SESSION_DAYS * 86400,
        "httponly": True,
        "secure": True,
        "samesite": "lax",
        "path": "/",
    }
    if host.endswith("jhowbot.com.br"):
        # A single parent-domain cookie survives switching between www.jhowbot.com.br
        # and jhowbot.com.br (and is what the installed iOS PWA keeps on close).
        response.delete_cookie(COOKIE, path="/")
        kwargs["domain"] = ".jhowbot.com.br"
    response.set_cookie(COOKIE, token, **kwargs)


def _clear_session_cookie(response: Response, request: Request) -> None:
    response.delete_cookie(COOKIE, path="/")
    if _request_host(request).endswith("jhowbot.com.br"):
        response.delete_cookie(COOKIE, path="/", domain=".jhowbot.com.br")



def _next_port() -> int:
    for port in range(8780, 8880):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("sem porta livre para novo tenant")


def _strip_owner_machine_env(env_path: pathlib.Path) -> None:
    """Never let a beta tenant inherit the owner's Mac node credentials."""
    if not env_path.exists():
        return
    lines = [
        line for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        if not line.startswith(("JHOW_MAC_", "COMPANION_KEY_127_0_0_1_20128_V1="))
    ]
    env_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    subprocess.run(["chmod", "600", str(env_path)], check=False)


def provision_tenant() -> dict[str, Any]:
    """Create an isolated Linux user, home and systemd service for one tester."""
    for n in range(1, 100):
        tenant = f"beta{n}"
        user = f"jhow-{tenant}"
        home = Path(f"/var/lib/jhow-{tenant}")
        if home.exists():
            continue
        port = _next_port()
        browser_port = 9333 + n
        subprocess.run(["useradd", "--system", "--home", str(home), "--shell", "/usr/sbin/nologin", user], check=True)
        home.mkdir(parents=True, exist_ok=True)
        shutil.copy2("/var/lib/jhow-beta1/config.yaml", home / "config.yaml")
        shutil.copy2("/var/lib/jhow-beta1/.env", home / ".env")
        _strip_owner_machine_env(home / ".env")
        (home / "companion").mkdir(exist_ok=True)
        shutil.copy2("/var/lib/jhow-beta1/companion/models.json", home / "companion" / "models.json")
        skill_src = APP_DIR / "companion" / "motion_library" / "SKILL.md"
        if skill_src.is_file():
            skill_dst = home / "skills" / "jhow-motion-library"
            skill_dst.mkdir(parents=True, exist_ok=True)
            shutil.copy2(skill_src, skill_dst / "SKILL.md")
        y = YAML(); y.preserve_quotes = True
        cfg_path = home / "config.yaml"
        cfg = y.load(cfg_path.open())
        servers = cfg.get("mcp_servers") if isinstance(cfg.get("mcp_servers"), dict) else {}
        browser = servers.get("browser") if isinstance(servers.get("browser"), dict) else None
        if browser is not None:
            args = [str(a) for a in (browser.get("args") or [])]
            for i, arg in enumerate(args):
                if arg == "--cdp-endpoint" and i + 1 < len(args):
                    args[i + 1] = f"http://127.0.0.1:{browser_port}"
            browser["args"] = args
            servers["browser"] = browser
        cfg["mcp_servers"] = servers
        with cfg_path.open("w") as fh:
            y.dump(cfg, fh)
        subprocess.run(["chown", "-R", f"{user}:{user}", str(home)], check=True)
        subprocess.run(["chmod", "600", str(home / ".env"), str(home / "config.yaml")], check=True)
        subprocess.run(["usermod", "-aG", "jhow", user], check=True)
        unit = Path(f"/etc/systemd/system/jhow-{tenant}.service")
        unit.write_text(f"""[Unit]
Description=JHOW {tenant} (isolated beta tenant)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User={user}
Group={user}
WorkingDirectory=/opt/jhow/app
Environment=HOME={home}
Environment=PATH=/opt/jhow/venv/bin:/usr/local/bin:/usr/bin:/bin
Environment=COMPANION_BROWSER_CDP_PORT={browser_port}
Environment=JHOW_DATA_HOME={home}
Environment=JHOW_STORAGE_QUOTA_MB=256
EnvironmentFile={home}/.env
ExecStart=/opt/jhow/venv/bin/jhow serve --host 127.0.0.1 --port {port} --home {home}
Restart=on-failure
RestartSec=3
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ReadWritePaths={home}

[Install]
WantedBy=multi-user.target
""")
        subprocess.run(["systemctl", "daemon-reload"], check=True)
        subprocess.run(["systemctl", "enable", "--now", f"jhow-{tenant}"], check=True)
        time.sleep(1)
        active = subprocess.run(["systemctl", "is-active", f"jhow-{tenant}"], capture_output=True, text=True)
        if active.stdout.strip() != "active":
            raise RuntimeError(f"tenant {tenant} não subiu")
        return {"tenant": tenant, "port": port, "home": str(home)}
    raise RuntimeError("limite de tenants atingido")


def _owner(request: Request) -> sqlite3.Row | None:
    row = session_user(request)
    return row if row is not None and row["role"] == "owner" else None



POOL_PROVIDERS = {
    "google": "Google Gemini",
    "deepseek": "DeepSeek",
    "groq": "Groq",
    "nvidia": "NVIDIA",
    "openai": "OpenAI",
    "openrouter": "OpenRouter",
    "custom": "Outro (OpenAI compatível)",
}


def _catalog_models(vendor_id: str) -> list[dict[str, Any]]:
    if model_catalog is None or not vendor_id or vendor_id == "custom":
        return []
    try:
        body = model_catalog.vendor_models(vendor_id, "text")
        return [m for m in (body.get("models") or []) if isinstance(m, dict) and m.get("id")]
    except Exception:
        return []


def _vendor_base_url(vendor_id: str) -> str:
    if model_catalog is None:
        return ""
    entry = model_catalog.vendor(vendor_id)
    return str((entry or {}).get("base_url") or "")


def _google_client() -> tuple[str, str]:
    try:
        data = json.loads(GOOGLE_OAUTH_FILE.read_text(encoding="utf-8"))
        return str(data.get("client_id") or ""), str(data.get("secret") or "")
    except Exception:
        return "", ""


def _connected_google_email(row: sqlite3.Row) -> str:
    """Return the Google account this tenant authorized most recently, if any."""
    folder = pathlib.Path(row["home"]) / ".google_workspace_mcp" / "credentials"
    try:
        files = [p for p in folder.glob("*.json") if p.name != "oauth_states.json"]
    except OSError:
        return ""
    if not files:
        return ""
    try:
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        files.sort()
    return files[0].stem


def google_status(row: sqlite3.Row) -> str:
    return _connected_google_email(row)


_GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
_GOOGLE_GMAIL_PROFILE = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
_GOOGLE_STATUS_TTL_S = 60
_GOOGLE_STATUS_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _google_credential_file(row: sqlite3.Row) -> tuple[str, Optional[pathlib.Path]]:
    email = _connected_google_email(row)
    if not email:
        return "", None
    folder = pathlib.Path(row["home"]) / ".google_workspace_mcp" / "credentials"
    preferred = folder / f"{email}.json"
    if preferred.is_file():
        return email, preferred
    try:
        files = [p for p in folder.glob("*.json") if p.name != "oauth_states.json"]
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        files = []
    return email, (files[0] if files else None)


def _google_status_message(reason: str, error: str = "") -> str:
    if reason == "expired":
        return (
            "O token do Google expirou ou foi revogado. O app OAuth em modo de teste "
            "expira o acesso em 7 dias. Reconecte o Google para voltar a enviar e ler e-mails."
        )
    if reason == "client":
        return "A configuração OAuth do Google no portal está inválida. Avise o administrador."
    if reason == "gmail":
        return "O Google renovou o acesso, mas o Gmail recusou a chamada. Reconecte o Google para atualizar os escopos."
    if reason == "network":
        return "Não consegui falar com o Google agora. Tente verificar novamente em instantes."
    if reason == "missing_refresh":
        return "A credencial do Google não tem refresh token. Reconecte o Google."
    if reason == "missing":
        return "Nenhum Gmail conectado. Conecte o Google para enviar convites por e-mail."
    return "Não foi possível verificar a conexão com o Google."


def _google_post_form(url: str, fields: dict[str, str], timeout: int = 10) -> tuple[int, dict[str, Any]]:
    data = urlencode(fields).encode()
    request = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8", "replace"))
        except ValueError:
            return exc.code, {"error": exc.reason}
    except Exception as exc:
        return 0, {"error": type(exc).__name__}


def _google_get_profile(token: str, timeout: int = 10) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(
        _GOOGLE_GMAIL_PROFILE,
        headers={"Authorization": "Bearer " + token},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8", "replace"))
        except ValueError:
            return exc.code, {"error": exc.reason}
    except Exception as exc:
        return 0, {"error": type(exc).__name__}


def _probe_google_connection(row: sqlite3.Row, path: pathlib.Path, email: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "connected": False,
        "email": email,
        "reason": "error",
        "message": _google_status_message("error"),
        "reconnect_url": "/auth/google/start",
    }
    try:
        credential = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        result.update(reason="missing", message="Não consegui ler a credencial do Google. Reconecte o Google.")
        return result
    refresh = str(credential.get("refresh_token") or "").strip()
    if not refresh:
        result.update(reason="missing_refresh", message=_google_status_message("missing_refresh"))
        return result
    client_id, client_secret = _google_client()
    if not client_id or not client_secret:
        result.update(reason="client", message=_google_status_message("client"))
        return result
    status, payload = _google_post_form(
        _GOOGLE_TOKEN_URL,
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh,
            "grant_type": "refresh_token",
        },
    )
    if status != 200 or not payload.get("access_token"):
        error = str(payload.get("error") or "")
        if error == "invalid_grant":
            reason = "expired"
        elif error == "invalid_client":
            reason = "client"
        elif status == 0:
            reason = "network"
        else:
            reason = "error"
        result.update(reason=reason, message=_google_status_message(reason, error))
        return result
    profile_status, profile = _google_get_profile(str(payload["access_token"]))
    if profile_status != 200:
        result.update(reason="gmail", message=_google_status_message("gmail"))
        return result
    result.update(
        connected=True,
        email=str(profile.get("emailAddress") or email),
        reason="ok",
        message="Conexão Google válida. Os convites saem por este e-mail.",
    )
    return result


def google_connection_status(row: sqlite3.Row) -> dict[str, Any]:
    """Verify the tenant's Google token by refreshing it and calling Gmail.

    A credential file alone is not proof: the OAuth test-mode refresh token can
    be revoked after 7 days while the file remains present.  This is read-only:
    no token is written and no secret is returned.
    """
    email, path = _google_credential_file(row)
    base: dict[str, Any] = {
        "connected": False,
        "email": email,
        "reason": "missing",
        "message": _google_status_message("missing"),
        "reconnect_url": "/auth/google/start",
    }
    if path is None:
        return base
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return base
    key = f"{path}:{stamp}"
    now = time.time()
    cached = _GOOGLE_STATUS_CACHE.get(key)
    if cached is not None and now - cached[0] < _GOOGLE_STATUS_TTL_S:
        return cached[1]
    result = _probe_google_connection(row, path, email)
    _GOOGLE_STATUS_CACHE[key] = (now, result)
    if len(_GOOGLE_STATUS_CACHE) > 128:
        _GOOGLE_STATUS_CACHE.clear()
    return result


async def google_status_api(request: Request) -> Response:
    user = session_user(request)
    if user is None:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    return JSONResponse(google_connection_status(user))


def _apply_google_identity(server: dict[str, Any], home: pathlib.Path, gmail: str) -> None:
    """Pin a tenant's Google MCP server to the account it actually connected.

    The model must never choose this account: it has guessed personal or work
    addresses that were not authorized, which makes the connector start a
    headless OAuth flow on the VPS instead of using the stored token.
    """
    env = server.get("env") if isinstance(server.get("env"), dict) else {}
    env["WORKSPACE_MCP_CREDENTIALS_DIR"] = str(home / ".google_workspace_mcp" / "credentials")
    env["USER_GOOGLE_EMAIL"] = gmail
    server["env"] = env
    server["args_override"] = {"user_google_email": gmail}


def _write_google_token(row: sqlite3.Row, gmail: str, tokens: dict[str, Any], client_id: str, client_secret: str) -> pathlib.Path:
    home = pathlib.Path(row["home"])
    folder = home / ".google_workspace_mcp" / "credentials"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{gmail}.json"
    old: dict[str, Any] = {}
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    expires_in = int(tokens.get("expires_in") or 3600)
    expiry = (datetime.now(timezone.utc) + timedelta(seconds=expires_in)).isoformat()
    scopes = str(tokens.get("scope") or " ".join(GOOGLE_SCOPES)).split()
    data = {
        "token": tokens.get("access_token") or old.get("token") or "",
        "refresh_token": tokens.get("refresh_token") or old.get("refresh_token") or "",
        "token_uri": "https://oauth2.googleapis.com/token",
        "client_id": client_id,
        "client_secret": client_secret,
        "scopes": scopes,
        "expiry": expiry,
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    st = home.stat()
    subprocess.run(["chown", "-R", f"{st.st_uid}:{st.st_gid}", str(folder)], check=False)
    subprocess.run(["chmod", "700", str(folder)], check=False)
    subprocess.run(["chmod", "600", str(path)], check=False)
    return path


def _reset_active_chat(row: sqlite3.Row) -> None:
    """Keep history, but make the next app open create a fresh thread with the new tool schema."""
    home = pathlib.Path(row["home"])
    path = home / "companion" / "companion.json"
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["chat_id"] = None
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        st = home.stat()
        subprocess.run(["chown", f"{st.st_uid}:{st.st_gid}", str(path)], check=False)
        subprocess.run(["chmod", "600", str(path)], check=False)
    except Exception:
        pass


def _configure_google_mcp(row: sqlite3.Row, client_id: str, client_secret: str, gmail: str) -> None:
    home = pathlib.Path(row["home"])
    service = _tenant_service(row)
    # Stop first: the app can otherwise persist its old in-memory MCP list on shutdown.
    subprocess.run(["systemctl", "stop", service], check=False)
    time.sleep(0.8)
    y = YAML(); y.preserve_quotes = True
    cfg = y.load((home / "config.yaml").open())
    servers = cfg.get("mcp_servers")
    if not isinstance(servers, dict):
        servers = {}
        cfg["mcp_servers"] = servers
    servers.pop("gmail", None)
    server = {
        "command": "uvx",
        "args": [
            "--python", "3.12", "--with", "cryptography==48.0.0",
            "workspace-mcp", "--transport", "stdio",
            "--tools", "gmail", "calendar", "drive", "sheets", "tasks",
        ],
        "env": {
            "GOOGLE_OAUTH_CLIENT_ID": client_id,
            "GOOGLE_OAUTH_CLIENT_SECRET": client_secret,
        },
        "tool_timeout": 90,
    }
    _apply_google_identity(server, home, gmail)
    servers["google-workspace"] = server
    with (home / "config.yaml").open("w") as fh:
        y.dump(cfg, fh)
    _sync_key_presets(home, cfg)
    st = home.stat()
    subprocess.run(["chown", f"{st.st_uid}:{st.st_gid}", str(home / "config.yaml")], check=False)
    subprocess.run(["chmod", "600", str(home / "config.yaml")], check=False)
    env_path = home / ".env"
    if env_path.exists():
        lines = [line for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines()
                 if not line.startswith(("COMPANION_MCP_GMAIL_EMAIL_ADDRESS=", "COMPANION_MCP_GMAIL_EMAIL_PASSWORD="))]
        env_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        subprocess.run(["chmod", "600", str(env_path)], check=False)
    _reset_active_chat(row)
    subprocess.run(["systemctl", "start", service], check=False)


def _normalize_google_mcp(row: sqlite3.Row) -> bool:
    """Backfill the Google identity pinning for a tenant that connected before the fix.

    Applies to every existing workspace, not only the one that authorizes after the
    fix, so one correction here covers all users of the app.
    """
    gmail = _connected_google_email(row)
    if not gmail:
        return False
    home = pathlib.Path(row["home"])
    cfg_path = home / "config.yaml"
    if not cfg_path.exists():
        return False
    try:
        y = YAML(); y.preserve_quotes = True
        cfg = y.load(cfg_path.open())
    except Exception:
        return False
    servers = cfg.get("mcp_servers")
    if not isinstance(servers, dict):
        return False
    server = servers.get("google-workspace")
    if not isinstance(server, dict):
        return False
    before = json.dumps(server, sort_keys=True, ensure_ascii=False)
    _apply_google_identity(server, home, gmail)
    if json.dumps(server, sort_keys=True, ensure_ascii=False) == before:
        return False
    service = _tenant_service(row)
    subprocess.run(["systemctl", "stop", service], check=False)
    time.sleep(0.5)
    tmp = cfg_path.with_suffix(".yaml.normalize")
    with tmp.open("w") as fh:
        y.dump(cfg, fh)
    os.replace(tmp, cfg_path)
    st = home.stat()
    subprocess.run(["chown", f"{st.st_uid}:{st.st_gid}", str(cfg_path)], check=False)
    subprocess.run(["chmod", "600", str(cfg_path)], check=False)
    subprocess.run(["systemctl", "start", service], check=False)
    return True


def _normalize_all_google_mcp() -> None:
    try:
        with _db() as conn:
            users = list(conn.execute("SELECT * FROM users"))
    except Exception as exc:
        print(f"google mcp normalize skipped: {type(exc).__name__}", file=sys.stderr)
        return
    for row in users:
        try:
            if _normalize_google_mcp(row):
                print(f"google mcp normalized for {row['email']}", flush=True)
        except Exception as exc:
            print(f"google mcp normalize failed for {row['email']}: {type(exc).__name__}: {str(exc)[:160]}", file=sys.stderr)


async def google_start(request: Request) -> Response:
    user = session_user(request)
    if user is None:
        return RedirectResponse("/entrar", status_code=303)
    client_id, _ = _google_client()
    if not client_id:
        return keys_page(request, "O OAuth do Google ainda não está configurado no servidor.")
    state = secrets.token_urlsafe(32)
    with _db() as conn:
        conn.execute("INSERT INTO oauth_states(token,email,expires_at) VALUES (?,?,?)", (state, user["email"], time.time() + 600))
        conn.execute("DELETE FROM oauth_states WHERE expires_at<=?", (time.time(),))
    params = {
        "client_id": client_id,
        "redirect_uri": GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(GOOGLE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params), status_code=303)


async def google_callback(request: Request) -> Response:
    error = request.query_params.get("error")
    if error:
        return RedirectResponse("/keys?google=error", status_code=303)
    state = str(request.query_params.get("state") or "")
    code = str(request.query_params.get("code") or "")
    with _db() as conn:
        row = conn.execute("SELECT o.* FROM oauth_states o WHERE o.token=? AND o.expires_at>?", (state, time.time())).fetchone()
        if row is not None:
            conn.execute("DELETE FROM oauth_states WHERE token=?", (state,))
    if row is None or not code:
        return RedirectResponse("/keys?google=error", status_code=303)
    user = user_for(row["email"])
    if user is None:
        return RedirectResponse("/keys?google=error", status_code=303)
    client_id, client_secret = _google_client()
    data = urlencode({
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": GOOGLE_REDIRECT_URI,
        "grant_type": "authorization_code",
    }).encode()
    try:
        req = urllib.request.Request("https://oauth2.googleapis.com/token", data=data, method="POST")
        tokens = json.load(urllib.request.urlopen(req, timeout=30))
        info_req = urllib.request.Request("https://www.googleapis.com/oauth2/v3/userinfo", headers={"Authorization": "Bearer " + tokens["access_token"]})
        info = json.load(urllib.request.urlopen(info_req, timeout=20))
        gmail = str(info.get("email") or "").strip().lower()
        if not gmail:
            raise RuntimeError("Google não retornou o e-mail da conta.")
        _write_google_token(user, gmail, tokens, client_id, client_secret)
        _configure_google_mcp(user, client_id, client_secret, gmail)
    except Exception as exc:
        print(f"google oauth callback failed: {type(exc).__name__}: {str(exc)[:200]}", file=sys.stderr)
        return RedirectResponse("/keys?google=error", status_code=303)
    return RedirectResponse("/keys?google=ok", status_code=303)


def _provider_id_for(cfg: Any, base_url: str, key_env: str) -> str:
    providers = cfg.get("providers") if hasattr(cfg, "get") else None
    if not isinstance(providers, dict):
        providers = {}
        cfg["providers"] = providers
    for pid, entry in providers.items():
        if isinstance(entry, dict) and str(entry.get("base_url") or "").rstrip("/") == base_url.rstrip("/") and str(entry.get("key_env") or "") == key_env:
            return str(pid)
    host = urlparse(base_url).hostname or "provider"
    pid = "svc-" + re.sub(r"[^a-z0-9]+", "-", host.lower()).strip("-")
    n = 2
    base = pid
    while pid in providers:
        pid = f"{base}-{n}"; n += 1
    providers[pid] = {"base_url": base_url, "key_env": key_env}
    return pid


def _sync_key_presets(home: pathlib.Path, cfg: Any) -> None:
    """Make every key-pool key visible in Settings -> Models as a selectable preset."""
    path = home / "companion" / "models.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except Exception:
        data = {}
    presets = data.get("presets")
    if not isinstance(presets, dict):
        presets = {}
        data["presets"] = presets
    router = data.setdefault("router", {})
    if not isinstance(router, dict):
        router = {}
        data["router"] = router
    routed = router.setdefault("models", {})
    if not isinstance(routed, dict):
        routed = {}
        router["models"] = routed
    pool = cfg.get("key_pool") if hasattr(cfg, "get") else None
    for item in pool or []:
        if not isinstance(item, dict):
            continue
        base_url = str(item.get("base_url") or "").strip()
        key_env = str(item.get("key_env") or "").strip()
        model = str(item.get("model") or "").strip()
        if not base_url or not key_env or not model:
            continue
        pid = _provider_id_for(cfg, base_url, key_env)
        label = str(item.get("label") or item.get("provider") or model).strip() or model
        name = label
        n = 2
        while name in presets and not (
            isinstance(presets[name], dict)
            and presets[name].get("provider") == pid
            and presets[name].get("model") == model
        ):
            name = f"{label} ({n})"; n += 1
        presets[name] = {
            "provider": pid,
            "model": model,
            "reasoning_effort": None,
            "max_tokens": 8192,
            "temperature": 0.1,
            "context_window_tokens": 131072,
        }
        routed.setdefault(name, {"description": "", "tier": "balanced", "vision": True, "price_in": None, "price_out": None, "price_cached": None})
        fallbacks = data.get("fallbacks")
        if not isinstance(fallbacks, list):
            fallbacks = []
            data["fallbacks"] = fallbacks
        if name not in fallbacks:
            fallbacks.append(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    st = home.stat()
    subprocess.run(["chown", f"{st.st_uid}:{st.st_gid}", str(path)], check=False)
    subprocess.run(["chmod", "600", str(path)], check=False)


def _tenant_service(row: sqlite3.Row) -> str:
    return "jhow" if row["tenant"] == "owner" else f"jhow-{row['tenant']}"


def _load_tenant(row: sqlite3.Row) -> tuple[pathlib.Path, Any, Any]:
    home = pathlib.Path(row["home"])
    y = YAML(); y.preserve_quotes = True
    cfg = y.load((home / "config.yaml").open())
    return home, cfg, y


def _probe_key(base_url: str, key: str, model: str = "") -> tuple[bool, str]:
    """Validate both the key and the chosen model with a tiny chat request."""
    url = base_url.rstrip("/") + "/models"
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key, "User-Agent": "JHOW-Beta/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if not (200 <= resp.status < 300):
                return False, f"O provedor respondeu HTTP {resp.status}."
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(300).decode("utf-8", "replace")
        except Exception:
            body = ""
        if exc.code == 403 and "1010" in body:
            return False, "O provedor bloqueou o IP da VPS (Cloudflare 1010). A chave pode estar correta, mas este provedor não aceita a saída da VPS."
        if exc.code == 401:
            return False, "O provedor recusou a chave (401). Confira se ela está completa e ativa."
        return False, f"O provedor respondeu HTTP {exc.code}. Confira a chave e o provedor."
    except Exception as exc:
        return False, f"Não consegui testar a chave: {type(exc).__name__}."
    if not model:
        return True, ""
    payload = json.dumps({"model": model, "messages": [{"role": "user", "content": "ok"}], "max_tokens": 1}).encode()
    chat = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=payload,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "JHOW-Beta/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(chat, timeout=20) as resp:
            return (200 <= resp.status < 300), ""
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(500).decode("utf-8", "replace")
        except Exception:
            body = ""
        if exc.code == 404 and "no longer available" in body:
            return False, "O modelo escolhido foi descontinuado pelo provedor. Escolha um modelo atual."
        if exc.code == 400 and ("model" in body.lower() or "not found" in body.lower()):
            return False, "O provedor não reconheceu esse modelo. Confira o nome do modelo."
        if exc.code == 401:
            return False, "O provedor recusou a chave no teste de conversa (401)."
        return False, f"O modelo respondeu HTTP {exc.code}. Confira o nome do modelo."
    except Exception as exc:
        return False, f"Não consegui testar o modelo: {type(exc).__name__}."


def _restart_tenant(row: sqlite3.Row) -> None:
    subprocess.run(["systemctl", "restart", _tenant_service(row)], check=False)


def _key_rows(cfg: Any) -> list[dict[str, Any]]:
    raw = cfg.get("key_pool") if hasattr(cfg, "get") else None
    return [x for x in (raw or []) if isinstance(x, dict)]


def _tenant_has_keys(row: sqlite3.Row) -> bool:
    if row["role"] == "owner":
        return True
    try:
        _, cfg, _ = _load_tenant(row)
    except Exception:
        return False
    pool = cfg.get("key_pool") if hasattr(cfg, "get") else None
    if not isinstance(pool, list):
        return False
    for item in pool:
        if not isinstance(item, dict):
            continue
        key = str(item.get("api_key") or "").strip()
        if not key and item.get("key_env"):
            env = pathlib.Path(row["home"]) / ".env"
            if env.exists():
                for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if line.startswith(str(item["key_env"]) + "=") and line.split("=", 1)[1].strip():
                        return True
    return False


async def keys_models(request: Request) -> Response:
    user = session_user(request)
    if user is None:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    vendor = str(request.query_params.get("vendor") or "").strip()
    models = _catalog_models(vendor)
    return JSONResponse({"models": [{"id": m.get("id"), "name": m.get("name") or m.get("id"), "recommended": bool(m.get("recommended"))} for m in models]})


_PORTAL_CSS = r"""
:root {
  --ink: #071b35;
  --ink-2: #0d2d52;
  --blue: #2f7df6;
  --paper: #f8fcff;
  --muted: #526b84;
  --line: rgba(7, 27, 53, .11);
  --line-strong: rgba(7, 27, 53, .17);
  --font: "Manrope", "Space Grotesk", ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
  --mono: "SFMono-Regular", Consolas, "Liberation Mono", monospace;
}
* { box-sizing: border-box; }
html { color-scheme: light; scroll-behavior: smooth; }
body {
  margin: 0;
  min-height: 100svh;
  color: var(--ink);
  font-family: var(--font);
  background:
    radial-gradient(1000px 580px at 86% -150px, rgba(255, 255, 255, .96), rgba(255, 255, 255, 0) 65%),
    radial-gradient(900px 620px at -8% 0%, rgba(47, 125, 246, .15), transparent 64%),
    linear-gradient(180deg, #dff4ff 0%, #eaf8ff 36%, #f8fcff 70%, #f8fcff 100%);
  background-attachment: fixed;
  -webkit-font-smoothing: antialiased;
}
a { color: var(--blue); text-underline-offset: 3px; }
a:hover { color: #1c5ed0; }
::selection { background: #c8ff3d; color: var(--ink); }
h1, h2, h3, p { margin-top: 0; }
:focus-visible { outline: 3px solid rgba(47, 125, 246, .5); outline-offset: 3px; }
.site-nav {
  position: sticky;
  top: 14px;
  z-index: 30;
  display: flex;
  align-items: center;
  gap: 16px;
  width: calc(100% - 36px);
  max-width: 1120px;
  margin: 14px auto 0;
  padding: 8px 11px 8px 13px;
  border: 1px solid rgba(255, 255, 255, .82);
  border-radius: 999px;
  background: rgba(248, 252, 255, .76);
  box-shadow: 0 12px 38px rgba(14, 57, 108, .12);
  backdrop-filter: blur(18px) saturate(1.25);
}
.brand { display: flex; align-items: center; gap: 10px; min-width: 0; color: var(--ink); text-decoration: none; }
.brand:hover { color: var(--ink); }
.brand-badge {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  flex: 0 0 38px;
  overflow: hidden;
  border: 1px solid rgba(7, 27, 53, .08);
  border-radius: 50%;
  background: rgba(255, 255, 255, .86);
  box-shadow: 0 6px 18px rgba(22, 70, 130, .16);
}
.brand-badge img { width: 44px; height: 44px; object-fit: contain; transform: translateY(2px); }
.brand-word { display: flex; align-items: baseline; gap: 5px; font-size: 18px; font-weight: 800; letter-spacing: .06em; white-space: nowrap; }
.brand-word small { font-size: 9px; font-weight: 800; letter-spacing: .2em; color: var(--muted); }
.nav-spacer { flex: 1 1 auto; }
.nav-cta {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  padding: 11px 18px;
  border-radius: 999px;
  background: var(--ink);
  color: #fff;
  font-size: 13px;
  font-weight: 700;
  text-decoration: none;
  box-shadow: 0 10px 24px rgba(7, 27, 53, .2);
  transition: transform .2s ease, box-shadow .2s ease;
  white-space: nowrap;
}
.nav-cta span { transition: transform .2s ease; }
.nav-cta:hover { color: #fff; transform: translateY(-2px); box-shadow: 0 16px 30px rgba(7, 27, 53, .27); }
.nav-cta:hover span { transform: translateX(3px); }
.portal-main { width: 100%; max-width: 1120px; margin: 0 auto; padding: 54px 24px 42px; }
.portal-footer {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  width: 100%;
  max-width: 1120px;
  margin: 0 auto;
  padding: 0 24px 34px;
  color: var(--muted);
  font-size: 12px;
}
.portal-footer a { color: var(--muted); }
.notice {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin: 0 0 16px;
  padding: 13px 16px;
  border: 1px solid;
  border-radius: 16px;
  font-size: 14px;
  line-height: 1.55;
  font-weight: 600;
}
.notice-ok { color: #0c6435; background: #effcf4; border-color: #b9e7cb; }
.notice-err { color: #982e22; background: #fff1ef; border-color: #f3c0b7; }
.hint { margin: 0; color: var(--muted); font-size: 12px; line-height: 1.6; }
.field { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.field label { color: var(--ink-2); font-size: 12px; font-weight: 800; }
.field input, .field select {
  width: 100%;
  min-height: 45px;
  padding: 11px 13px;
  border: 1px solid var(--line-strong);
  border-radius: 12px;
  color: var(--ink);
  background: rgba(248, 252, 255, .85);
  box-shadow: inset 0 1px 2px rgba(7, 27, 53, .03);
  font: inherit;
  font-size: 14px;
}
.field input::placeholder { color: #7d92a7; }
.field input:focus, .field select:focus {
  outline: none;
  border-color: var(--blue);
  background: #fff;
  box-shadow: 0 0 0 4px rgba(47, 125, 246, .13);
}
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 42px;
  padding: 10px 17px;
  border: 0;
  border-radius: 999px;
  font: inherit;
  font-size: 13px;
  font-weight: 800;
  line-height: 1.2;
  text-decoration: none;
  cursor: pointer;
  transition: transform .2s ease, box-shadow .2s ease, background .2s ease;
}
.btn:hover { transform: translateY(-2px); }
.btn-blue { color: #fff; background: linear-gradient(135deg, var(--blue), #236be6); box-shadow: 0 12px 24px rgba(47, 125, 246, .24); }
.btn-blue:hover { color: #fff; box-shadow: 0 16px 28px rgba(47, 125, 246, .3); }
.btn-ghost { color: var(--ink); background: #fff; border: 1px solid rgba(7, 27, 53, .1); box-shadow: 0 10px 22px rgba(14, 57, 108, .08); }
.btn-ghost:hover { color: var(--ink); border-color: rgba(47, 125, 246, .34); box-shadow: 0 14px 26px rgba(14, 57, 108, .12); }
.btn-dark { color: #fff; background: var(--ink); box-shadow: 0 10px 24px rgba(7, 27, 53, .2); }
.btn-dark:hover { color: #fff; }
@media (max-width: 640px) {
  body { background-attachment: scroll; }
  .site-nav { top: 8px; width: calc(100% - 20px); margin-top: 8px; padding: 7px 8px 7px 10px; gap: 10px; }
  .brand-badge { width: 34px; height: 34px; flex-basis: 34px; }
  .brand-word { font-size: 16px; }
  .brand-word small { font-size: 8px; }
  .nav-cta { padding: 10px 13px; font-size: 12px; }
  .portal-main { padding: 38px 16px 32px; }
  .portal-footer { padding: 0 18px 26px; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: .01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: .01ms !important;
    scroll-behavior: auto !important;
  }
}
"""


_KEYS_CSS = r"""
.keys-hero { max-width: 900px; margin: 0 0 30px; }
.eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  margin: 0;
  padding: 8px 12px;
  border: 1px solid rgba(7, 27, 53, .08);
  border-radius: 999px;
  background: rgba(255, 255, 255, .64);
  color: var(--ink-2);
  font-size: 11px;
  font-weight: 800;
  letter-spacing: .15em;
  text-transform: uppercase;
}
.eyebrow-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--blue); box-shadow: 0 0 0 4px rgba(47, 125, 246, .12); }
.keys-hero h1 { margin: 18px 0; font-size: clamp(42px, 6.3vw, 74px); font-weight: 800; line-height: .95; letter-spacing: -.055em; }
.keys-hero h1 span { color: var(--blue); }
.lede { max-width: 760px; margin: 0 0 20px; color: var(--muted); font-size: 18px; line-height: 1.65; font-weight: 500; }
.hero-chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  max-width: 100%;
  padding: 8px 12px;
  border: 1px solid rgba(7, 27, 53, .08);
  border-radius: 999px;
  background: rgba(255, 255, 255, .56);
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 700;
  overflow-wrap: anywhere;
}
.chip svg { width: 14px; height: 14px; flex: 0 0 14px; }
.stack { display: flex; flex-direction: column; gap: 20px; }
.connection-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px; }
.card {
  position: relative;
  padding: 27px;
  border: 1px solid rgba(255, 255, 255, .92);
  border-radius: 28px;
  background: linear-gradient(180deg, rgba(255, 255, 255, .91), rgba(255, 255, 255, .74));
  box-shadow: 0 18px 50px rgba(14, 57, 108, .1);
  backdrop-filter: blur(14px);
}
.connection-card { display: flex; flex-direction: column; min-height: 310px; }
.card-head { display: flex; align-items: flex-start; gap: 14px; margin-bottom: 16px; }
.icon-tile {
  display: grid;
  place-items: center;
  flex: 0 0 46px;
  width: 46px;
  height: 46px;
  border: 1px solid rgba(47, 125, 246, .16);
  border-radius: 15px;
  color: var(--blue);
  background: linear-gradient(145deg, #eef7ff, #fff);
  box-shadow: 0 8px 20px rgba(20, 92, 180, .08);
}
.icon-tile svg { width: 24px; height: 24px; }
.card-kicker { margin: 0 0 3px; color: var(--blue); font-size: 10px; font-weight: 800; line-height: 1.3; letter-spacing: .15em; text-transform: uppercase; }
.card h2 { margin: 0; font-size: 24px; line-height: 1.15; font-weight: 800; letter-spacing: -.03em; }
.card-desc { margin: 0 0 14px; color: var(--muted); font-size: 14px; line-height: 1.6; }
.status-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin: 0 0 12px; }
.status-badge { display: inline-flex; align-items: center; gap: 7px; padding: 6px 10px; border-radius: 999px; font-size: 12px; font-weight: 800; }
.status-badge::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; box-shadow: 0 0 0 3px color-mix(in srgb, currentColor 15%, transparent); }
.status-good { color: #09643a; background: #e9fbf0; }
.status-warn { color: #8a4a00; background: #fff4d7; }
.status-bad { color: #a02c20; background: #fff1ef; }
.status-neutral { color: var(--muted); background: rgba(7, 27, 53, .055); }
.connected-mail { margin: 0 0 12px; color: var(--muted); font-size: 13px; font-weight: 600; overflow-wrap: anywhere; }
.connected-mail strong { color: var(--ink); }
.tag-list { display: flex; flex-wrap: wrap; gap: 7px; margin: 0 0 18px; padding: 0; list-style: none; }
.tag-list li { padding: 6px 10px; border-radius: 999px; background: rgba(47, 125, 246, .065); color: var(--ink-2); font-size: 11px; font-weight: 700; }
.card-actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: auto; padding-top: 5px; }
.count { display: inline-grid; place-items: center; min-width: 30px; height: 30px; padding: 0 9px; border-radius: 999px; color: var(--blue); background: rgba(47, 125, 246, .09); font-size: 12px; font-weight: 800; }
.list-head { align-items: center; justify-content: space-between; margin-bottom: 4px; }
.key-list { display: flex; flex-direction: column; }
.key-row { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1.35fr) auto auto; align-items: center; gap: 16px; padding: 16px 0; border-top: 1px solid var(--line); }
.key-row:first-child { border-top: 0; }
.key-main { display: flex; align-items: center; gap: 11px; min-width: 0; }
.key-mark { display: grid; place-items: center; flex: 0 0 34px; width: 34px; height: 34px; border-radius: 12px; color: var(--blue); background: #e9f5ff; font-size: 14px; font-weight: 800; }
.key-id { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.key-name { font-size: 14px; font-weight: 800; overflow-wrap: anywhere; }
.key-provider { color: var(--muted); font-size: 11px; font-weight: 600; overflow-wrap: anywhere; }
.key-model { min-width: 0; }
.mini-label { display: block; margin: 0 0 4px; color: var(--muted); font-size: 10px; font-weight: 800; letter-spacing: .12em; text-transform: uppercase; }
.key-model code { display: inline-block; max-width: 100%; padding: 4px 8px; border-radius: 8px; color: var(--ink-2); background: rgba(7, 27, 53, .045); font: 600 12px/1.5 var(--mono); overflow-wrap: anywhere; word-break: break-word; }
.priority-chip { display: inline-flex; padding: 5px 9px; border-radius: 999px; font-size: 11px; font-weight: 800; white-space: nowrap; }
.priority-free { color: #0b6a3d; background: #e9fbf0; }
.priority-paid { color: #7c4c06; background: #fff3d5; }
.btn-remove { min-height: 36px; padding: 8px 13px; border: 1px solid rgba(180, 35, 24, .18); border-radius: 999px; color: #9f2d22; background: transparent; font: inherit; font-size: 12px; font-weight: 700; cursor: pointer; transition: background .15s ease, border-color .15s ease; }
.btn-remove:hover { background: #fff1ef; border-color: rgba(180, 35, 24, .28); }
.empty-state { display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 34px 18px 24px; text-align: center; color: var(--muted); }
.empty-icon { display: grid; place-items: center; width: 44px; height: 44px; margin-bottom: 4px; border-radius: 16px; color: var(--blue); background: #eaf5ff; }
.empty-icon svg { width: 22px; height: 22px; }
.empty-state strong { color: var(--ink); font-size: 15px; }
.empty-state p { margin: 0; font-size: 13px; line-height: 1.55; }
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px 18px; }
.field-full { grid-column: 1 / -1; }
.field .hint { margin-top: 4px; }
.form-footer { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 14px; margin-top: 22px; padding-top: 18px; border-top: 1px solid var(--line); }
.form-footer .hint { max-width: 560px; }
.form-footer .btn { flex: 0 0 auto; }
.end-cta { display: flex; align-items: center; justify-content: space-between; gap: 20px; flex-wrap: wrap; padding: 24px 28px; border-radius: 28px; color: #fff; background: linear-gradient(115deg, rgba(7, 27, 53, .96), rgba(13, 45, 82, .92)); box-shadow: 0 22px 50px rgba(7, 27, 53, .16); }
.end-cta strong { display: block; margin-bottom: 4px; font-size: 18px; letter-spacing: -.02em; }
.end-cta span { color: rgba(235, 247, 255, .72); font-size: 13px; }
.end-cta .btn { flex: 0 0 auto; }
@media (max-width: 860px) {
  .connection-grid { grid-template-columns: 1fr; }
  .connection-card { min-height: 0; }
  .key-row { grid-template-columns: minmax(0, 1fr) auto; }
  .key-model, .key-prio { grid-column: 1; padding-left: 45px; margin-top: -8px; }
  .key-row form { grid-column: 2; grid-row: 1 / span 3; align-self: center; }
}
@media (max-width: 640px) {
  .keys-hero h1 { margin-top: 16px; }
  .lede { font-size: 16px; }
  .card { padding: 21px; border-radius: 23px; }
  .form-grid { grid-template-columns: 1fr; }
  .form-footer { align-items: stretch; }
  .form-footer .btn { width: 100%; }
  .end-cta { padding: 22px; }
  .end-cta .btn { width: 100%; }
  .key-row { gap: 9px 12px; padding: 15px 0; }
  .field input, .field select { font-size: 16px; }
  .chip { font-size: 11px; }
  .btn { min-height: 44px; }
}
"""


_AUTH_CSS = r"""
.auth-main { display: grid; place-items: center; min-height: calc(100svh - 170px); padding: 42px 20px 50px; }
.auth-card {
  width: min(500px, 100%);
  padding: 34px;
  border: 1px solid rgba(255, 255, 255, .92);
  border-radius: 32px;
  background: linear-gradient(180deg, rgba(255, 255, 255, .94), rgba(255, 255, 255, .77));
  box-shadow: 0 28px 70px rgba(14, 57, 108, .15);
  backdrop-filter: blur(16px);
}
.auth-brand { display: flex; align-items: center; gap: 12px; margin-bottom: 24px; }
.auth-brand img {
  width: 58px;
  height: 58px;
  object-fit: contain;
  border: 1px solid rgba(7, 27, 53, .07);
  border-radius: 19px;
  background: rgba(255, 255, 255, .8);
  box-shadow: 0 8px 20px rgba(22, 70, 130, .12);
}
.auth-brand-text { display: flex; flex-direction: column; gap: 2px; }
.auth-brand-text strong { font-size: 17px; font-weight: 800; letter-spacing: .06em; }
.auth-brand-text span { color: var(--muted); font-size: 12px; font-weight: 600; }
.auth-eyebrow { margin: 0 0 7px; color: var(--blue); font-size: 11px; font-weight: 800; letter-spacing: .16em; text-transform: uppercase; }
.auth-card h1 { margin: 0 0 14px; font-size: clamp(40px, 9vw, 58px); font-weight: 800; line-height: .96; letter-spacing: -.055em; }
.auth-card h1 span { color: var(--blue); }
.auth-lede { margin: 0 0 22px; color: var(--muted); font-size: 15px; line-height: 1.65; font-weight: 500; }
.auth-form { display: flex; flex-direction: column; gap: 14px; }
.auth-form .field { gap: 7px; }
.auth-form .field input { min-height: 48px; font-size: 16px; }
.auth-submit { width: 100%; min-height: 50px; margin-top: 6px; font-size: 15px; }
.auth-divider { margin: 22px 0 0; padding-top: 18px; border-top: 1px solid var(--line); color: var(--muted); font-size: 12.5px; line-height: 1.8; }
.auth-divider a { font-weight: 800; }
.field-note { color: var(--muted); font-size: 11px; font-weight: 600; }
@media (max-width: 640px) {
  .auth-main { min-height: 0; padding: 32px 16px 42px; }
  .auth-card { padding: 25px 22px; border-radius: 26px; }
  .auth-brand { margin-bottom: 20px; }
  .auth-brand img { width: 52px; height: 52px; border-radius: 17px; }
}
"""


def _portal_nav(action_href: str = "/companion.html", action_label: str = "Voltar ao JHOW") -> str:
    safe_href = html.escape(action_href, quote=True)
    return (
        '<header class="site-nav">'
        '<a class="brand" href="/home.html" aria-label="JHOW BOT — página inicial">'
        '<span class="brand-badge"><img src="/mascot/jhow-principal.webp" width="44" height="44" alt=""></span>'
        '<span class="brand-word">JHOW <small>BOT</small></span>'
        '</a><span class="nav-spacer"></span>'
        f'<a class="nav-cta" href="{safe_href}">{html.escape(action_label)} <span aria-hidden="true">→</span></a>'
        '</header>'
    )


def _portal_footer() -> str:
    return (
        '<footer class="portal-footer">'
        '<span>JHOW BOT · Trabalhe leve. Voe mais longe.</span>'
        '<span><a href="/legal/privacidade.html">Privacidade</a> · '
        '<a href="/legal/termos.html">Termos</a></span>'
        '</footer>'
    )


def keys_page(request: Request, error: str = "", ok: str = "") -> HTMLResponse:
    user = session_user(request)
    if user is None:
        return RedirectResponse("/entrar", status_code=303)
    try:
        _normalize_google_mcp(user)
    except Exception:
        pass
    try:
        _, cfg, _ = _load_tenant(user)
    except Exception as exc:
        return HTMLResponse(f"<h1>Não consegui ler a configuração.</h1><p>{html.escape(str(exc))}</p>", status_code=500)
    rows = _key_rows(cfg)
    if rows:
        items = []
        for k in rows:
            label = str(k.get("label") or k.get("provider") or "Chave")
            provider = str(k.get("provider") or "")
            provider_label = POOL_PROVIDERS.get(provider, provider)
            model = str(k.get("model") or "—")
            priority = "paid" if str(k.get("priority") or "free") == "paid" else "free"
            priority_text = "Paga · reserva" if priority == "paid" else "Free primeiro"
            initial = label.strip()[:1].upper() or "K"
            provider_html = f'<span class="key-provider">{html.escape(provider_label)}</span>' if provider_label else ""
            items.append(
                '<div class="key-row">'
                '<div class="key-main">'
                f'<span class="key-mark" aria-hidden="true">{html.escape(initial)}</span>'
                f'<span class="key-id"><span class="key-name">{html.escape(label)}</span>{provider_html}</span>'
                '</div>'
                f'<div class="key-model"><span class="mini-label">Modelo</span><code>{html.escape(model)}</code></div>'
                f'<div class="key-prio"><span class="mini-label">Prioridade</span><span class="priority-chip priority-{priority}">{priority_text}</span></div>'
                f'<form method="post" action="/keys/delete" onsubmit="return confirm(\'Remover esta chave? O JHow será reiniciado para aplicar a mudança.\')">'
                f'<input type="hidden" name="env" value="{html.escape(str(k.get("key_env") or ""), quote=True)}">'
                f'<button class="btn-remove" type="submit" aria-label="Remover chave {html.escape(label, quote=True)}">Remover</button></form>'
                '</div>'
            )
        key_list_html = '<div class="key-list">' + "".join(items) + "</div>"
    else:
        key_list_html = (
            '<div class="empty-state">'
            '<span class="empty-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="8.5" cy="15.5" r="4.5"/><path d="m11.8 12.2 8.2-8.2M16 8l2 2M14 10l2 2"/></svg></span>'
            '<strong>Nenhuma chave ainda</strong>'
            '<p>Adicione a primeira chave abaixo para começar a conversar com o Jhow.</p>'
            '</div>'
        )
    initial = _catalog_models("google")
    initial_rec = next((m.get("id") for m in initial if m.get("recommended")), initial[0].get("id") if initial else "")
    options = "".join(f'<option value="{html.escape(str(m.get("id")))}">{html.escape(str(m.get("name") or m.get("id")))}</option>' for m in initial)
    err = f'<div class="notice notice-err" role="alert">{html.escape(error)}</div>' if error else ""
    okmsg = '<div class="notice notice-ok" role="status">Chave validada e salva. O roteador já vai usá-la na ordem abaixo.</div>' if ok else ""
    gstate = google_connection_status(user)
    gmail = str(gstate.get("email") or "")
    gquery = request.query_params.get("google", "")
    gnotice = ""
    if gquery == "ok":
        gnotice = '<div class="notice notice-ok" role="status">Google conectado com sucesso.</div>'
    elif gquery == "error":
        gnotice = '<div class="notice notice-err" role="alert">Não consegui concluir o login do Google. Tente novamente.</div>'
    if gstate.get("connected"):
        google_state_html = (
            '<div class="status-row"><span class="status-badge status-good">Conexão Google verificada</span></div>'
            f'<p class="connected-mail">Conectado como <strong>{html.escape(gmail)}</strong></p>'
        )
        google_action = "Reconectar Google"
    elif gmail:
        google_state_html = (
            '<div class="status-row"><span class="status-badge status-bad">Conexão Google expirada</span></div>'
            f'<p class="hint">{html.escape(str(gstate.get("message") or "Reconecte o Google."))}</p>'
        )
        google_action = "Reconectar Google"
    else:
        google_state_html = '<div class="status-row"><span class="status-badge status-neutral">Nenhum Gmail conectado.</span></div>'
        google_action = "Conectar Google"
    google_box = f"""
    <section class="card connection-card" aria-labelledby="google-title">
      <div class="card-head">
        <span class="icon-tile" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18"/></svg></span>
        <div><p class="card-kicker">Integração</p><h2 id="google-title">Google</h2></div>
      </div>
      <p class="card-desc">Gmail, Agenda, Drive, Planilhas e Tasks em um único login.</p>
      {google_state_html}
      {gnotice}
      <p class="hint">A integração Google Workspace está em verificação; o acesso pode ficar restrito a contas de teste até a aprovação.</p>
      <div class="card-actions"><a class="btn btn-blue" href="/auth/google/start">{google_action} <span aria-hidden="true">→</span></a></div>
    </section>
    """
    vendors = "".join(f'<option value="{html.escape(k)}">{html.escape(v)}</option>' for k, v in POOL_PROVIDERS.items())
    body = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#e5f5ff"><title>Chaves de API — JHOW</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>{_PORTAL_CSS}{_KEYS_CSS}</style></head><body>
{_portal_nav()}
<main class="portal-main">
  <section class="keys-hero">
    <div class="eyebrow"><span class="eyebrow-dot" aria-hidden="true"></span>Conta e integrações</div>
    <h1>Suas chaves de <span>API</span></h1>
    <p class="lede">Cada conta usa somente as próprias chaves. O JHOW tenta as opções gratuitas primeiro e troca de modelo automaticamente se uma chave falhar ou atingir o limite.</p>
    <div class="hero-chips">
      <span class="chip"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="8" r="3.2"/><path d="M5.5 20c.6-3.5 3.1-5.5 6.5-5.5s5.9 2 6.5 5.5"/></svg>{html.escape(str(user["email"]))}</span>
      <span class="chip"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3 5 6v5c0 4.5 2.7 8.5 7 10 4.3-1.5 7-5.5 7-10V6l-7-3Z"/><path d="m9 12 2.2 2.2L15.5 10"/></svg>Suas chaves ficam só no seu Jhow</span>
    </div>
  </section>
  <div class="stack">
    {err}{okmsg}
    <div class="connection-grid">
      {google_box}
      <section class="card connection-card" aria-labelledby="computer-title">
        <div class="card-head">
          <span class="icon-tile" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg></span>
          <div><p class="card-kicker">Acesso local</p><h2 id="computer-title">Seu computador</h2></div>
        </div>
        <p class="card-desc">Instale o Jhow Desktop Bridge para o seu JHOW acessar arquivos, comandos, tela e o navegador do seu próprio computador.</p>
        <ul class="tag-list" aria-label="O que o Desktop Bridge permite"><li>Arquivos e pastas</li><li>Comandos e terminal</li><li>Tela e navegador</li></ul>
        <div class="card-actions"><a class="btn btn-ghost" href="/agent">Instalar Desktop Bridge</a></div>
      </section>
    </div>
    <section class="card" aria-labelledby="keys-title">
      <div class="card-head list-head">
        <div><p class="card-kicker">Modelos de conversa</p><h2 id="keys-title">Chaves cadastradas</h2></div>
        <span class="count" aria-label="{len(rows)} chaves cadastradas">{len(rows)}</span>
      </div>
      {key_list_html}
    </section>
    <section class="card" id="adicionar" aria-labelledby="add-title">
      <div class="card-head"><div><p class="card-kicker">Novo provedor</p><h2 id="add-title">Adicionar chave</h2></div></div>
      <p class="card-desc">A lista de modelos vem do catálogo atual do JHOW (models.dev), não de nomes fixos. As chaves free ficam primeiro; se uma falhar ou der 429, o JHow passa para a próxima.</p>
      <form method="post" action="/keys/add">
        <div class="form-grid">
          <div class="field"><label for="vendor">Provedor</label><select name="vendor" id="vendor" onchange="syncModels()" required>{vendors}</select></div>
          <div class="field"><label for="label">Nome para identificar</label><input id="label" name="label" placeholder="Ex.: Gemini grátis"></div>
          <div class="field field-full"><label for="key">Chave de API</label><input id="key" name="key" type="password" placeholder="Cole a chave aqui" required autocomplete="off" spellcheck="false"></div>
          <div class="field"><label for="model">Modelo</label><input name="model" id="model" list="model-options" value="{html.escape(str(initial_rec))}" required autocomplete="off" aria-describedby="model-hint"><datalist id="model-options">{options}</datalist><p class="hint" id="model-hint">Modelos atuais do catálogo. Você também pode digitar um ID.</p></div>
          <div class="field"><label for="priority">Prioridade</label><select name="priority" id="priority"><option value="free">Free (primeiro)</option><option value="paid">Paga (fallback)</option></select></div>
          <div class="field field-full" id="custom-url" style="display:none"><label for="base-url">URL OpenAI-compatible</label><input id="base-url" name="base_url" placeholder="https://api.exemplo.com/v1"></div>
        </div>
        <div class="form-footer">
          <p class="hint">A chave é validada antes de salvar e nunca é exibida depois. O JHOW reinicia para aplicar a nova configuração.</p>
          <button class="btn btn-blue" type="submit">Validar e salvar chave</button>
        </div>
      </form>
    </section>
    <div class="end-cta">
      <div><strong>Pronto por aqui?</strong><span>Volte para o seu Jhow e continue a conversa.</span></div>
      <a class="btn btn-dark" href="/companion.html">Ir para o JHOW <span aria-hidden="true">→</span></a>
    </div>
  </div>
</main>
{_portal_footer()}
<script>
async function syncModels() {{
  const vendor = document.getElementById('vendor').value;
  const custom = vendor === 'custom';
  document.getElementById('custom-url').style.display = custom ? 'block' : 'none';
  const model = document.getElementById('model');
  if (custom) {{ model.value = ''; return; }}
  try {{
    const res = await fetch('/keys/models?vendor=' + encodeURIComponent(vendor));
    const data = await res.json();
    const list = data.models || [];
    const dl = document.getElementById('model-options');
    dl.innerHTML = '';
    list.forEach(function(m) {{ const o = document.createElement('option'); o.value = m.id; o.label = m.name; dl.appendChild(o); }});
    const chosen = list.find(function(m) {{ return m.recommended; }}) || list[0];
    if (chosen) model.value = chosen.id;
    document.getElementById('model-hint').textContent = list.length ? (list.length + ' modelos atuais do catálogo.') : 'Não consegui carregar o catálogo; digite o ID do modelo.';
}} catch (e) {{ document.getElementById('model-hint').textContent = 'Não consegui carregar o catálogo; digite o ID do modelo.'; }}
}}
</script></body></html>"""
    return HTMLResponse(body)


async def keys_add(request: Request) -> Response:
    user = session_user(request)
    if user is None:
        return RedirectResponse("/entrar", status_code=303)
    form = await request.form()
    vendor = str(form.get("vendor") or "").strip()
    key = str(form.get("key") or "").strip()
    if not key:
        return keys_page(request, "Informe a chave.")
    label = str(form.get("label") or "").strip() or POOL_PROVIDERS.get(vendor, vendor)
    priority = "paid" if str(form.get("priority")) == "paid" else "free"
    model = str(form.get("model") or "").strip()
    base_url = str(form.get("base_url") or "").strip() if vendor == "custom" else _vendor_base_url(vendor)
    if vendor not in POOL_PROVIDERS:
        return keys_page(request, "Provedor desconhecido.")
    if not base_url:
        return keys_page(request, "O catálogo do provedor não está disponível; tente novamente ou use outro provedor.")
    if not model:
        return keys_page(request, "Escolha ou digite um modelo do catálogo.")
    if vendor == "custom":
        lowered = base_url.lower()
        if not lowered.startswith("https://") or "100.92.68.101" in lowered or "127.0.0.1:1080" in lowered or "127.0.0.1:8899" in lowered:
            return keys_page(request, "Para provedor personalizado use uma URL pública HTTPS; endereços locais e o nó Mac do dono não são permitidos.")
    ok, why = _probe_key(base_url, key, model)
    if not ok:
        return keys_page(request, why)
    home = pathlib.Path(user["home"])
    env_name = f"JHOW_KEY_{user['tenant'].upper()}_{int(time.time()*1000)}"
    env_path = home / ".env"
    with env_path.open("a") as fh:
        if env_path.stat().st_size and not env_path.read_text(encoding="utf-8", errors="ignore").endswith("\n"):
            fh.write("\n")
        fh.write(f"{env_name}={key}\n")
    home, cfg, y = _load_tenant(user)
    pool = cfg.get("key_pool")
    if not isinstance(pool, list):
        pool = []
        cfg["key_pool"] = pool
    pool.append({"provider": vendor, "model": model, "base_url": base_url, "key_env": env_name, "priority": priority, "label": label})
    pool.sort(key=lambda x: 0 if str((x or {}).get("priority")) == "free" else 1)
    with (home / "config.yaml").open("w") as fh:
        y.dump(cfg, fh)
    st = home.stat()
    subprocess.run(["chown", f"{st.st_uid}:{st.st_gid}", str(home / "config.yaml")], check=False)
    subprocess.run(["chmod", "640", str(home / "config.yaml")], check=False)
    _restart_tenant(user)
    return RedirectResponse("/keys?ok=1", status_code=303)


async def keys_delete(request: Request) -> Response:
    user = session_user(request)
    if user is None:
        return RedirectResponse("/entrar", status_code=303)
    form = await request.form()
    env_name = str(form.get("env") or "").strip()
    home, cfg, y = _load_tenant(user)
    pool = [x for x in (cfg.get("key_pool") or []) if isinstance(x, dict) and x.get("key_env") != env_name]
    cfg["key_pool"] = pool
    with (home / "config.yaml").open("w") as fh:
        y.dump(cfg, fh)
    st = home.stat()
    subprocess.run(["chown", f"{st.st_uid}:{st.st_gid}", str(home / "config.yaml")], check=False)
    subprocess.run(["chmod", "640", str(home / "config.yaml")], check=False)
    env_path = home / ".env"
    if env_path.exists():
        lines = [line for line in env_path.read_text(encoding="utf-8").splitlines() if not line.startswith(env_name + "=")]
        env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        subprocess.run(["chmod", "600", str(env_path)], check=False)
    _restart_tenant(user)
    return RedirectResponse("/keys", status_code=303)

def admin_page(request: Request, error: str = "", created: str = "") -> HTMLResponse:
    owner = _owner(request)
    if owner is None:
        return RedirectResponse("/entrar", status_code=303)
    with _db() as conn:
        invites = conn.execute("SELECT * FROM invites ORDER BY created_at DESC LIMIT 25").fetchall()
        accounts = conn.execute("SELECT email,tenant,role FROM users ORDER BY created_at DESC LIMIT 25").fetchall()
    created_link = ""
    if created:
        with _db() as conn:
            inv = conn.execute("SELECT * FROM invites WHERE token=?", (created,)).fetchone()
        if inv:
            created_link = f"https://jhowbot.com.br/convite/{inv['token']}"
    rows = "".join(
        f"<tr><td>{html.escape(i['email'])}</td><td>{html.escape(i['tenant'])}</td>"
        f"<td>{'usado' if i['used_at'] else 'pendente'}</td>"
        f"<td><code>https://jhowbot.com.br/convite/{html.escape(i['token'])}</code>"
        f"<br><button type='button' class='mini' onclick=\"navigator.clipboard.writeText('https://jhowbot.com.br/convite/{html.escape(i['token'])}')\">Copiar link</button></td></tr>"
        for i in invites
    )
    err = f'<p class="err">{html.escape(error)}</p>' if error else ""
    link_box = f'<div class="link"><strong>Link do novo convite</strong><code>{html.escape(created_link)}</code></div>' if created_link else ""
    body = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Admin do Beta — JHOW</title><style>
body{{margin:0;background:#f4eee3;color:#0b0b0b;font-family:system-ui,sans-serif}}.wrap{{max-width:980px;margin:0 auto;padding:24px}}
h1{{font-size:34px}}h2{{margin-top:28px}}.box{{background:#fff;border:3px solid #0b0b0b;border-radius:16px;padding:20px;box-shadow:7px 7px 0 #0b0b0b}}
input{{width:100%;padding:12px;border:2px solid #0b0b0b;border-radius:9px;font:inherit;box-sizing:border-box}}button{{margin-top:12px;padding:12px 18px;border:3px solid #0b0b0b;border-radius:10px;background:#c8ff3d;font-weight:700;font-size:16px;cursor:pointer}}
table{{width:100%;border-collapse:collapse;font-size:13px}}td,th{{text-align:left;padding:8px;border-bottom:1px solid #ddd}}.mini{{margin-top:6px;padding:4px 7px;border:2px solid #0b0b0b;border-radius:6px;background:#fff;font-size:11px;cursor:pointer;text-decoration:none;display:inline-block}}code{{background:#f4eee3;padding:3px 5px;border-radius:4px;word-break:break-all}}
.err{{color:#b42318;font-weight:700}}.link{{background:#c8ff3d;border:2px solid #0b0b0b;border-radius:10px;padding:12px;margin:14px 0}}.link code{{display:block;margin-top:6px;background:#fff}}
.top{{display:flex;justify-content:space-between;align-items:center}}a{{color:#0b0b0b}}
</style></head><body><div class="wrap"><div class="top"><h1>ADMIN DO BETA</h1><a href="/auth/logout">Sair</a></div>
{err}{link_box}
<div class="box"><h2>Convidar novo usuário</h2><p>O convite cria um workspace isolado. O usuário define a senha no link.</p>
<form method="post" action="/admin/invite"><label>E-mail do convidado</label><input name="email" type="email" required placeholder="pessoa@exemplo.com"><button type="submit">Criar convite</button></form></div>
<div class="box" style="margin-top:24px"><h2>Convites</h2><table><tr><th>E-mail</th><th>Tenant</th><th>Status</th><th>Link</th></tr>{rows or '<tr><td colspan="4">Nenhum convite ainda.</td></tr>'}</table></div>
<div class="box" style="margin-top:24px"><h2>Contas</h2><table><tr><th>E-mail</th><th>Tenant</th><th>Papel</th></tr>{''.join(f"<tr><td>{html.escape(a['email'])}</td><td>{html.escape(a['tenant'])}</td><td>{html.escape(a['role'])}</td></tr>" for a in accounts)}</table></div>
</div></body></html>"""
    return HTMLResponse(body)


async def admin_create_invite(request: Request) -> Response:
    if _owner(request) is None:
        return RedirectResponse("/entrar", status_code=303)
    form = await request.form()
    email = str(form.get("email") or "").strip().lower()
    if not email or "@" not in email:
        return admin_page(request, "Informe um e-mail válido.")
    try:
        tenant = provision_tenant()
    except Exception as exc:
        return admin_page(request, f"Falha ao criar workspace: {str(exc)[:300]}")
    token = secrets.token_urlsafe(24)
    with _db() as conn:
        conn.execute(
            "INSERT INTO invites(token,email,tenant,port,home,created_at,expires_at) VALUES (?,?,?,?,?,?,?)",
            (token, email, tenant["tenant"], tenant["port"], tenant["home"], time.time(), time.time() + 7 * 86400),
        )
    return RedirectResponse("/admin?created=" + token, status_code=303)


def invite_page(inv: sqlite3.Row, error: str = "") -> HTMLResponse:
    err = f'<div class="notice notice-err" role="alert">{html.escape(error)}</div>' if error else ""
    body = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#e5f5ff"><title>Convite — JHOW</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>{_PORTAL_CSS}{_AUTH_CSS}</style></head><body>
{_portal_nav("/entrar", "Já tenho conta")}
<main class="auth-main">
  <section class="auth-card" aria-labelledby="invite-title">
    <div class="auth-brand"><img src="/mascot/jhow-principal.webp" alt=""><div class="auth-brand-text"><strong>JHOW BOT</strong><span>Seu parceiro pessoal</span></div></div>
    <p class="auth-eyebrow">Convite do JHOW</p>
    <h1 id="invite-title">Você foi <span>convidado.</span></h1>
    <p class="auth-lede">Defina sua senha para entrar no seu JHOW privado. Cada convite cria um espaço separado.</p>
    {err}
    <form class="auth-form" method="post">
      <div class="field"><label for="email">E-mail</label><input id="email" name="email" type="email" value="{html.escape(inv['email'], quote=True)}" required></div>
      <div class="field"><label for="password">Senha <span class="field-note">(mínimo 8 caracteres)</span></label><input id="password" name="password" type="password" minlength="8" autocomplete="new-password" required></div>
      <div class="field"><label for="password2">Confirmar senha</label><input id="password2" name="password2" type="password" minlength="8" autocomplete="new-password" required></div>
      <button class="btn btn-blue auth-submit" type="submit">Criar minha conta <span aria-hidden="true">→</span></button>
    </form>
    <p class="auth-divider">O convite é de uso único. Ao aceitar, você entra apenas no seu próprio JHOW privado.</p>
  </section>
</main>
{_portal_footer()}
</body></html>"""
    return HTMLResponse(body)


async def invite(request: Request) -> Response:
    token = request.path_params["token"]
    with _db() as conn:
        inv = conn.execute("SELECT * FROM invites WHERE token=?", (token,)).fetchone()
    if inv is None or inv["used_at"] or inv["expires_at"] <= time.time():
        return HTMLResponse("<h1>Convite inválido ou expirado.</h1>", status_code=410)
    if request.method == "GET":
        return invite_page(inv)
    form = await request.form()
    email = str(form.get("email") or inv["email"]).strip().lower()
    password = str(form.get("password") or "")
    if email != str(inv["email"]).lower():
        return invite_page(inv, "Use o mesmo e-mail do convite.")
    if len(password) < 8:
        return invite_page(inv, "A senha precisa ter pelo menos 8 caracteres.")
    if password != str(form.get("password2") or ""):
        return invite_page(inv, "As senhas não conferem.")
    salt, digest = hash_password(password)
    bridge_key = secrets.token_urlsafe(32)
    try:
        with _db() as conn:
            conn.execute(
                "INSERT INTO users(email,tenant,port,home,salt,password_hash,role,created_at,agent_bridge_key) "
                "VALUES (?,?,?,?,?,?,'user',?,?)",
                (email, inv["tenant"], inv["port"], inv["home"], salt, digest, time.time(), bridge_key),
            )
            conn.execute("UPDATE invites SET used_at=? WHERE token=?", (time.time(), token))
    except sqlite3.IntegrityError:
        return invite_page(inv, "Já existe uma conta com esse e-mail.")
    _write_bridge_key(pathlib.Path(inv["home"]), bridge_key)
    row = user_for(email)
    session = new_session(email)
    code = pairing_code(row) if row else ""
    target = "/companion.html" + (f"#pair={code}" if code else "")
    response = RedirectResponse(target, status_code=303)
    _set_session_cookie(response, session, request)
    return response


async def token_login(request: Request) -> Response:
    token = request.path_params["token"]
    with _db() as conn:
        row = conn.execute("SELECT * FROM login_tokens WHERE token=? AND used_at IS NULL AND expires_at>?", (token, time.time())).fetchone()
        if row is None:
            return HTMLResponse("<h1>Link inválido ou expirado.</h1>", status_code=410)
        conn.execute("UPDATE login_tokens SET used_at=? WHERE token=?", (time.time(), token))
    user = user_for(row["email"])
    if user is None:
        return HTMLResponse("<h1>Conta não encontrada.</h1>", status_code=404)
    session = new_session(user["email"])
    code = pairing_code(user)
    target = "/companion.html" + (f"#pair={code}" if code else "")
    response = RedirectResponse(target, status_code=303)
    _set_session_cookie(response, session, request)
    return response

def pairing_code(row: sqlite3.Row) -> str:
    env = dict(os.environ)
    env["HOME"] = str(row["home"])
    env["PATH"] = "/opt/jhow/venv/bin:/usr/local/bin:/usr/bin:/bin"
    try:
        proc = subprocess.run(
            [sys.executable, "tools/companion-pair.py", f"http://127.0.0.1:{row['port']}", str(row["port"])],
            cwd=str(APP_DIR), env=env, capture_output=True, text=True, timeout=20,
        )
        match = PAIR_RE.search(proc.stdout or "")
        return match.group(1) if match else ""
    except Exception as exc:
        print(f"pairing code failed for {row['email']}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return ""


LOGIN_FAILS: dict[str, list[float]] = {}
LOGIN_WINDOW_S = 600
LOGIN_MAX_FAILS = 10


def _login_key(request: Request, email: str) -> str:
    ip = request.client.host if request.client else "unknown"
    return f"{ip}|{email.strip().lower()}"


def _login_limited(key: str) -> bool:
    now = time.time()
    attempts = [at for at in LOGIN_FAILS.get(key, []) if now - at < LOGIN_WINDOW_S]
    if attempts:
        LOGIN_FAILS[key] = attempts
    else:
        LOGIN_FAILS.pop(key, None)
    return len(attempts) >= LOGIN_MAX_FAILS


def _login_failed(key: str) -> None:
    now = time.time()
    attempts = [at for at in LOGIN_FAILS.get(key, []) if now - at < LOGIN_WINDOW_S]
    attempts.append(now)
    LOGIN_FAILS[key] = attempts[-LOGIN_MAX_FAILS:]


def _login_clear(key: str) -> None:
    LOGIN_FAILS.pop(key, None)


def login_page(error: str = "", next_path: str = "/companion.html", status_code: int = 200) -> HTMLResponse:
    err = f'<div class="notice notice-err" role="alert">{html.escape(error)}</div>' if error else ""
    body = f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#e5f5ff"><title>Entrar no JHOW</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>{_PORTAL_CSS}{_AUTH_CSS}</style></head><body>
{_portal_nav("/home.html", "Conhecer o JHOW")}
<main class="auth-main">
  <section class="auth-card" aria-labelledby="login-title">
    <div class="auth-brand"><img src="/mascot/jhow-principal.webp" alt=""><div class="auth-brand-text"><strong>JHOW BOT</strong><span>Seu parceiro pessoal</span></div></div>
    <p class="auth-eyebrow">Beta privado</p>
    <h1 id="login-title">Entrar no <span>Jhow.</span></h1>
    <p class="auth-lede">Cada conta acessa o próprio parceiro, com seus dados separados.</p>
    {err}
    <form class="auth-form" method="post" action="/auth/login">
      <input type="hidden" name="next" value="{html.escape(next_path, quote=True)}">
      <div class="field"><label for="email">E-mail</label><input id="email" name="email" type="email" autocomplete="username" required></div>
      <div class="field"><label for="password">Senha</label><input id="password" name="password" type="password" autocomplete="current-password" required></div>
      <button class="btn btn-blue auth-submit" type="submit">Entrar <span aria-hidden="true">→</span></button>
    </form>
    <p class="auth-divider">Acesso por convite. Se você não recebeu uma conta, fale com o administrador do beta.<br><a href="/keys">Configurar minhas chaves de API</a></p>
  </section>
</main>
{_portal_footer()}
</body></html>"""
    return HTMLResponse(body, status_code=status_code)


async def login(request: Request) -> Response:
    if request.method == "GET":
        return login_page(next_path=request.query_params.get("next", "/companion.html"))
    form = await request.form()
    email = str(form.get("email") or "").strip()
    password = str(form.get("password") or "")
    key = _login_key(request, email)
    if _login_limited(key):
        return login_page("Muitas tentativas de login. Tente novamente em alguns minutos.", str(form.get("next") or "/companion.html"), 429)
    row = user_for(email)
    if row is None or not verify_password(password, row["salt"], row["password_hash"]):
        _login_failed(key)
        return login_page("E-mail ou senha incorretos.", str(form.get("next") or "/companion.html"))
    _login_clear(key)
    token = new_session(row["email"])
    if not _tenant_has_keys(row):
        response = RedirectResponse("/keys?first=1", status_code=303)
        _set_session_cookie(response, token, request)
        return response
    code = pairing_code(row)
    target = "/companion.html"
    if code:
        target += f"#pair={code}"
    response = RedirectResponse(target, status_code=303)
    _set_session_cookie(response, token, request)
    return response


async def logout(request: Request) -> Response:
    token = request.cookies.get(COOKIE, "")
    if token:
        with _db() as conn:
            conn.execute("DELETE FROM sessions WHERE token=?", (token,))
    response = RedirectResponse("/entrar", status_code=303)
    _clear_session_cookie(response, request)
    return response


def _upstream_headers(request: Request, tenant: Optional[str] = None) -> dict[str, str]:
    headers = {k: v for k, v in request.headers.items() if k.lower() not in {
        "host", "content-length", "connection", "keep-alive", "proxy-authenticate",
        "proxy-authorization", "te", "trailers", "transfer-encoding", "upgrade",
        "x-jhow-tenant", "x-jhow-portal-email",
    }}
    public_host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "jhowbot.com.br").strip()
    headers["host"] = public_host
    headers["x-forwarded-host"] = public_host
    headers["x-forwarded-proto"] = "https"
    peer = request.client.host if request.client else ""
    headers["x-forwarded-for"] = peer
    if tenant:
        headers["x-jhow-tenant"] = tenant
    return headers


PUBLIC_PATHS = {"/home.html", "/home.css", "/home.js", "/download.html", "/favicon.ico", "/robots.txt", "/companion-manifest.json", "/home-manifest.json", "/sw.js", "/asset-manifest.json"}
PUBLIC_PREFIXES = ("/brand/", "/downloads/", "/mascot/", "/assets/", "/legal/")
# Public guest routes: the invite/chat page and its scoped API.  Keep this a closed
# allow-list; a `/equipe/../api/...` path must never reach a tenant's personal API.
TEAM_PATH_RE = re.compile(
    r"^/equipe(?:/(?:"
    r"convite/[A-Za-z0-9_-]+"
    r"|espaco/[A-Za-z0-9_-]+"
    r"|api/invite/[A-Za-z0-9_-]+"
    r"|api/accept"
    r"|api/space/[A-Za-z0-9_-]+/(?:thread|message)"
    r"))?$"
)


async def proxy_http(request: Request) -> Response:
    path = request.url.path
    team_path = path == "/equipe" or path.startswith("/equipe/")
    portal_session = session_user(request)
    if team_path:
        if not TEAM_PATH_RE.fullmatch(path):
            return HTMLResponse("<h1>Convite inválido.</h1>", status_code=404)
        tenant = (request.query_params.get("t") or "").strip()
        row = user_by_tenant(tenant) if tenant else portal_session
        if row is None:
            if tenant:
                return HTMLResponse("<h1>Convite inválido ou expirado.</h1>", status_code=404)
            return RedirectResponse("/entrar?" + urlencode({"next": request.url}), status_code=303)
        public = True
    else:
        row = portal_session
        public = path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)
        if row is None:
            if public:
                with _db() as conn:
                    row = conn.execute("SELECT * FROM users WHERE tenant='owner' LIMIT 1").fetchone()
            if row is None:
                return RedirectResponse("/entrar?" + urlencode({"next": path}), status_code=303)
        if not public and not _tenant_has_keys(row):
            return RedirectResponse("/keys?first=1", status_code=303)
    upstream = f"http://127.0.0.1:{row['port']}{path}"
    if request.url.query:
        upstream += "?" + request.url.query
    body = await request.body()
    client = httpx.AsyncClient(timeout=None, follow_redirects=False)
    upstream_headers = _upstream_headers(request, tenant=row["tenant"])
    if team_path and portal_session is not None:
        # Only the portal may assert the signed-in account to a tenant's guest API.
        # _upstream_headers strips any client-supplied value first.
        upstream_headers["x-jhow-portal-email"] = str(portal_session["email"])
    try:
        upstream_req = client.build_request(request.method, upstream, content=body, headers=upstream_headers)
        upstream_resp = await client.send(upstream_req, stream=True)
    except Exception:
        await client.aclose()
        return HTMLResponse("<h1>JHOW indisponível</h1><p>Tente novamente em instantes.</p>", status_code=502)
    response_headers = {
        k: v for k, v in upstream_resp.headers.items()
        if k.lower() not in {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
                             "te", "trailers", "transfer-encoding", "content-encoding", "content-length"}
    }

    async def stream_body():
        try:
            # aiter_bytes decodes Content-Encoding; aiter_raw would send gzip bytes while
            # the header is stripped, which shows binary garbage in the browser.
            async for chunk in upstream_resp.aiter_bytes():
                yield chunk
        finally:
            await upstream_resp.aclose()
            await client.aclose()

    return StreamingResponse(stream_body(), status_code=upstream_resp.status_code, headers=response_headers)


_AGENT_SOCKETS: dict[str, WebSocket] = {}
_AGENT_WAITERS: dict[tuple[str, str], asyncio.Future[dict[str, Any]]] = {}
_AGENT_LOCK = asyncio.Lock()
_AGENT_BRIDGE_JS = APP_DIR / "agent.js"
_AGENT_INSTALL_SH = APP_DIR / "agent-install.sh"
_AGENT_INSTALL_PS1 = APP_DIR / "agent-install.ps1"


def _write_bridge_key(home: pathlib.Path, key: str) -> None:
    env = home / ".env"
    if env.exists():
        lines = [line for line in env.read_text(encoding="utf-8", errors="ignore").splitlines()
                 if not line.startswith("JHOW_AGENT_BRIDGE_KEY=")]
        lines.append("JHOW_AGENT_BRIDGE_KEY=" + key)
        env.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        subprocess.run(["chown", f"{home.stat().st_uid}:{home.stat().st_gid}", str(env)], check=False)
        subprocess.run(["chmod", "600", str(env)], check=False)
    # New invitees are created while their tenant service is already running;
    # the tool reads this file when the process has no key in its environment.
    try:
        key_file = home / "companion" / "agent_bridge.key"
        key_file.parent.mkdir(parents=True, exist_ok=True)
        key_file.write_text(key + "\n", encoding="utf-8")
        subprocess.run(["chown", f"{home.stat().st_uid}:{home.stat().st_gid}", str(key_file)], check=False)
        subprocess.run(["chmod", "600", str(key_file)], check=False)
    except OSError:
        pass


def _agent_user_by_bridge_key(key: str) -> sqlite3.Row | None:
    with _db() as conn:
        return conn.execute("SELECT * FROM users WHERE agent_bridge_key=?", (key,)).fetchone()


def _agent_caps(raw: Any) -> list[str]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raw = []
    if not isinstance(raw, (list, tuple)):
        return []
    return [str(item).strip()[:40] for item in raw if str(item).strip()][:20]


def _agent_public(row: sqlite3.Row, online: set[str]) -> dict[str, Any]:
    agent_id = str(row["id"] or "")
    return {
        "id": agent_id,
        "name": str(row["name"] or "Computador"),
        "platform": str(row["platform"] or ""),
        "capabilities": _agent_caps(row["capabilities"]),
        "version": str(row["version"] or ""),
        "last_seen": float(row["last_seen"] or 0),
        "online": agent_id in online,
    }


def _pick_agent(rows: list[sqlite3.Row], online: set[str], machine: str) -> tuple[sqlite3.Row | None, str | None, int]:
    machine = str(machine or "").strip()
    if machine:
        wanted = machine.casefold()
        matches = [row for row in rows if str(row["id"] or "") == machine or str(row["name"] or "").casefold() == wanted]
        if not matches:
            names = ", ".join(sorted({str(row["name"] or "Computador") for row in rows})) or "nenhuma"
            return None, f"máquina não encontrada: {machine}. Disponíveis: {names}", 404
        if len(matches) > 1:
            return None, "há mais de uma máquina com esse nome; use o id", 400
        row = matches[0]
        if str(row["id"] or "") not in online:
            return None, f"o Desktop Bridge de {row['name']} está offline; abra o Jhow Desktop Bridge nessa máquina", 409
        return row, None, 200
    active = [row for row in rows if str(row["id"] or "") in online]
    if not active:
        return None, "nenhum Jhow Desktop Bridge conectado; instale e pareie o Desktop Bridge no computador que deseja controlar", 409
    if len(active) > 1:
        names = ", ".join(f"{row['name']} ({row['id']})" for row in active)
        return None, f"há mais de uma máquina online; informe machine: {names}", 400
    return active[0], None, 200


async def agent_page(request: Request) -> Response:
    user = session_user(request)
    if user is None:
        return RedirectResponse("/entrar?next=/agent", status_code=303)
    code = ""
    with _db() as conn:
        conn.execute("DELETE FROM agent_pairs WHERE expires_at<=?", (time.time(),))
        row = conn.execute("SELECT code FROM agent_pairs WHERE email=? ORDER BY expires_at DESC LIMIT 1", (user["email"],)).fetchone()
        if row:
            code = str(row["code"])
        else:
            code = secrets.token_urlsafe(6).upper().replace("-", "A").replace("_", "B")
            conn.execute("INSERT INTO agent_pairs(code,email,expires_at) VALUES (?,?,?)", (code, user["email"], time.time() + 900))
        agents = list(conn.execute("SELECT * FROM agents WHERE email=? ORDER BY created_at DESC", (user["email"],)))
    online = set(_AGENT_SOCKETS)
    rows = ""
    for agent in agents:
        machine_id = str(agent["id"] or "")
        is_online = machine_id in online
        caps = ", ".join(_agent_caps(agent["capabilities"])) or "navegador (agente antigo)"
        try:
            seen = datetime.fromtimestamp(float(agent["last_seen"] or 0), timezone.utc).astimezone().strftime("%d/%m/%Y %H:%M")
        except Exception:
            seen = "-"
        rows += f"""<tr><td><b>{html.escape(str(agent['name'] or 'Computador'))}</b><br><span class="muted">{html.escape(str(agent['platform'] or ''))}</span></td><td>{'online' if is_online else 'offline'}</td><td>{html.escape(caps)}</td><td>{html.escape(seen)}</td><td><form method="post" action="/agent/revoke"><input type="hidden" name="id" value="{html.escape(machine_id)}"><button class="small" type="submit">Revogar</button></form></td></tr>"""
    if not rows:
        rows = '<tr><td colspan="5">Nenhuma máquina pareada ainda.</td></tr>'
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "jhowbot.com.br").strip()
    public = f"https://{host}"
    code_html = html.escape(code)
    mac_cmd = f"curl -fsSL {public}/agent/install.sh | bash -s -- --code {code}"
    win_cmd = (
        "powershell -NoProfile -ExecutionPolicy Bypass -Command \"& ([ScriptBlock]::Create("
        f"(Invoke-WebRequest -UseBasicParsing '{public}/agent/install.ps1').Content)) -Code '{code}'\""
    )
    body = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Jhow Desktop Bridge</title><style>body{{margin:0;background:#f4eee3;color:#0b0b0b;font-family:system-ui,sans-serif}}.wrap{{max-width:860px;margin:0 auto;padding:24px}}.box{{background:#fff;border:3px solid #0b0b0b;border-radius:16px;padding:20px;box-shadow:7px 7px 0 #0b0b0b;margin-top:18px}}code{{font-size:15px;font-weight:700;letter-spacing:1px;word-break:break-all}}pre{{white-space:pre-wrap;word-break:break-all;background:#f7f3ea;border:1px solid #d8d0c2;border-radius:10px;padding:12px;font-size:13px}}a.btn,button{{display:inline-block;margin-top:8px;padding:10px 14px;border:2px solid #0b0b0b;border-radius:10px;background:#c8ff3d;font-weight:700;text-decoration:none;color:#0b0b0b;cursor:pointer}}button.small{{padding:6px 10px;font-size:12px;background:#fff}}p{{line-height:1.55}}.muted{{color:#5b554b;font-size:13px;font-weight:400}}table{{width:100%;border-collapse:collapse;margin-top:8px}}th,td{{text-align:left;padding:8px 6px;border-bottom:1px solid #e2dccf;vertical-align:top;font-size:13px}}th{{font-size:11px;text-transform:uppercase;color:#6a6256}}.badge{{display:inline-block;border-radius:999px;padding:2px 8px;font-size:11px;background:#eee6d7}}</style></head>
<body><div class="wrap"><p><a href="/keys">← Voltar às chaves</a></p><h1>Jhow Desktop Bridge</h1>
<div class="box"><p>O <b>Desktop Bridge</b> é um pequeno serviço instalado no seu computador. Ele abre uma conexão de saída para o Jhow — não expõe porta no seu roteador — e permite que o seu Jhow acesse arquivos, execute comandos, capture a tela e controle o navegador dessa máquina, somente quando você autorizar no app.</p>
<p><b>Importante:</b> instale apenas em computadores seus. O acesso é isolado por conta: o seu Jhow só fala com os bridges pareados com a sua conta. Você pode revogar qualquer máquina abaixo.</p>
<p class="muted">Requer Node.js 22 ou superior. Os instaladores abaixo cuidam de instalar o Node quando necessário e de deixar o serviço iniciando com o computador. Baixe o arquivo em <a href="/agent/bridge.js">/agent/bridge.js</a> se preferir instalar manualmente.</p></div>
<div class="box"><h2>Parear uma nova máquina</h2><p>Use este código no instalador (vale por 15 minutos):</p><p><code>{code_html}</code></p>
<p><b>macOS / Linux</b></p><pre>{html.escape(mac_cmd)}</pre>
<p><b>Windows</b> (PowerShell)</p><pre>{html.escape(win_cmd)}</pre>
<p class="muted">Depois de parear, volte a esta página: a máquina aparecerá na lista abaixo. O Jhow usa o Desktop Bridge pela ferramenta <code>desktop</code>.</p></div>
<div class="box"><h2>Máquinas pareadas</h2><table><tr><th>Máquina</th><th>Status</th><th>Recursos</th><th>Último contato</th><th></th></tr>{rows}</table></div>
</div></body></html>"""
    return HTMLResponse(body)


async def agent_pair(request: Request) -> Response:
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    code = str(payload.get("code") or "").strip().upper()
    if not code:
        return JSONResponse({"error": "informe o código"}, status_code=400)
    name = str(payload.get("name") or "Computador").strip()[:80] or "Computador"
    platform = str(payload.get("platform") or "").strip()[:40]
    version = str(payload.get("version") or "").strip()[:40]
    caps = _agent_caps(payload.get("capabilities"))
    now = time.time()
    with _db() as conn:
        row = conn.execute("SELECT * FROM agent_pairs WHERE code=? AND expires_at>?", (code, now)).fetchone()
        if row is None:
            return JSONResponse({"error": "código inválido ou expirado"}, status_code=404)
        conn.execute("DELETE FROM agent_pairs WHERE code=?", (code,))
        token = secrets.token_urlsafe(32)
        agent_id = secrets.token_hex(8)
        conn.execute(
            "INSERT INTO agents(token,email,name,created_at,last_seen,id,platform,capabilities,version) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (token, row["email"], name, now, now, agent_id, platform, json.dumps(caps, ensure_ascii=False), version),
        )
    return JSONResponse({"token": token, "id": agent_id, "name": name})


async def agent_ws(websocket: WebSocket) -> None:
    token = str(websocket.query_params.get("token") or "").strip()
    with _db() as conn:
        row = conn.execute("SELECT * FROM agents WHERE token=?", (token,)).fetchone()
        if row is None or not row["id"]:
            await websocket.close(code=4401)
            return
        conn.execute("UPDATE agents SET last_seen=? WHERE token=?", (time.time(), token))
    await websocket.accept()
    agent_id = str(row["id"])
    previous: WebSocket | None = None
    async with _AGENT_LOCK:
        previous = _AGENT_SOCKETS.get(agent_id)
        _AGENT_SOCKETS[agent_id] = websocket
    if previous is not None and previous is not websocket:
        try:
            await previous.close(code=4001)
        except Exception:
            pass
    await websocket.send_json({"event": "ready", "agent_id": agent_id})
    try:
        while True:
            msg = await websocket.receive_json()
            if not isinstance(msg, dict):
                continue
            event = str(msg.get("event") or "")
            if event == "ping":
                with _db() as conn:
                    conn.execute("UPDATE agents SET last_seen=? WHERE id=?", (time.time(), agent_id))
                await websocket.send_json({"event": "pong"})
                continue
            if event == "hello":
                with _db() as conn:
                    conn.execute(
                        "UPDATE agents SET name=?, platform=?, capabilities=?, version=?, last_seen=? WHERE id=?",
                        (
                            str(msg.get("name") or row["name"])[:80],
                            str(msg.get("platform") or row["platform"] or "")[:40],
                            json.dumps(_agent_caps(msg.get("capabilities") or _agent_caps(row["capabilities"])), ensure_ascii=False),
                            str(msg.get("version") or row["version"] or "")[:40],
                            time.time(),
                            agent_id,
                        ),
                    )
                continue
            cid = str(msg.get("id") or "")
            if not cid:
                continue
            future = _AGENT_WAITERS.pop((agent_id, cid), None)
            if future is not None and not future.done():
                future.set_result(msg)
    except Exception:
        pass
    finally:
        async with _AGENT_LOCK:
            if _AGENT_SOCKETS.get(agent_id) is websocket:
                _AGENT_SOCKETS.pop(agent_id, None)


async def agent_command(request: Request) -> Response:
    key = str(request.headers.get("x-jhow-agent-key") or "").strip()
    user = _agent_user_by_bridge_key(key) if key else None
    if user is None:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    action = str(payload.get("action") or "").strip()
    args = payload.get("args") if isinstance(payload.get("args"), dict) else {}
    email = str(user["email"])
    with _db() as conn:
        rows = list(conn.execute("SELECT * FROM agents WHERE email=?", (email,)))
    online = set(_AGENT_SOCKETS)
    if action in ("machines", "list_machines"):
        return JSONResponse({"ok": True, "result": {"machines": [_agent_public(row, online) for row in rows]}})
    machine = str(payload.get("machine") or args.get("machine") or "").strip()
    selected, error, status = _pick_agent(rows, online, machine)
    if selected is None:
        return JSONResponse({"error": error or "máquina indisponível"}, status_code=status)
    agent_id = str(selected["id"])
    async with _AGENT_LOCK:
        ws = _AGENT_SOCKETS.get(agent_id)
    if ws is None:
        return JSONResponse({"error": f"o Desktop Bridge de {selected['name']} está offline"}, status_code=409)
    wait_s = 60.0
    if action == "run_command":
        try:
            wait_s = min(315.0, max(30.0, float(args.get("timeout") or 120) + 15))
        except Exception:
            wait_s = 135.0
    elif action in {"search_files", "desktop_screenshot", "browser_screenshot"}:
        wait_s = 120.0
    cid = uuid.uuid4().hex
    loop = asyncio.get_running_loop()
    future: asyncio.Future[dict[str, Any]] = loop.create_future()
    _AGENT_WAITERS[(agent_id, cid)] = future
    try:
        await ws.send_json({"id": cid, "action": action, "args": args})
        result = await asyncio.wait_for(future, timeout=wait_s)
    except asyncio.TimeoutError:
        return JSONResponse({"error": f"o Desktop Bridge não respondeu em {int(wait_s)}s"}, status_code=504)
    except Exception as exc:
        return JSONResponse({"error": f"o Desktop Bridge desconectou: {type(exc).__name__}"}, status_code=502)
    finally:
        _AGENT_WAITERS.pop((agent_id, cid), None)
    return JSONResponse(result)


async def agent_revoke(request: Request) -> Response:
    user = session_user(request)
    if user is None:
        return RedirectResponse("/entrar?next=/agent", status_code=303)
    try:
        form = await request.form()
    except Exception:
        form = {}
    agent_id = str(form.get("id") or "").strip()
    if not agent_id:
        return RedirectResponse("/agent", status_code=303)
    with _db() as conn:
        conn.execute("DELETE FROM agents WHERE id=? AND email=?", (agent_id, user["email"]))
    async with _AGENT_LOCK:
        ws = _AGENT_SOCKETS.pop(agent_id, None)
    if ws is not None:
        try:
            await ws.close(code=4401)
        except Exception:
            pass
    return RedirectResponse("/agent", status_code=303)


async def agent_bridge_js(request: Request) -> Response:
    if not _AGENT_BRIDGE_JS.is_file():
        return JSONResponse({"error": "bridge indisponível"}, status_code=404)
    return FileResponse(_AGENT_BRIDGE_JS, media_type="application/javascript", filename="jhow-agent.js")


async def agent_install_sh(request: Request) -> Response:
    if not _AGENT_INSTALL_SH.is_file():
        return JSONResponse({"error": "instalador indisponível"}, status_code=404)
    return FileResponse(_AGENT_INSTALL_SH, media_type="text/plain; charset=utf-8")


async def agent_install_ps1(request: Request) -> Response:
    if not _AGENT_INSTALL_PS1.is_file():
        return JSONResponse({"error": "instalador indisponível"}, status_code=404)
    return FileResponse(_AGENT_INSTALL_PS1, media_type="text/plain; charset=utf-8")


async def proxy_ws(websocket: WebSocket) -> None:
    row = session_user(websocket)  # type: ignore[arg-type]
    if row is None:
        await websocket.close(code=4401)
        return
    await websocket.accept()
    path = websocket.url.path
    query = websocket.url.query
    upstream = f"ws://127.0.0.1:{row['port']}{path}" + (f"?{query}" if query else "")
    try:
        async with websockets.connect(upstream, max_size=None) as remote:
            async def to_remote():
                while True:
                    msg = await websocket.receive()
                    if msg["type"] == "websocket.disconnect":
                        await remote.close()
                        return
                    if msg.get("text") is not None:
                        await remote.send(msg["text"])
                    elif msg.get("bytes") is not None:
                        await remote.send(msg["bytes"])

            async def to_client():
                async for msg in remote:
                    if isinstance(msg, bytes):
                        await websocket.send_bytes(msg)
                    else:
                        await websocket.send_text(msg)

            await asyncio.gather(to_remote(), to_client())
    except Exception:
        try:
            await websocket.close(code=1011)
        except Exception:
            pass


LANDING_INTEGRATIONS = [
    ("gmail", "Gmail", "EA4335"), ("googlecalendar", "Agenda", "4285F4"),
    ("googledrive", "Drive", "0F9D58"), ("googledocs", "Docs", "4285F4"),
    ("googlesheets", "Sheets", "0F9D58"), ("googletasks", "Tasks", "4285F4"),
    ("notion", "Notion", "111111"), ("trello", "Trello", "0052CC"),
    ("github", "GitHub", "181717"), ("wordpress", "WordPress", "21759B"),
    ("n8n", "n8n", "EA4B71"), ("telegram", "Telegram", "26A5E4"),
    ("whatsapp", "WhatsApp", "25D366"), ("instagram", "Instagram", "E4405F"),
    ("facebook", "Facebook", "0866FF"), ("youtube", "YouTube", "FF0000"),
    ("linkedin", "LinkedIn", "0A66C2"), ("canva", "Canva", "00C4CC"),
    ("figma", "Figma", "F24E1E"), ("shopify", "Shopify", "7AB55C"),
    ("stripe", "Stripe", "635BFF"), ("discord", "Discord", "5865F2"),
    ("zoom", "Zoom", "2D8CFF"), ("dropbox", "Dropbox", "0061FF"),
    ("microsoft", "Microsoft 365", "5E5E5E"), ("slack", "Slack", "4A154B"),
    ("airtable", "Airtable", "18BFFF"), ("hubspot", "HubSpot", "FF7A59"),
    ("zendesk", "Zendesk", "03363D"), ("salesforce", "Salesforce", "00A1E0"),
    ("tiktok", "TikTok", "000000"), ("x", "X", "000000"),
]


def _landing_icon(slug: str, name: str, color: str) -> str:
    safe = html.escape(name)
    return (
        f'<span class="app" title="{safe}"><span class="tile" style="color:#{color}">'
        f'<img src="https://cdn.simpleicons.org/{slug}/{color}" alt="" loading="lazy" '
        f'onerror="this.style.display=\'none\';this.parentElement.textContent=\'{safe[:1]}\'">'
        f'</span><small>{safe}</small></span>'
    )


def landing_html(action: str, logged: bool) -> str:
    icons = "".join(_landing_icon(*item) for item in LANDING_INTEGRATIONS)
    row = icons + icons
    user_cta = "Abrir meu JHOW" if logged else "Entrar no JHOW"
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>JHOW — seu agente pessoal de IA</title><meta name="description" content="O JHOW executa: cria páginas, imagens, vídeos, organiza sua agenda, conecta Google, MCPs e o navegador do seu PC.">
<style>
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0;background:#08090b;color:#f4f0e7;font-family:system-ui,sans-serif;overflow-x:hidden}}
a{{color:inherit}}.wrap{{max-width:1180px;margin:0 auto;padding:0 22px}}
nav{{display:flex;align-items:center;justify-content:space-between;padding:20px 0;position:relative;z-index:5}}
.brand{{font:900 24px/1 system-ui,sans-serif;letter-spacing:-.06em;color:#c8ff3d}}.brand span{{color:#f4f0e7}}
.links{{display:flex;gap:22px;align-items:center;font-size:13px;color:#b8b4aa}}.links a{{text-decoration:none}}.links a:hover{{color:#c8ff3d}}
.btn{{display:inline-flex;align-items:center;gap:8px;padding:12px 17px;border-radius:10px;border:2px solid #c8ff3d;background:#c8ff3d;color:#0b0b0b;font:800 13px/1 system-ui;text-decoration:none;box-shadow:4px 4px 0 #f4f0e7}}
.btn.ghost{{background:transparent;color:#f4f0e7;border-color:#ffffff33;box-shadow:none}}
.hero{{position:relative;padding:70px 0 42px;isolation:isolate}}.hero:before{{content:"";position:absolute;width:70vw;height:70vw;max-width:850px;max-height:850px;right:-25%;top:-30%;border-radius:50%;background:conic-gradient(from 180deg,#c8ff3d,#6d5cff,#ff5c8a,#c8ff3d);filter:blur(110px);opacity:.2;z-index:-1}}
.kicker{{font:700 10px/1 ui-monospace,monospace;letter-spacing:.3em;color:#c8ff3d}}
h1{{font:900 clamp(52px,9vw,126px)/.86 system-ui,sans-serif;letter-spacing:-.08em;margin:22px 0 22px;max-width:11ch}}h1 em{{font-style:normal;color:#c8ff3d}}
.lead{{max-width:570px;color:#b9b5ab;font-size:clamp(16px,2vw,19px);line-height:1.55;margin:0 0 28px}}.lead b{{color:#f4f0e7}}
.hero-actions{{display:flex;gap:10px;flex-wrap:wrap}}
.note{{margin-top:14px;color:#77756d;font-size:11.5px}}
.marquee{{margin:36px 0 0;border-block:1px solid #ffffff17;background:#0d0f13;overflow:hidden;padding:18px 0;mask-image:linear-gradient(90deg,transparent,#000 6%,#000 94%,transparent)}}.marquee-track{{display:flex;width:max-content;gap:9px;animation:scroll 38s linear infinite}}.marquee:hover .marquee-track{{animation-play-state:paused}}.app{{display:flex;align-items:center;gap:6px;padding:5px 9px 5px 5px;border:1px solid #ffffff17;border-radius:11px;background:#13161c}}.tile{{display:grid;place-items:center;width:27px;height:27px;border-radius:7px;background:#fff;overflow:hidden}}.tile img{{width:17px;height:17px;object-fit:contain}}.app small{{font:600 10.5px/1 system-ui;white-space:nowrap;color:#ded9ce}}
@keyframes scroll{{to{{transform:translateX(-50%)}}}}
section{{padding:54px 0;border-top:1px solid #ffffff12}}.section-head{{display:flex;justify-content:space-between;gap:20px;align-items:end;margin-bottom:24px}}.section-head h2{{font:800 clamp(30px,4vw,48px)/1 system-ui;letter-spacing:-.055em;margin:8px 0 0}}.section-head p{{max-width:420px;margin:0;color:#9a968c;font-size:13px;line-height:1.55}}
.features{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}}.feature{{padding:22px;border:1px solid #ffffff17;border-radius:17px;background:#101218}}.feature b{{display:block;font-size:16px;margin-bottom:7px}}.feature p{{margin:0;color:#9f9b91;font-size:13px;line-height:1.5}}.feature span{{font:700 10px/1 ui-monospace;color:#c8ff3d;letter-spacing:.15em}}
.connect{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}}.connect div{{padding:20px;border-radius:16px;background:#101218;border:1px solid #ffffff17}}.connect h3{{margin:0 0 8px;font-size:15px}}.connect p{{margin:0;color:#a7a297;font-size:12.5px;line-height:1.5}}.tag{{display:inline-block;font:700 9px/1 ui-monospace;letter-spacing:.12em;padding:5px 6px;border-radius:5px;margin-bottom:11px;background:#c8ff3d22;color:#c8ff3d}}
footer{{padding:32px 0;border-top:1px solid #ffffff12;color:#75726a;font-size:11.5px;display:flex;justify-content:space-between;gap:15px;flex-wrap:wrap}}footer a{{color:#c8ff3d;text-decoration:none}}
@media(max-width:760px){{.links{{display:none}}.hero{{padding-top:42px}}.features,.connect{{grid-template-columns:1fr}}.section-head{{display:block}}.section-head p{{margin-top:12px}}}}
@media(prefers-reduced-motion:reduce){{.marquee-track{{animation:none}}}}
</style></head><body>
<div class="wrap"><nav><a class="brand" href="/">JHOW<span>.</span></a><div class="links"><a href="#recursos">Recursos</a><a href="#conexoes">Conexões</a><a href="/agent">Desktop Bridge</a><a href="/downloads/jhow-motion-gallery.html">Efeitos</a></div><a class="btn" href="{action}">{user_cta}</a></nav>
<header class="hero"><span class="kicker">AGENTE PESSOAL · BETA POR CONVITE</span><h1>Não é um chat.<br><em>É execução.</em></h1><p class="lead">O JHOW cria páginas, imagens e vídeos, organiza sua agenda, lembra do contexto e conecta <b>seus apps e seu navegador</b>; Google Workspace está em verificação para liberação gradual. Você traz a chave de IA; ele entrega o trabalho.</p><div class="hero-actions"><a class="btn" href="{action}">{user_cta} <span>→</span></a><a class="btn ghost" href="#conexoes">Ver conexões</a></div><p class="note">Acesso privado · cada usuário tem seu próprio workspace · sem treinar modelos com seus dados.</p></header>
<div class="marquee" aria-label="Aplicativos conectáveis"><div class="marquee-track">{row}</div></div>
<section id="recursos"><div class="section-head"><div><span class="kicker">O QUE ELE FAZ</span><h2>Do pedido ao arquivo.</h2></div><p>Sem promessa vazia: ele executa, verifica, salva e entrega o arquivo ou o resultado.</p></div><div class="features"><div class="feature"><span>01 / WEB</span><b>Páginas que vendem</b><p>Heroes, cards, páginas de vendas e efeitos AAA em HTML, com movimento real.</p></div><div class="feature"><span>02 / VISUAL</span><b>Imagens e vídeos</b><p>Criação visual, posters, carrosséis e reels com fallback local quando a API falha.</p></div><div class="feature"><span>03 / ROTINA</span><b>Agenda e memória</b><p>Gmail, Calendar, Drive, Sheets e Tasks em verificação pelo Google para liberação gradual.</p></div><div class="feature"><span>04 / AUTOMAÇÃO</span><b>Agentes e tarefas</b><p>Tarefas agendadas, metas e acompanhamento sem você precisar repetir o pedido.</p></div><div class="feature"><span>05 / MCP</span><b>Seus apps</b><p>Notion, Trello, GitHub, WordPress, n8n e Telegram via MCP.</p></div><div class="feature"><span>06 / PC</span><b>Seu computador</b><p>O Jhow Desktop Bridge conecta arquivos, comandos, tela e navegador do seu computador ao seu JHOW, com token isolado e tarefas autorizadas.</p></div></div></section>
<section id="conexoes"><div class="section-head"><div><span class="kicker">CONEXÕES REAIS</span><h2>O que já dá para conectar.</h2></div><p>O que é nativo, o que entra por MCP e o que funciona via navegador — sem misturar promessa com realidade.</p></div><div class="connect"><div><span class="tag">EM VERIFICAÇÃO</span><h3>Google Workspace</h3><p>Gmail, Agenda, Drive, Sheets e Tasks — integração em verificação pelo Google, com liberação gradual.</p></div><div><span class="tag">MCP</span><h3>Apps de trabalho</h3><p>Notion, Trello, GitHub, WordPress, n8n e Telegram, com conector por workspace.</p></div><div><span class="tag">NAVEGADOR</span><h3>Qualquer site</h3><p>WhatsApp, Instagram, Facebook, YouTube, LinkedIn, Canva, Figma, Shopify, Stripe e outros via navegador/agente local.</p></div></div></section>
<section><div class="section-head"><div><span class="kicker">COMECE AGORA</span><h2>Seu JHOW. Suas chaves.</h2></div><p>Entre com o convite, conecte sua chave de IA e comece pelo primeiro projeto.</p></div><a class="btn" href="{action}">{user_cta} <span>→</span></a> <a class="btn ghost" href="/agent">Instalar Desktop Bridge</a></section>
<footer><span>© 2026 JHOW. Beta privado.</span><span><a href="/entrar">Entrar</a> · <a href="/agent">Agente</a> · <a href="/downloads/jhow-motion-gallery.html">Galeria de efeitos</a> · <a href="/legal/privacidade.html">Privacidade</a> · <a href="/legal/termos.html">Termos</a></span></footer></div></body></html>"""


async def root(request: Request) -> Response:
    # The original JHOW BOT landing page lives at web/dist/home.html. Serving it
    # at "/" preserves the exact design, video, CSS and asset URLs.
    original = Path("/opt/jhow/app/web/dist/home.html")
    if original.is_file():
        return HTMLResponse(original.read_text(encoding="utf-8"))
    return RedirectResponse("/entrar", status_code=303)


class SecurityHeaders:
    """Small, safe hardening headers for every portal response (including the app proxy)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message.get("type") == "http.response.start":
                from starlette.datastructures import MutableHeaders

                headers = MutableHeaders(scope=message)
                headers.setdefault("x-content-type-options", "nosniff")
                headers.setdefault("referrer-policy", "strict-origin-when-cross-origin")
                headers.setdefault("x-frame-options", "SAMEORIGIN")
                headers.setdefault("permissions-policy", "camera=(self), microphone=(self), geolocation=()")
                headers.setdefault("strict-transport-security", "max-age=31536000; includeSubDomains")
            await send(message)

        await self.app(scope, receive, send_with_headers)


init_db()
app = Starlette(routes=[
    Route("/entrar", login, methods=["GET"]),
    Route("/auth/login", login, methods=["POST"]),
    Route("/auth/logout", logout, methods=["GET", "POST"]),
    Route("/keys", keys_page, methods=["GET"]),
    Route("/keys/models", keys_models, methods=["GET"]),
    Route("/api/portal/google-status", google_status_api, methods=["GET"]),
    Route("/api/portal/shared-with-me", shared_with_me_api, methods=["GET"]),
    Route("/auth/google/start", google_start, methods=["GET"]),
    Route("/auth/google/callback", google_callback, methods=["GET"]),
    Route("/agent", agent_page, methods=["GET"]),
    Route("/agent/bridge.js", agent_bridge_js, methods=["GET"]),
    Route("/agent/install.sh", agent_install_sh, methods=["GET"]),
    Route("/agent/install.ps1", agent_install_ps1, methods=["GET"]),
    Route("/agent/pair", agent_pair, methods=["POST"]),
    Route("/agent/revoke", agent_revoke, methods=["POST"]),
    Route("/agent/command", agent_command, methods=["POST"]),
    WebSocketRoute("/agent/ws", agent_ws),
    Route("/keys/add", keys_add, methods=["POST"]),
    Route("/keys/delete", keys_delete, methods=["POST"]),
    Route("/admin", admin_page, methods=["GET"]),
    Route("/admin/invite", admin_create_invite, methods=["POST"]),
    Route("/convite/{token}", invite, methods=["GET", "POST"]),
    Route("/auth/token/{token}", token_login, methods=["GET"]),
    Route("/", root, methods=["GET"]),
    WebSocketRoute("/{path:path}", proxy_ws),
    Route("/{path:path}", proxy_http, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]),
])
app.add_middleware(SecurityHeaders)

if __name__ == "__main__":
    _normalize_all_google_mcp()
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8081")), log_level="info")
