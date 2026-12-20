"""Team-space invitations, scoped guest access, revocation and e-mail tool selection."""

from __future__ import annotations

import asyncio
import importlib
import json
import time
import types
import unittest
from pathlib import Path

from _loader import temp_dir
from test_auth_devices import _companion_pkg


class TeamSpacesTest(unittest.TestCase):
    def setUp(self):
        pkg = _companion_pkg()
        self.mod = importlib.import_module(f"{pkg}.modules.team_spaces")
        self.folder = Path(temp_dir("companion-team-"))
        self.path = self.folder / "team_spaces.json"
        self.team = self.mod.TeamSpaces(self.path)

    def _share(self, chat: str = "chat-1", email: str = "456@example.com"):
        return self.team.share(chat, email, title="Projeto X", inviter="Jhow")

    def test_share_accept_is_scoped_to_one_chat(self):
        first = self._share()
        second = self._share("chat-2", "789@example.com")
        info = self.team.invite_info(first["invite_token"])
        self.assertEqual(info["email"], "456@example.com")
        self.assertEqual(info["title"], "Projeto X")
        self.assertTrue(self.team.is_chat_shared("chat-1"))
        self.assertTrue(self.team.is_chat_shared("chat-2"))

        with self.assertRaises(self.mod.TeamError) as wrong:
            self.team.accept(first["invite_token"], "other@example.com")
        self.assertEqual(wrong.exception.code, "email_mismatch")

        accepted = self.team.accept(first["invite_token"], "456@example.com")
        self.assertEqual(accepted["chat_id"], "chat-1")
        self.assertIn("guest_token", accepted)
        self.assertEqual(self.team.validate_guest(accepted["space_id"], accepted["guest_token"])["chat_id"], "chat-1")
        # The token from chat-1 never resolves through chat-2's space id.
        self.assertIsNone(self.team.validate_guest(second["space_id"], accepted["guest_token"]))
        # A used invitation can only reopen the same space, and rotates the guest token.
        reentered = self.team.accept(first["invite_token"], "456@example.com")
        self.assertTrue(reentered["reentered"])
        self.assertEqual(reentered["chat_id"], "chat-1")
        self.assertIsNone(self.team.validate_guest(accepted["space_id"], accepted["guest_token"]))
        self.assertEqual(
            self.team.validate_guest(reentered["space_id"], reentered["guest_token"])["chat_id"], "chat-1"
        )

    def test_accepted_invite_link_can_reenter_and_rotates_the_guest_token(self):
        shared = self._share()
        accepted = self.team.accept(shared["invite_token"], "456@example.com")
        info = self.team.invite_info(shared["invite_token"])
        self.assertTrue(info["accepted"])
        self.assertEqual(info["space_id"], accepted["space_id"])
        self.assertEqual(info["chat_id"], "chat-1")
        with self.assertRaises(self.mod.TeamError) as wrong:
            self.team.accept(shared["invite_token"], "other@example.com")
        self.assertEqual(wrong.exception.code, "email_mismatch")
        reentered = self.team.accept(shared["invite_token"], "456@example.com")
        self.assertTrue(reentered["reentered"])
        self.assertNotEqual(reentered["guest_token"], accepted["guest_token"])
        self.assertIsNone(self.team.validate_guest(accepted["space_id"], accepted["guest_token"]))
        self.assertIsNotNone(self.team.validate_guest(reentered["space_id"], reentered["guest_token"]))
        people = self.team.owner_view()["spaces"][0]["people"]
        self.assertEqual(len(people), 1)
        self.assertEqual(people[0]["status"], "accepted")

    def test_portal_email_resolves_only_an_accepted_grant_for_that_space(self):
        shared = self._share()
        pending = self._share("chat-2", "789@example.com")
        pending_space = self.team.invite_info(pending["invite_token"])["space_id"]
        self.assertIsNone(self.team.validate_guest_email(pending_space, "789@example.com"))
        accepted = self.team.accept(shared["invite_token"], "456@example.com")
        grant = self.team.validate_guest_email(accepted["space_id"], "456@example.com")
        self.assertIsNotNone(grant)
        self.assertEqual(grant["chat_id"], "chat-1")
        self.assertIsNone(self.team.validate_guest_email(accepted["space_id"], "other@example.com"))
        self.assertIsNone(self.team.validate_guest_email(pending_space, "456@example.com"))

    def test_tokens_are_not_stored_in_clear_on_disk(self):
        shared = self._share()
        self.assertNotIn(shared["invite_token"], self.path.read_text(encoding="utf-8"))
        accepted = self.team.accept(shared["invite_token"], "456@example.com")
        self.assertNotIn(accepted["guest_token"], self.path.read_text(encoding="utf-8"))
        self.assertNotIn(shared["invite_token"], self.path.read_text(encoding="utf-8"))

    def test_pending_invitation_resend_rotates_the_link(self):
        first = self._share()
        second = self._share()
        self.assertNotEqual(first["invite_token"], second["invite_token"])
        with self.assertRaises(self.mod.TeamError) as old:
            self.team.invite_info(first["invite_token"])
        self.assertEqual(old.exception.code, "invite_invalid")
        self.assertEqual(self.team.invite_info(second["invite_token"])["email"], "456@example.com")

    def test_already_accepted_email_cannot_be_invited_again(self):
        shared = self._share()
        self.team.accept(shared["invite_token"], "456@example.com")
        with self.assertRaises(self.mod.TeamError) as again:
            self._share()
        self.assertEqual(again.exception.code, "already_member")

    def test_expired_invitation_is_rejected_and_hides_the_space(self):
        shared = self._share()
        data = json.loads(self.path.read_text(encoding="utf-8"))
        data["spaces"]["chat-1"]["grants"][0]["expires_at"] = time.time() - 1
        self.path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(self.mod.TeamError) as info:
            self.team.invite_info(shared["invite_token"])
        self.assertEqual(info.exception.code, "invite_expired")
        with self.assertRaises(self.mod.TeamError) as accept:
            self.team.accept(shared["invite_token"], "456@example.com")
        self.assertEqual(accept.exception.code, "invite_expired")
        self.assertFalse(self.team.is_chat_shared("chat-1"))
        self.assertEqual(self.team.owner_view()["spaces"], [])

    def test_revocation_invalidates_the_guest_token_immediately(self):
        shared = self._share()
        accepted = self.team.accept(shared["invite_token"], "456@example.com")
        people = self.team.owner_view()["spaces"][0]["people"]
        self.assertEqual(people[0]["status"], "accepted")
        self.team.revoke("chat-1", people[0]["id"])
        self.assertIsNone(self.team.validate_guest(accepted["space_id"], accepted["guest_token"]))
        self.assertFalse(self.team.is_chat_shared("chat-1"))
        self.assertEqual(self.team.owner_view()["spaces"], [])

    def test_delete_for_chat_removes_the_share(self):
        shared = self._share()
        self.assertTrue(self.team.is_chat_shared("chat-1"))
        self.team.delete_for_chat("chat-1")
        self.assertFalse(self.team.is_chat_shared("chat-1"))
        with self.assertRaises(self.mod.TeamError):
            self.team.invite_info(shared["invite_token"])

    def test_invalid_email_is_rejected(self):
        with self.assertRaises(self.mod.TeamError) as exc:
            self._share(email="not-an-email")
        self.assertEqual(exc.exception.code, "invalid_email")

    def test_sanitize_messages_drops_tool_output(self):
        rows = [
            {"role": "user", "content": "oi"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "1"}]},
            {"role": "tool", "content": "segredo de outra conversa", "tool_name": "session_search"},
            {"role": "assistant", "content": "resposta final"},
        ]
        cleaned = self.mod.sanitize_messages(rows)
        self.assertEqual([row["role"] for row in cleaned], ["user", "assistant"])
        self.assertEqual(cleaned[-1]["content"], "resposta final")
        self.assertNotIn("tool_calls", cleaned[0])


