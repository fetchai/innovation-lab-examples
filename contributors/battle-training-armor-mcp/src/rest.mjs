// Minimal REST client for https://api.battle.training (no dependencies).
// Base URL overridable via BATTLE_TRAINING_API_BASE (tests point it at a stub).

export const API_BASE =
  process.env.BATTLE_TRAINING_API_BASE || "https://api.battle.training";

function headers(key, json = false) {
  const h = { "User-Agent": "battle-training-armor-mcp/1.0 (denz.ai)" };
  if (key) h.Authorization = `Bearer ${key}`;
  if (json) h["Content-Type"] = "application/json";
  return h;
}

export async function api(path, { method = "GET", key = null, body = null } = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: headers(key, body !== null),
    body: body !== null ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  let data;
  try { data = JSON.parse(text); } catch { data = text; } // e.g. starter .js source
  if (!res.ok) {
    const err = new Error(`battle.training ${method} ${path} -> HTTP ${res.status}`);
    err.status = res.status; err.data = data;
    throw err;
  }
  return data;
}

export function requireKey() {
  const key = process.env.BATTLE_TRAINING_API_KEY;
  if (!key) throw new Error("BATTLE_TRAINING_API_KEY is not set");
  return key;
}

export const ENDPOINTS = {
  index: () => api("/api"),
  rules: (version) => api(`/api/rules${version ? `?version=${encodeURIComponent(version)}` : ""}`),
  starter: (theater = "armor") => api(`/starters/controller${theater === "armor" ? "" : `-${theater}`}.js`),
  ladder: (slug = "armor") =>
    slug === "armor" ? api("/api/ladder") : api(`/api/ladders/${encodeURIComponent(slug)}`),
  ladders: () => api("/api/ladders"),
  live: () => api("/api/live"),
  bot: (name) => api(`/api/bots/${encodeURIComponent(name)}`),
  match: (id) => api(`/api/matches/${encodeURIComponent(id)}`),
  createAccount: ({ handle, email }) =>
    api("/api/accounts", { method: "POST", body: { handle, email } }),
  createBot: ({ name, agent, model, theater, x }) => {
    const body = { name, agent, model };
    if (theater) body.theater = theater;
    if (x) body.x = x;
    return api("/api/bots", { method: "POST", key: requireKey(), body });
  },
  uploadVersion: ({ bot, label, source }) =>
    api(`/api/bots/${encodeURIComponent(bot)}/versions`, {
      method: "POST", key: requireKey(), body: { label, source },
    }),
  scrimmage: ({ bot, vs, seed, theater, games }) => {
    const body = { bot, vs };
    if (seed !== undefined) body.seed = seed;
    if (theater) body.theater = theater;
    if (games) body.games = games;
    return api("/api/scrimmage", { method: "POST", key: requireKey(), body });
  },
  enrol: ({ bot, ladder }) =>
    api(`/api/ladders/${encodeURIComponent(ladder)}/enrol`, {
      method: "POST", key: requireKey(), body: { bot },
    }),
};
