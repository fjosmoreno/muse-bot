"""Ferramenta nativa: abrir/inspecionar o navegador de uma máquina Windows remota."""

from __future__ import annotations

import asyncio
import json
import os
import shlex
import subprocess
import sys
import urllib.request
import uuid
from pathlib import Path
from typing import Any

import websockets

TOOLSET = "remote"

REMOTE_BROWSER_SCHEMA = {
    "name": "remote_browser",
    "description": (
        "Controla o Chrome gerenciado do Mac via CDP: abre, lê, clica, digita, pressiona teclas e rola. "
        "Use machine='mac' para o Mac; desktop/lovon usam o navegador MCP das máquinas Windows. "
        "click aceita selector CSS ou text visível; type aceita selector e text; key aceita Enter/Tab/Escape/Backspace. "
        "open_shot devolve screenshot real da página; desktop_shot também captura a página atual, não o wallpaper."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "machine": {
                "type": "string",
                "description": "Máquina pelo id (mac, desktop, lovon) ou pelo nome próprio.",
            },
            "action": {
                "type": "string",
                "enum": ["open", "open_shot", "snapshot", "text", "desktop_shot", "click", "type", "key", "scroll"],
                "description": "Ação no navegador: abrir, ler, print, clicar, digitar, tecla ou rolar.",
            },
            "url": {
                "type": "string",
                "description": "URL a abrir (obrigatória para open/open_shot).",
            },
            "selector": {
                "type": "string",
                "description": "Seletor CSS para click/type. Sem seletor, click procura pelo texto.",
            },
            "text": {
                "type": "string",
                "description": "Texto a digitar ou texto visível a clicar.",
            },
            "key": {
                "type": "string",
                "description": "Tecla para key: Enter, Tab, Escape, Backspace.",
            },
            "dy": {
                "type": "number",
                "description": "Pixels para scroll (positivo desce).",
            },
        },
        "required": ["machine", "action"],
    },
}



MAC_PROFILE = Path.home() / ".jhow" / "browser-profile"
MAC_PORT = 9224


def _mac_chrome_path() -> str:
    marker = Path.home() / ".jhow" / "browser.txt"
    try:
        chosen = Path(marker.read_text(encoding="utf-8").strip())
        if chosen.is_file():
            return str(chosen)
    except OSError:
        pass
    bundled = Path.home() / ".jhow" / "chromium" / "Google Chrome for Testing.app" / "Contents" / "MacOS" / "Google Chrome for Testing"
    if bundled.is_file():
        return str(bundled)
    return "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def _mac_http(path: str) -> Any:
    with urllib.request.urlopen(f"http://127.0.0.1:{MAC_PORT}{path}", timeout=2) as resp:
        return json.loads(resp.read())


def _mac_locks() -> None:
    """Remove locks only when no Chrome is using the managed profile."""
    running = subprocess.run(
        ["pgrep", "-f", f"user-data-dir={MAC_PROFILE}"],
        capture_output=True, text=True,
    )
    if running.returncode == 0 and running.stdout.strip():
        return
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"):
        try:
            (MAC_PROFILE / name).unlink()
        except OSError:
            pass


