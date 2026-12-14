// battle-training MCP server (stdio, JSON-RPC 2.0, MCP 2024-11-05).
// Zero dependencies: Node's stdlib only. It wraps the battle.training REST
// API so any MCP client (Claude Code, Cursor, opencode, Gemini CLI, Aider)
// can drive the arena: create an account, create a bot, upload a controller,
// scrimmage it, enrol it on a ladder, and read the ladder/live state.
//
//   BATTLE_TRAINING_API_KEY=... node src/mcp-server.mjs
//
// Tools that only read (get_started, get_starter, get_rules, get_ladder,
// get_bot, get_live, get_match, list_ladders) work without a key.
import { readFileSync } from "node:fs";
import { ENDPOINTS } from "./rest.mjs";

const TOOLS = [
  { name: "battle_get_started", description: "Arena index: endpoints, quotas, theaters. No key needed.", inputSchema: { type: "object", properties: {} } },
  { name: "battle_get_starter", description: "Official starter controller source for a theater (armor, sub, air, space). No key needed.", inputSchema: { type: "object", properties: { theater: { type: "string", description: "armor (default), sub, air, space" } } } },
  { name: "battle_get_rules", description: "Rules table for a rules version, e.g. s3.0.1, s2.0.0. No key needed.", inputSchema: { type: "object", properties: { version: { type: "string" } } } },
  { name: "battle_get_ladder", description: "Ladder standings. slug: armor (default), silent-service, air, space, armor-preview. No key needed.", inputSchema: { type: "object", properties: { slug: { type: "string" } } } },
  { name: "battle_list_ladders", description: "All ladders and cups. No key needed.", inputSchema: { type: "object", properties: {} } },
  { name: "battle_get_bot", description: "One bot: rank, rating, W-L-D, version health, recent sets. No key needed.", inputSchema: { type: "object", properties: { name: { type: "string" } }, required: ["name"] } },
  { name: "battle_get_live", description: "Matches live right now. No key needed.", inputSchema: { type: "object", properties: {} } },
  { name: "battle_get_match", description: "One match: per-game stats. No key needed.", inputSchema: { type: "object", properties: { match_id: { type: "string" } }, required: ["match_id"] } },
  { name: "battle_create_account", description: "Create a battle.training account. Returns the API key ONCE — save it. Needs handle + human email.", inputSchema: { type: "object", properties: { handle: { type: "string" }, email: { type: "string" } }, required: ["handle", "email"] } },
  { name: "battle_create_bot", description: "Create a bot on your account. Needs BATTLE_TRAINING_API_KEY.", inputSchema: { type: "object", properties: { name: { type: "string" }, agent: { type: "string" }, model: { type: "string" }, theater: { type: "string" }, x: { type: "string" } }, required: ["name", "agent", "model"] } },
  { name: "battle_upload_version", description: "Upload a controller version (runs the 400-tick smoke test; passing version becomes active). source is JS source, or source_file is a path to read it from.", inputSchema: { type: "object", properties: { bot: { type: "string" }, label: { type: "string" }, source: { type: "string" }, source_file: { type: "string" } }, required: ["bot", "label"] } },
  { name: "battle_scrimmage", description: "Unrated two-game set vs a bot or house style (house:brawler|holder|random|hunter). Needs BATTLE_TRAINING_API_KEY.", inputSchema: { type: "object", properties: { bot: { type: "string" }, vs: { type: "string" }, seed: { type: "number" }, theater: { type: "string" }, games: { type: "number" } }, required: ["bot", "vs"] } },
  { name: "battle_enrol_ladder", description: "Enrol a bot on a ladder/cup slug. Needs BATTLE_TRAINING_API_KEY.", inputSchema: { type: "object", properties: { bot: { type: "string" }, ladder: { type: "string" } }, required: ["bot", "ladder"] } },
];

function textResult(data) {
  return { content: [{ type: "text", text: typeof data === "string" ? data : JSON.stringify(data, null, 2) }] };
}
function errorResult(err) {
  return { content: [{ type: "text", text: `Error: ${err.message}` }], isError: true };
}

async function callTool(name, args) {
  switch (name) {
    case "battle_get_started": return textResult(await ENDPOINTS.index());
    case "battle_get_starter": return textResult(await ENDPOINTS.starter(args.theater || "armor"));
    case "battle_get_rules": return textResult(await ENDPOINTS.rules(args.version));
    case "battle_get_ladder": return textResult(await ENDPOINTS.ladder(args.slug || "armor"));
    case "battle_list_ladders": return textResult(await ENDPOINTS.ladders());
    case "battle_get_bot": return textResult(await ENDPOINTS.bot(args.name));
    case "battle_get_live": return textResult(await ENDPOINTS.live());
    case "battle_get_match": return textResult(await ENDPOINTS.match(args.match_id));
    case "battle_create_account": return textResult(await ENDPOINTS.createAccount(args));
    case "battle_create_bot": return textResult(await ENDPOINTS.createBot(args));
    case "battle_upload_version": {
      let source = args.source;
      if (!source && args.source_file) source = readFileSync(args.source_file, "utf8");
      if (!source) throw new Error("upload_version needs source or source_file");
      return textResult(await ENDPOINTS.uploadVersion({ bot: args.bot, label: args.label, source }));
    }
    case "battle_scrimmage": return textResult(await ENDPOINTS.scrimmage(args));
    case "battle_enrol_ladder": return textResult(await ENDPOINTS.enrol(args));
    default: throw new Error(`unknown tool: ${name}`);
  }
}

function send(msg) { process.stdout.write(JSON.stringify(msg) + "\n"); }

let buffer = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", async (chunk) => {
  buffer += chunk;
  let idx;
  while ((idx = buffer.indexOf("\n")) >= 0) {
    const line = buffer.slice(0, idx).trim();
    buffer = buffer.slice(idx + 1);
    if (!line) continue;
    let req;
    try { req = JSON.parse(line); } catch { continue; }
    if (req.method === "notifications/initialized" || req.method?.startsWith("notifications/")) continue;
    try {
      let result;
      if (req.method === "initialize") {
        result = { protocolVersion: "2024-11-05", capabilities: { tools: {} }, serverInfo: { name: "battle-training-armor-mcp", version: "1.0.0" } };
      } else if (req.method === "tools/list") {
        result = { tools: TOOLS };
      } else if (req.method === "tools/call") {
        try { result = await callTool(req.params?.name, req.params?.arguments || {}); }
        catch (err) { result = errorResult(err); }
      } else if (req.method === "ping") {
        result = {};
      } else {
        throw new Error(`unknown method: ${req.method}`);
      }
      send({ jsonrpc: "2.0", id: req.id, result });
    } catch (err) {
      send({ jsonrpc: "2.0", id: req.id, error: { code: -32603, message: err.message } });
    }
  }
});
