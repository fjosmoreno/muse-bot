"""Desktop Bridge router tests against a temporary portal database."""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

from _loader import ROOT
from starlette.testclient import TestClient


class PortalAgentsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="jhow-portal-agent-")
        root = Path(cls._tmp.name)
        cls._saved_env = {key: os.environ.get(key) for key in ("JHOW_PORTAL_DIR", "JHOW_PORTAL_DB", "JHOW_APP_DIR")}
        os.environ["JHOW_PORTAL_DIR"] = str(root / "portal")
        os.environ["JHOW_PORTAL_DB"] = str(root / "portal" / "portal.db")
        os.environ["JHOW_APP_DIR"] = str(root / "app")
        spec = importlib.util.spec_from_file_location("portal_agents_test_mod", ROOT.parent / "deploy" / "jhow-portal" / "portal.py")
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)
        cls.mod = cls.module
        cls.email = "bridge@example.invalid"
        cls.key = "bridge-test-key"
        with cls.mod._db() as conn:
            conn.execute(
                "INSERT INTO users(email,tenant,port,home,salt,password_hash,role,created_at,agent_bridge_key) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (cls.email, "test", 9999, str(root / "home"), "salt", "hash", "user", time.time(), cls.key),
            )
        cls.client = TestClient(cls.mod.app)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client.close()
        for key, value in cls._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        cls._tmp.cleanup()

    def setUp(self) -> None:
        with self.mod._db() as conn:
            conn.execute("DELETE FROM agents")
            conn.execute("DELETE FROM agent_pairs")

    def _pair(self, code: str, name: str, platform: str) -> dict:
        with self.mod._db() as conn:
            conn.execute("INSERT INTO agent_pairs(code,email,expires_at) VALUES (?,?,?)", (code, self.email, time.time() + 60))
        response = self.client.post("/agent/pair", json={
            "code": code, "name": name, "platform": platform,
            "capabilities": ["files", "shell"], "version": "test",
        })
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_pairs_multiple_machines_and_lists_them_for_the_owner(self) -> None:
        first = self._pair("PAIR0001", "Mac", "darwin")
        second = self._pair("PAIR0002", "PC", "win32")
        self.assertNotEqual(first["id"], second["id"])
        # The pairing code is one-time.
        self.assertEqual(self.client.post("/agent/pair", json={"code": "PAIR0001"}).status_code, 404)
        response = self.client.post("/agent/command", json={"action": "machines"}, headers={"x-jhow-agent-key": self.key})
        self.assertEqual(response.status_code, 200, response.text)
        machines = response.json()["result"]["machines"]
        self.assertEqual({m["name"] for m in machines}, {"Mac", "PC"})
        self.assertTrue(all(m["online"] is False for m in machines))
        self.assertEqual(machines[0]["capabilities"], ["files", "shell"])

    def test_command_is_scoped_to_the_bridge_key_and_reports_offline(self) -> None:
        machine = self._pair("PAIR0003", "Notebook", "linux")
        self.assertEqual(self.client.post("/agent/command", json={"action": "info"}).status_code, 401)
        response = self.client.post(
            "/agent/command",
            json={"action": "info", "machine": machine["id"]},
            headers={"x-jhow-agent-key": self.key},
        )
        self.assertEqual(response.status_code, 409, response.text)
        self.assertIn("offline", response.json()["error"])

    def test_selection_refuses_ambiguous_machine_names(self) -> None:
        rows = [
            {"id": "a", "name": "Mac", "platform": "darwin", "capabilities": "[]", "version": "", "last_seen": 1},
            {"id": "b", "name": "PC", "platform": "win32", "capabilities": "[]", "version": "", "last_seen": 1},
        ]
        selected, error, status = self.mod._pick_agent(rows, {"a", "b"}, "")
        self.assertIsNone(selected)
        self.assertEqual(status, 400)
        self.assertIn("mais de uma máquina", error or "")
        selected, error, status = self.mod._pick_agent(rows, {"a", "b"}, "pc")
        self.assertEqual(selected["id"], "b")
        self.assertEqual(status, 200)

    def test_agent_capability_json_is_sanitized(self) -> None:
        self.assertEqual(self.mod._agent_caps("not-json"), [])
        self.assertEqual(self.mod._agent_caps('["files", "", 4, "shell"]'), ["files", "4", "shell"])


if __name__ == "__main__":
    unittest.main()
