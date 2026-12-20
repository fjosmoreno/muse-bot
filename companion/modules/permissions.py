"""权限: what the companion (and its helpers) may do on their own, set by the user per kind of action.

Each kind has a level — 禁止 (``deny``), 询问我 (``ask``) or 允许 (``allow``) — kept in
``<companion dir>/permissions.json``. Before a tool runs (``activity.on_pre_tool_call``), ``kind_of``
names the kind of the call; ``deny`` blocks it with a message saying so, ``ask`` holds it as an
approval card (unless a standing yes from 不用再问的事 covers it), ``allow`` lets it run.

Some kinds don't offer every level: paying can't be 允许, and a command is only ever held when
Hermes judges it risky.
"""

from __future__ import annotations

import json
import os
import re
import threading
from typing import Any, Optional

from .paths import get_webui_dir

DENY, ASK, ALLOW = "deny", "ask", "allow"
LEVELS = (DENY, ASK, ALLOW)

# key, label, what it covers, default, the levels offered
KINDS: tuple[tuple[str, str, str, str, tuple[str, ...]], ...] = (
    ("browse", "Abrir e navegar em páginas", "Abrir páginas no navegador, ver conteúdo, clicar em links e botões comuns", ALLOW, LEVELS),
    ("desktop", "Usar arquivos e tela do computador", "Ler, procurar, gravar arquivos e capturar a tela do computador conectado pelo Jhow Desktop Bridge", ASK, LEVELS),
    ("browser_submit", "Enviar em páginas", "Enviar formulários, confirmar, cadastrar, publicar, reservar — ações que têm efeito", ASK, LEVELS),
    ("payment", "Pagar e fazer pedidos", "Pagar, fazer pedidos, transferir em páginas", ASK, (DENY, ASK)),
    ("browser_upload", "Enviar arquivos para páginas", "Enviar arquivos do computador para sites", ASK, LEVELS),
    ("send_private", "Enviar informações pessoais para sites", "Preencher páginas com conteúdo após ler seus e-mails ou agenda", ASK, LEVELS),
    ("send_message", "Enviar e-mails e mensagens", "Enviar, encaminhar e-mails e mensagens em seu nome", ASK, LEVELS),
    ("delete", "Excluir", "Excluir e-mails, compromissos e outros conteúdos", ASK, LEVELS),
    ("connector_read", "Ler serviços conectados", "Consultar e ler conteúdo de serviços conectados", ALLOW, LEVELS),
    ("connector_write", "Modificar em serviços conectados", "Criar e modificar conteúdo via serviços conectados (ex.: adicionar compromisso, criar tarefa)", ALLOW, LEVELS),
    ("run_command", "Executar comandos e código", "Executar comandos ou código no computador; comandos arriscados sempre perguntam antes", ASK, (DENY, ASK)),
    ("schedule", "Criar tarefas agendadas e gatilhos automáticos", "Criar tarefas que executam automaticamente depois", ALLOW, LEVELS),
    ("remote_machines", "Usar as máquinas remotas", "Criar tarefas de equipe nas máquinas conectadas e renomear máquinas", ALLOW, LEVELS),
)
_DEFAULTS = {key: default for key, _, _, default, _ in KINDS}
_OFFERED = {key: offered for key, _, _, _, offered in KINDS}
_LABELS = {key: label for key, label, _, _, _ in KINDS}
_LOCK = threading.Lock()

# Um clique é pagamento se a palavra do elemento/site disser isso em português, inglês ou chinês
# (o usuário pode navegar em lojas chinesas: a detecção não pode ficar cega).
_PAY = re.compile("Pagar|pagamento|comprar|pedido|checkout|transferir|pay|purchase|buy|check\\s*out|place\\s+order"
                  "|付款|支付|购买|下单|结账|结算|订单|预订|订购", re.I)
_STRING = re.compile(r"""(["'])((?:(?!\1).){1,200})\1""")
# A page's address names where a script goes, not what it clicks (…/shop/buy-mac/… is no purchase).
_ADDRESS = re.compile(r"^\s*(?:[a-z][\w+.-]*://|//|/|www\.)", re.IGNORECASE)
_READ_ONLY = re.compile(r"(?:^|__|_)(list|get|search|read|query|find|check|fetch|view|describe|count|lookup)(_|$)")
_COMMAND_TOOLS = {"terminal", "execute_code", "exec", "exec_session", "process", "process_manage", "run_cli_app",
                  # Ferramentas próprias do JHOW: rodam comandos em máquinas remotas (SSH/PowerShell), então
                  # passam pelo mesmo gate de "executar comandos" e pelo classificador de comando arriscado.
                  "remote_shell"}
