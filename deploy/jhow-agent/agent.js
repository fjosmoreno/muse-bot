#!/usr/bin/env node
/*
 * Jhow Desktop Bridge — outbound-only bridge between a user's computer and their JHOW account.
 *
 * Install it on the machine the user wants JHOW to use. It opens a WebSocket to the portal
 * (no inbound port), authenticates with a token obtained by pairing once, and executes only
 * the actions carried by a request the portal's command router sends to this machine.
 *
 * Node.js 22+ is required (global fetch/WebSocket). No npm dependencies.
 */
"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");
const readline = require("readline");

const VERSION = "1.0.0";
const DEFAULT_SERVER = "https://jhowbot.com.br";
const CDP_PORT = Number(process.env.JHOW_BRIDGE_CDP_PORT || 9224);
const CONFIG_DIR = process.env.JHOW_BRIDGE_CONFIG_DIR
  || (process.platform === "win32"
    ? path.join(process.env.APPDATA || os.homedir(), "JhowBridge")
    : path.join(os.homedir(), ".jhow-bridge"));
const CONFIG_PATH = path.join(CONFIG_DIR, "agent.json");
const PROFILE_DIR = path.join(CONFIG_DIR, "browser-profile");

const BROWSER_ACTION_ALIASES = {
  browser_open: "open",
  browser_text: "text",
  browser_screenshot: "screenshot",
  browser_click: "click",
  browser_type: "type",
  browser_key: "key",
  browser_scroll: "scroll",
};
const LEGACY_BROWSER_ACTIONS = new Set(["open", "text", "screenshot", "click", "type", "key", "scroll"]);

function parseArgs(argv) {
  const out = { _: [] };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = String(argv[i]);
    if (!arg.startsWith("--")) {
      out._.push(arg);
      continue;
    }
    const key = arg.slice(2);
    if (key === "pair-only") out.pairOnly = true;
    else if (key === "no-shell") out.allowShell = false;
    else if (key === "allow-shell") out.allowShell = true;
    else if (key === "help" || key === "-h") out.help = true;
    else if (key === "version" || key === "-v") out.version = true;
    else {
      const next = argv[i + 1];
      if (next === undefined || String(next).startsWith("--")) {
        out[key] = true;
      } else {
        out[key] = String(next);
        i += 1;
      }
    }
  }
  return out;
}

