#!/usr/bin/env node
/*
 * JHOW Windows Agent — outbound-only bridge to the user's own JHOW tenant.
 * It launches a dedicated Chrome/Edge profile with CDP and never opens a public port.
 */
const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");
const readline = require("readline");

const DEFAULT_SERVER = "https://jhowbot.com.br";
const CDP_PORT = Number(process.env.JHOW_AGENT_CDP_PORT || 9222);
const CONFIG_DIR = process.platform === "win32"
  ? path.join(process.env.APPDATA || os.homedir(), "JHOW")
  : path.join(os.homedir(), ".jhow-agent");
const CONFIG_PATH = path.join(CONFIG_DIR, "agent.json");
const PROFILE_DIR = path.join(CONFIG_DIR, "browser-profile");

function parseArgs(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i++) {
    if (argv[i].startsWith("--")) out[argv[i].slice(2)] = argv[i + 1] || "";
  }
  return out;
}

function loadConfig() {
  try { return JSON.parse(fs.readFileSync(CONFIG_PATH, "utf8")); } catch { return {}; }
}
function saveConfig(cfg) {
  fs.mkdirSync(CONFIG_DIR, { recursive: true });
  fs.writeFileSync(CONFIG_PATH, JSON.stringify(cfg, null, 2), { mode: 0o600 });
}

function chromeCandidates() {
  if (process.platform === "win32") {
    const p = process.env;
    return [
      path.join(p.PROGRAMFILES || "C:\\Program Files", "Google\\Chrome\\Application\\chrome.exe"),
      path.join(p["PROGRAMFILES(X86)"] || "C:\\Program Files (x86)", "Google\\Chrome\\Application\\chrome.exe"),
      path.join(p.LOCALAPPDATA || "", "Google\\Chrome\\Application\\chrome.exe"),
      path.join(p["PROGRAMFILES(X86)"] || "C:\\Program Files (x86)", "Microsoft\\Edge\\Application\\msedge.exe"),
      path.join(p.PROGRAMFILES || "C:\\Program Files", "Microsoft\\Edge\\Application\\msedge.exe"),
    ];
  }
  if (process.platform === "darwin") {
    return [
      "/Applications/Google Chrome 2.app/Contents/MacOS/Google Chrome",
      "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
      "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    ];
  }
  return ["/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"];
}

async function cdp(pathname) {
  const res = await fetch(`http://127.0.0.1:${CDP_PORT}${pathname}`);
  if (!res.ok) throw new Error(`CDP HTTP ${res.status}`);
  return res.json();
}

async function ensureBrowser() {
  try {
    await cdp("/json/version");
    return;
  } catch {}
  const exe = chromeCandidates().find((p) => p && fs.existsSync(p));
  if (!exe) throw new Error("Chrome/Edge não encontrado. Instale o Chrome ou Edge.");
  fs.mkdirSync(PROFILE_DIR, { recursive: true });
  const child = spawn(exe, [
    `--remote-debugging-port=${CDP_PORT}`,
    "--remote-debugging-address=127.0.0.1",
    `--user-data-dir=${PROFILE_DIR}`,
    "--no-first-run",
    "--no-default-browser-check",
    "--new-window",
    "about:blank",
  ], { detached: true, stdio: "ignore" });
  child.unref();
  for (let i = 0; i < 50; i++) {
    await new Promise((r) => setTimeout(r, 300));
    try { await cdp("/json/version"); return; } catch {}
  }
  throw new Error("o Chrome/Edge não abriu a porta CDP");
}

async function pageTarget() {
  await ensureBrowser();
  let targets = await cdp("/json/list");
  let target = targets.find((t) => t.type === "page") || targets[0];
  if (!target) {
    const created = await fetch(`http://127.0.0.1:${CDP_PORT}/json/new?about:blank`, { method: "PUT" });
    if (!created.ok) throw new Error(`não consegui abrir uma aba (${created.status})`);
    target = await created.json();
  }
  return target;
}

class CdpSession {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.seq = 0;
    this.waiters = new Map();
    this.ready = new Promise((resolve, reject) => {
      this.ws.onopen = resolve;
      this.ws.onerror = (e) => reject(new Error("CDP websocket error"));
    });
    this.ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      if (msg.id && this.waiters.has(msg.id)) {
        const { resolve, reject } = this.waiters.get(msg.id);
        this.waiters.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message || "CDP error"));
        else resolve(msg.result || {});
      }
    };
  }
  async send(method, params = {}) {
    await this.ready;
    const id = ++this.seq;
    return new Promise((resolve, reject) => {
      this.waiters.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() { try { this.ws.close(); } catch {} }
}

async function evaluate(session, expression) {
  const result = await session.send("Runtime.evaluate", {
    expression,
    returnByValue: true,
    awaitPromise: true,
    userGesture: true,
  });
  if (result.exceptionDetails) {
    throw new Error(result.exceptionDetails.text || "JavaScript error");
  }
  return result.result ? result.result.value : null;
}

async function control(action, args) {
  const page = await pageTarget();
  const session = new CdpSession(page.webSocketDebuggerUrl);
  try {
    if (action === "open") {
      const url = String(args.url || "").trim();
      if (!url) throw new Error("informe url");
      await session.send("Page.navigate", { url });
      await new Promise((r) => setTimeout(r, 1500));
      return `Página aberta no PC: ${url}`;
    }
    if (action === "text") {
      const text = await evaluate(session, "document.body ? document.body.innerText : ''");
      return String(text || "").slice(0, 12000);
    }
    if (action === "screenshot") {
      const shot = await session.send("Page.captureScreenshot", { format: "png" });
      return shot.data;
    }
    if (action === "click") {
      const sel = JSON.stringify(String(args.selector || ""));
      const wanted = JSON.stringify(String(args.text || ""));
      const expression = "(() => {" +
        "const sel=" + sel + ", wanted=" + wanted + ";" +
        "const nodes=sel?[document.querySelector(sel)].filter(Boolean):[...document.querySelectorAll('button,a,input,textarea,[contenteditable=\\\"true\\\"],[role=\\\"button\\\"],[role=\\\"link\\\"],div,span')];" +
        "const label=(el)=>((el.innerText||el.getAttribute('aria-label')||el.getAttribute('placeholder')||el.getAttribute('title')||el.value||'').trim());" +
        "const target=sel?nodes[0]:nodes.find((el)=>label(el)===wanted)||nodes.find((el)=>label(el).includes(wanted));" +
        "if(!target)return 'NOT_FOUND';target.scrollIntoView({block:'center'});target.focus&&target.focus();target.click();return 'CLICKED';" +
        "})()";
      return `Clique: ${await evaluate(session, expression)}`;
    }
    if (action === "type") {
      const value = JSON.stringify(String(args.text || ""));
      const sel = JSON.stringify(String(args.selector || ""));
      const expression = "(() => {" +
        "const sel=" + sel + ",value=" + value + ";" +
        "let el=sel?document.querySelector(sel):document.activeElement;" +
        "if(!el||!(el.isContentEditable||'value' in el)){el=[...document.querySelectorAll('input,textarea,[contenteditable=\\\"true\\\"]')].find((n)=>!n.disabled&&n.offsetParent!==null)||el;}" +
        "if(!el)return 'NOT_FOUND';el.focus();" +
        "if(el.isContentEditable){el.textContent=value;}else{" +
        "const proto=el instanceof HTMLTextAreaElement?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;" +
        "const setter=Object.getOwnPropertyDescriptor(proto,'value')?.set;if(setter)setter.call(el,value);else el.value=value;}" +
        "el.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:value}));" +
        "el.dispatchEvent(new Event('change',{bubbles:true}));return 'TYPED';})()";
      return `Digitação: ${await evaluate(session, expression)}`;
    }
    if (action === "key") {
      const key = String(args.key || "Enter");
      const codes = { Enter: [13, "Enter", "\r"], Tab: [9, "Tab", "\t"], Escape: [27, "Escape", ""], Backspace: [8, "Backspace", ""] };
      const [code, keyName, text] = codes[key] || [0, key, ""];
      await session.send("Input.dispatchKeyEvent", { type: "keyDown", key: keyName, code: keyName, windowsVirtualKeyCode: code, text });
      await session.send("Input.dispatchKeyEvent", { type: "keyUp", key: keyName, code: keyName, windowsVirtualKeyCode: code });
      return `Tecla: ${key}`;
    }
    if (action === "scroll") {
      const dy = Number(args.dy || 700);
      return `Scroll: ${await evaluate(session, `window.scrollBy(0, ${dy}); window.scrollY`)}`;
    }
    throw new Error("ação inválida");
  } finally {
    session.close();
  }
}

async function pair(server, code) {
  const res = await fetch(server.replace(/\/$/, "") + "/agent/pair", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ code }),
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`pareamento falhou: ${body.slice(0, 200)}`);
  }
  const data = await res.json();
  return data.token;
}

