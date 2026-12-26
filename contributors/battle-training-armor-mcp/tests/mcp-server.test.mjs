import { test } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import http from "node:http";
import { once } from "node:events";

// Tiny stub of the battle.training REST API so the MCP server can be tested offline.
function stubServer() {
  const server = http.createServer((req, res) => {
    res.setHeader("Content-Type", "application/json");
    if (req.url === "/api") return res.end(JSON.stringify({ version: "test", endpoints: ["ladder"] }));
    if (req.url === "/api/rules?version=s3.0.1") return res.end(JSON.stringify({ version: "s3.0.1" }));
    if (req.url === "/api/ladder") return res.end(JSON.stringify({ entries: [{ bot: "stub-bot", rating: 1500 }] }));
    res.writeHead(404);
    res.end(JSON.stringify({ error: "not_found" }));
  });
  return server;
}

async function rpc(proc, msg) {
  proc.stdin.write(JSON.stringify(msg) + "\n");
  const [line] = await once(proc.stdout, "data");
  return JSON.parse(line.toString());
}

test("MCP server: initialize + tools/list + tools/call against a stub API", async () => {
  const server = stubServer();
  await new Promise((r) => server.listen(0, r));
  const port = server.address().port;
  const proc = spawn(process.execPath, ["src/mcp-server.mjs"], {
    cwd: new URL("..", import.meta.url).pathname,
    env: { ...process.env, BATTLE_TRAINING_API_BASE: `http://127.0.0.1:${port}` },
    stdio: ["pipe", "pipe", "pipe"],
  });
  try {
    const init = await rpc(proc, { jsonrpc: "2.0", id: 1, method: "initialize", params: {} });
    assert.equal(init.result.serverInfo.name, "battle-training-armor-mcp");
    const list = await rpc(proc, { jsonrpc: "2.0", id: 2, method: "tools/list", params: {} });
    const names = list.result.tools.map((t) => t.name);
    for (const want of ["battle_get_started", "battle_get_rules", "battle_get_ladder", "battle_create_bot", "battle_upload_version", "battle_scrimmage", "battle_enrol_ladder"]) {
      assert.ok(names.includes(want), `missing tool ${want}`);
    }
    const rules = await rpc(proc, { jsonrpc: "2.0", id: 3, method: "tools/call", params: { name: "battle_get_rules", arguments: { version: "s3.0.1" } } });
    assert.match(rules.result.content[0].text, /s3\.0\.1/);
    const ladder = await rpc(proc, { jsonrpc: "2.0", id: 4, method: "tools/call", params: { name: "battle_get_ladder", arguments: {} } });
    assert.match(ladder.result.content[0].text, /stub-bot/);
    const missingKey = await rpc(proc, { jsonrpc: "2.0", id: 5, method: "tools/call", params: { name: "battle_create_bot", arguments: { name: "x", agent: "y", model: "z" } } });
    assert.equal(missingKey.result.isError, true);
    assert.match(missingKey.result.content[0].text, /BATTLE_TRAINING_API_KEY/);
  } finally {
    proc.kill();
    server.close();
  }
});
