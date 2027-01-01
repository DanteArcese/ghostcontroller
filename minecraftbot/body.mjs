// The bot's eyes and hands. It can walk, look, and press the same buttons a player can.
// It has no opinion about any of it: what is worth doing is up to brain.mjs.
import AABB from "prismarine-physics/lib/aabb.js";
import mineflayer from "mineflayer";
import pathfinding from "mineflayer-pathfinder";
import { Vec3 } from "vec3";
import { LOOK, parse } from "./brain.mjs";
import { craftLikeAPlayer } from "./craft.mjs";
import { digLikeAPlayer } from "./dig.mjs";

const { pathfinder, Movements, goals } = pathfinding;
const SIGHT = 28; // blocks
const AIR = new Set(["air", "cave_air", "void_air"]);
const FALLS = /sand$|gravel$|concrete_powder$|anvil$/; // no good as a roof
const WET = /water|kelp|seagrass|bubble_column/;
const BUSY = { go: 40, make: 20, cook: 45 }; // seconds before it gives up; 30 for the rest
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** The recipes in the game's recipe book, with what each needs. The brain only gets to see some. */
export function recipeBook(registry) {
  const name = (id) => registry.items[id]?.name, out = [];
  for (const [id, list] of Object.entries(registry.recipes))
    for (const r of list) {
      const needs = {}, cells = (r.inShape ? r.inShape.flat() : r.ingredients).filter((c) => c !== null && c !== undefined);
      for (const c of cells) {
        const i = name(c?.id ?? c);
        if (i) needs[i] = (needs[i] || 0) + 1;
      }
      const wide = r.inShape && (r.inShape.length > 2 || r.inShape.some((row) => row.length > 2));
      if (name(id) && Object.keys(needs).length) out.push({ item: name(id), count: r.result.count, needs, table: Boolean(wide || cells.length > 4) });
    }
  return out;
}

/**
 * Which way to wander: straight on, unless that way is mostly water and another way has dry land in sight.
 * With only water in sight it keeps going, so it can still cross a sea.
 * from: {x, z}; land, water: [{x, z}], the ground and the water it can see.
 */
export function wander(from, heading, land, water) {
  const count = (list, a) => list.filter((p) => {
    const x = p.x - from.x, z = p.z - from.z;
    return Math.hypot(x, z) > 10 && Math.cos(Math.atan2(z, x) - a) > 0.9; // about 25 degrees either side
  }).length;
  const dry = (turn) => count(land, heading + turn) - count(water, heading + turn);
  if (dry(0) >= 0) return heading;
  const best = [0.8, -0.8, 1.6, -1.6, 2.4, -2.4, Math.PI].reduce((a, b) => (dry(b) > dry(a) ? b : a));
  return dry(best) > 0 ? heading + best : heading;
}

/**
 * Against a wall, rounding can put it a hair inside (at 16 or 128, for one). Mineflayer then no longer sees that wall at all and walks
 * into it, until the server puts it back. So boxes may overlap by the millimetre that it is wider here than on the server, and still touch.
 */
const HAIR = { X: 0.001001, Y: 1e-6, Z: 0.001001 };
export function touching(Box = AABB) {
  const beside = (p, q, s) => p[`max${s}`] > q[`min${s}`] + HAIR[s] && p[`min${s}`] < q[`max${s}`] - HAIR[s];
  for (const [a, b, c] of ["XYZ", "YXZ", "ZXY"]) {
    Box.prototype[`computeOffset${a}`] = function (other, by) {
      if (!beside(other, this, b) || !beside(other, this, c)) return by;
      const ahead = this[`min${a}`] - other[`max${a}`], behind = this[`max${a}`] - other[`min${a}`];
      if (by > 0 && ahead >= -HAIR[a]) return Math.min(ahead, by);
      if (by < 0 && behind <= HAIR[a]) return Math.max(behind, by);
      return by;
    };
  }
}

/**
 * The game moves every bamboo stalk and dripstone spike off the middle of its block, by an amount that depends on where it
 * stands. Mineflayer puts them all where the one at 0, 0 would be, so it walks into stalks it thinks are elsewhere and the
 * server puts it back. This puts them where they are.
 */
const LEANS = { bamboo: 0.25, pointed_dripstone: 0.125 }; // how far at most
export function lean(x, z, most) {
  let n = BigInt.asIntN(64, BigInt(Math.imul(x, 3129871)) ^ (BigInt(z) * 116129781n));
  n = BigInt.asIntN(64, n * n * 42317861n + n * 11n) >> 16n;
  return [n & 15n, (n >> 8n) & 15n].map((v) => Math.max(-most, Math.min(most, (Number(v) / 15 - 0.5) * 0.5)));
}
export function straighten(bot) {
  const blockAt = bot.blockAt;
  bot.blockAt = (...args) => {
    const b = blockAt(...args), most = LEANS[b?.name];
    if (most) {
      const [dx, dz] = lean(b.position.x, b.position.z, most).map((v) => v + most); // the one at 0, 0 leans all the way back
      b.shapes = b.shapes.map(([x1, y1, z1, x2, y2, z2]) => [x1 + dx, y1, z1 + dz, x2 + dx, y2, z2 + dz]);
    }
    return b;
  };
}

/**
 * What would come down if it cut a step beside it: the sand from 3 blocks up, or from 4 with a lid under it that has to go first,
 * or it would come down on its head one step later. at(h): the block h above the floor it stands on now.
 */
export function overhead(at) {
  const falls = [], lid = at(3)?.boundingBox === "block" && !FALLS.test(at(3).name) && FALLS.test(at(4)?.name) ? at(3) : null;
  let h = lid ? 4 : 3;
  while (FALLS.test(at(h)?.name)) falls.push(at(h++));
  return { lid, falls, top: at(h) };
}

/**
 * Pathfinder only plans a way out of water it can stand in with its head out: afloat it finds every bank too high, and it never
 * swims up. This adds both, the way the game allows them: up through the water, and out onto a bank level with the surface.
 */