async function promptCode() {
  return new Promise((resolve) => {
    const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
    rl.question("Código de pareamento do JHOW: ", (answer) => { rl.close(); resolve(answer.trim()); });
  });
}

async function connect(server, token) {
  const wsUrl = server.replace(/^http/, "ws").replace(/\/$/, "") + "/agent/ws?token=" + encodeURIComponent(token);
  let ws;
  await new Promise((resolve, reject) => {
    ws = new WebSocket(wsUrl);
    ws.onopen = resolve;
    ws.onerror = () => reject(new Error("não consegui conectar ao JHOW"));
  });
  console.log("JHOW Agent conectado. Navegador do PC sob controle do seu JHOW.");
  ws.onmessage = async (event) => {
    let msg;
    try { msg = JSON.parse(event.data); } catch { return; }
    if (!msg.id) return;
    try {
      const result = await control(String(msg.action || ""), msg.args || {});
      ws.send(JSON.stringify({ id: msg.id, ok: true, result }));
    } catch (error) {
      ws.send(JSON.stringify({ id: msg.id, ok: false, error: String(error.message || error) }));
    }
  };
  ws.onclose = () => {
    console.log("Conexão caiu; tentando de novo em 5s…");
    setTimeout(() => main().catch((e) => console.error(e.message)), 5000);
  };
  return ws;
}

async function main() {
  const cfg = loadConfig();
  const args = parseArgs(process.argv.slice(2));
  const server = String(args.server || cfg.server || DEFAULT_SERVER).replace(/\/$/, "");
  let token = String(args.token || cfg.token || "").trim();
  if (!token && args.pair) token = await pair(server, args.pair);
  if (!token) {
    const code = await promptCode();
    token = await pair(server, code);
  }
  saveConfig({ server, token });
  await connect(server, token);
}

main().catch((error) => {
  console.error("JHOW Agent:", error.message || error);
  process.exitCode = 1;
});