class EmailToolSelectionTest(unittest.TestCase):
    def setUp(self):
        pkg = _companion_pkg()
        self.mod = importlib.import_module(f"{pkg}.modules.team_spaces")

    def _binding(self, raw: str, server: str, props: dict | None = None):
        spec = types.SimpleNamespace(
            raw_name=raw,
            server=server,
            input_schema={"properties": props or {"to": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}}},
        )
        return types.SimpleNamespace(spec=spec)

    def test_prefers_google_send_gmail_message(self):
        google = self._binding(
            "send_gmail_message", "google-workspace",
            {"to": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}, "body_format": {"type": "string"}},
        )
        other = self._binding("send_mail", "outlook")
        chosen = self.mod._pick_email_tool({
            "mcp__outlook__send_mail": other,
            "mcp__google_workspace__send_gmail_message": google,
        })
        self.assertEqual(chosen["full_name"], "mcp__google_workspace__send_gmail_message")
        args = self.mod._email_tool_arguments(google, "456@example.com", "Assunto", "Corpo")
        self.assertEqual(args["to"], "456@example.com")
        self.assertEqual(args["subject"], "Assunto")
        self.assertEqual(args["body"], "Corpo")
        self.assertEqual(args["body_format"], "plain")

    def test_no_connected_email_tool_returns_none(self):
        self.assertIsNone(self.mod._pick_email_tool({}))

    def test_invite_email_uses_the_connected_mailbox_tool(self):
        google = self._binding(
            "send_gmail_message", "google-workspace",
            {"to": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}},
        )
        calls = []

        class FakeManager:
            def snapshot_tools(self):
                return {"mcp__google_workspace__send_gmail_message": google}

            async def reload_mcp(self):
                return {}

            async def call_tool(self, name, args):
                calls.append((name, args))
                return "Email sent successfully"

        adapter = types.SimpleNamespace(engine=types.SimpleNamespace(mcp_manager=FakeManager()))
        result = asyncio.run(self.mod.send_invite_email(adapter, "456@example.com", "Assunto", "Corpo"))
        self.assertTrue(result["sent"])
        self.assertEqual(len(calls), 1)
        name, args = calls[0]
        self.assertEqual(name, "mcp__google_workspace__send_gmail_message")
        self.assertEqual(args["to"], "456@example.com")
        self.assertEqual(args["subject"], "Assunto")
        self.assertEqual(args["body"], "Corpo")


if __name__ == "__main__":
    unittest.main()