export function outOfWater(moves) {
  const plain = moves.getNeighbors.bind(moves);
  moves.getNeighbors = (node) => {
    const list = plain(node), at = (x, y, z) => moves.getBlock(node, x, y, z);
    const add = (x, z, cost) => list.push(new node.constructor(node.x + x, node.y + 1, node.z + z, node.remainingBlocks, cost));
    if (!at(0, 0, 0).liquid) return list;
    if (at(0, 1, 0).liquid) add(0, 0, 1);
    else if (!at(0, -1, 0).physical && at(0, 2, 0).safe)
      for (const [x, z] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const bank = at(x, 0, z);
        if (bank.physical && bank.height <= node.y + 1 && at(x, 1, z).safe && at(x, 2, z).safe) add(x, z, 2);
      }
    return list;
  };
}

/**
 * The shortest swim to somewhere it can breathe: the spots its head goes through, or null if it's shut in.
 * what(x, y, z): "water", "air" or "solid". Its body, a block below its head, has to fit too.
 */
export function wayUp([x, y, z], what, reach = 14) {
  const from = new Map([[`${x},${y},${z}`, null]]), queue = [[x, y, z]];
  while (queue.length) {
    const at = queue.shift();
    if (what(...at) === "air") {
      const path = [];
      for (let p = at; p; p = from.get(p.join())) path.unshift(p);
      return path.slice(1);
    }
    for (const [dx, dy, dz] of [[0, 1, 0], [1, 0, 0], [-1, 0, 0], [0, 0, 1], [0, 0, -1], [0, -1, 0]]) {
      const next = [at[0] + dx, at[1] + dy, at[2] + dz], key = next.join();
      if (from.has(key) || Math.abs(next[0] - x) + Math.abs(next[2] - z) > reach || Math.abs(next[1] - y) > 24) continue;
      if (what(...next) === "solid" || what(next[0], next[1] - 1, next[2]) === "solid") continue;
      from.set(key, at);
      queue.push(next);
    }
  }
  return null;
}

export class Body {
  constructor(options) {
    this.bot = mineflayer.createBot({ ...options, respawn: false, hideErrors: true });
    this.bot.loadPlugin(pathfinder);
    this.spots = new Map(); // what it has seen in this life: block name -> [positions]
    this.swam = [];
    this.gaveUp = new Map(); // spots it couldn't get to -> when to try them again
    this.heading = Math.random() * Math.PI * 2;
    this.stopped = false;
  }
  ready() {
    const { bot } = this;
    // Against a wall, rounding puts it a hair inside the block, and the server keeps pushing it back ("moved wrongly").
    bot.physics.playerHalfWidth = 0.301;
    digLikeAPlayer(bot);
    straighten(bot);
    touching();
    const moves = (this.moves = new Movements(bot));
    moves.allowParkour = false;
    // These stand in water. Pathfinder takes them for air, and plans to walk there.
    for (const weed of ["kelp", "kelp_plant", "seagrass", "tall_seagrass"]) moves.liquids.add(bot.registry.blocksByName[weed].id);
    outOfWater(moves);
    bot.pathfinder.setMovements(moves);
    bot.pathfinder.thinkTimeout = 4000;
    // It walks through things with the tool it believes in, not the one the game data says is right.
    bot.pathfinder.bestHarvestTool = (block) => this.items().find((i) => i.name === this.brain.toolFor(block.name, this.tools())) || null;
    if (process.env.GHOST_DEBUG) {
      bot.on("path_update", (r) => console.log(`  path ${r.status} ${r.path.length} steps, ${r.visitedNodes} seen, ${Math.round(r.time)} ms`));
      bot.on("path_reset", (why) => console.log(`  path reset: ${why}`));
    }
    this.book = recipeBook(bot.registry);
    this.blockNames = new Set(bot.registry.blocksArray.map((b) => b.name));
  }

  // ---------- senses ----------
  items() {
    return this.bot.inventory.items();
  }
  inv() {
    const out = {};
    for (const i of this.items()) out[i.name] = (out[i.name] || 0) + i.count;
    for (const s of [5, 6, 7, 8, 45]) {
      const i = this.bot.inventory.slots[s];
      if (i) out[i.name] = (out[i.name] || 0) + i.count;
    }
    return out;
  }
  /** Things with a wear bar. */
  tools() {
    return [...new Set(this.items().filter((i) => this.bot.registry.itemsByName[i.name]?.maxDurability).map((i) => i.name))];
  }
  /** Looks around: lines of sight in every direction, stopping at the first solid block. No seeing through walls. */
  look(rays = 500) {
    const { bot, spots } = this, eye = bot.entity.position.offset(0, 1.62, 0), states = bot.registry.blocksByStateId, found = new Map();
    const turn = Math.random() * 6.28;
    for (let i = 0; i < rays; i++) {
      const y = 1 - (2 * (i + 0.5)) / rays, flat = Math.sqrt(1 - y * y), a = i * 2.39996 + turn;
      const d = [Math.cos(a) * flat, y, Math.sin(a) * flat];
      let last = "";
      for (let s = 0.4; s < SIGHT; s += 0.45) {
        const p = new Vec3(Math.floor(eye.x + d[0] * s), Math.floor(eye.y + d[1] * s), Math.floor(eye.z + d[2] * s)), id = `${p.x},${p.y},${p.z}`;
        if (id === last) continue;
        last = id;
        const block = states[bot.world.getBlockStateId(p) || 0];
        if (!block || AIR.has(block.name)) continue;
        if (!found.has(block.name)) found.set(block.name, new Map());
        found.get(block.name).set(id, p);
        if (block.boundingBox === "block" && !block.transparent) break;
      }
    }
    for (const [name, list] of found) {
      const old = (spots.get(name) || []).filter((p) => !list.has(`${p.x},${p.y},${p.z}`));
      spots.set(name, [...list.values(), ...old].slice(0, 60));
    }
    return found;
  }
  /** The nearest place it remembers seeing a block that is still there. */
  find(name) {
    const { bot } = this, here = bot.entity.position, list = this.spots.get(name) || [];
    const still = list.filter((p) => {
      const b = bot.blockAt(p, false);
      return !b || b.name === name; // out of range: trust the memory
    });
    if (still.length) this.spots.set(name, still);
    else this.spots.delete(name);
    // Climbing out, it leaves things far below alone, or it walks back down the steps it cut.
    return still.filter((p) => !(this.gaveUp.get(`${p}`) > Date.now()) && !(this.rising != null && p.y < here.y - 8)).reduce((best, p) => (!best || p.distanceTo(here) < best.distanceTo(here) ? p : best), null);
  }
  near() {
    const out = {}, here = this.bot.entity.position;
    for (const name of [...this.spots.keys()]) {
      const p = this.find(name);
      if (p) out[name] = p.distanceTo(here) / 3 + 1;
    }
    return out;
  }
  creatures(range = 24) {
    const { bot } = this, here = bot.entity.position;
    return Object.values(bot.entities)
      .filter((e) => e !== bot.entity && e.position.distanceTo(here) < range && !["player", "object", "orb", "other", "projectile"].includes(e.type) && e.name !== "item")
      .sort((a, b) => a.position.distanceTo(here) - b.position.distanceTo(here));
  }
  dark() {
    const t = this.bot.time.timeOfDay;
    return t > 13000 && t < 23000;
  }
  /** Is there rock overhead, more than a tree or a roof? */
  underground() {
    const p = this.bot.entity.position.floored();
    const least = this.rising != null ? 1 : 4; // on its way up it goes on to daylight, not to just below it
    let rock = 0;
    for (let y = 2; y < 100 && rock < least; y++) {
      const b = this.bot.blockAt(p.offset(0, y, 0), false);
      if (b?.boundingBox === "block" && !/leaves|log$/.test(b.name)) rock++;
    }
    return rock >= least;
  }
  /** Walled in on every side? */
  sheltered() {
    const p = this.bot.entity.position.floored(), solid = (x, y, z) => this.bot.blockAt(p.offset(x, y, z), false)?.boundingBox === "block";
    return solid(0, 2, 0) && solid(0, -1, 0) && [0, 1].every((y) => solid(1, y, 0) && solid(-1, y, 0) && solid(0, y, 1) && solid(0, y, -1));
  }

