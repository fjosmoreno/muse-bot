"""Shared-space delivery guardrails.

Shared chats intentionally have no personal file, desktop or media tools. The
model used to still be told to call ``write_file``/``MEDIA:``; when it did, the
pseudo-tool-call could leak into the chat and a non-existent file produced a
misleading "file couldn't be sent" error. These helpers keep that guidance and
the final text safe without putting more code into the ``jhow`` core kernel.
"""

from __future__ import annotations

import re

SHARED_DELIVERY_GUIDANCE = (
    "## Companion App Delivery — Shared Space\n"
    "This conversation is a shared space. Personal tools are disabled here: you cannot create, "
    "read, send or stage files, images, videos, commands, desktop actions or email, and there is "
    "no write_file, MEDIA: delivery or tool_search. Do not write tool calls, XML/JSON tool "
    "syntax or `<tool_call>` blocks as text, and do not claim a file was created or sent. "
    "If the user asks for a page, HTML, document, image, video or any file, explain in one short "
    "paragraph that file creation is not available in a shared space and that they should ask "
    "the owner to make the delivery in a private conversation. You may still help with text, "
    "ideas, copy and code shown inline in the message. Never invent a MEDIA path."
)

_SHARED_TOOL_TEXT_NOTE = (
    "Não consigo criar ou enviar arquivos neste espaço compartilhado. "
    "Para gerar e receber uma página ou arquivo, peça ao dono para fazer isso "
    "em uma conversa privada."
)
_TEXT_TOOL_CALL_OPEN = "<tool_call>"
_TEXT_TOOL_CALL_RE = re.compile(r"<tool_call>.*?(?:</tool_call>|$)", re.DOTALL)


def strip_textual_tool_calls(text: str) -> str:
    """Hide pseudo-tool-call prose emitted when tools are unavailable."""
    if not text:
        return text
    cleaned = _TEXT_TOOL_CALL_RE.sub("", text)
    for size in range(len(_TEXT_TOOL_CALL_OPEN) - 1, 0, -1):
        if cleaned.endswith(_TEXT_TOOL_CALL_OPEN[:size]):
            cleaned = cleaned[:-size]
            break
    return cleaned.rstrip()


def clean_shared_reply(text: str, raw_source: str = "") -> str:
    """Strip tool-call prose and replace a tool-only reply with a clear notice."""
    cleaned = strip_textual_tool_calls(text)
    if _TEXT_TOOL_CALL_OPEN in raw_source and not cleaned.strip():
        return _SHARED_TOOL_TEXT_NOTE
    return cleaned
