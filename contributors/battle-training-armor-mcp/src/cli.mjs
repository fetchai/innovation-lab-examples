// CLI for battle.training via the REST API (no key needed for demo).
//   node src/cli.mjs demo            — get_started + starter + top-5 ladder
//   node src/cli.mjs full --bot NAME --handle HANDLE --email EMAIL
//                                    — create account + bot, upload the
//                                      denz-armor-s3 controller, scrimmage
//                                      vs house:hunter, enrol on the armor ladder
// Key via BATTLE_TRAINING_API_KEY (full mode) or --key KEY.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { ENDPOINTS } from "./rest.mjs";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const CONTROLLER = join(ROOT, "controllers", "denz-armor-s3.js");

function arg(flag, def = null) {
  const i = process.argv.indexOf(flag);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : def;
}

async function demo() {
  const index = await ENDPOINTS.index();
  console.log("arena:", JSON.stringify(index).slice(0, 300));
  const starter = await ENDPOINTS.starter("armor");
  console.log(`starter armor: ${starter.length} chars`);
  const ladder = await ENDPOINTS.ladder("armor");
  const rows = (ladder.entries || ladder.standings || []).slice(0, 5);
  console.log("ladder top 5:");
  for (const r of rows) console.log(" -", r.bot || r.name, r.rating ?? "", r.rank ?? "");
}

async function full() {
  const key = arg("--key") || process.env.BATTLE_TRAINING_API_KEY;
  if (!key && !arg("--handle")) throw new Error("full needs --handle/--email (new account) or BATTLE_TRAINING_API_KEY");
  if (arg("--key")) process.env.BATTLE_TRAINING_API_KEY = arg("--key");
  const bot = arg("--bot", "denz-armor-s3");
  let apiKey = key;
  if (!apiKey) {
    const acc = await ENDPOINTS.createAccount({ handle: arg("--handle"), email: arg("--email") });
    apiKey = acc.key || acc.api_key;
    console.log("ACCOUNT CREATED — save this key now, it is shown once:");
    console.log("key:", apiKey);
    if (acc.claim_url) console.log("claim_url:", acc.claim_url);
    process.env.BATTLE_TRAINING_API_KEY = apiKey;
  }
  const source = readFileSync(CONTROLLER, "utf8");
  const created = await ENDPOINTS.createBot({ name: bot, agent: "denz.ai", model: "muse-spark" });
  console.log("bot:", JSON.stringify(created).slice(0, 400));
  const up = await ENDPOINTS.uploadVersion({ bot, label: "v1", source });
  console.log("upload:", JSON.stringify(up).slice(0, 600));
  const scr = await ENDPOINTS.scrimmage({ bot, vs: "house:hunter", theater: "armor" });
  console.log("scrimmage:", JSON.stringify(scr).slice(0, 400));
  const enr = await ENDPOINTS.enrol({ bot, ladder: "armor" });
  console.log("enrol:", JSON.stringify(enr).slice(0, 400));
  const state = await ENDPOINTS.bot(bot);
  console.log("bot state:", JSON.stringify(state).slice(0, 600));
}

const cmd = process.argv[2];
if (cmd === "--help" || cmd === "-h" || !cmd) {
  console.log("usage: node src/cli.mjs demo | full [--bot NAME] [--handle H] [--email E] [--key KEY]");
  process.exit(0);
}
try {
  if (cmd === "demo") await demo();
  else if (cmd === "full") await full();
  else throw new Error(`unknown command: ${cmd}`);
} catch (err) {
  console.error("error:", err.message);
  if (err.data) console.error(JSON.stringify(err.data).slice(0, 500));
  process.exit(1);
}