  // ---------- moving ----------
  stop() {
    if (this.freeing && this.bot.isAlive) return; // being hurt is no reason to stop digging itself out or coming up for air
    this.stopped = true;
    try {
      this.bot.pathfinder.setGoal(null);
      this.bot.stopDigging();
      this.bot.clearControlStates();
    } catch {}
  }
  check() {
    if (this.stopped || !this.bot.isAlive) throw new Error("stopped");
  }
  async walk(goal, seconds = 30) {
    this.check();
    let timer, stuck = 0, jam;
    try {
      await Promise.race([
        this.bot.pathfinder.goto(goal),
        new Promise((_, no) => {
          timer = setTimeout(() => no(new Error("too far")), seconds * 1000);
          this.bot.on("path_reset", (jam = (why) => why === "stuck" && ++stuck >= 2 && no(new Error("stuck"))));
        }),
      ]);
    } finally {
      clearTimeout(timer);
      this.bot.off("path_reset", jam);
      if (this.bot.isAlive) this.bot.pathfinder.setGoal(null);
    }
    this.check();
  }
  /** Can't get there. Leave it alone for a few minutes, even if it's in plain sight, and use another or make one. */
  giveUp() {
    if (this.bound) this.gaveUp.set(`${this.bound}`, Date.now() + 180000);
    this.bound = null;
  }
  async reach(name) {
    const p = this.find(name);
    if (!p) throw new Error(`can't see ${name}`);
    if (this.bot.entity.position.offset(0, 1.6, 0).distanceTo(p.offset(0.5, 0.5, 0.5)) > 4) {
      try {
        this.bound = p;
        await this.walk(new goals.GoalGetToBlock(p.x, p.y, p.z));
        this.bound = null;
      } catch (e) {
        if (!this.stopped) this.giveUp();
        throw e;
      }
    }
    const block = this.bot.blockAt(p);
    if (block?.name !== name) throw new Error(`${name} is gone`);
    return block;
  }
  async hold(name) {
    if (!name) {
      if (this.bot.heldItem && this.bot.inventory.emptySlotCount()) await this.bot.unequip("hand");
      return;
    }
    const item = this.items().find((i) => i.name === name);
    if (!item) throw new Error(`no ${name}`);
    await this.bot.equip(item, "hand");
  }
  async gather() {
    await sleep(350);
    for (let i = 0; i < 4; i++) {
      const drop = Object.values(this.bot.entities).find((e) => e.name === "item" && e.position.distanceTo(this.bot.entity.position) < 6);
      if (!drop) break;
      const p = drop.position;
      await this.walk(new goals.GoalNear(p.x, p.y, p.z, 0.8), 5).catch(() => {});
      this.check();
      await sleep(250);
    }
  }
  async place(name) {
    await this.hold(name);
    const { bot } = this, here = bot.entity.position.floored(), sides = [[1, 0], [-1, 0], [0, 1], [0, -1]];
    // Shut in, or standing among plants, it clears a space beside it first. Not where water or lava would come in.
    const clears = (block) => block?.diggable && [[0, 1, 0], [0, 0, 0], ...sides.map(([x, z]) => [x, 0, z])].every((d) => {
      const by = bot.blockAt(block.position.offset(...d));
      return by && by.name !== "lava" && !WET.test(by.name) && !(d[1] && FALLS.test(by.name));
    });
    for (const [y, dig] of [[-1], [0], [-2], [-1, true], [0, true]])
      for (const [x, z] of dig ? sides : [...sides, [1, 1], [-1, -1], [2, 0], [0, 2], [-2, 0], [0, -2]]) {
        const under = bot.blockAt(here.offset(x, y, z)), above = bot.blockAt(here.offset(x, y + 1, z));
        if (under?.boundingBox !== "block" || (dig ? !clears(above) : !AIR.has(above?.name))) continue;
        if (dig) {
          await this.hold(this.brain.toolFor(above.name, this.tools()));
          await bot.dig(above, true);
          this.check();
          await this.hold(name);
        }
        await bot.placeBlock(under, new Vec3(0, 1, 0));
        const now = bot.blockAt(above.position)?.name;
        if (now && !AIR.has(now)) this.spots.set(now, [above.position, ...(this.spots.get(now) || [])]);
        return;
      }
    throw new Error("nowhere to put it");
  }

  /** Whether it has got as far as trying the action itself, and since when. */
  get reached() {
    return Boolean(this.trying);
  }
  set reached(yes) {
    this.trying = yes;
    if (yes) this.since ??= Date.now();
  }