_SCHEDULE_TOOLS = {"cronjob", "cronjob_manage", "trigger_add", "trigger_remove"}
# Ferramentas próprias que agem nas máquinas remotas (tarefas de equipe e o nome da máquina): não
# rodam comando diretamente, mas mandam trabalho para outra máquina — o usuário decide se permite.
_REMOTE_MACHINE_TOOLS = {"team_task_create", "team_task_update", "machine_rename"}
# The approval actions (``approvals.approval_action``) and the kind each belongs to.
_ACTION_KIND = {
    "send_email": "send_message", "forward_email": "send_message", "delete_emails": "delete",
    "email_command": "delete", "delete_event": "delete", "browser_submit": "browser_submit",
    "browser_upload": "browser_upload", "send_private": "send_private",
}


def _path():
    return get_webui_dir() / "permissions.json"


def levels() -> dict[str, str]:
    try:
        saved = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    saved = saved if isinstance(saved, dict) else {}
    return {key: saved[key] if saved.get(key) in _OFFERED[key] else default for key, default in _DEFAULTS.items()}


def set_level(kind: str, level: str) -> dict[str, Any]:
    if kind not in _DEFAULTS:
        raise ValueError("Não existe essa permissão")
    if level not in _OFFERED[kind]:
        raise ValueError("Essa permissão não pode ser definida assim")
    with _LOCK:
        current = levels()
        current[kind] = level
        path = _path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    return payload()


def payload() -> dict[str, Any]:
    current = levels()
    return {"kinds": [{"key": key, "label": label, "detail": detail, "level": current[key], "levels": list(offered)}
                      for key, label, detail, _, offered in KINDS]}


def label(kind: str) -> str:
    return _LABELS.get(kind, kind)


def kind_of(tool_name: str, args: Any, action: Optional[str], is_browser: bool) -> Optional[str]:
    """The kind of a tool call (None: not one the user sets, e.g. reading its own notes)."""
    name = tool_name or ""
    if action == "browser_submit":
        args = args if isinstance(args, dict) else {}
        # What it clicks: the element's name, or (Hermes's own browser tool) the strings in its
        # script that name it (not the code itself: "display" has "pay" in it).
        named = [str(args.get("element") or "")] + [
            m[1] for m in _STRING.findall(str(args.get("code") or "")) if not _ADDRESS.match(m[1])]
        return "payment" if any(_PAY.search(text) for text in named) else "browser_submit"
    if action in _ACTION_KIND:
        return _ACTION_KIND[action]
    if is_browser:
        return "browse"
    if name == "desktop":
        action = str((args if isinstance(args, dict) else {}).get("action") or "").strip().lower()
        if action in {"machines", "info"}:
            return None
        if action == "run_command":
            return "run_command"
        if action.startswith("browser_"):
            return "browse"
        return "desktop"
    if name == "local_browser":
        return "browse"
    if name == "remote_browser":
        # Abre uma página e captura a tela numa máquina remota: é navegar, não executar comando.
        return "browse"
    if name in _REMOTE_MACHINE_TOOLS:
        return "remote_machines"
    if name in _COMMAND_TOOLS:
        return "run_command"
    if name == "cronjob_manage" and isinstance(args, dict) and str(args.get("action") or "").strip().lower() == "list":
        return None
    if name in _SCHEDULE_TOOLS:
        return "schedule"
    if name.startswith(("mcp__", "mcp_")):
        return "connector_read" if _READ_ONLY.search(name) else "connector_write"
    return None


def level_of(kind: Optional[str]) -> str:
    return levels().get(kind or "", ALLOW)


def denied_message(kind: str) -> str:
    return (f"用户在「设置 → 权限」里把「{label(kind)}」设成了禁止，这一步不能做。"
            "告诉用户需要做这一步，以及怎么在权限里打开，或者请用户自己来做。")
