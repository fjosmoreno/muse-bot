import json
import tempfile
import unittest
from pathlib import Path

from jhow.paths import bind_jhow_home, reset_jhow_home

from companion.modules import proactive, routines


class ProactiveToolsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="proactive-test-")
        self.home = Path(self._tmp.name)
        (self.home / "companion").mkdir(parents=True)
        (self.home / "companion" / "companion.json").write_text(json.dumps({
            "chat_id": "main-chat", "timezone": "America/Sao_Paulo", "schema_version": 1,
        }), encoding="utf-8")
        self._token = bind_jhow_home(self.home)
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(reset_jhow_home, self._token)

    def test_watchlist_roundtrip(self) -> None:
        added = json.loads(proactive.handle_proactive_watch({
            "action": "add", "name": "Virada Digital", "check": "Conferir preço e estoque da página de vendas",
            "source": "https://example.invalid/virada", "cadence": "every_check",
        }))
        self.assertTrue(added["success"])
        watch_id = added["watch"]["id"]
        state_path = self.home / "companion" / "proactive.json"
        self.assertTrue(state_path.is_file())

        listed = json.loads(proactive.handle_proactive_watch({"action": "list"}))
        self.assertEqual([w["name"] for w in listed["watches"]], ["Virada Digital"])

        updated = json.loads(proactive.handle_proactive_watch({
            "action": "update", "id": watch_id, "last_result": "12x de R$ 35,89; sem 3x",
        }))
        self.assertTrue(updated["success"])
        self.assertTrue(updated["watch"]["last_checked"])
        self.assertEqual(updated["watch"]["last_result"], "12x de R$ 35,89; sem 3x")

        recorded = json.loads(proactive.handle_proactive_watch({
            "action": "record", "summary": "Página conferida; nada novo", "message": False,
        }))
        self.assertTrue(recorded["success"])
        self.assertIn("Página conferida", state_path.read_text(encoding="utf-8"))

        removed = json.loads(proactive.handle_proactive_watch({"action": "remove", "id": watch_id}))
        self.assertTrue(removed["success"])
        self.assertEqual(json.loads(proactive.handle_proactive_watch({"action": "list"}))["watches"], [])

    def test_rejects_missing_watch_fields(self) -> None:
        result = json.loads(proactive.handle_proactive_watch({"action": "add", "name": "Só nome"}))
        self.assertFalse(result["success"])
        result = json.loads(proactive.handle_proactive_watch({"action": "update", "id": "missing"}))
        self.assertFalse(result["success"])

    def test_context_includes_goals_chats_files_and_watchlist(self) -> None:
        (self.home / "companion" / "chats.json").write_text(json.dumps({
            "main-chat": {"title": "Projeto Virada", "preview": "Página pronta para a live", "updated_at": "2026-12-17T18:00:00+00:00"},
            "side-chat": {"title": "Outro projeto", "preview": "preço conferido", "updated_at": "2026-12-17T17:00:00+00:00"},
        }), encoding="utf-8")
        (self.home / "companion" / "goals.json").write_text(json.dumps([{
            "id": "g1", "title": "Perder 5 kg", "steps": [{"text": "Pesagem", "status": "doing", "note": "110,7 kg"}],
            "done": False, "paused": False,
        }]), encoding="utf-8")
        creations = self.home / "companion" / "criacoes" / "documentos"
        creations.mkdir(parents=True)
        (creations / "virada.html").write_text("<html></html>", encoding="utf-8")
        proactive.handle_proactive_watch({"action": "add", "name": "Virada", "check": "preço"})

        payload = json.loads(proactive.handle_proactive_context({}))
        self.assertEqual(payload["main_chat"], "main-chat")
        self.assertEqual(payload["timezone"], "America/Sao_Paulo")
        self.assertEqual(payload["goals"][0]["title"], "Perder 5 kg")
        self.assertEqual(payload["recent_chats"][0]["title"], "Projeto Virada")
        self.assertEqual(payload["watches"][0]["name"], "Virada")
        self.assertIn("documentos/virada.html", [f["name"] for f in payload["recent_files"]])

    def test_prompts_drive_investigation_and_tools(self) -> None:
        for text in (routines.CHECKIN_PROMPT, routines.BRIEF_PROMPT):
            self.assertIn("proactive_context", text)
        self.assertIn("proactive_watch", routines.CHECKIN_PROMPT)
        self.assertIn("[SILENT]", routines.CHECKIN_PROMPT)
        self.assertIn("preços", routines.CHECKIN_PROMPT)
        self.assertNotIn("não faça nenhuma ação externa", routines.CHECKIN_PROMPT)

    def test_registers_both_tools(self) -> None:
        class Context:
            def __init__(self) -> None:
                self.names: list[str] = []

            def register_tool(self, **kwargs) -> None:
                self.names.append(kwargs["name"])

        ctx = Context()
        proactive.register_tools(ctx)
        self.assertEqual(ctx.names, ["proactive_context", "proactive_watch"])


if __name__ == "__main__":
    unittest.main()
