"""Ferramenta nativa: executar comandos shell nas máquinas Windows remotas via SSH.

Quem usa o JHOW configura as máquinas no próprio servidor, nunca no código:

- ``JHOW_MACHINES_JSON`` (JSON com ``{"desktop": {"host": "...", "user": "..."}}``), ou
- ``jhow-home/companion/remote_machines.json``, no mesmo formato (é o caminho do app).

Sem nenhuma das duas, a ferramenta responde dizendo como configurar — nada de dados de quem
implantou ficam no repositório.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

TOOLSET = "remote"
KEY = Path(os.environ.get("JHOW_SSH_KEY") or (Path.home() / ".ssh" / "jhow_windows"))
SETUP_HINT = (
    "Nenhuma máquina remota configurada. Cadastre as máquinas neste servidor em "
    "jhow-home/companion/remote_machines.json (ou defina JHOW_MACHINES_JSON), no formato "
    '{"desktop": {"host": "100.x.y.z", "user": "Usuario"}}.'
)


def _machines() -> dict[str, tuple[str, str]]:
    raw = os.environ.get("JHOW_MACHINES_JSON", "").strip()
    if not raw:
        try:
            from companion.modules.paths import get_webui_dir

            cfg = get_webui_dir() / "remote_machines.json"
            if cfg.is_file():
                raw = cfg.read_text(encoding="utf-8")
        except Exception:
            raw = ""
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except Exception:
        return {}
    out: dict[str, tuple[str, str]] = {}
    for name, value in (data or {}).items():
        if isinstance(value, dict) and value.get("host") and value.get("user"):
            out[str(name)] = (str(value["host"]), str(value["user"]))
        elif isinstance(value, (list, tuple)) and len(value) == 2:
            out[str(name)] = (str(value[0]), str(value[1]))
    return out


REMOTE_SHELL_SCHEMA = {
    "name": "remote_shell",
    "description": (
        "Executa um comando no Windows de uma máquina remota via SSH. "
        "Use machine='lovon' para o PC Lovon e machine='desktop' para o PC principal. "
        "O shell padrão é PowerShell."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "machine": {
                "type": "string",
                "description": "Máquina onde o comando será executado.",
            },
            "command": {
                "type": "string",
                "description": "Comando PowerShell a executar na máquina.",
            },
            "timeout": {
                "type": "number",
                "description": "Timeout em segundos (padrão 120).",
                "default": 120,
            },
        },
        "required": ["machine", "command"],
    },
}


def remote_shell_handler(args: dict[str, Any], **_: Any) -> str:
    machine = str(args.get("machine") or "").strip()
    command = str(args.get("command") or "").strip()
    from companion.modules import machines as machine_names
    resolved = machine_names.resolve(machine) or machine.strip().lower()
    machine = resolved
    machines = _machines()
    if not machines:
        return json.dumps({"success": False, "error": SETUP_HINT}, ensure_ascii=False)
    if machine not in machines:
        return json.dumps({"success": False, "error": "machine deve ser um id (mac, desktop, lovon) ou um nome cadastrado"}, ensure_ascii=False)
    if not command:
        return json.dumps({"success": False, "error": "informe o command"}, ensure_ascii=False)
    host, user = machines[machine]
    try:
        timeout = max(5, min(600, int(args.get("timeout") or 120)))
    except Exception:
        timeout = 120
    cmd = [
        "ssh",
        "-i", str(KEY),
        "-o", "BatchMode=yes",
        "-o", "StrictHostKeyChecking=accept-new",
        "-o", "ConnectTimeout=10",
        "-l", user,
        host,
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; " + command,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return json.dumps({"success": False, "machine": machine, "error": f"timeout após {timeout}s"}, ensure_ascii=False)
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    return json.dumps(
        {
            "success": proc.returncode == 0,
            "machine": machine,
            "exit_code": proc.returncode,
            "stdout": out[-12000:],
            "stderr": err[-4000:],
        },
        ensure_ascii=False,
    )


def register_remote_shell(registry) -> None:
    registry.register(
        "remote_shell",
        toolset=TOOLSET,
        schema=REMOTE_SHELL_SCHEMA,
        handler=remote_shell_handler,
        always_loaded=True,
    )


__all__ = [
    "SETUP_HINT",
    "REMOTE_SHELL_SCHEMA",
    "register_remote_shell",
    "remote_shell_handler",
]