function loadConfig() {
  try {
    const parsed = JSON.parse(fs.readFileSync(CONFIG_PATH, "utf8"));
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function saveConfig(cfg) {
  fs.mkdirSync(CONFIG_DIR, { recursive: true, mode: 0o700 });
  const tmp = CONFIG_PATH + ".tmp";
  fs.writeFileSync(tmp, JSON.stringify(cfg, null, 2), { mode: 0o600 });
  fs.renameSync(tmp, CONFIG_PATH);
}

function expandHome(value) {
  let text = String(value === undefined || value === null ? "" : value).trim();
  if (!text) return text;
  if (text === "~") return os.homedir();
  if (text.startsWith("~/") || text.startsWith("~\\")) text = path.join(os.homedir(), text.slice(2));
  if (!path.isAbsolute(text)) text = path.resolve(os.homedir(), text);
  return path.resolve(text);
}

function normalizeConfig(input) {
  const cfg = { ...(input || {}) };
  cfg.server = String(cfg.server || DEFAULT_SERVER).replace(/\/$/, "");
  const roots = Array.isArray(cfg.allowed_roots)
    ? cfg.allowed_roots
    : typeof cfg.allowed_roots === "string" && cfg.allowed_roots.trim()
      ? cfg.allowed_roots.split(",")
      : [];
  cfg.allowed_roots = (roots.length ? roots : [os.homedir()]).map(expandHome).filter(Boolean);
  if (!cfg.allowed_roots.length) cfg.allowed_roots = [os.homedir()];
  cfg.allowed_roots = [...new Set(cfg.allowed_roots)];
  cfg.allow_shell = cfg.allow_shell !== false;
  cfg.allow_screenshot = cfg.allow_screenshot !== false;
  cfg.allow_browser = cfg.allow_browser !== false;
  cfg.name = String(cfg.name || os.hostname() || "Computador").trim().slice(0, 80) || "Computador";
  cfg.cdp_port = Number(cfg.cdp_port || CDP_PORT);
  return cfg;
}

function capabilities(cfg) {
  const caps = ["files"];
  if (cfg.allow_shell) caps.push("shell");
  if (cfg.allow_screenshot) caps.push("screen");
  if (cfg.allow_browser) caps.push("browser");
  return caps;
}

function relativeToRoots(candidate, cfg) {
  const roots = cfg.allowed_roots.map((root) => {
    try { return fs.realpathSync(root); } catch { return path.resolve(root); }
  });
  return roots.some((root) => candidate === root || candidate.startsWith(root + path.sep));
}

function resolveSafePath(input, cfg) {
  const raw = String(input === undefined || input === null ? "" : input).trim();
  if (!raw) throw new Error("informe um caminho");
  const target = expandHome(raw);
  let probe = target;
  const tail = [];
  while (!fs.existsSync(probe)) {
    const parent = path.dirname(probe);
    if (parent === probe) break;
    tail.unshift(path.basename(probe));
    probe = parent;
  }
  let realBase = probe;
  try { realBase = fs.realpathSync(probe); } catch { realBase = path.resolve(probe); }
  const candidate = tail.length ? path.join(realBase, ...tail) : realBase;
  if (!relativeToRoots(candidate, cfg)) {
    throw new Error(`caminho fora das pastas permitidas pelo Desktop Bridge: ${cfg.allowed_roots.join(", ")}`);
  }
  return candidate;
}

function fileEntry(dir, name, base) {
  const full = path.join(dir, name);
  let stat;
  try { stat = fs.lstatSync(full); } catch { return null; }
  let type = "file";
  if (stat.isDirectory()) type = "dir";
  else if (stat.isSymbolicLink()) type = "symlink";
  else if (!stat.isFile()) type = "other";
  return {
    name,
    path: full,
    relative: path.relative(base, full),
    type,
    size: stat.size,
    modified: stat.mtime.toISOString(),
  };
}

function listDir(args, cfg) {
  const raw = String(args.path || "~").trim();
  const dir = resolveSafePath(raw, cfg);
  const stat = fs.statSync(dir);
  if (!stat.isDirectory()) throw new Error(`não é uma pasta: ${dir}`);
  const limit = Math.min(2000, Math.max(1, Number(args.limit) || 500));
  const entries = [];
  for (const name of fs.readdirSync(dir)) {
    const entry = fileEntry(dir, name, dir);
    if (entry) entries.push(entry);
    if (entries.length >= limit) break;
  }
  entries.sort((a, b) => (a.type === b.type ? a.name.localeCompare(b.name) : a.type === "dir" ? -1 : 1));
  return {
    path: dir,
    entries,
    truncated: fs.readdirSync(dir).length > entries.length,
  };
}

function patternMatcher(pattern) {
  const text = String(pattern || "*").trim();
  if (!text || text === "*") return () => true;
  if (!/[*?]/.test(text)) {
    const needle = text.toLowerCase();
    return (name) => name.toLowerCase().includes(needle);
  }
  const escaped = text.replace(/[.+^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*").replace(/\?/g, ".");
  const regex = new RegExp(`^${escaped}$`, "i");
  return (name) => regex.test(name);
}

function searchFiles(args, cfg) {
  const root = resolveSafePath(String(args.path || "~"), cfg);
  const stat = fs.statSync(root);
  if (!stat.isDirectory()) throw new Error(`não é uma pasta: ${root}`);
  const matches = patternMatcher(args.pattern);
  const maxDepth = Math.min(10, Math.max(0, Number(args.depth) || 6));
  const maxResults = Math.min(500, Math.max(1, Number(args.max_results) || 100));
  const skip = new Set(["node_modules", ".git", ".hg", ".svn"]);
  const results = [];
  let truncated = false;
  const walk = (dir, depth) => {
    if (results.length >= maxResults || depth > maxDepth) return;
    let entries;
    try { entries = fs.readdirSync(dir, { withFileTypes: true }); } catch { return; }
    for (const entry of entries) {
      if (results.length >= maxResults) { truncated = true; return; }
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        if (entry.name.startsWith(".") || skip.has(entry.name)) continue;
        if (matches(entry.name)) results.push({ name: entry.name, path: full, type: "dir" });
        walk(full, depth + 1);
      } else {
        if (matches(entry.name)) results.push({ name: entry.name, path: full, type: entry.isFile() ? "file" : "other" });
      }
    }
  };
  walk(root, 0);
  if (results.length >= maxResults) truncated = true;
  return { path: root, pattern: String(args.pattern || "*"), results, truncated };
}

function readFile(args, cfg) {
  const file = resolveSafePath(String(args.path || ""), cfg);
  const stat = fs.statSync(file);
  if (!stat.isFile()) throw new Error(`não é um arquivo: ${file}`);
  const limit = Math.min(2 * 1024 * 1024, Math.max(1, Number(args.max_bytes) || 512 * 1024));
  const size = stat.size;
  const fd = fs.openSync(file, "r");
  try {
    const length = Math.min(size, limit);
    const buffer = Buffer.allocUnsafe(length);
    const read = fs.readSync(fd, buffer, 0, length, 0);
    const data = buffer.subarray(0, read);
    if (data.includes(0)) throw new Error("o arquivo parece ser binário; leitura de texto não disponível");
    return {
      path: file,
      size,
      truncated: size > limit,
      content: data.toString("utf8"),
    };
  } finally {
    fs.closeSync(fd);
  }
}

function writeFile(args, cfg) {
  const file = resolveSafePath(String(args.path || ""), cfg);
  const content = String(args.content === undefined || args.content === null ? "" : args.content);
  if (Buffer.byteLength(content, "utf8") > 4 * 1024 * 1024) throw new Error("conteúdo maior que 4 MB");
  fs.mkdirSync(path.dirname(file), { recursive: true });
  if (args.append) fs.appendFileSync(file, content, "utf8");
  else fs.writeFileSync(file, content, "utf8");
  return { path: file, bytes: Buffer.byteLength(content, "utf8"), appended: Boolean(args.append) };
}

function runProcess(command, args, options, timeoutMs) {
  return new Promise((resolve) => {
    let child;
    try {
      child = spawn(command, args, { ...options, windowsHide: true });
    } catch (error) {
      resolve({ stdout: "", stderr: String(error.message || error), exit_code: -1, timed_out: false });
      return;
    }
    let stdout = "";
    let stderr = "";
    let timedOut = false;
    let settled = false;
    const finish = (code) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve({ stdout, stderr, exit_code: code === null ? -1 : code, timed_out: timedOut });
    };
    const timer = setTimeout(() => {
      timedOut = true;
      try {
        if (process.platform === "win32") spawn("taskkill", ["/pid", String(child.pid), "/T", "/F"]);
        else process.kill(-child.pid, "SIGKILL");
      } catch {
        try { child.kill("SIGKILL"); } catch { /* ignore */ }
      }
    }, timeoutMs);
    child.stdout && child.stdout.on("data", (chunk) => { stdout += chunk.toString(); if (stdout.length > 500000) stdout = stdout.slice(-500000); });
    child.stderr && child.stderr.on("data", (chunk) => { stderr += chunk.toString(); if (stderr.length > 100000) stderr = stderr.slice(-100000); });
    child.on("error", (error) => { stderr += String(error.message || error); finish(-1); });
    child.on("close", (code) => finish(code));
  });
}

async function runCommand(args, cfg) {
  if (!cfg.allow_shell) throw new Error("execução de comandos está desativada neste Desktop Bridge");
  const command = String(args.command || "").trim();
  if (!command) throw new Error("informe command");
  const timeout = Math.min(300, Math.max(1, Number(args.timeout) || 120));
  let cwd = os.homedir();
  if (args.cwd) {
    cwd = resolveSafePath(String(args.cwd), cfg);
    if (!fs.statSync(cwd).isDirectory()) throw new Error(`cwd não é uma pasta: ${cwd}`);
  }
  const options = { cwd, env: process.env, detached: process.platform !== "win32", stdout: "pipe", stderr: "pipe" };
  let result;
  if (process.platform === "win32") {
    result = await runProcess("powershell.exe", [
      "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", command,
    ], options, timeout * 1000);
  } else {
    const shell = process.env.SHELL || "/bin/sh";
    result = await runProcess(shell, ["-lc", command], options, timeout * 1000);
  }
  return { command, cwd, timeout_s: timeout, ...result };
}

function tempPngPath(prefix) {
  return path.join(os.tmpdir(), `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2)}.png`);
}

async function desktopScreenshot(cfg) {
  if (!cfg.allow_screenshot) throw new Error("captura de tela está desativada neste Desktop Bridge");
  const target = tempPngPath("jhow-screen");
  let result = { exit_code: -1, stderr: "sistema não suportado" };
  if (process.platform === "darwin") {
    result = await runProcess("screencapture", ["-x", "-t", "png", target], {}, 20000);
  } else if (process.platform === "win32") {
    const ps = [
      "Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing;",
      "$b=[System.Windows.Forms.SystemInformation]::VirtualScreen;",
      `$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height;`,
      "$g=[System.Drawing.Graphics]::FromImage($bmp);",
      "$g.CopyFromScreen($b.Left,$b.Top,0,0,$bmp.Size);",
      `$bmp.Save('${target.replace(/'/g, "''")}',[System.Drawing.Imaging.ImageFormat]::Png);`,
    ].join(" ");
    result = await runProcess("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", ps], {}, 30000);
  } else {
    const candidates = [
      ["gnome-screenshot", ["-f", target]],
      ["scrot", [target]],
      ["import", ["-window", "root", target]],
      ["grim", [target]],
    ];
    for (const [cmd, args] of candidates) {
      const attempt = await runProcess(cmd, args, {}, 20000);
      if (fs.existsSync(target) && fs.statSync(target).size > 0) { result = attempt; break; }
      result = attempt;
    }
  }
  try {
    if (!fs.existsSync(target) || fs.statSync(target).size === 0) {
      throw new Error(`não foi possível capturar a tela: ${(result.stderr || result.stdout || "").trim().slice(0, 300)}`);
    }
    return fs.readFileSync(target).toString("base64");
  } finally {
    try { fs.unlinkSync(target); } catch { /* ignore */ }
  }
}

// ── Browser control over the managed Chrome profile ─────────────────────────
function chromeCandidates() {
  if (process.platform === "win32") {
    const env = process.env;
    return [
      path.join(env.PROGRAMFILES || "C:\\Program Files", "Google\\Chrome\\Application\\chrome.exe"),
      path.join(env["PROGRAMFILES(X86)"] || "C:\\Program Files (x86)", "Google\\Chrome\\Application\\chrome.exe"),
      path.join(env.LOCALAPPDATA || "", "Google\\Chrome\\Application\\chrome.exe"),
      path.join(env["PROGRAMFILES(X86)"] || "C:\\Program Files (x86)", "Microsoft\\Edge\\Application\\msedge.exe"),
      path.join(env.PROGRAMFILES || "C:\\Program Files", "Microsoft\\Edge\\Application\\msedge.exe"),
    ];
  }
  if (process.platform === "darwin") {
    return [
      "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
      "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
      "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ];
  }
  return ["/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser", "/snap/bin/chromium"];
}

async function cdp(pathname, cfg) {
  const res = await fetch(`http://127.0.0.1:${cfg.cdp_port}${pathname}`);
  if (!res.ok) throw new Error(`CDP HTTP ${res.status}`);
  return res.json();
}

async function ensureBrowser(cfg) {
  try {
    await cdp("/json/version", cfg);
    return;
  } catch { /* launch below */ }
  const exe = chromeCandidates().find((candidate) => candidate && fs.existsSync(candidate));
  if (!exe) throw new Error("Chrome/Edge não encontrado. Instale o Chrome ou Edge.");
  fs.mkdirSync(PROFILE_DIR, { recursive: true });
  const child = spawn(exe, [
    `--remote-debugging-port=${cfg.cdp_port}`,
    "--remote-debugging-address=127.0.0.1",
    `--user-data-dir=${PROFILE_DIR}`,
    "--no-first-run",
    "--no-default-browser-check",
    "--new-window",
    "about:blank",
  ], { detached: true, stdio: "ignore" });
  child.unref();
  for (let i = 0; i < 50; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 300));
    try { await cdp("/json/version", cfg); return; } catch { /* retry */ }
  }
  throw new Error("o Chrome/Edge não abriu a porta CDP");
}

