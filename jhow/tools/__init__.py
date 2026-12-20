"""Jhow built-in tools package (`ToolRegistry` and all core toolset registrations)."""

from __future__ import annotations

from jhow.tools.clarify_tool import register_clarify_tools
from jhow.tools.files import register_file_tools
from jhow.tools.local_browser import register_local_browser
from jhow.tools.desktop_bridge import register_desktop_bridge
from jhow.tools.motion_library import register_motion_library
from jhow.tools.knowledge import register_knowledge_tools
from jhow.tools.memory_store import (
    ENTRY_DELIMITER,
    MemoryStore,
    get_memory_dir,
    load_on_disk_store,
    register_memory_tools,
)
from jhow.tools.registry import (
    CORE_TOOLSETS,
    MAX_DIRECT_TOOLS,
    TOOL_SEARCH_SCHEMA,
    ToolEntry,
    ToolRegistry,
)
from jhow.tools.session_search import register_session_search_tools
from jhow.tools.terminal import cleanup_all_processes, register_terminal_tools, sanitize_subprocess_env
from jhow.tools.tool_search import register_tool_search
from jhow.tools.remote_browser_tool import register_remote_browser
from jhow.tools.remote_shell_tool import register_remote_shell
from jhow.tools.team_tool import register_team_tools
from jhow.tools.machine_tool import register_machine_tools
from jhow.tools.vault_cdp import (
    VaultError,
    VaultItemMeta,
    VaultStore,
    get_vault_store,
    normalize_origin,
    normalize_otp_secret,
    register_vault_tools,
    scrub_secret_from_text,
    totp_now,
)
from jhow.tools.web import is_safe_public_url, register_web_tools


def register_skill_tools(registry: ToolRegistry) -> None:
    from jhow.skills.tools import register_skill_tools as _reg_skills

    _reg_skills(registry)


def register_media_tools(registry: ToolRegistry) -> None:
    from jhow.media import register_media_tools as _reg_media

    _reg_media(registry)


def register_cron_tools(registry: ToolRegistry) -> None:
    from jhow.cron import register_cron_tools as _reg_cron

    _reg_cron(registry)


def register_builtin_tools(registry: ToolRegistry) -> ToolRegistry:
    """Register all native built-in toolsets onto `registry`."""
    register_machine_tools(registry)
    register_team_tools(registry)
    # The old SSH/CDP remote tools are legacy. The Desktop Bridge is the
    # per-user, cross-platform path; the legacy tools stay available only when
    # explicitly enabled for a special deployment.
    import os as _os
    if _os.environ.get("JHOW_ENABLE_LEGACY_REMOTE_TOOLS", "").strip() == "1":
        register_remote_shell(registry)
        register_remote_browser(registry)
    register_terminal_tools(registry)
    register_file_tools(registry)
    register_local_browser(registry)
    register_desktop_bridge(registry)
    register_motion_library(registry)
    register_web_tools(registry)
    register_memory_tools(registry)
    register_knowledge_tools(registry)
    register_skill_tools(registry)
    register_vault_tools(registry)
    register_session_search_tools(registry)
    register_clarify_tools(registry)
    register_media_tools(registry)
    register_cron_tools(registry)
    register_tool_search(registry)
    return registry


def create_default_tool_registry(*, max_direct_tools: int = MAX_DIRECT_TOOLS) -> ToolRegistry:
    """Create a `ToolRegistry` pre-populated with all Jhow built-in tools."""
    reg = ToolRegistry(max_direct_tools=max_direct_tools)
    return register_builtin_tools(reg)


__all__ = [
    "CORE_TOOLSETS",
    "ENTRY_DELIMITER",
    "MAX_DIRECT_TOOLS",
    "MemoryStore",
    "TOOL_SEARCH_SCHEMA",
    "ToolEntry",
    "ToolRegistry",
    "VaultError",
    "VaultItemMeta",
    "VaultStore",
    "cleanup_all_processes",
    "create_default_tool_registry",
    "get_memory_dir",
    "get_vault_store",
    "is_safe_public_url",
    "load_on_disk_store",
    "normalize_origin",
    "normalize_otp_secret",
    "register_builtin_tools",
    "register_clarify_tools",
    "register_cron_tools",
    "register_file_tools",
    "register_local_browser",
    "register_desktop_bridge",
    "register_motion_library",
    "register_knowledge_tools",
    "register_media_tools",
    "register_memory_tools",
    "register_session_search_tools",
    "register_skill_tools",
    "register_terminal_tools",
    "register_tool_search",
    "register_vault_tools",
    "register_web_tools",
    "sanitize_subprocess_env",
    "scrub_secret_from_text",
    "totp_now",
]
