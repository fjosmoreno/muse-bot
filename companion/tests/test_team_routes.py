"""End-to-end route tests for team sharing: owner invite, guest accept, scoped chat and revoke."""

from __future__ import annotations

import importlib
import unittest
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch

from starlette.testclient import TestClient

from _loader import chat_store, temp_dir
from test_auth_devices import _companion_pkg


class TeamRoutesTest(unittest.TestCase):
    def setUp(self):
        pkg = _companion_pkg()
        auth_mod = importlib.import_module(f"{pkg}.auth")
        devices_mod = importlib.import_module(f"{pkg}.devices")
        media_mod = importlib.import_module(f"{pkg}.media")
        self.server_mod = importlib.import_module(f"{pkg}.server")
        self.folder = Path(temp_dir("companion-team-routes-"))
        self.adapter = self._stub(auth_mod, devices_mod, media_mod, self.folder)
        self.app = self.server_mod.build_app(self.adapter)

    @staticmethod
    def _stub(auth_mod, devices_mod, media_mod, folder):
        class StubAdapter:
            def __init__(self):
                self.webui_dir = folder
                self.tokens = auth_mod.TokenIssuer(None)
                self.devices = devices_mod.Devices(folder)
                self.media = media_mod.MediaStore(folder)
                self.store = chat_store(folder)
                self.web_dist = folder / "web-dist"
                self.socket_devices = {}
                self._turns = {}
                self.submitted = []

            def attach(self, chat_id, socket):
                pass

            def detach_all(self, socket):
                pass

            def get_active_turn(self, chat_id):
                return None

            async def submit(self, chat_id, text, turn_id=None, attachments=None, *, sender=None):
                self.submitted.append({"chat_id": chat_id, "text": text, "sender": sender})
                self.store.append(
                    chat_id,
                    {"event": "user_message", "text": text, "turn_id": turn_id, "sender": sender,
                     "starts_turn": True, "turn_phase": "user"},
                )

        return StubAdapter()

    def _owner_token(self, client):
        boot = client.get("/webui/bootstrap")
        self.assertEqual(boot.status_code, 200, boot.text)
        return boot.json()["api_token"]

    def test_guest_page_sets_the_state_before_starting_the_chat(self):
        html = self.server_mod.team_web.TEAM_PAGE_HTML
        self.assertLess(html.index('var token = "";'), html.index("if (inviteToken) startInvite();"))

    def test_invite_accept_scope_and_revoke(self):
        chat_id = self.adapter.store.create()
        self.adapter.store.set_title(chat_id, "Projeto em equipe")
        other_id = self.adapter.store.create()
        self.adapter.store.append(
            other_id,
            {"event": "user_message", "text": "conversa privada do dono", "turn_id": "p1", "turn_phase": "user"},
        )
        self.adapter.store.append(
            chat_id,
            {"event": "user_message", "text": "mensagem anterior do dono", "turn_id": "t0", "turn_phase": "user"},
        )
        self.adapter.store.append(
            chat_id,
            {"event": "message", "text": "resposta anterior", "turn_phase": "answer", "turn_id": "t0",
             "source": {"kind": "assistant"}},
        )
        self.adapter.store.append(
            chat_id,
            {"event": "message", "text": "detalhe de ferramenta", "kind": "tool_hint", "turn_phase": "activity"},
        )

        with TestClient(self.app, client=("127.0.0.1", 50123), base_url="http://127.0.0.1:8766") as client:
            owner = self._owner_token(client)
            owner_headers = {"Authorization": f"Bearer {owner}"}

            shared = client.post(
                "/api/webui/team",
                headers=owner_headers,
                json={"action": "share", "chat_id": chat_id, "email": "456@example.com"},
            )
            self.assertEqual(shared.status_code, 200, shared.text)
            body = shared.json()
            self.assertTrue(body["ok"])
            self.assertFalse(body["email_sent"])  # no connected mailbox in the test stub
            invite_path = urlsplit(body["invite_url"]).path
            invite_token = invite_path.rsplit("/", 1)[-1]
            self.assertEqual(client.get(invite_path).status_code, 200)
            info = client.get(f"/equipe/api/invite/{invite_token}").json()
            self.assertEqual(info["email"], "456@example.com")
            self.assertEqual(info["title"], "Projeto em equipe")

            accepted = client.post("/equipe/api/accept", json={"token": invite_token, "email": "456@example.com"})
            self.assertEqual(accepted.status_code, 200, accepted.text)
            guest = accepted.json()
            guest_token = guest["guest_token"]
            space_id = guest["space_id"]
            guest_headers = {"Authorization": f"Bearer {guest_token}"}
            self.assertNotEqual(guest_token, invite_token)

            thread = client.get(f"/equipe/api/space/{space_id}/thread", headers=guest_headers)
            self.assertEqual(thread.status_code, 200, thread.text)
            payload = thread.json()
            texts = [message["text"] for message in payload["messages"]]
            self.assertIn("mensagem anterior do dono", texts)
            self.assertIn("resposta anterior", texts)
            self.assertNotIn("detalhe de ferramenta", texts)
            self.assertNotIn("conversa privada do dono", texts)
            self.assertEqual(payload["messages"][0]["author"], "owner")
            self.assertEqual(payload["messages"][1]["author"], "assistant")

            sent = client.post(
                f"/equipe/api/space/{space_id}/message",
                headers=guest_headers,
                json={"text": "Oi Jhow, vamos trabalhar"},
            )
            self.assertEqual(sent.status_code, 200, sent.text)
            self.assertEqual(self.adapter.submitted[-1]["chat_id"], chat_id)
            self.assertEqual(self.adapter.submitted[-1]["sender"]["kind"], "team_guest")

            # The guest bearer is not an owner session; it cannot use the owner's API.
            denied = client.get("/api/sessions", headers=guest_headers)
            self.assertEqual(denied.status_code, 401)
            denied_owner_api = client.get("/api/webui/team", headers=guest_headers)
            self.assertEqual(denied_owner_api.status_code, 401)

            view = client.get("/api/webui/team", headers=owner_headers).json()
            self.assertEqual(view["spaces"][0]["chat_id"], chat_id)
            person = view["spaces"][0]["people"][0]
            self.assertEqual(person["email"], "456@example.com")
            self.assertEqual(person["status"], "accepted")

            revoked = client.post(
                "/api/webui/team",
                headers=owner_headers,
                json={"action": "revoke", "chat_id": chat_id, "grant_id": person["id"]},
            )
            self.assertEqual(revoked.status_code, 200, revoked.text)
            self.assertEqual(client.get(f"/equipe/api/space/{space_id}/thread", headers=guest_headers).status_code, 401)
            self.assertEqual(
                client.post(
                    f"/equipe/api/space/{space_id}/message",
                    headers=guest_headers,
                    json={"text": "depois de revogado"},
                ).status_code,
                401,
            )

    def test_main_chat_cannot_be_shared(self):
        chat_id = self.adapter.store.create()
        with TestClient(self.app, client=("127.0.0.1", 50124), base_url="http://127.0.0.1:8766") as client:
            owner = self._owner_token(client)
            with patch.object(
                self.server_mod.companion_state, "read_companion_state", return_value={"chat_id": chat_id}
            ):
                res = client.post(
                    "/api/webui/team",
                    headers={"Authorization": f"Bearer {owner}"},
                    json={"action": "share", "chat_id": chat_id, "email": "456@example.com"},
                )
            self.assertEqual(res.status_code, 400)
            self.assertEqual(res.json()["error"], "chat_not_shareable")

    def test_guest_enters_with_portal_email_assertion_without_a_guest_token(self):
        chat_id = self.adapter.store.create()
        self.adapter.store.set_title(chat_id, "Projeto com sessão")
        with TestClient(self.app, client=("127.0.0.1", 50126), base_url="http://127.0.0.1:8766") as client:
            owner = self._owner_token(client)
            shared = client.post(
                "/api/webui/team",
                headers={"Authorization": f"Bearer {owner}"},
                json={"action": "share", "chat_id": chat_id, "email": "456@example.com"},
            ).json()
            invite = urlsplit(shared["invite_url"]).path.rsplit("/", 1)[-1]
            pending_space = shared["spaces"][0]["space_id"]
            # A pending invitation is not a membership yet.
            self.assertEqual(
                client.get(
                    f"/equipe/api/space/{pending_space}/thread",
                    headers={"x-jhow-portal-email": "456@example.com"},
                ).status_code,
                401,
            )
            accepted = client.post("/equipe/api/accept", json={"token": invite, "email": "456@example.com"}).json()
            space_id = accepted["space_id"]
            # The portal's signed-in e-mail is enough; no guest bearer/local token is needed.
            allowed = client.get(
                f"/equipe/api/space/{space_id}/thread",
                headers={"x-jhow-portal-email": "456@example.com"},
            )
            self.assertEqual(allowed.status_code, 200, allowed.text)
            self.assertEqual(
                client.get(
                    f"/equipe/api/space/{space_id}/thread",
                    headers={"x-jhow-portal-email": "other@example.com"},
                ).status_code,
                401,
            )
            self.assertEqual(client.get(f"/equipe/api/space/{space_id}/thread").status_code, 401)

    def test_guest_message_slash_command_is_blocked(self):
        chat_id = self.adapter.store.create()
        self.adapter.store.set_title(chat_id, "Projeto")
        with TestClient(self.app, client=("127.0.0.1", 50125), base_url="http://127.0.0.1:8766") as client:
            owner = self._owner_token(client)
            shared = client.post(
                "/api/webui/team",
                headers={"Authorization": f"Bearer {owner}"},
                json={"action": "share", "chat_id": chat_id, "email": "456@example.com"},
            ).json()
            token = urlsplit(shared["invite_url"]).path.rsplit("/", 1)[-1]
            accepted = client.post("/equipe/api/accept", json={"token": token, "email": "456@example.com"}).json()
            headers = {"Authorization": f"Bearer {accepted['guest_token']}"}
            res = client.post(
                f"/equipe/api/space/{accepted['space_id']}/message",
                headers=headers,
                json={"text": "/stop"},
            )
            self.assertEqual(res.status_code, 400)
            self.assertEqual(res.json()["error"], "slash_not_allowed")
            self.assertEqual(self.adapter.submitted, [])
            self.assertEqual(
                client.get(f"/equipe/api/space/{accepted['space_id']}/thread", headers={}).status_code,
                401,
            )


if __name__ == "__main__":
    unittest.main()