async function pageTarget(cfg) {
  await ensureBrowser(cfg);
  const targets = await cdp("/json/list", cfg);
  let target = targets.find((item) => item.type === "page") || targets[0];
  if (!target) {
    const created = await fetch(`http://127.0.0.1:${cfg.cdp_port}/json/new?about:blank`, { method: "PUT" });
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
      this.ws.onerror = () => reject(new Error("CDP websocket error"));
    });
    this.ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      const waiter = msg.id && this.waiters.get(msg.id);
      if (!waiter) return;
      this.waiters.delete(msg.id);
      if (msg.error) waiter.reject(new Error(msg.error.message || "CDP error"));
      else waiter.resolve(msg.result || {});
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
  close() { try { this.ws.close(); } catch { /* ignore */ } }
}

async function evaluate(session, expression) {
  const result = await session.send("Runtime.evaluate", {
    expression, returnByValue: true, awaitPromise: true, userGesture: true,
  });
  if (result.exceptionDetails) throw new Error(result.exceptionDetails.text || "JavaScript error");
  return result.result ? result.result.value : null;
}

async function browserControl(action, args, cfg) {
  if (!cfg.allow_browser) throw new Error("controle do navegador está desativado neste Desktop Bridge");
  const normalized = BROWSER_ACTION_ALIASES[action] || action;
  const page = await pageTarget(cfg);
  const session = new CdpSession(page.webSocketDebuggerUrl);
  try {
    if (normalized === "open") {
      const url = String(args.url || "").trim();
      if (!url) throw new Error("informe url");
      await session.send("Page.navigate", { url });
      await new Promise((resolve) => setTimeout(resolve, 1500));
      return `Página aberta no computador: ${url}`;
    }
    if (normalized === "text") {
      const text = await evaluate(session, "document.body ? document.body.innerText : ''");
      return String(text || "").slice(0, 12000);
    }
    if (normalized === "screenshot") {
      const shot = await session.send("Page.captureScreenshot", { format: "png" });
      return shot.data;
    }
    if (normalized === "click") {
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
    if (normalized === "type") {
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
    if (normalized === "key") {
      const key = String(args.key || "Enter");
      const codes = { Enter: [13, "Enter", "\r"], Tab: [9, "Tab", "\t"], Escape: [27, "Escape", ""], Backspace: [8, "Backspace", ""] };
      const [code, keyName, text] = codes[key] || [0, key, ""];
      await session.send("Input.dispatchKeyEvent", { type: "keyDown", key: keyName, code: keyName, windowsVirtualKeyCode: code, text });
      await session.send("Input.dispatchKeyEvent", { type: "keyUp", key: keyName, code: keyName, windowsVirtualKeyCode: code });
      return `Tecla: ${key}`;
    }
    if (normalized === "scroll") {
      const dy = Number(args.dy || 700);
      return `Scroll: ${await evaluate(session, `window.scrollBy(0, ${dy}); window.scrollY`)}`;
    }
    throw new Error("ação de navegador inválida");
  } finally {
    session.close();
  }
}

async function handleAction(action, args, cfg) {
  const name = String(action || "").trim();
  const params = args && typeof args === "object" ? args : {};
  if (name === "info" || name === "machines") {
    return {
      name: cfg.name, platform: process.platform, arch: process.arch,
      hostname: os.hostname(), home: os.homedir(), version: VERSION,
      capabilities: capabilities(cfg), allowed_roots: cfg.allowed_roots,
      allow_shell: cfg.allow_shell, allow_screenshot: cfg.allow_screenshot, allow_browser: cfg.allow_browser,
    };
  }
  if (name === "list_dir") return listDir(params, cfg);
  if (name === "search_files") return searchFiles(params, cfg);
  if (name === "read_file") return readFile(params, cfg);
  if (name === "write_file") return writeFile(params, cfg);
  if (name === "run_command") return runCommand(params, cfg);
  if (name === "desktop_screenshot") return desktopScreenshot(cfg);
  if (BROWSER_ACTION_ALIASES[name] || LEGACY_BROWSER_ACTIONS.has(name)) {
    return browserControl(name, params, cfg);
  }
  throw new Error(`ação desconhecida: ${name}`);
}

async function pair(server, code, cfg) {
  const res = await fetch(String(server).replace(/\/$/, "") + "/agent/pair", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      code,
      name: cfg.name,
      platform: process.platform,
      capabilities: capabilities(cfg),
      version: VERSION,
    }),
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`pareamento falhou: ${body.slice(0, 200)}`);
  }
  return res.json();
}

