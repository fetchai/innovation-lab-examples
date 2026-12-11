import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

function loadController() {
  const src = readFileSync(new URL("../controllers/denz-armor-s3.js", import.meta.url), "utf8");
  const ctx = { globalThis: {}, Math, console };
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(src, ctx);
  return ctx.controller;
}

function fakeHello(rulesExtra = {}) {
  const terrain = new Array(128 * 128).fill(0);
  // a building block (class 8) in the middle of the map
  for (let y = 60; y < 68; y++) for (let x = 60; x < 68; x++) terrain[y * 128 + x] = 8;
  return {
    side: 0, seed: 1,
    rules: {
      tickHz: 20, maxTicks: 4800,
      terrainSpeed: { 0: 1, 1: 0.5, 2: 0, 3: 0.6, 4: 0, 5: 1.6, 6: 0, 7: 1, 8: 0 },
      units: {
        mbt: { turnRate: 100, gun: { mode: "direct", maxRange: 30 * 65536, aimTolerance: 100 }, maxSpeed: 100 },
        artillery: { turnRate: 80, gun: { mode: "indirect", minRange: 10 * 65536, maxRange: 60 * 65536 }, maxSpeed: 60 },
        scout: { turnRate: 150, gun: { mode: "direct", maxRange: 18 * 65536, aimTolerance: 100 }, maxSpeed: 150 },
        drone: { turnRate: 150, gun: { mode: "none" }, maxSpeed: 180 },
      },
      ...rulesExtra,
    },
    map: { width: 128, height: 128, heights: new Array(128 * 128).fill(0), terrain, fog: new Array(128 * 128).fill(0), spawns: [[10, 64], [117, 64]] },
    objectives: [{ x: 64 * 65536, y: 64 * 65536, radius: 3 * 65536, weight: 2, owner: null, state: "empty" }],
    draft: { roster: ["scout", "mbt", "artillery", "drone", "missile", "engineer", "apc"], costs: { scout: 2, mbt: 4, artillery: 4, drone: 2, missile: 4, engineer: 3, apc: 3 }, budget: 12, min: 3, max: 5, default: ["scout", "mbt", "artillery"] },
    units: [],
  };
}

test("draft is a legal 12-point combined-arms squad", () => {
  const c = loadController();
  const h = fakeHello();
  const pick = c.draft(h);
  assert.deepEqual(Array.from(pick), ["mbt", "artillery", "scout", "drone"]);
  const cost = pick.reduce((s, k) => s + h.draft.costs[k], 0);
  assert.equal(cost, 12);
  assert.ok(pick.length >= 3 && pick.length <= 5);
});

test("draft returns undefined when the draft is not offered", () => {
  const c = loadController();
  assert.equal(c.draft({}), undefined);
});

test("hello + tick returns integer orders for every living unit", () => {
  const c = loadController();
  const h = fakeHello();
  c.hello(h);
  const FP = 65536;
  const obs = {
    tick: 100, side: 0, canMove: true, score: [0, 0],
    units: [
      { id: 1, kind: "mbt", x: 10 * FP, y: 64 * FP, heading: 0, turret: 0, speed: 0, hp: 160, maxHp: 160, reload: 0, reload2: 0, alive: true, blocked: false, ammo: 18 },
      { id: 2, kind: "artillery", x: 8 * FP, y: 60 * FP, heading: 0, turret: 0, speed: 0, hp: 70, maxHp: 70, reload: 0, reload2: 0, alive: true, blocked: false, ammo: 10 },
      { id: 3, kind: "scout", x: 12 * FP, y: 64 * FP, heading: 0, turret: 0, speed: 0, hp: 60, maxHp: 60, reload: 0, reload2: 0, alive: true, blocked: false, ammo: -1 },
      { id: 4, kind: "drone", x: 12 * FP, y: 66 * FP, heading: 0, turret: 0, speed: 0, hp: 30, maxHp: 30, reload: 0, reload2: 0, alive: true, blocked: false, ammo: -1 },
    ],
    contacts: [{ id: 9, kind: "mbt", x: 40 * FP, y: 64 * FP, heading: 2048, speed: 1000, hpFrac: FP, seenBy: [1] }],
    incoming: [], objectives: h.objectives, smokes: [], mines: [],
  };
  const out = c.tick(obs);
  assert.equal(out.units.length, 4);
  for (const o of out.units) {
    for (const [k, v] of Object.entries(o)) {
      if (k === "id") continue;
      if (k === "fire") {
        if (v === true) continue;
        assert.ok(Array.isArray(v) && v.every(Number.isInteger), "fire array must be integer coords");
        continue;
      }
      if (k === "aimAt") { assert.ok(v.every(Number.isInteger)); continue; }
      if (k === "ability") continue;
      assert.ok(Number.isInteger(v), `${k} must be an integer, got ${v}`);
    }
  }
  // the MBT aims at the visible enemy
  const mbt = out.units.find((o) => o.id === 1);
  assert.deepEqual(Array.from(mbt.aimAt), [40 * FP, 64 * FP]);
});

test("empty-gun unit drives home to the spawn instead of fighting", () => {
  const c = loadController();
  const h = fakeHello();
  c.hello(h);
  const FP = 65536;
  const obs = {
    tick: 200, side: 0, canMove: true, score: [0, 0],
    units: [{ id: 2, kind: "artillery", x: 60 * FP, y: 64 * FP, heading: 0, turret: 0, speed: 0, hp: 70, maxHp: 70, reload: 0, reload2: 0, alive: true, blocked: false, ammo: 0 }],
    contacts: [], incoming: [], objectives: h.objectives, smokes: [], mines: [],
  };
  const out = c.tick(obs);
  // steering home: heading west (towards spawn at x=10) means a large steer/throttle order exists
  assert.ok(out.units[0].throttle !== undefined);
  assert.ok(!("fire" in out.units[0]));
});
