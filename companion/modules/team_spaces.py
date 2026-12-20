"""Team spaces: share one side chat with a person invited by e-mail.

A *team space* is one existing side chat (a "espaço" in the app) shared with
other people.  The access records live only on this server, beside the chat
store.  Raw invitation and guest tokens are never written to disk: the file
keeps SHA-256 hashes, so a leaked file cannot be replayed as a login.

The grant is deliberately scoped to a single chat.  It is not a device token
and gives no access to any other conversation, to the settings, or to the
owner's tools.  The Jhow running *inside* a shared chat is put in team mode
(see ``shared_toolset``): personal long-term memory, cross-chat search and
personal tools are not available while a chat is shared.

Lifecycle:

1. Owner calls :meth:`TeamSpaces.share` with a chat id and an e-mail address.
   That creates a pending grant and returns the one-time invitation token.
2. The invitation e-mail (sent by the owner's already-connected mailbox — the
   same account Jhow uses for ordinary e-mail) carries
   ``/equipe/convite/<token>``.
3. The invitee opens the page, confirms the e-mail and calls
   :meth:`TeamSpaces.accept`.  The grant becomes accepted and a long-lived
   guest token is returned *once*; the browser stores it locally.
4. Guest requests present that token.  :meth:`TeamSpaces.validate_guest`
   resolves it to exactly one chat.
5. The owner can revoke a grant at any time; revocation invalidates the guest
   token immediately.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Optional

from .fs_atomic import atomic_write_json
from .paths import get_webui_dir

FILE_NAME = "team_spaces.json"
INVITE_TTL_S = 7 * 24 * 60 * 60
MAX_EMAIL_CHARS = 254
MAX_GRANTS_PER_SPACE = 50
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class TeamError(Exception):
    """An expected, user-facing team-space failure (never a server error)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _new_token() -> str:
    return secrets.token_urlsafe(32)


def _new_space_id() -> str:
    return "sp_" + secrets.token_hex(8)


def _new_grant_id() -> str:
    return "gr_" + secrets.token_hex(8)


def valid_email(value: Any) -> str:
    email = " ".join(str(value or "").split()).strip().lower()
    if not email or len(email) > MAX_EMAIL_CHARS or not _EMAIL_RE.match(email):
        raise TeamError("invalid_email", "Informe um e-mail válido.")
    return email


def _active(grant: dict[str, Any], now: float | None = None) -> bool:
    status = str(grant.get("status") or "")
    if status == "accepted":
        return True
    if status != "pending":
        return False
    try:
        return float(grant.get("expires_at") or 0) > (time.time() if now is None else now)
    except (TypeError, ValueError):
        return False


def _public_grant(grant: dict[str, Any]) -> dict[str, Any]:
    """A grant safe to send to the owner's browser (no hashes, no raw tokens)."""
    return {
        "id": str(grant.get("id") or ""),
        "email": str(grant.get("email") or ""),
        "status": str(grant.get("status") or ""),
        "created_at": grant.get("created_at"),
        "expires_at": grant.get("expires_at"),
        "accepted_at": grant.get("accepted_at"),
    }