function promptCode() {
  return new Promise((resolve) => {
    const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
    rl.question("Código de pareamento do Jhow: ", (answer) => { rl.close(); resolve(answer.trim()); });
  });
}

function sleep(ms) { return new Promise((resolve) => setTimeout(resolve, ms)); }

function connectOnce(server, cfg) {
  return new Promise((resolve) => {
    if (typeof WebSocket === "undefined") {
      console.error("Jhow Desktop Bridge requer Node.js 22 ou superior (WebSocket global).");
      resolve();
      return;
    }
    const wsUrl = String(server).replace(/^http/, "ws").replace(/\/$/, "") + "/agent/ws?token=" + encodeURIComponent(cfg.token);
    let ws;
    try {
      ws = new WebSocket(wsUrl);
    } catch (error) {
      console.error("Jhow Desktop Bridge: falha ao criar WebSocket:", error.message || error);
      resolve();
      return;
    }
    let closed = false;
    let pingTimer = null;
    let lastPong = Date.now();
    const finish = () => {
      if (closed) return;
      closed = true;
      if (pingTimer) clearInterval(pingTimer);
      resolve();
    };
    ws.onopen = () => {
      console.log("Jhow Desktop Bridge conectado:", cfg.name);
      ws.send(JSON.stringify({
        event: "hello",
        name: cfg.name,
        platform: process.platform,
        capabilities: capabilities(cfg),
        version: VERSION,
      }));
      pingTimer = setInterval(() => {
        if (closed) return;
        try { ws.send(JSON.stringify({ event: "ping" })); } catch { /* close follows */ }
        if (Date.now() - lastPong > 90000) {
          try { ws.close(); } catch { /* ignore */ }
        }
      }, 25000);
    };
    ws.onmessage = (event) => {
      let msg;
      try { msg = JSON.parse(String(event.data)); } catch { return; }
      if (msg.event === "pong" || msg.event === "ready") {
        lastPong = Date.now();
        return;
      }
      if (!msg.id) return;
      Promise.resolve()
        .then(() => handleAction(String(msg.action || ""), msg.args || {}, cfg))
        .then((result) => ws.send(JSON.stringify({ id: msg.id, ok: true, result })))
        .catch((error) => ws.send(JSON.stringify({ id: msg.id, ok: false, error: String(error.message || error).slice(0, 500) })));
    };
    ws.onerror = () => { /* onclose follows */ };
    ws.onclose = () => finish();
  });
}

