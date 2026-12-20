"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const bridge = require("../jhow-agent/agent.js");

function makeRoot() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "jhow-bridge-test-"));
}

test("files: list, search, read and write inside allowed roots", async () => {
  const root = makeRoot();
  const cfg = bridge.normalizeConfig({ allowed_roots: [root], allow_shell: true });
  fs.mkdirSync(path.join(root, "Downloads"));
  fs.writeFileSync(path.join(root, "Downloads", "nota.txt"), "conteúdo de teste", "utf8");
  fs.writeFileSync(path.join(root, "Downloads", "relatorio.pdf"), "não é texto", "utf8");
  const listed = await bridge.handleAction("list_dir", { path: path.join(root, "Downloads") }, cfg);
  assert.equal(listed.entries.length, 2);
  assert.ok(listed.entries.some((entry) => entry.name === "nota.txt"));
  const found = await bridge.handleAction("search_files", { path: root, pattern: "*.pdf" }, cfg);
  assert.equal(found.results.length, 1);
  assert.ok(found.results[0].path.endsWith("relatorio.pdf"));
  const read = await bridge.handleAction("read_file", { path: path.join(root, "Downloads", "nota.txt") }, cfg);
  assert.equal(read.content, "conteúdo de teste");
  const written = await bridge.handleAction("write_file", {
    path: path.join(root, "Downloads", "novo.txt"), content: "abc",
  }, cfg);
  assert.equal(written.bytes, 3);
  assert.equal(fs.readFileSync(path.join(root, "Downloads", "novo.txt"), "utf8"), "abc");
});

test("paths: cannot escape the configured roots", async () => {
  const root = makeRoot();
  const cfg = bridge.normalizeConfig({ allowed_roots: [root] });
  assert.throws(() => bridge.resolveSafePath("/etc/passwd", cfg), /fora das pastas permitidas/);
  await assert.rejects(
    bridge.handleAction("read_file", { path: "/etc/passwd" }, cfg),
    /fora das pastas permitidas/,
  );
});

test("shell: runs a command when allowed and refuses when disabled", async () => {
  const root = makeRoot();
  const allowed = bridge.normalizeConfig({ allowed_roots: [root], allow_shell: true });
  const command = process.platform === "win32"
    ? `& "${process.execPath}" -e "console.log(42)"`
    : `"${process.execPath}" -e "console.log(42)"`;
  const result = await bridge.handleAction("run_command", {
    command, timeout: 15,
  }, allowed);
  assert.equal(result.exit_code, 0);
  assert.match(result.stdout, /42/);
  const denied = bridge.normalizeConfig({ allowed_roots: [root], allow_shell: false });
  await assert.rejects(
    bridge.handleAction("run_command", { command: "echo nope" }, denied),
    /execução de comandos está desativada/,
  );
});

test("capabilities reflect the bridge configuration", () => {
  const cfg = bridge.normalizeConfig({ allowed_roots: ["~"], allow_shell: false, allow_screenshot: true, allow_browser: false });
  assert.deepEqual(bridge.capabilities(cfg), ["files", "screen"]);
});
