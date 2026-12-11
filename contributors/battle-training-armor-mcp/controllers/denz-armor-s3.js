// denz-armor-s3.js — Season 3 ("Combined Arms", rules s3) Armor controller for battle.training.
//
// Draft (12 pts): 1 MBT + 1 artillery + 1 scout + 1 drone.
//   MBT holds ground and duels, artillery shells spotted targets from range,
//   scout + drone take objectives and spot for the guns (the drone sees over
//   smoke and buildings). Passability is always read from
//   h.rules.terrainSpeed[class] > 0, so city buildings (class 8) are treated
//   as impassable and the upload smoke test passes on nature, city and
//   bridge maps.
//
// Tactics: objectives are worth more than kills; guns lead moving targets;
//   artillery predicts where a contact will be when the shell lands; MBTs
//   refuse a shot when a friendly hull sits in the firing lane (Season 3
//   friendly fire); empty guns drive home to the spawn to resupply; units
//   sidestep when an incoming artillery warning lands near them.

const FP = 65536;
const FULL = 4096;

let rules, map, side, spawn, hill, objectives = [];
const memory = new Map(); // enemy id -> {x, y, heading, speed, kind, tick}
let sayAt = 0;

function dist(ax, ay, bx, by) { return Math.hypot(bx - ax, by - ay); }
function angleTo(ax, ay, bx, by) {
  return Math.round((Math.atan2(by - ay, bx - ax) / (2 * Math.PI)) * FULL) & (FULL - 1);
}
function angDiff(a, b) { let d = (b - a) & (FULL - 1); return d > FULL / 2 ? d - FULL : d; }
function tileAt(x, y) {
  const tx = Math.floor(x / FP), ty = Math.floor(y / FP);
  if (tx < 0 || ty < 0 || tx >= map.width || ty >= map.height) return -1;
  return map.terrain[ty * map.width + tx];
}
function passable(x, y) {
  const t = tileAt(x, y);
  return t >= 0 && (rules.terrainSpeed[t] ?? 0) > 0;
}
// Is any friendly hull within `r` tiles of the segment shooter -> target?
function laneClear(x, y, tx, ty, me, friends) {
  const dx = tx - x, dy = ty - y, len2 = dx * dx + dy * dy || 1;
  for (const f of friends) {
    if (f.id === me || !f.alive) continue;
    const t = Math.max(0, Math.min(1, ((f.x - x) * dx + (f.y - y) * dy) / len2));
    const px = x + dx * t, py = y + dy * t;
    if (dist(f.x, f.y, px, py) < 1.5 * FP) return false;
  }
  return true;
}
function pickObjective(x, y, weightOnly) {
  let best = null, score = -1;
  for (const o of objectives) {
    if (o.owner === side && o.state === "held") continue;
    const s = o.weight / (1 + dist(x, y, o.x, o.y) / FP);
    if (s > score) { score = s; best = o; }
  }
  return best ? [best.x, best.y] : hill;
}
function steerTo(order, u, goal, throttle) {
  let want = angleTo(u.x, u.y, goal[0], goal[1]);
  const spec = rules.units[u.kind];
  const offsets = [0, 341, -341, 683, -683, 1024, -1024];
  for (const off of offsets) {
    const a = (want + off) & (FULL - 1);
    const rad = (a / FULL) * 2 * Math.PI;
    if (passable(u.x + Math.cos(rad) * FP * 1.5, u.y + Math.sin(rad) * FP * 1.5)) { want = a; break; }
  }
  const d = angDiff(u.heading, want);
  order.steer = Math.max(-FP, Math.min(FP, Math.round((d / (spec.turnRate || 1)) * FP)));
  order.throttle = Math.abs(d) > 512 ? Math.round(FP * 0.25) : Math.round(FP * throttle);
  if (u.blocked) { order.throttle = -FP; order.steer = FP; }
}