async function connectLoop(server, cfg) {
  let delay = 1000;
  for (;;) {
    await connectOnce(server, cfg);
    console.error(`Jhow Desktop Bridge desconectado; tentando de novo em ${Math.round(delay / 1000)}s…`);
    await sleep(delay);
    delay = Math.min(delay * 2, 30000);
  }
}

function usage() {
  return [
    "Jhow Desktop Bridge",
    "",
    "Uso: node agent.js --server https://jhowbot.com.br --pair CODIGO",
    "     node agent.js --pair-only --pair CODIGO --server URL",
    "",
    "Opções:",
    "  --server URL          portal Jhow (padrão: https://jhowbot.com.br)",
    "  --pair CODIGO         pareia esta máquina e salva o token",
    "  --pair-only           pareia e sai (usado pelo instalador)",
    "  --name NOME           nome da máquina no Jhow",
    "  --allowed-roots LISTA pastas permitidas, separadas por vírgula (padrão: ~)",
    "  --no-shell            desativa execução de comandos",
    "  --version             mostra a versão",
  ].join("\n");
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help) { console.log(usage()); return; }
  if (args.version) { console.log(VERSION); return; }
  let cfg = normalizeConfig(loadConfig());
  if (args.server) cfg.server = String(args.server).replace(/\/$/, "");
  if (args.name) cfg.name = String(args.name).trim().slice(0, 80) || cfg.name;
  if (args.allowShell !== undefined) cfg.allow_shell = args.allowShell;
  if (args["allowed-roots"]) {
    cfg.allowed_roots = String(args["allowed-roots"]).split(",").map(expandHome).filter(Boolean);
    if (!cfg.allowed_roots.length) cfg.allowed_roots = [os.homedir()];
  }
  cfg = normalizeConfig(cfg);
  let token = String(args.token || cfg.token || "").trim();
  const code = String(args.pair || args.code || "").trim();
  if (code) {
    const paired = await pair(cfg.server, code, cfg);
    token = String(paired.token || "").trim();
    if (!token) throw new Error("o portal não devolveu token de pareamento");
    cfg.token = token;
    cfg.id = paired.id || cfg.id;
    cfg.name = paired.name || cfg.name;
    cfg = normalizeConfig(cfg);
    saveConfig(cfg);
    console.log("Jhow Desktop Bridge pareado:", cfg.name);
    if (args.pairOnly || args["pair-only"]) return;
  }
  if (!token) {
    if (args.pairOnly || process.stdin.isTTY === false) {
      throw new Error("esta máquina ainda não está pareada. Informe --pair CODIGO.");
    }
    const answer = await promptCode();
    if (!answer) throw new Error("código vazio");
    const paired = await pair(cfg.server, answer, cfg);
    cfg.token = paired.token;
    cfg.id = paired.id || cfg.id;
    cfg.name = paired.name || cfg.name;
    saveConfig(cfg);
  } else if (!cfg.token) {
    cfg.token = token;
    saveConfig(cfg);
  }
  await connectLoop(cfg.server, cfg);
}

module.exports = {
  VERSION, parseArgs, loadConfig, saveConfig, normalizeConfig, capabilities, expandHome,
  resolveSafePath, listDir, searchFiles, readFile, writeFile, runCommand, desktopScreenshot,
  handleAction, pair, connectLoop, usage,
};

if (require.main === module) {
  main().catch((error) => {
    console.error("Jhow Desktop Bridge:", error.message || error);
    process.exitCode = 1;
  });
}