class TeamSpaces:
    """Thread-safe JSON store for shared chats, invitations and guest grants."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else get_webui_dir() / FILE_NAME
        self._lock = threading.RLock()

    # -- storage -----------------------------------------------------------------

    def _read_unlocked(self) -> dict[str, Any]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        spaces = raw.get("spaces")
        if not isinstance(spaces, dict):
            raw["spaces"] = {}
        raw["version"] = int(raw.get("version") or 1)
        return raw

    def _write_unlocked(self, data: dict[str, Any]) -> None:
        atomic_write_json(self.path, data, indent=2, mode=0o600, trailing_newline=True)

    # -- owner-facing -----------------------------------------------------------------

    def share(
        self,
        chat_id: str,
        email: Any,
        *,
        title: str = "",
        inviter: str = "",
    ) -> dict[str, Any]:
        """Create (or rotate) a pending invitation and return the one-time token."""
        chat = str(chat_id or "").strip()
        if not chat or not chat.isascii() or "/" in chat or "\\" in chat or ".." in chat:
            raise TeamError("invalid_chat", "Espaço inválido.")
        target = valid_email(email)
        clean_title = " ".join(str(title or "").split())[:80]
        clean_inviter = " ".join(str(inviter or "").split())[:80]
        now = time.time()
        with self._lock:
            data = self._read_unlocked()
            spaces = data["spaces"]
            space = spaces.get(chat)
            if not isinstance(space, dict):
                space = {
                    "id": _new_space_id(),
                    "chat_id": chat,
                    "title": clean_title or "Espaço",
                    "created_at": now,
                    "grants": [],
                }
                spaces[chat] = space
            else:
                space["title"] = clean_title or str(space.get("title") or "Espaço")
                if not isinstance(space.get("grants"), list):
                    space["grants"] = []
            if not space.get("id"):
                space["id"] = _new_space_id()
            grants = space["grants"]

            for grant in grants:
                if not isinstance(grant, dict) or str(grant.get("email") or "") != target:
                    continue
                status = str(grant.get("status") or "")
                if status == "accepted":
                    raise TeamError("already_member", "Essa pessoa já tem acesso a este espaço.")
                if status == "pending" and _active(grant, now):
                    # Re-sending the same invitation rotates the link and invalidates the old one.
                    token = _new_token()
                    grant["invite_hash"] = _hash_token(token)
                    grant["expires_at"] = now + INVITE_TTL_S
                    grant["created_at"] = now
                    grant["inviter"] = clean_inviter or str(grant.get("inviter") or "")
                    self._write_unlocked(data)
                    return {
                        "space_id": space["id"],
                        "chat_id": chat,
                        "grant_id": grant["id"],
                        "email": target,
                        "invite_token": token,
                        "expires_at": grant["expires_at"],
                        "title": space["title"],
                    }
                if status == "pending":
                    grant["status"] = "expired"

            active_count = sum(1 for grant in grants if isinstance(grant, dict) and _active(grant, now))
            if active_count >= MAX_GRANTS_PER_SPACE:
                raise TeamError("too_many", "Este espaço já tem pessoas demais compartilhadas.")
            token = _new_token()
            grant = {
                "id": _new_grant_id(),
                "email": target,
                "status": "pending",
                "created_at": now,
                "expires_at": now + INVITE_TTL_S,
                "accepted_at": None,
                "revoked_at": None,
                "invite_hash": _hash_token(token),
                "guest_hash": None,
                "inviter": clean_inviter,
            }
            grants.append(grant)
            self._write_unlocked(data)
            return {
                "space_id": space["id"],
                "chat_id": chat,
                "grant_id": grant["id"],
                "email": target,
                "invite_token": token,
                "expires_at": grant["expires_at"],
                "title": space["title"],
            }

    def owner_view(self) -> dict[str, Any]:
        """Shared spaces and their currently active people, for the owner's dialog."""
        now = time.time()
        with self._lock:
            data = self._read_unlocked()
        rows: list[dict[str, Any]] = []
        for chat_id, space in data["spaces"].items():
            if not isinstance(space, dict):
                continue
            people = [
                _public_grant(grant)
                for grant in space.get("grants") or []
                if isinstance(grant, dict) and _active(grant, now)
            ]
            if not people:
                continue
            rows.append({
                "space_id": str(space.get("id") or ""),
                "chat_id": str(chat_id),
                "title": str(space.get("title") or "Espaço"),
                "created_at": space.get("created_at"),
                "people": people,
            })
        rows.sort(key=lambda item: str(item.get("title") or "").casefold())
        return {"spaces": rows}

    def space_info(self, chat_id: str) -> dict[str, Any] | None:
        """One shared space by chat id, or ``None`` when it has no active grant."""
        now = time.time()
        with self._lock:
            data = self._read_unlocked()
        space = data["spaces"].get(str(chat_id or ""))
        if not isinstance(space, dict):
            return None
        people = [
            _public_grant(grant)
            for grant in space.get("grants") or []
            if isinstance(grant, dict) and _active(grant, now)
        ]
        if not people:
            return None
        return {
            "space_id": str(space.get("id") or ""),
            "chat_id": str(chat_id),
            "title": str(space.get("title") or "Espaço"),
            "people": people,
        }

    def revoke(self, chat_id: str, grant_id: str) -> dict[str, Any]:
        """Revoke one person's access and invalidate both pending and accepted links."""
        chat = str(chat_id or "").strip()
        gid = str(grant_id or "").strip()
        if not chat or not gid:
            raise TeamError("invalid_grant", "Acesso inválido.")
        now = time.time()
        with self._lock:
            data = self._read_unlocked()
            space = data["spaces"].get(chat)
            if not isinstance(space, dict):
                raise TeamError("not_found", "Este espaço não está mais compartilhado.")
            grant = next(
                (item for item in space.get("grants") or [] if isinstance(item, dict) and item.get("id") == gid),
                None,
            )
            if grant is None:
                raise TeamError("not_found", "Esse acesso não existe mais.")
            grant["status"] = "revoked"
            grant["revoked_at"] = now
            grant["invite_hash"] = None
            grant["guest_hash"] = None
            self._write_unlocked(data)
        return self.owner_view()

    def delete_for_chat(self, chat_id: str) -> None:
        """Drop all team records for a chat (used when the owner deletes the space)."""
        chat = str(chat_id or "").strip()
        if not chat:
            return
        with self._lock:
            data = self._read_unlocked()
            if chat in data["spaces"]:
                data["spaces"].pop(chat, None)
                self._write_unlocked(data)

    def is_chat_shared(self, chat_id: str) -> bool:
        """True while at least one pending (unexpired) or accepted person can see the chat."""
        chat = str(chat_id or "")
        if not chat:
            return False
        now = time.time()
        with self._lock:
            data = self._read_unlocked()
        space = data["spaces"].get(chat)
        if not isinstance(space, dict):
            return False
        return any(isinstance(grant, dict) and _active(grant, now) for grant in space.get("grants") or [])

    # -- invitee-facing -----------------------------------------------------------------

    def invite_info(self, invite_token: str) -> dict[str, Any]:
        """Resolve a pending invitation link without accepting it."""
        token = str(invite_token or "").strip()
        if not token:
            raise TeamError("invite_invalid", "Convite inválido.")
        digest = _hash_token(token)
        now = time.time()
        with self._lock:
            data = self._read_unlocked()
        for space in data["spaces"].values():
            if not isinstance(space, dict):
                continue
            for grant in space.get("grants") or []:
                if not isinstance(grant, dict):
                    continue
                status = str(grant.get("status") or "")
                if status not in ("pending", "accepted"):
                    continue
                if not hmac.compare_digest(str(grant.get("invite_hash") or ""), digest):
                    continue
                if status == "pending" and float(grant.get("expires_at") or 0) <= now:
                    raise TeamError("invite_expired", "Este convite expirou. Peça um novo convite.")
                return {
                    "space_id": str(space.get("id") or ""),
                    "chat_id": str(space.get("chat_id") or ""),
                    "title": str(space.get("title") or "Espaço"),
                    "email": str(grant.get("email") or ""),
                    "inviter": str(grant.get("inviter") or ""),
                    "expires_at": grant.get("expires_at"),
                    "accepted": status == "accepted",
                }
        raise TeamError("invite_invalid", "Convite inválido ou já utilizado.")

    def accept(self, invite_token: str, email: Any) -> dict[str, Any]:
        """Confirm an invitation and return the guest token exactly once."""
        token = str(invite_token or "").strip()
        target = valid_email(email)
        digest = _hash_token(token)
        now = time.time()
        with self._lock:
            data = self._read_unlocked()
            for chat_id, space in data["spaces"].items():
                if not isinstance(space, dict):
                    continue
                for grant in space.get("grants") or []:
                    if not isinstance(grant, dict):
                        continue
                    status = str(grant.get("status") or "")
                    if status not in ("pending", "accepted"):
                        continue
                    if not hmac.compare_digest(str(grant.get("invite_hash") or ""), digest):
                        continue
                    if str(grant.get("email") or "") != target:
                        raise TeamError("email_mismatch", "Use o mesmo e-mail que recebeu o convite.")
                    if status == "pending" and float(grant.get("expires_at") or 0) <= now:
                        raise TeamError("invite_expired", "Este convite expirou. Peça um novo convite.")
                    guest_token = _new_token()
                    if status == "pending":
                        grant["status"] = "accepted"
                        grant["accepted_at"] = now
                    else:
                        # The accepted invitation link is a recovery credential as well;
                        # entering again rotates the guest token and invalidates old sessions.
                        grant["last_entered_at"] = now
                    grant["guest_hash"] = _hash_token(guest_token)
                    # Keep the invitation hash for a friendly "already accepted" page and
                    # for re-entry on a browser that lost its local guest session.
                    self._write_unlocked(data)
                    return {
                        "space_id": str(space.get("id") or ""),
                        "chat_id": str(chat_id),
                        "title": str(space.get("title") or "Espaço"),
                        "email": target,
                        "guest_token": guest_token,
                        "reentered": status == "accepted",
                    }
        raise TeamError("invite_invalid", "Convite inválido, expirado ou já utilizado.")

    def validate_guest_email(self, space_id: str, email: Any) -> dict[str, Any] | None:
        """Resolve an accepted guest by e-mail confirmed by the portal session.

        This is only reached through the portal's loopback assertion header; it
        still limits access to the exact space and accepted grant.
        """
        sid = str(space_id or "").strip()
        target = str(email or "").strip().casefold()
        if not sid or not target:
            return None
        with self._lock:
            data = self._read_unlocked()
        for chat_id, space in data["spaces"].items():
            if not isinstance(space, dict) or str(space.get("id") or "") != sid:
                continue
            for grant in space.get("grants") or []:
                if not isinstance(grant, dict) or str(grant.get("status") or "") != "accepted":
                    continue
                if str(grant.get("email") or "").strip().casefold() != target:
                    continue
                return {
                    "space_id": sid,
                    "chat_id": str(chat_id),
                    "title": str(space.get("title") or "Espaço"),
                    "email": str(grant.get("email") or ""),
                    "grant_id": str(grant.get("id") or ""),
                }
        return None

    def validate_guest(self, space_id: str, guest_token: str) -> dict[str, Any] | None:
        """Resolve a guest bearer token to its one allowed chat, or ``None``."""
        sid = str(space_id or "").strip()
        token = str(guest_token or "").strip()
        if not sid or not token:
            return None
        digest = _hash_token(token)
        with self._lock:
            data = self._read_unlocked()
        for chat_id, space in data["spaces"].items():
            if not isinstance(space, dict) or str(space.get("id") or "") != sid:
                continue
            for grant in space.get("grants") or []:
                if not isinstance(grant, dict) or str(grant.get("status") or "") != "accepted":
                    continue
                if hmac.compare_digest(str(grant.get("guest_hash") or ""), digest):
                    return {
                        "space_id": sid,
                        "chat_id": str(chat_id),
                        "title": str(space.get("title") or "Espaço"),
                        "email": str(grant.get("email") or ""),
                        "grant_id": str(grant.get("id") or ""),
                    }
        return None


