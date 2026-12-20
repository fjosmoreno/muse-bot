"""Tests for the restricted "team mode" used by shared Jhow spaces."""

from __future__ import annotations

import tempfile
import types
import unittest
from pathlib import Path

from companion.modules.team_spaces import TeamSpaces, set_actor_shared_mode, shared_chat_llm_messages, shared_prompt_section
from jhow.context import PromptAssembler
from jhow.runtime import NativeAgentEngine


class _Actor:
    def __init__(self) -> None:
        self.enabled_toolsets: tuple[str, ...] = ()
        self.shared_chat = False
        self._team_original_toolsets: tuple[str, ...] | None = None


class SharedChatModeTest(unittest.TestCase):
    def test_set_shared_mode_disables_and_restores_tools(self):
        actor = _Actor()
        set_actor_shared_mode(actor, True)
        self.assertTrue(actor.shared_chat)
        self.assertEqual(actor.enabled_toolsets, ("__jhow_team_shared__",))
        # Idempotent: the original setting is not overwritten by the sentinel.
        set_actor_shared_mode(actor, True)
        set_actor_shared_mode(actor, False)
        self.assertFalse(actor.shared_chat)
        self.assertEqual(actor.enabled_toolsets, ())

    def test_engine_detects_a_shared_chat_in_the_adapter_home(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            TeamSpaces(home / "team_spaces.json").share("chat-1", "456@example.com")
            engine = object.__new__(NativeAgentEngine)
            engine._adapter = types.SimpleNamespace(webui_dir=home)
            self.assertTrue(engine._chat_is_shared("chat-1"))
            self.assertFalse(engine._chat_is_shared("chat-2"))

    def test_shared_messages_drop_tool_output(self):
        actor = _Actor()
        set_actor_shared_mode(actor, True)
        rows = [
            {"role": "user", "content": "oi"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "call-1"}]},
            {"role": "tool", "content": "segredo de outra conversa"},
            {"role": "assistant", "content": "resposta final"},
        ]
        messages = shared_chat_llm_messages(actor, rows)
        self.assertEqual([row["role"] for row in messages], ["user", "assistant"])
        self.assertEqual(messages[-1]["content"], "resposta final")
        self.assertNotIn("tool_calls", messages[0])

    def test_shared_messages_label_owner_and_guest_speakers(self):
        class _Sink:
            def store_events(self, chat_id):
                return [
                    {
                        "event": "user_message",
                        "turn_id": "t-guest",
                        "text": "oi, sou o convidado",
                        "sender": {"kind": "team_guest", "email": "456@example.com"},
                    }
                ]

        actor = _Actor()
        actor.chat_id = "chat-1"
        actor.sink = _Sink()
        set_actor_shared_mode(actor, True)
        rows = [
            {"role": "user", "content": "oi, sou o convidado", "turn_id": "t-guest"},
            {"role": "assistant", "content": "Olá, convidado."},
            {"role": "user", "content": "oi, sou o dono", "turn_id": "t-owner"},
        ]
        messages = shared_chat_llm_messages(actor, rows)
        self.assertEqual(messages[0]["content"], "[Convidado: 456@example.com] oi, sou o convidado")
        self.assertEqual(messages[2]["content"], "[Dono] oi, sou o dono")
        self.assertIn("[Convidado:", shared_prompt_section())
        self.assertIn("convidado nunca é o dono", shared_prompt_section())

    def test_prompt_assembler_omits_long_term_memory_for_shared_space(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            memories = home / "memories"
            memories.mkdir()
            (memories / "USER.md").write_text("Informação privada do dono XYZ\n", encoding="utf-8")
            (home / "SOUL.md").write_text("Personalidade privada do dono ZZZ\n", encoding="utf-8")
            assembler = PromptAssembler()
            normal = assembler.assemble(session_id="", chat_id="", home=home)
            shared = assembler.assemble(session_id="", chat_id="", home=home, shared=True)
            self.assertIn("Informação privada do dono XYZ", normal)
            self.assertNotIn("Informação privada do dono XYZ", shared)
            self.assertIn("Personalidade privada do dono ZZZ", normal)
            self.assertNotIn("Personalidade privada do dono ZZZ", shared)
            self.assertIn("JHOW", shared)
            self.assertIn("criação/entrega de arquivos", shared_prompt_section())
            self.assertIn("não está disponível em espaço compartilhado", shared_prompt_section())
            self.assertNotIn("To send a file", shared)
            self.assertNotIn("MEDIA:/absolute/path", shared)
            self.assertNotIn("write_file first", shared)
            self.assertIn("Shared Space", shared)


if __name__ == "__main__":
    unittest.main()
