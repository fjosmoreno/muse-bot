"""Tests for the tenant-side Jhow Desktop Bridge tool."""
from __future__ import annotations

import base64
import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from jhow.tools.desktop_bridge import desktop_handler


class DesktopToolTest(unittest.TestCase):
    def test_unknown_action_does_not_call_the_bridge(self):
        with patch("jhow.tools.desktop_bridge._call_bridge") as call:
            result = json.loads(desktop_handler({"action": "rm_rf"}))
        self.assertFalse(result["success"])
        call.assert_not_called()

    @patch("jhow.tools.desktop_bridge._call_bridge")
    def test_machines_lists_paired_computers(self, call):
        call.return_value = {
            "ok": True,
            "result": {"machines": [{"id": "abc", "name": "Mac", "online": True, "capabilities": ["files", "shell"]}]},
        }
        result = json.loads(desktop_handler({"action": "machines"}))
        self.assertTrue(result["success"])
        self.assertEqual(result["machines"][0]["name"], "Mac")
        call.assert_called_once_with({"action": "machines", "args": {}}, timeout_s=45.0)

    @patch("jhow.tools.desktop_bridge._call_bridge")
    def test_file_action_forwards_machine_and_args(self, call):
        call.return_value = {"ok": True, "result": {"path": "/Users/me/Downloads", "entries": []}}
        raw = desktop_handler({
            "action": "list_dir", "machine": "Mac", "path": "~/Downloads", "limit": 20,
        })
        result = json.loads(raw)
        self.assertTrue(result["success"])
        payload = call.call_args.args[0]
        self.assertEqual(payload["action"], "list_dir")
        self.assertEqual(payload["machine"], "Mac")
        self.assertEqual(payload["args"], {"path": "~/Downloads", "limit": 20})

    @patch("jhow.tools.desktop_bridge._save_image")
    @patch("jhow.tools.desktop_bridge._call_bridge")
    def test_screenshot_maps_to_desktop_screenshot_and_saves_media(self, call, save):
        call.return_value = {"ok": True, "result": base64.b64encode(b"png").decode()}
        save.return_value = Path("/tmp/desktop-test.png")
        result = desktop_handler({"action": "screenshot", "machine": "Mac"})
        self.assertTrue(result.startswith(f"MEDIA:{save.return_value}"))
        self.assertEqual(call.call_args.args[0]["action"], "desktop_screenshot")
        save.assert_called_once()

    @patch("jhow.tools.desktop_bridge._call_bridge")
    def test_bridge_errors_are_reported_without_crashing(self, call):
        call.return_value = {"ok": False, "error": "caminho fora das pastas permitidas"}
        result = json.loads(desktop_handler({"action": "read_file", "machine": "Mac", "path": "/etc/passwd"}))
        self.assertFalse(result["success"])
        self.assertIn("fora das pastas", result["error"])

    @patch("jhow.tools.desktop_bridge._call_bridge")
    def test_command_uses_a_long_enough_http_timeout(self, call):
        call.return_value = {"ok": True, "result": {"stdout": "ok", "exit_code": 0}}
        raw = desktop_handler({"action": "run_command", "command": "echo ok", "timeout": 5})
        self.assertTrue(json.loads(raw)["success"])
        self.assertEqual(call.call_args.kwargs["timeout_s"], 345.0)


if __name__ == "__main__":
    unittest.main()