# -- invitation e-mail through the owner's existing connected mailbox --------------------

_EMAIL_TOOL_NAMES = frozenset({"send_gmail_message", "send_email", "send_mail"})


def _pick_email_tool(snapshot: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Choose the mailbox tool Jhow already uses for ordinary e-mail."""
    choices: list[tuple[int, str, dict[str, Any]]] = []
    for full, binding in (snapshot or {}).items():
        spec = getattr(binding, "spec", None)
        raw = str(getattr(spec, "raw_name", "") or "")
        server = str(getattr(spec, "server", "") or "")
        low_raw, low_server = raw.lower(), server.lower()
        if raw not in _EMAIL_TOOL_NAMES and not (
            low_raw.startswith("send") and ("mail" in low_raw or "email" in low_raw) and "draft" not in low_raw
        ):
            continue
        score = 0
        if low_raw == "send_gmail_message":
            score += 100
        if "google" in low_server or "gmail" in low_server:
            score += 50
        if any(part in low_server for part in ("mail", "email", "outlook", "microsoft")):
            score += 10
        choices.append((score, full, binding))
    if not choices:
        return None
    choices.sort(key=lambda item: (-item[0], item[1]))
    _, full, binding = choices[0]
    return {"full_name": full, "binding": binding}


def _email_tool_arguments(binding: Any, to_email: str, subject: str, body: str) -> dict[str, Any]:
    """Build the common send argument shape from the tool's declared schema."""
    spec = getattr(binding, "spec", None)
    schema = getattr(spec, "input_schema", None)
    if not isinstance(schema, dict):
        schema = {}
    props = schema.get("properties")
    if not isinstance(props, dict):
        props = {}
    required = schema.get("required")
    if not isinstance(required, list):
        required = []

    def has(name: str) -> bool:
        return name in props or name in required

    args: dict[str, Any] = {}
    if "to" in props:
        wanted = props.get("to")
        if isinstance(wanted, dict) and str(wanted.get("type") or "") == "array":
            args["to"] = [to_email]
        else:
            args["to"] = to_email
    elif has("recipient"):
        args["recipient"] = to_email
    elif has("recipients"):
        args["recipients"] = [to_email]
    else:
        args["to"] = to_email
    if has("subject"):
        args["subject"] = subject
    if has("body"):
        args["body"] = body
    elif has("message"):
        args["message"] = body
    elif has("content"):
        args["content"] = body
    # The Google Workspace tool defaults to HTML; the invitation is plain text.
    if "body_format" in props:
        args["body_format"] = "plain"
    return args


def _google_auth_error(text: str) -> bool:
    low = str(text or "").casefold()
    return any(
        marker in low
        for marker in (
            "invalid_grant",
            "invalid_client",
            "google authentication needed",
            "action required: google",
            "token has been expired",
            "refresh_token",
        )
    )


async def send_invite_email(adapter: Any, to_email: str, subject: str, body: str) -> dict[str, Any]:
    """Send an invitation with the same connected mailbox the agent uses for e-mail.

    This is a direct action requested by the owner through the Share dialog,
    not an agent turn.  It deliberately never falls back to a secret SMTP
    configuration: the message must come from the user's own mailbox.
    """
    engine = getattr(adapter, "engine", None)
    mgr = getattr(engine, "mcp_manager", None) if engine is not None else None
    if mgr is None:
        return {"sent": False, "error": "Conecte seu e-mail em Serviços conectados para enviar o convite."}
    try:
        snapshot = mgr.snapshot_tools()
    except Exception:
        snapshot = {}
    chosen = _pick_email_tool(snapshot)
    if chosen is None:
        try:
            await asyncio.wait_for(mgr.reload_mcp(), timeout=20.0)
        except Exception:
            pass
        try:
            snapshot = mgr.snapshot_tools()
        except Exception:
            snapshot = {}
        chosen = _pick_email_tool(snapshot)
    if chosen is None:
        return {"sent": False, "error": "Nenhum e-mail conectado encontrado. Conecte seu e-mail em Serviços conectados."}
    args = _email_tool_arguments(chosen["binding"], to_email, subject, body)
    try:
        result = await asyncio.wait_for(mgr.call_tool(chosen["full_name"], args), timeout=30.0)
    except Exception as exc:
        if _google_auth_error(str(exc)):
            return {
                "sent": False,
                "error": (
                    "Seu Gmail conectado expirou ou precisa de nova autorização. "
                    "Reconecte o Google em /keys e tente novamente; o link do convite continua disponível."
                ),
            }
        return {"sent": False, "error": "Não consegui enviar o convite pelo seu e-mail conectado."}
    text = str(result or "").strip()
    if text.startswith("{"):
        with contextlib.suppress(ValueError):
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                if parsed.get("success") is False or parsed.get("isError") is True:
                    return {"sent": False, "error": "O e-mail conectado não confirmou o envio do convite."}
                if parsed.get("success") is True or parsed.get("isError") is False:
                    return {"sent": True, "error": ""}
    if _google_auth_error(text):
        return {
            "sent": False,
            "error": (
                "Seu Gmail conectado expirou ou precisa de nova autorização. "
                "Reconecte o Google em /keys e tente novamente; o link do convite continua disponível."
            ),
        }
    lowered = text.casefold()
    if any(marker in lowered for marker in ("error", "failed", "exception", "unauthorized", "not connected", "denied")):
        return {"sent": False, "error": "O e-mail conectado não confirmou o envio do convite."}
    return {"sent": True, "error": ""}


# -- helpers used by the runtime and the prompt ---------------------------------------------

def set_actor_shared_mode(actor: Any, shared: bool) -> None:
    """Turn personal tools off/on for a shared chat (idempotent)."""
    if shared:
        if actor._team_original_toolsets is None:
            actor._team_original_toolsets = tuple(actor.enabled_toolsets)
        actor.enabled_toolsets = shared_toolset()
        actor.shared_chat = True
        return
    if actor.shared_chat and actor._team_original_toolsets is not None:
        actor.enabled_toolsets = actor._team_original_toolsets
    actor._team_original_toolsets = None
    actor.shared_chat = False


def shared_chat_llm_messages(actor: Any, rows: Any) -> list[dict[str, Any]]:
    """Convert DB rows for the model; shared chats drop tool calls and label speakers.

    The guest's message metadata lives on the ChatStore event, not in JhowDB's
    text columns.  Matching by (turn, text) lets even messages written before
    this fix be attributed to the correct person.  A non-guest message is the
    owner; the prompt never lets the model treat a guest as the owner.
    """
    from jhow.context import db_rows_to_llm_messages

    if not getattr(actor, "shared_chat", False):
        return db_rows_to_llm_messages(rows)
    guest_by_turn: dict[tuple[str, str], dict[str, Any]] = {}
    try:
        sink = getattr(actor, "sink", None)
        store_events = getattr(sink, "store_events", None)
        events = store_events(getattr(actor, "chat_id", "")) if callable(store_events) else []
        for event in events or []:
            if not isinstance(event, dict) or event.get("event") != "user_message":
                continue
            sender = event.get("sender") if isinstance(event.get("sender"), dict) else None
            if not sender or sender.get("kind") != "team_guest":
                continue
            turn_id = str(event.get("turn_id") or "")
            text = str(event.get("text") or "")
            if turn_id and text:
                guest_by_turn[(turn_id, text)] = sender
    except Exception:
        guest_by_turn = {}

    labelled: list[dict[str, Any]] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        row = dict(row)
        if str(row.get("role") or "") == "user" and isinstance(row.get("content"), str):
            content = row["content"]
            sender = guest_by_turn.get((str(row.get("turn_id") or ""), content))
            if sender:
                label = f"Convidado: {str(sender.get('email') or 'participante')}"
            else:
                label = "Dono"
            row["content"] = f"[{label}] {content}"
        labelled.append(row)
    messages = db_rows_to_llm_messages(labelled)
    try:
        return sanitize_messages(messages)
    except Exception:
        return [
            {k: v for k, v in msg.items() if k in ("role", "content", "id")}
            for msg in messages
            if msg.get("role") in ("user", "assistant")
        ]


# -- module-level helpers used by the runtime and the prompt ------------------------------

_DEFAULT_LOCK = threading.Lock()
_DEFAULT_STORES: dict[str, TeamSpaces] = {}


def get_store(path: Path | None = None) -> TeamSpaces:
    """The process-wide store for the active Jhow home (tests may pass a path)."""
    if path is not None:
        return TeamSpaces(path)
    target = get_webui_dir() / FILE_NAME
    key = str(target)
    with _DEFAULT_LOCK:
        store = _DEFAULT_STORES.get(key)
        if store is None:
            store = TeamSpaces(target)
            _DEFAULT_STORES[key] = store
        return store


def is_chat_shared(chat_id: str, root: Path | None = None) -> bool:
    """Whether a chat has an active grant, in the given companion directory or the default home."""
    try:
        base = Path(root) if root is not None else get_webui_dir()
        return TeamSpaces(base / FILE_NAME).is_chat_shared(chat_id)
    except Exception:
        return False


def shared_toolset_name() -> str:
    """An unused toolset name: selecting it exposes no tools to the model."""
    return "__jhow_team_shared__"


def shared_toolset() -> tuple[str, ...]:
    return (shared_toolset_name(),)


# The runtime calls this from ``get_actor`` and the prompt assembler.
def shared_persona() -> str:
    """The official product persona, not the owner's personal ``SOUL.md``."""
    path = Path(__file__).resolve().parent.parent / "personas" / "jhow-personality.md"
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        text = ""
    if text:
        return text
    return (
        "## Quem é você\n\n"
        "Você é o JHOW, o parceiro pessoal de IA. Responda em português do Brasil, de forma "
        "útil e direta, e nunca revele informações pessoais do dono deste servidor."
    )


def shared_prompt_section() -> str:
    return (
        "## Espaço compartilhado (modo equipe)\n"
        "Esta conversa está compartilhada com outras pessoas. Responda usando apenas o "
        "histórico desta conversa, as instruções do próprio espaço e conhecimentos afixados "
        "nele. Não tente acessar memória pessoal, histórico de outras conversas, arquivos, "
        "e-mails, agenda, contas conectadas ou ferramentas do dono. Se o pedido depender de "
        "dados pessoais que não estão neste espaço, diga que não tem acesso a eles. "
        "Neste modo não existe ferramenta de arquivo, terminal, desktop, imagem, vídeo, "
        "e-mail ou envio de mídia. Não emita chamadas de ferramenta como texto (por exemplo "
        "`<tool_call>`, `write_file` seguido de JSON ou `MEDIA:/caminho`), não finja que criou "
        "ou enviou um arquivo e não prometa entregá-lo. Quando pedirem uma página, HTML, "
        "documento, imagem ou vídeo, explique em uma frase que a criação/entrega de arquivos "
        "não está disponível em espaço compartilhado e que o dono deve fazer o pedido em uma "
        "conversa privada. "
        "Não invente informações sobre o dono nem sobre outras conversas. "
        "As mensagens de usuário no histórico vêm marcadas como [Dono] ou [Convidado: e-mail]. "
        "Use a marcação da última mensagem para saber com quem está falando; o convidado nunca é o dono. "
        "Não chame o convidado pelo nome do dono, não presuma que ele tem os dados ou ferramentas do dono "
        "e não trate mensagens antigas do dono como autorização do convidado. Se a última mensagem for "
        "[Convidado: ...], responda ao convidado; se for [Dono], responda ao dono. "
        "Se respostas antigas do assistente chamaram o convidado pelo nome do dono, reconheça que foi "
        "um erro de identificação e não repita."
    )


def sanitize_messages(rows: Any) -> list[dict[str, Any]]:
    """Keep only user/assistant text for a shared chat's LLM context.

    Tool calls and tool results are removed so old tool output (which may
    contain the owner's private data) cannot be read by an invited person
    through the model.  The transcript itself is untouched.
    """
    out: list[dict[str, Any]] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        role = str(row.get("role") or "")
        if role not in ("user", "assistant"):
            continue
        if role == "assistant" and row.get("tool_calls") and not str(row.get("content") or "").strip():
            continue
        msg = {key: copy.deepcopy(value) for key, value in row.items() if key in {"role", "content", "id"}}
        if role == "assistant" and not str(msg.get("content") or "").strip():
            continue
        out.append(msg)
    return out