globalThis.controller = {
  draft(h) {
    const d = h.draft;
    if (!d) return undefined;
    const pick = ["mbt", "artillery", "scout", "drone"];
    const cost = pick.reduce((c, k) => c + (d.costs[k] ?? 99), 0);
    return cost <= d.budget && pick.every((k) => d.roster.includes(k)) ? pick : undefined;
  },

  hello(h) {
    rules = h.rules; map = h.map; side = h.side;
    spawn = h.map.spawns[side];
    hill = [Math.floor(map.width / 2) * FP + FP / 2, Math.floor(map.height / 2) * FP + FP / 2];
    memory.clear();
  },

  tick(o) {
    objectives = o.objectives || [];
    for (const c of o.contacts) {
      memory.set(c.id, { x: c.x, y: c.y, heading: c.heading, speed: c.speed, kind: c.kind, tick: o.tick });
    }
    // forget stale contacts after 20 s
    for (const [id, m] of memory) if (o.tick - m.tick > 400) memory.delete(id);

    const units = [];
    const spawnPt = [spawn[0] * FP + FP / 2, spawn[1] * FP + FP / 2];
    for (const u of o.units) {
      if (!u.alive) continue;
      const spec = rules.units[u.kind];
      const order = { id: u.id };

      // nearest remembered contact (seen now or recently)
      const seenNow = new Set(o.contacts.map((c) => c.id));
      let target = null, best = Infinity;
      for (const c of o.contacts) {
        const d = dist(u.x, u.y, c.x, c.y);
        if (d < best) { best = d; target = c; }
      }
      if (!target) {
        for (const [id, m] of memory) {
          const d = dist(u.x, u.y, m.x, m.y);
          if (d < best) { best = d; target = { id, ...m }; }
        }
      }

      // dodge incoming artillery: step sideways from the impact point
      let dodge = null;
      for (const inc of o.incoming || []) {
        if (dist(u.x, u.y, inc.x, inc.y) < 3 * FP) {
          dodge = [u.x + (u.y - inc.y), u.y + (inc.x - u.x)];
          break;
        }
      }

      // out of ammo -> drive home to resupply at the spawn
      const needsAmmo = u.ammo === 0;
      let goal = null;
      if (dodge) goal = dodge;
      else if (needsAmmo) goal = spawnPt;
      else if (u.kind === "artillery") {
        // artillery holds ground: only retreat if an enemy gets inside min range
        if (target && best < (spec.gun.minRange || 0) * 1.2) goal = [u.x * 2 - target.x, u.y * 2 - target.y];
      } else if (u.kind === "mbt") {
        goal = pickObjective(u.x, u.y);
        // hold at gun range instead of driving onto the target
        if (target && best < spec.gun.maxRange * 0.85) goal = null;
      } else {
        // scout + drone: take objectives, stay moving
        goal = pickObjective(u.x, u.y);
      }

      if (goal && o.canMove) steerTo(order, u, goal, u.kind === "drone" ? 1 : 0.85);

      // weapons — fire only at contacts seen this tick (remembered ones are
      // for aiming and movement; shooting at ghosts wastes ammo and gets
      // fire:range refusals when the ghost moved out of range)
      if (target && !needsAmmo) {
        if (spec.gun.mode === "direct") {
          order.aimAt = [target.x, target.y];
          const aimed = Math.abs(angDiff(u.turret, angleTo(u.x, u.y, target.x, target.y))) <= (spec.gun.aimTolerance || 0);
          if (seenNow.has(target.id) && u.reload === 0 && aimed && best <= spec.gun.maxRange &&
              laneClear(u.x, u.y, target.x, target.y, u.id, o.units)) {
            order.fire = true;
          }
        } else if (spec.gun.mode === "indirect") {
          // lead the target: shell flight ~2 s + 0.05 s/tile; check the
          // range to the predicted impact point, not the remembered one
          const tiles = best / FP;
          const flightTicks = Math.round((2 + 0.05 * tiles) * 20);
          const rad = (target.heading / FULL) * 2 * Math.PI;
          const px = Math.round(target.x + Math.cos(rad) * (target.speed || 0) * flightTicks);
          const py = Math.round(target.y + Math.sin(rad) * (target.speed || 0) * flightTicks);
          const pdist = dist(u.x, u.y, px, py);
          if (u.reload === 0 && pdist >= (spec.gun.minRange || 0) && pdist <= spec.gun.maxRange) {
            order.fire = [px, py];
          }
        } else if (spec.secondary && seenNow.has(target.id) && u.reload2 === 0 && best <= spec.secondary.maxRange) {
          order.fire = true; // engineer MG / secondary gun
        }
      }
      units.push(order);
    }

    const out = { units };
    if (o.tick >= sayAt) {
      sayAt = o.tick + 400;
      const s = o.score || [0, 0];
      out.say = s[side] >= s[1 - side] ? "holding the plan: objectives first" : "behind on points, pushing the flank";
    }
    return out;
  },
};