  // ---------- doing ----------
  /**
   * Does one action and says what came of it. `reached` is false when it never got as far as trying.
   * step: { key, look, recipe } from Brain.decide
   */
  async act(step) {
    const { bot } = this, { verb, target, tool } = parse(step.key), before = this.inv(), health = bot.health, food = bot.food, start = Date.now();
    this.stopped = false;
    this.reached = false;
    this.atBlock = this.since = this.bound = null;
    let worked = true, killed = false, problem = "", timer;
    const work = (async () => {
      if (verb === "go") await this.go(step);
      else if (verb === "make") await this.make(target, step.recipe);
      else if (verb === "cook") await this.cook(target, tool);
      else if (verb === "hit") worked = killed = await this.hit(target, tool); // giving up on something that is still alive is no success
      else if (verb === "break") await this.break(target, tool);
      else if (verb === "put") (this.reached = true), await this.place(target);
      else if (verb === "touch" || verb === "use") {
        const block = await this.reach(target);
        await this.hold(tool);
        this.reached = true;
        await bot.activateBlock(block);
        await sleep(600);
        if (bot.currentWindow) bot.closeWindow(bot.currentWindow);
        if (tool) {
          await bot.lookAt(block.position.offset(0.5, 0.5, 0.5), true);
          bot.activateItem(); // buckets and the like work on what is looked at
          await sleep(400);
          bot.deactivateItem();
        }
      } else if (verb === "enter") {
        const p = this.find(target);
        if (!p) throw new Error("gone");
        await this.walk(new goals.GoalNear(p.x, p.y, p.z, 1));
        this.reached = true;
        await bot.lookAt(p.offset(0.5, 1, 0.5), true);
        bot.setControlState("forward", true);
        await sleep(700);
        bot.clearControlStates();
        await sleep(5000); // some things take a moment
      } else {
        await this.hold(target);
        this.reached = true;
        if (verb === "eat") {
          if (food === 20 && !/^(potion|milk_bucket|(enchanted_)?golden_apple)$/.test(target)) (this.reached = false), await sleep(300); // full: the game won't let it bite
          // Mineflayer calls a bite finished when anything in its hands changes, such as picking up dirt. This waits for the food to go.
          const gone = () => bot.isAlive && (bot.food > food || (this.inv()[target] || 0) < before[target]), until = Date.now() + 2600;
          if (this.reached) {
            const began = Date.now();
            bot.activateItem();
            while (!gone() && Date.now() < until && bot.isAlive) await sleep(50); // being hit doesn't stop a bite, in the game either
            // Even the quickest bite takes 0.8 s. If it went faster, it was put down or thrown, like a boat.
            worked = gone() && (bot.food > food || Date.now() - began > 700);
            if (!worked) bot.deactivateItem();
            this.reached = worked || bot.isAlive; // cut short, it says nothing about the food
            await sleep(100);
          } else [worked, problem] = [false, "too full"];
        } else {
          bot.activateItem(); // wears it, throws it, or does nothing
          await sleep(900);
          bot.deactivateItem();
          worked = !bot.heldItem || bot.heldItem.name !== target || bot.heldItem.count < before[target];
        }
      }
    })();
    try {
      await Promise.race([work, new Promise((_, no) => (timer = setTimeout(() => no(new Error("took too long")), (step.recipe?.table ? 45 : BUSY[verb] || 30) * 1000)))]);
    } catch (e) {
      [worked, problem] = [false, e?.message || String(e)];
    }
    clearTimeout(timer);
    const interrupted = this.stopped;
    if (problem === "took too long") this.giveUp(); // still on its way there
    if (problem) this.stop();
    await Promise.race([work.catch(() => {}), sleep(1500)]); // let it let go before the next action starts
    if (bot.currentWindow && bot.isAlive) bot.closeWindow(bot.currentWindow);
    const after = this.inv(), gains = {};
    for (const [i, n] of Object.entries(after)) if (n > (before[i] || 0)) gains[i] = n - (before[i] || 0);
    if (verb === "make" && !gains[target]) worked = false;
    // What it dug out on the way to a block says nothing about that block.
    const own = {}, since = this.atBlock || before;
    for (const i in gains) if (after[i] > (since[i] || 0)) own[i] = Math.min(gains[i], after[i] - (since[i] || 0));
    return { worked, killed, problem, interrupted, reached: this.reached || worked, secs: (Date.now() - start) / 1000, gains, own, since: this.since, fed: Math.max(0, bot.food - food), hurt: Math.max(0, health - bot.health) };
  }
  async break(name, tool) {
    const block = await this.reach(name);
    await this.hold(tool);
    this.reached = true;
    this.atBlock = this.inv();
    if (!block.diggable) throw new Error("it won't budge");
    await this.bot.dig(block, true);
    this.check();
    await this.gather();
  }
  async make(name, recipe) {
    const id = this.bot.registry.itemsByName[name].id, paving = this.moves.scafoldingBlocks;
    let table = null;
    if (recipe?.table) {
      // It would pave its way to the table with the very cobblestone it's bringing.
      this.moves.scafoldingBlocks = paving.filter((i) => !(this.bot.registry.items[i]?.name in recipe.needs));
      try {
        table = await this.reach("crafting_table");
      } finally {
        this.moves.scafoldingBlocks = paving;
      }
    }
    const [how] = this.bot.recipesFor(id, null, 1, table);
    if (!how) throw new Error("missing something");
    this.reached = true;
    const had = this.inv()[name] || 0;
    await craftLikeAPlayer(this.bot, how, table);
    for (let i = 0; i < 10 && (this.inv()[name] || 0) <= had; i++) await sleep(150); // it can take a moment to show up
  }
  async cook(name, fuel) {
    const oven = await this.bot.openFurnace(await this.reach("furnace")), ids = this.bot.registry.itemsByName;
    this.reached = true;
    try {
      if (oven.outputItem()) await oven.takeOutput();
      for (const [slot, take] of [[oven.inputItem(), "takeInput"], [oven.fuelItem(), "takeFuel"]]) if (slot && ![name, fuel].includes(slot.name)) await oven[take]();
      const count = Math.min(3, this.inv()[name] || 1);
      await oven.putInput(ids[name].id, null, count);
      await oven.putFuel(ids[fuel].id, null, Math.min(3, this.inv()[fuel] || 1));
      for (let i = 0, lit = false, out = 0; i < 70 && !this.stopped; i++) {
        await sleep(500);
        if ((oven.outputItem()?.count || 0) >= count) break;
        if (oven.fuel) [lit, out] = [true, 0];
        else if (!lit && i > 5) throw new Error("it won't light");
        else if (lit && ++out > 2) break; // burnt out: take what's done
      }
      if (oven.outputItem()) await oven.takeOutput();
      else throw new Error("nothing came out");
    } finally {
      for (const [slot, take] of [[oven.inputItem(), "takeInput"], [oven.fuelItem(), "takeFuel"]]) if (slot && this.bot.isAlive) await oven[take]().catch(() => {});
      oven.close();
    }
  }
  async hit(name, tool, seconds = 20) {
    const mob = this.creatures().find((e) => e.name === name);
    if (!mob) throw new Error("it's gone");
    if (tool) await this.hold(tool).catch(() => {});
    const { bot } = this, end = Date.now() + seconds * 1000;
    let hits = 0, dead = false;
    const died = (e) => e === mob && (dead = true);
    bot.on("entityDead", died);
    this.fighting = name;
    try {
      while (!dead && Date.now() < end) {
        this.check();
        if (!bot.entities[mob.id]) break;
        if (mob.position.distanceTo(bot.entity.position) > 3) await this.walk(new goals.GoalNear(mob.position.x, mob.position.y, mob.position.z, 2), 3).catch(() => this.check());
        else {
          this.reached = true;
          await bot.lookAt(mob.position.offset(0, mob.height * 0.7, 0), true);
          bot.attack(mob);
          hits++;
          await sleep(650);
        }
      }
    } finally {
      bot.off("entityDead", died);
      this.fighting = null;
    }
    if (dead || (hits && !bot.entities[mob.id])) await this.gather();
    if (!hits) throw new Error("couldn't get close");
    return dead;
  }
  async go({ key, look, height }) {
    this.reached = true;
    const { bot } = this, p = bot.entity.position.clone();
    const under = this.underground();
    if (!under || key === "go:down") this.rising = null;
    if (key === LOOK) {
      // On its way out it measures from where it began to climb. A mountain's top is above where most things usually are.
      const dy = (height ?? p.y) - (this.rising ?? p.y);
      if (under && dy > 2) this.rising ??= p.y; // going round inside a mountain won't show it
      if (dy < -8) [key, this.rising] = ["go:down", null];
      else key = dy > 8 || this.rising != null ? "go:up" : "go:around";
    } else if (key === "go:around" && this.rising != null) key = "go:up"; // or it walks back down the steps it cut
    if (key === "go:around") {
      const land = [], water = [];
      for (const [name, list] of this.look())
        for (const at of list.values()) {
          const top = bot.blockAt(at.offset(0, 1, 0), false);
          if (name === "water") AIR.has(top?.name) && water.push(at);
          else if (top && !WET.test(top.name) && bot.blockAt(at, false)?.boundingBox === "block") land.push(at); // not the sea floor
        }
      this.heading = wander(p, this.heading, land, water);
    }
    const far = key === "go:around" ? 36 : 9, [x, z] = [p.x + Math.cos(this.heading) * far, p.z + Math.sin(this.heading) * far];
    try {
      if (key === "go:around") await this.walk(new goals.GoalNearXZ(x, z, 4), 35);
      else if (key === "go:up" && this.underground()) await this.climb(38), this.check(); // there's no path through rock, only steps to cut
      else await this.walk(new goals.GoalNear(x, p.y + (key === "go:down" ? -8 : 8), z, 3), 35);
    } catch (e) {
      this.heading += 1 + Math.random() * 3; // blocked: try another way
      if (bot.entity.position.distanceTo(p) < 6) throw e;
    }
    if (bot.entity.position.distanceTo(p) < 1.5 && !(under && bot.entity.position.y > p.y + 0.9)) { // a step up through rock is getting somewhere
      this.heading += 1 + Math.random() * 3;
      this.reached = false; // how long a walk that never happened took says nothing about walking
      await sleep(500);
      throw new Error("got nowhere");
    }
    if (Math.random() < 0.15) this.heading += Math.random() - 0.5;
    if (look) this.look();
  }
  /** Get away from whatever is closest. */
  /** What it runs from: what it fears, or else whatever is nearest. */
  chaser() {
    const all = this.creatures(16);
    return all.find((e) => this.brain.afraidOf(e.name)) || all[0];
  }
  gap() {
    return this.chaser()?.position.distanceTo(this.bot.entity.position) ?? Infinity;
  }
  /** Hit while running: is it no further away than when it set off, so that running isn't helping? */
  caught() {
    return Date.now() - this.fleeing.since > 1000 && this.gap() < this.fleeing.gap + 2;
  }
  /** Whether being hurt should make it stop and think again. */
  shaken(lost) {
    if (this.fleeing) return this.caught();
    // In a fight it takes a few hits. It thinks again when it's in a worse state than before, not at each one.
    const now = this.bot.health, state = (h) => (h > 13 ? 2 : h > 6 ? 1 : 0);
    return !this.fighting || state(now) < state(now + lost) || now <= 3;
  }
  /** Being hit doesn't stop it while it's getting away, and nor does seeing another monster. */
  async run(seconds = 6) {
    this.stopped = false;
    this.fleeing = { since: Date.now(), gap: this.gap() };
    const { bot } = this, until = Date.now() + seconds * 1000;
    try {
      for (let turn = 0, mob; (mob = this.chaser()) && !this.stopped && !this.breathless() && bot.isAlive && until - Date.now() > 500; ) {
        const p = bot.entity.position, was = p.clone(), a = Math.atan2(p.z - mob.position.z, p.x - mob.position.x) + turn;
        await this.walk(new goals.GoalNearXZ(p.x + Math.cos(a) * 18, p.z + Math.sin(a) * 18, 3), (until - Date.now()) / 1000).catch(() => {});
        if (bot.isAlive && bot.entity.position.distanceTo(was) < 3) turn = turn > 0 ? -turn : 1 - turn; // blocked that way: try to the side
        await sleep(50);
      }
    } finally {
      this.fleeing = null;
    }
  }
  /** Is its head in the water? */
  under() {
    return Boolean(this.bot.blockAt(this.bot.entity.position.offset(0, 1.62, 0), false)?.name.match(WET));
  }
  /** Is its head under with less than half its air left? A player sees that as bubbles. */
  breathless() {
    return this.under() && (this.bot.oxygenLevel ?? 20) < 10;
  }
  /** Where it is, for working out afterwards what it was stuck on. */
  whereabouts() {
    const { bot } = this, p = bot.entity.position, at = (dy) => bot.blockAt(p.offset(0, dy, 0), false)?.name;
    return `at ${p.x.toFixed(1)} ${p.y.toFixed(1)} ${p.z.toFixed(1)}, ${bot.entity.isInWater ? "in water, " : ""}${bot.entity.onGround ? "" : "off the ground, "}feet in ${at(0.1)}, on ${at(-0.5)}, head in ${at(1.62)}`;
  }
  /** Path finding keeps failing, so push off by hand: forward and jumping, one way after another, digging if that does nothing. */
  async wriggle() {
    this.stopped = false;
    const { bot } = this, from = bot.entity.position.clone(), moved = () => bot.entity.position.distanceTo(from);
    const block = (x, y, z) => bot.blockAt(new Vec3(x, y, z), false);
    // Not off a cliff, and not into lava.
    const safe = (a) => [1, 2, 3, 4, 5, 6].every((d) => {
      const p = bot.entity.position, x = p.x + Math.cos(a) * d, z = p.z + Math.sin(a) * d;
      for (let dy = 1; dy >= -4; dy--) {
        const here = block(x, p.y + dy, z);
        if (here?.name === "lava" || here?.name === "fire" || here?.name === "magma_block") return false;
        if (dy < 1 && here && (WET.test(here.name) || here.boundingBox === "block")) return true;
      }
      return false;
    });
    const start = Math.random() * 2 * Math.PI;
    try {
      for (let i = 0; i < 8 && moved() < 5 && !this.stopped && !this.breathless() && bot.isAlive; i++) {
        const a = start + (i * 3 * Math.PI) / 4, [dx, dz] = [Math.cos(a), Math.sin(a)];
        if (!safe(a)) continue;
        const push = async (ms) => {
          const p = bot.entity.position;
          await bot.look(Math.atan2(-dx, -dz), 0, true);
          bot.setControlState("forward", true);
          bot.setControlState("jump", true);
          const was = p.clone();
          await sleep(ms);
          bot.clearControlStates();
          return bot.entity.position.distanceTo(was);
        };
        if ((await push(1500)) > 1.5) {
          if (moved() < 5 && !this.stopped && safe(a)) await push(1200);
          continue;
        }
        for (const dy of [1, 0]) {
          const p = bot.entity.position, wall = bot.blockAt(p.offset(dx * 0.8, dy + 0.1, dz * 0.8), false);
          if (this.stopped || wall?.boundingBox !== "block" || !wall.diggable) continue;
          await this.hold(this.brain.toolFor(wall.name, this.tools()));
          await Promise.race([bot.dig(wall, true), sleep(5000)]).catch(() => {});
        }
      }
    } finally {
      if (bot.isAlive) bot.clearControlStates();
    }
    return moved();
  }
  /** In a hole it can't jump out of, flooded or not, it cuts steps up the easiest side by hand. Returns how far up it got. */
  async climb(seconds = 170) {
    this.stopped = false;
    const { bot } = this, from = bot.entity.position.y, until = Date.now() + seconds * 1000, at = (x, y, z) => bot.blockAt(new Vec3(x, y, z), false);
    const solid = (b) => b?.boundingBox === "block", bad = (b) => !b || b.name === "lava" || (solid(b) && !b.diggable), going = () => !this.stopped && !this.breathless() && bot.isAlive && Date.now() < until;
    let last = null, slips = 0;
    try {
      while (going() && slips < 3) {
        for (let i = 0; i < 10 && !bot.entity.onGround && !bot.entity.isInWater; i++) await sleep(100); // land first
        const p = bot.entity.position.floored();
        let y = p.y;
        while (WET.test(at(p.x, y + 1, p.z)?.name)) y++; // from the top of the water
        if (y > p.y + 1) {
          bot.setControlState("jump", true); // not up yet
          await sleep(400);
          continue;
        }
        bot.setControlState("jump", false);
        const secs = (b) => {
          const tool = this.items().find((i) => i.name === this.brain.toolFor(b.name, this.tools()));
          return b.digTime(tool?.type ?? null, false, this.under(), !bot.entity.onGround) / 1000;
        };
        const ways = [[1, 0], [-1, 0], [0, 1], [0, -1]].map(([dx, dz]) => {
          const [x, z] = [p.x + dx, p.z + dz], step = at(x, y, z), dig = [at(p.x, y + 2, p.z), at(x, y + 1, z), at(x, y + 2, z)].filter(solid);
          const above = [at(p.x, y + 3, p.z)], sand = overhead((h) => at(x, y + h, z)); // nothing that would pour or fall in on it
          if (sand.lid) dig.push(sand.lid);
          for (const b of sand.falls) above.push(...[[1, 0], [-1, 0], [0, 1], [0, -1]].map(([i, k]) => bot.blockAt(b.position.offset(i, 0, k), false)));
          if (!solid(step) || dig.some(bad) || FALLS.test(above[0]?.name) || [...above, sand.top].some((b) => bad(b) || WET.test(b.name)) || sand.falls.length > (slips < 2 ? 0 : 8)) return null; // sand is for when there's nothing else
          return { dx, dz, dig, falls: sand.falls.length, secs: [...dig, ...sand.falls].reduce((n, b) => n + secs(b), sand.falls.length / 2) + (last && last.dx === -dx && last.dz === -dz ? 3 : 0) };
        }).filter((w) => w && w.secs < 60).sort((a, b) => a.secs - b.secs);
        const [way] = ways;
        if (!way) {
          slips++; // nowhere to cut from here: try from a little further along
          await this.shove();
          continue;
        }
        if (!way.dig.length && last && !WET.test(at(p.x, p.y, p.z)?.name) && !this.underground()) break; // it can walk from here
        const hold = Boolean(bot.entity.isInWater);
        for (const b of way.dig) {
          // A block it has no time to finish waits for the next go: half a dig is lost.
          if (!going() || (secs(b) < seconds && secs(b) * 1000 > until - Date.now())) return;
          await this.hold(this.brain.toolFor(b.name, this.tools())).catch(() => {});
          bot.setControlState("jump", hold); // stay at the surface
          await Promise.race([bot.dig(b, true), sleep(Math.max(1000, until - Date.now()))]).catch(() => {});
        }
        // From beside it, dig what falls until no more comes. Only then is it safe to stand there.
        for (let i = 0; way.falls && i < way.falls + 4 && going(); i++) {
          await sleep(600);
          const b = [2, 1].map((h) => at(p.x + way.dx, y + h, p.z + way.dz)).find(solid);
          if (!b) break;
          await this.hold(this.brain.toolFor(b.name, this.tools())).catch(() => {});
          await bot.dig(b, true).catch(() => {});
        }
        const to = new Vec3(p.x + way.dx + 0.5, y + 1, p.z + way.dz + 0.5);
        for (let i = 0; i < 12 && going() && !(bot.entity.position.y >= y + 0.9 && bot.entity.onGround && bot.entity.position.xzDistanceTo(to) < 0.45); i++) {
          await bot.lookAt(to.offset(0, 1.6, 0), true);
          bot.setControlState("forward", true);
          bot.setControlState("jump", bot.entity.position.y < y + 0.9);
          await sleep(bot.entity.position.xzDistanceTo(to) < 1 ? 100 : 200);
        }
        bot.clearControlStates();
        if (bot.entity.position.y < y + 0.5) {
          slips++; // pressed right against the wall it can't get up: step back
          bot.setControlState("back", true);
          await sleep(200);
          bot.clearControlStates();
        } else slips = 0;
        await sleep(150);
        last = way;
      }
    } finally {
      if (bot.isAlive) bot.clearControlStates();
    }
    return bot.entity.position.y - from;
  }
  /** Magma under water burns, and its bubbles pull down harder than it can swim up. Walk along the bottom to where they stop. */
  async offMagma(until) {
    const { bot } = this, feet = () => bot.entity.position.offset(0, 0.1, 0).floored(), at = (x, y, z) => bot.blockAt(new Vec3(x, y, z), false);
    const pulls = (x, y, z) => {
      let d = 0;
      while (d < 12 && at(x, y - d, z)?.name === "bubble_column") d++;
      return at(x, y - d, z)?.name === "magma_block";
    };
    const from = feet(), { y } = from, open = (x, z) => [0, 1].every((d) => at(x, y + d, z)?.boundingBox === "empty" && at(x, y + d, z).name !== "lava");
    if (!pulls(from.x, y, from.z)) return false;
    const came = new Map([[`${from.x},${from.z}`, null]]), queue = [[from.x, from.z]];
    let out = null;
    for (const [x, z] of queue) {
      if (!pulls(x, y, z)) {
        out = [x, z];
        break;
      }
      for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const next = [x + dx, z + dz];
        if (came.has(`${next}`) || queue.length > 400 || !open(...next)) continue;
        came.set(`${next}`, [x, z]);
        queue.push(next);
      }
    }
    if (!out) {
      // Magma all the way to the walls: dig out what it's standing on.
      const floor = at(from.x, y - 1, from.z);
      if (floor?.name !== "magma_block") return false;
      await this.hold(this.brain.toolFor(floor.name, this.tools()) || this.brain.toolFor("stone", this.tools())).catch(() => {});
      await Promise.race([bot.dig(floor, true), sleep(until - Date.now())]).catch(() => {});
      return true;
    }
    const path = [];
    for (let c = out; came.get(`${c}`); c = came.get(`${c}`)) path.unshift(c);
    for (const [x, z] of path) {
      const late = Date.now() + 1500, side = () => Math.hypot(x + 0.5 - bot.entity.position.x, z + 0.5 - bot.entity.position.z);
      while (side() > 0.3 && Date.now() < Math.min(late, until) && bot.isAlive) {
        await bot.lookAt(new Vec3(x + 0.5, bot.entity.position.y + 1.62, z + 0.5), true);
        bot.setControlState("forward", true);
        await sleep(50);
      }
    }
    bot.setControlState("forward", false);
    return true;
  }
  /** Swim round whatever is overhead to where it can breathe. Shut in, it digs upwards. */
  async surface(until) {
    const { bot } = this, go = () => this.under() && bot.isAlive && Date.now() < until;
    // Bubble columns can drag it down, so it only goes through one when there's no other way.
    const what = (bubbles) => (x, y, z) => {
      const block = bot.blockAt(new Vec3(x, y, z), false);
      return !block || (block.name === "bubble_column" && !bubbles) ? "solid" : WET.test(block.name) ? "water" : block.boundingBox === "empty" ? "air" : "solid";
    };
    const head = () => bot.entity.position.offset(0, 1.62, 0), began = Date.now();
    const plan = () => {
      const h = head().floored(), at = [h.x, h.y, h.z];
      return wayUp(at, what(false)) || wayUp(at, what(true));
    };
    const note = (doing) => this.swam.push(`${((Date.now() - began) / 1000).toFixed(1)}s ${head().toArray().map((n) => n.toFixed(1)).join(" ")} air ${bot.oxygenLevel ?? 20} ${doing}`);
    let snags = 0;
    this.swam = []; // for the log, if it doesn't make it
    while (go()) {
      if (await this.offMagma(until)) continue;
      const path = plan();
      if (!path) {
        const roof = bot.blockAt(head().offset(0, 1, 0), false), floor = [0, 1, 2].some((d) => bot.blockAt(bot.entity.position.offset(0, -0.1 - d, 0), false)?.boundingBox === "block");
        bot.setControlState("jump", !floor); // digging is five times quicker with its feet on the ground
        if (floor) for (let i = 0; i < 15 && !bot.entity.onGround; i++) await sleep(100);
        if (roof?.boundingBox === "block" && roof.diggable) {
          note(`no way up, digging ${roof.name}`);
          await this.hold(this.brain.toolFor(roof.name, this.tools())).catch(() => {});
          let done = false;
          const dig = bot.dig(roof, true).catch(() => {}).then(() => (done = true));
          // The water can carry it somewhere better while it digs, and digging can take longer than it has.
          while (!done && go() && !plan()) await sleep(200);
          if (!done) bot.stopDigging();
          await dig;
        } else {
          note(`no way up, under ${roof?.name}`);
          await this.shove();
        }
        await sleep(100);
        continue;
      }
      note(`way up ${path.length} steps to ${path.at(-1)?.join(" ")}`);
      for (const [x, y, z] of path) {
        const late = Date.now() + 1500;
        for (;;) {
          const p = head(), side = Math.hypot(x + 0.5 - p.x, z + 0.5 - p.z);
          if (!go() || (side < 0.18 && p.y >= y && p.y < y + 1.2)) break;
          if (side > 0.1) await bot.lookAt(new Vec3(x + 0.5, p.y, z + 0.5), true);
          bot.setControlState("forward", side > 0.1);
          bot.setControlState("jump", p.y < y + 0.3);
          await sleep(50);
          if (Date.now() > late) break;
        }
        if (Date.now() > late) snags++;
        if (!go() || Date.now() > late) break; // off course: look again
      }
      bot.setControlState("forward", false);
      if (snags >= 2 && go()) {
        note("caught on something");
        await this.shove();
        snags = 0;
      }
    }
  }
  /** A push in any direction, to come loose. */
  async shove() {
    const { bot } = this;
    await bot.look(Math.random() * 2 * Math.PI, 0, true);
    bot.setControlState("forward", true);
    bot.setControlState("jump", true);
    await sleep(500);
    bot.setControlState("forward", false);
  }
  /** Swim up for air, then make for the nearest land in sight. */
  async swim() {
    this.stopped = false;
    const { bot } = this;
    this.freeing = true; // running out of air hurts every second, and that's no reason to give up
    try {
      await this.surface(Date.now() + 14000);
      bot.clearControlStates();
      if (this.under() || !bot.isAlive) return;
      // Catch its breath before going anywhere, or the next dip finds it with no air.
      bot.setControlState("jump", true);
      for (let i = 0; i < 24 && (bot.oxygenLevel ?? 20) < 15 && bot.isAlive; i++) await sleep(250);
      bot.clearControlStates();
      if (this.under()) return;
      const p = bot.entity.position, shore = [];
      for (const [name, list] of this.look())
        for (const at of list.values()) if (!WET.test(name) && at.y >= p.y - 1.5 && AIR.has(bot.blockAt(at.offset(0, 1, 0), false)?.name)) shore.push(at);
      const [land] = shore.sort((a, c) => a.distanceTo(p) - c.distanceTo(p));
      this.moves.canDig = false; // digging through a bank or ice while it floats, it sinks again
      if (land) await this.walk(new goals.GoalNear(land.x, land.y + 1, land.z, 1), 8).catch(() => {});
    } finally {
      this.moves.canDig = true;
      bot.clearControlStates();
      this.freeing = false;
    }
  }
  /** Is its head inside a solid block? */
  buried() {
    const b = this.bot.blockAt(this.bot.entity.position.offset(0, 1.62, 0), false);
    return b?.boundingBox === "block" && !b.transparent;
  }
  /** Dig away whatever its head is in. */
  async free() {
    this.stopped = false;
    this.freeing = true;
    try {
      for (let i = 0; i < 4 && this.buried() && this.bot.isAlive; i++) {
        const block = this.bot.blockAt(this.bot.entity.position.offset(0, 1.62, 0));
        await this.hold(this.brain.toolFor(block.name, this.tools()));
        await Promise.race([this.bot.dig(block, true), sleep(6000)]);
        await sleep(700); // more may fall in
      }
    } catch {
    } finally {
      this.freeing = false;
    }
  }
  /** Dig in, pull the ground shut overhead, and wait a while. */
  async hide() {
    this.stopped = false;
    const { bot } = this;
    if (!this.sheltered()) {
      try {
        const lid = () => this.items().find((i) => bot.registry.blocksByName[i.name]?.boundingBox === "block" && !FALLS.test(i.name));
        // Under rock it walls itself in where it stands. Digging down would undo its way up.
        const stay = this.underground() && bot.entity.onGround && lid();
        if (stay) {
          const at = bot.entity.position.floored(), solid = (v) => bot.blockAt(v, false)?.boundingBox === "block";
          for (const [x, z] of [[1, 0], [-1, 0], [0, 1], [0, -1]])
            for (const y of [0, 1]) {
              const gap = at.offset(x, y, z), below = gap.offset(0, -1, 0);
              if (this.stopped || solid(gap) || !solid(below) || !lid()) continue;
              await this.hold(lid().name);
              await bot.placeBlock(bot.blockAt(below), new Vec3(0, 1, 0)).catch(() => {});
            }
          // A roof needs something beside it to hang from.
          const beside = [[1, 0], [-1, 0], [0, 1], [0, -1]].map(([x, z]) => at.offset(x, 2, z)), wall = beside.find((v) => solid(v.offset(0, -1, 0)));
          if (!solid(at.offset(0, 2, 0)) && !beside.some(solid) && wall && lid()) {
            await this.hold(lid().name);
            await bot.placeBlock(bot.blockAt(wall.offset(0, -1, 0)), new Vec3(0, 1, 0)).catch(() => {});
          }
        }
        for (let i = 0; i < 3 && !stay && !this.stopped; i++) {
          const under = bot.blockAt(bot.entity.position.offset(0, -0.5, 0)), below = under && bot.blockAt(under.position.offset(0, -1, 0));
          if (!under || under.boundingBox !== "block" || below?.boundingBox !== "block") break;
          await this.hold(this.brain.toolFor(under.name, this.tools()));
          await bot.dig(under, true);
          await sleep(350);
        }
        const p = bot.entity.position.floored();
        if (lid() && bot.blockAt(p.offset(0, 2, 0), false)?.boundingBox !== "block") {
          await this.hold(lid().name);
          for (const [x, z] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
            const side = bot.blockAt(p.offset(x, 2, z));
            if (side?.boundingBox !== "block") continue;
            await bot.placeBlock(side, new Vec3(-x, 0, -z));
            break;
          }
        }
      } catch {}
    }
    for (let i = 0; i < 16 && !this.stopped && bot.isAlive; i++) await sleep(500);
  }
}