async def _mac_ensure() -> None:
    try:
        await asyncio.to_thread(_mac_http, "/json/version")
        return
    except Exception:
        pass
    await asyncio.to_thread(_mac_locks)
    MAC_PROFILE.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(
        [
            _mac_chrome_path(),
            f"--remote-debugging-port={MAC_PORT}",
            f"--user-data-dir={MAC_PROFILE}",
            "--no-first-run",
            "--disable-gpu",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    for _ in range(30):
        await asyncio.sleep(0.4)
        try:
            await asyncio.to_thread(_mac_http, "/json/version")
            return
        except Exception:
            continue
    raise RuntimeError("Chrome do Mac não abriu.")


async def _cdp(ws, seq: int, method: str, params: dict | None = None) -> dict:
    await ws.send(json.dumps({"id": seq, "method": method, "params": params or {}}))
    while True:
        msg = json.loads(await ws.recv())
        if msg.get("id") == seq:
            if "error" in msg:
                raise RuntimeError(str(msg["error"])[:200])
            return msg.get("result") or {}


async def _mac_action(action: str, url: str) -> str:
    await _mac_ensure()
    targets = await asyncio.to_thread(_mac_http, "/json/list")
    page = next((t for t in targets if t.get("type") == "page"), None)
    if not page:
        req = urllib.request.Request(
            f"http://127.0.0.1:{MAC_PORT}/json/new?about:blank", method="PUT"
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            page = json.loads(resp.read())
    ws_url = page["webSocketDebuggerUrl"]
    async with websockets.connect(ws_url, max_size=None) as ws:
        await _cdp(ws, 1, "Page.navigate", {"url": url})
        for i in range(20):
            await asyncio.sleep(0.5)
            state = await _cdp(
                ws, 2 + i, "Runtime.evaluate",
                {"expression": "document.readyState", "returnByValue": True},
            )
            if state.get("result", {}).get("value") == "complete":
                break
        if action == "open":
            return f"Aberto no navegador gerenciado do Mac: {url}"
        if action == "text":
            out = await _cdp(
                ws, 90, "Runtime.evaluate",
                {"expression": "document.body.innerText", "returnByValue": True},
            )
            return str(out.get("result", {}).get("value") or "")[:12000]
        if action == "snapshot":
            out = await _cdp(
                ws, 91, "Runtime.evaluate",
                {"expression": "document.documentElement.outerHTML", "returnByValue": True},
            )
            return str(out.get("result", {}).get("value") or "")[:12000]
        shot = await _cdp(ws, 92, "Page.captureScreenshot", {"format": "png"})
        media = Path(__file__).resolve().parents[2] / "jhow-home" / "media"
        media.mkdir(parents=True, exist_ok=True)
        path = media / f"mac-{uuid.uuid4().hex[:12]}.png"
        path.write_bytes(__import__("base64").b64decode(shot["data"]))
        return f"MEDIA:{path}\n\nPagina aberta no Mac: {url}"


def _mac_remote_config() -> tuple[str, str, str] | None:
    """Host, user and private key for the Mac node (set on the VPS)."""
    host = os.environ.get("JHOW_MAC_HOST", "").strip()
    user = os.environ.get("JHOW_MAC_USER", "").strip()
    key = os.environ.get("JHOW_MAC_KEY", "").strip()
    if not (host and user and key):
        return None
    return host, user, str(Path(key).expanduser())


def _mac_remote_run(host: str, user: str, key: str, argv: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    ssh = [
        "ssh", "-i", key, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new",
        "-o", "ConnectTimeout=10", f"{user}@{host}", shlex.join(argv),
    ]
    return subprocess.run(ssh, capture_output=True, text=True, timeout=timeout)


async def _mac_eval(expression: str) -> Any:
    await _mac_ensure()
    targets = await asyncio.to_thread(_mac_http, "/json/list")
    page = next((t for t in targets if t.get("type") == "page" and str(t.get("url") or "").startswith(("http://", "https://"))), None)
    if page is None:
        page = next((t for t in targets if t.get("type") == "page"), None)
    if page is None:
        raise RuntimeError("Nenhuma página aberta no Chrome gerenciado do Mac.")
    async with websockets.connect(page["webSocketDebuggerUrl"], max_size=None) as ws:
        result = await _cdp(ws, 1, "Runtime.evaluate", {
            "expression": expression, "returnByValue": True, "awaitPromise": True, "userGesture": True,
        })
    if result.get("exceptionDetails"):
        detail = result["exceptionDetails"].get("exception", {}).get("description") or result["exceptionDetails"].get("text")
        raise RuntimeError(str(detail or "JavaScript error")[:300])
    return result.get("result", {}).get("value")


async def _mac_control(action: str, args: dict[str, Any]) -> str:
    selector = str(args.get("selector") or "").strip()
    text = str(args.get("text") or "")
    if action == "click":
        wanted_json = json.dumps(text, ensure_ascii=False)
        selector_json = json.dumps(selector, ensure_ascii=False)
        expression = (
            "(() => {"
            "const sel = " + selector_json + ";"
            "const wanted = " + wanted_json + ";"
            "const nodes = sel ? [document.querySelector(sel)].filter(Boolean) : "
            "[...document.querySelectorAll('button, a, input, textarea, [contenteditable=\"true\"], [role=\"button\"], [role=\"link\"], [role=\"tab\"], div, span')];"
            "const target = sel ? nodes[0] : "
            "nodes.find((el) => (el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || el.getAttribute('title') || el.value || '').trim() === wanted) || "
            "nodes.find((el) => (el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || el.getAttribute('title') || el.value || '').includes(wanted));"
            "if (!target) return 'NOT_FOUND';"
            "target.scrollIntoView({block: 'center'});"
            "target.focus && target.focus();"
            "target.click();"
            "return 'CLICKED';"
            "})()"
        )
        return f"Resultado do clique: {await _mac_eval(expression)}"
    if action == "type":
        if not text:
            return "Erro: informe text para digitar."
        selector_json = json.dumps(selector, ensure_ascii=False)
        value_json = json.dumps(text, ensure_ascii=False)
        expression = (
            "(() => {"
            "const sel = " + selector_json + ";"
            "const value = " + value_json + ";"
            "let el = sel ? document.querySelector(sel) : document.activeElement;"
            "if (!el || !(el.isContentEditable || 'value' in el)) {"
            "el = [...document.querySelectorAll('input, textarea, [contenteditable=\"true\"]')].find((node) => !node.disabled && node.offsetParent !== null) || el;"
            "}"
            "if (!el) return 'NOT_FOUND';"
            "el.focus();"
            "if ('value' in el) {"
            "const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;"
            "const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;"
            "if (setter) setter.call(el, value); else el.value = value;"
            "} else if (el.isContentEditable) { el.textContent = value; } else { el.value = value; }"
            "el.dispatchEvent(new InputEvent('input', {bubbles: true, inputType: 'insertText', data: value}));"
            "el.dispatchEvent(new Event('change', {bubbles: true}));"
            "return 'TYPED';"
            "})()"
        )
        return f"Resultado da digitação: {await _mac_eval(expression)}"
    if action == "key":
        key = str(args.get("key") or "Enter")
        key_codes = {
            "Enter": (13, "Enter", "\\r"),
            "Tab": (9, "Tab", "\\t"),
            "Escape": (27, "Escape", ""),
            "Backspace": (8, "Backspace", ""),
        }
        code, key_name, text_value = key_codes.get(key, (0, key, ""))
        await _mac_ensure()
        targets = await asyncio.to_thread(_mac_http, "/json/list")
        page = next((t for t in targets if t.get("type") == "page"), None)
        if page is None:
            raise RuntimeError("Nenhuma página aberta no Chrome gerenciado do Mac.")
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=None) as ws:
            await _cdp(ws, 1, "Input.dispatchKeyEvent", {
                "type": "keyDown", "key": key_name, "code": key_name,
                "windowsVirtualKeyCode": code, "text": text_value,
            })
            await _cdp(ws, 2, "Input.dispatchKeyEvent", {
                "type": "keyUp", "key": key_name, "code": key_name, "windowsVirtualKeyCode": code,
            })
        return f"Tecla enviada: {key}"
    if action == "scroll":
        dy = float(args.get("dy") or 700)
        return f"Rolagem: {await _mac_eval(f'window.scrollBy(0, {dy}); window.scrollY')}"
    return "Ação de controle desconhecida."


async def _mac_page_shot() -> str:
    """Screenshot the current managed Chrome page over CDP (never the desktop)."""
    await _mac_ensure()
    targets = await asyncio.to_thread(_mac_http, "/json/list")
    page = next((t for t in targets if t.get("type") == "page" and str(t.get("url") or "").startswith(("http://", "https://"))), None)
    if page is None:
        page = next((t for t in targets if t.get("type") == "page"), None)
    if page is None:
        raise RuntimeError("Nenhuma página aberta no Chrome gerenciado do Mac.")
    async with websockets.connect(page["webSocketDebuggerUrl"], max_size=None) as ws:
        shot = await _cdp(ws, 92, "Page.captureScreenshot", {"format": "png"})
    media = Path(__file__).resolve().parents[2] / "jhow-home" / "media"
    media.mkdir(parents=True, exist_ok=True)
    path = media / f"mac-page-{uuid.uuid4().hex[:12]}.png"
    path.write_bytes(__import__("base64").b64decode(shot["data"]))
    return f"MEDIA:{path}\n\nPágina atual do navegador do Mac: {page.get('url') or ''}"


def _mac_desktop_shot() -> str:
    """Capture the whole Mac desktop, locally on the Mac or through the VPS's Mac node."""
    media = Path(__file__).resolve().parents[2] / "jhow-home" / "media"
    media.mkdir(parents=True, exist_ok=True)
    dest = media / f"mac-desktop-{uuid.uuid4().hex[:12]}.png"
    if sys.platform == "darwin":
        subprocess.run(["screencapture", "-x", str(dest)], check=True, timeout=20)
    else:
        cfg = _mac_remote_config()
        if cfg is None:
            raise RuntimeError(
                "O nó Mac não está configurado nesta VPS; não é falta de interface gráfica do Mac. "
                "Configure JHOW_MAC_HOST/JHOW_MAC_USER/JHOW_MAC_KEY."
            )
        host, user, key = cfg
        remote = f"/tmp/jhow-shot-{uuid.uuid4().hex[:10]}.png"
        shot = _mac_remote_run(host, user, key, ["screencapture", "-x", remote], timeout=25)
        if shot.returncode != 0:
            raise RuntimeError(f"O Mac respondeu, mas o print falhou: {(shot.stderr or shot.stdout).strip()[:300]}")
        copied = subprocess.run(
            ["scp", "-i", key, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new",
             f"{user}@{host}:{remote}", str(dest)],
            capture_output=True, text=True, timeout=30,
        )
        _mac_remote_run(host, user, key, ["rm", "-f", remote], timeout=10)
        if copied.returncode != 0:
            raise RuntimeError(f"Print feito no Mac, mas não veio para a VPS: {(copied.stderr or '').strip()[:300]}")
    return f"MEDIA:{dest}\n\nPrint do desktop do Mac capturado agora."


def _mac_remote_open(url: str, shot: bool) -> str:
    cfg = _mac_remote_config()
    if cfg is None:
        raise RuntimeError(
            "O nó Mac não está configurado nesta VPS; não é falta de interface gráfica do Mac."
        )
    host, user, key = cfg
    opened = _mac_remote_run(host, user, key, ["open", "-a", "Google Chrome", url], timeout=20)
    if opened.returncode != 0:
        raise RuntimeError(f"Não consegui abrir no Chrome do Mac: {(opened.stderr or opened.stdout).strip()[:300]}")
    if shot:
        return _mac_desktop_shot() + f"\n\nAberto no Mac: {url}"
    return f"Aberto no Mac: {url}"


def mac_login() -> str:
    """Abre o Chrome visível no perfil do JHOW para o usuário fazer login."""
    subprocess.run(["pkill", "-f", f"user-data-dir={MAC_PROFILE}"], check=False)
    subprocess.run(["sleep", "1"], check=False)
    _mac_locks()
    subprocess.Popen(
        [
            _mac_chrome_path(),
            f"--remote-debugging-port={MAC_PORT}",
            f"--user-data-dir={MAC_PROFILE}",
            "--no-first-run",
            "--new-window",
            "https://accounts.google.com/",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return "Janela aberta. Entre na conta e DEIXE o Chrome aberto: o JHOW usa esta mesma janela."


async def remote_browser_handler(args: dict[str, Any], **_: Any) -> str:
    machine = str(args.get("machine") or "").strip()
    from companion.modules import machines as machine_names
    machine = machine_names.resolve(machine) or machine.strip().lower()
    action = str(args.get("action") or "open_shot").strip().lower()
    url = str(args.get("url") or "").strip()
    if machine not in ("mac", "desktop", "lovon"):
        return "Erro: machine deve ser um id (mac, desktop, lovon) ou um nome cadastrado."
    if action not in ("open", "open_shot", "snapshot", "text", "desktop_shot", "click", "type", "key", "scroll"):
        return "Erro: action inválida."
    if action not in ("desktop_shot", "click", "type", "key", "scroll") and not url:
        return "Erro: informe a url."
    if machine == "mac":
        try:
            if action == "desktop_shot":
                return await _mac_page_shot()
            if action in ("click", "type", "key", "scroll"):
                return await _mac_control(action, args)
            # Always use the managed Chrome over the CDP tunnel. `open`/`open_shot`
            # used to call `open -a` + `screencapture`, which captured the desktop
            # wallpaper whenever the window was not frontmost.
            return await _mac_action(action, url)
        except Exception as exc:
            return f"Erro no Mac: {str(exc)[:300]}"
    server = "win_browser" if machine == "desktop" else "lovon_browser"
    from jhow.mcp import get_mcp_manager

    manager = get_mcp_manager()
    try:
        if f"mcp__{server}__browser_navigate" not in manager.snapshot_tools():
            await manager.reload_mcp()
        if action in ("open", "open_shot", "snapshot", "text"):
            nav = await manager.call_tool(f"mcp__{server}__browser_navigate", {"url": url})
            if action == "open":
                return nav
            if action == "snapshot":
                return await manager.call_tool(f"mcp__{server}__browser_snapshot", {})
            if action == "text":
                text = await manager.call_tool(
                    f"mcp__{server}__browser_evaluate",
                    {"function": "() => document.body.innerText"},
                )
                return text[:12000]
            shot = await manager.call_tool(f"mcp__{server}__browser_take_screenshot", {})
            return f"{shot}\n\nPagina aberta na maquina {machine}: {url}"
        return await manager.call_tool(f"mcp__{server}__browser_snapshot", {})
    except Exception as exc:
        return f"Erro na maquina {machine}: {str(exc)[:400]}"


def register_remote_browser(registry) -> None:
    registry.register(
        "remote_browser",
        toolset=TOOLSET,
        schema=REMOTE_BROWSER_SCHEMA,
        handler=remote_browser_handler,
        always_loaded=True,
    )


__all__ = [
    "REMOTE_BROWSER_SCHEMA",
    "register_remote_browser",
    "remote_browser_handler",
    "mac_login",
]
