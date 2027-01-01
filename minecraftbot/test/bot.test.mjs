import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import AABB from "prismarine-physics/lib/aabb.js";
import registry from "prismarine-registry";
import { Brain, notes, parse, tiresome } from "../brain.mjs";
import { Body, recipeBook, wander, wayUp, outOfWater, overhead, lean, touching } from "../body.mjs";
import { achievementIn, causeOf, during, within } from "../life.mjs";
import { SERIES, spot, write } from "../milestones.mjs";
import { NAME, VERSION, playerId, properties, rename, tidy, worldName } from "../server.mjs";

const book = recipeBook(registry(VERSION));
const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), "ghost-"));
let seed = 1;
const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const blocks = new Set(["oak_log", "oak_planks", "crafting_table", "dirt", "stone", "cobblestone"]);
const state = (o = {}) => ({ inv: {}, near: {}, mobs: {}, y: 64, food: 20, earned: new Set(), failed: {}, tools: [], blocks, open: new Set(), ...o });

/** A tiny pretend Minecraft: trees, dirt, and stone that only gives anything with a pickaxe. */
function pretend(brain, steps, { earned = new Set(), kit = [] } = {}) {
  const inv = {}, near = { oak_log: 3, dirt: 1, stone: 4 }, failed = {};
  for (let i = 0; i < steps; i++) {
    for (const b of Object.keys(near)) brain.saw(b, 60);
    const tools = Object.keys(inv).filter((t) => /_(pickaxe|axe|shovel|sword|hoe)$/.test(t));
    const step = brain.decide(state({ inv: { ...inv }, near: { ...near }, earned, failed, tools, kit }), book, random), { verb, target, tool } = parse(step.key), gains = {}, achieved = [];
    let worked = true;
    const give = (i, n) => ((inv[i] = (inv[i] || 0) + n), (gains[i] = n));
    const take = (i, n = 1) => ((inv[i] -= n), inv[i] > 0 || delete inv[i]);
    if (verb === "break") {
      if (target === "stone") {
        if (tool.endsWith("pickaxe")) give("cobblestone", 1), achieved.push("story/mine_stone");
      } else give(target, 1);
    } else if (verb === "make") {
      for (const [i, n] of Object.entries(step.recipe.needs)) assert.ok(inv[i] >= n, `${step.key} without ${i}`), take(i, n);
      if (step.recipe.table) assert.ok(near.crafting_table);
      give(target, step.recipe.count);
    } else if (verb === "put") take(target), (near[target] = 1);
    else worked = verb === "go";
    for (const a of achieved) earned.add(a);
    if (!worked) failed[step.key] = (failed[step.key] || 0) + 1;
    brain.record(step.key, { secs: 2, gains, worked, achieved });
    if (earned.size) return i + 1;
  }
  return Infinity;
}

test("it starts knowing nothing", () => {
  const brain = new Brain();
  assert.equal(brain.recipes(book).length, 0);
  assert.ok(Object.values({ ...brain, lives: {} }).every((x) => !Object.keys(x).length));
  const step = brain.decide(state({ near: { dirt: 1 } }), book, random);
  assert.ok(["dirt", "around", "down", "up"].includes(parse(step.key).target));
});

test("recipes come from what it has held", () => {
  const brain = new Brain({ held: { oak_log: 1 } });
  assert.ok(brain.recipes(book).some((r) => r.item === "oak_planks"));
  assert.ok(!brain.recipes(book).some((r) => r.item === "stick" || r.item === "wooden_pickaxe"));
});

test("it works out pickaxes by itself, and is much quicker the next life", () => {
  const brain = new Brain(), first = pretend(brain, 3000);
  assert.ok(first < 3000, "never got cobblestone");
  const second = pretend(brain, 3000);
  assert.ok(second < first / 2 && second < 40, `${first} steps, then ${second}`);
  assert.match(notes(brain), /stone with a \w+ pickaxe: gives cobblestone/);
});

test("it makes a tool again to try it on what gave nothing by hand", () => {
  const known = (gains, secs = 2) => ({ tries: 2, worked: 2, secs, gains, fed: 0, hurt: 0, deaths: 0, kills: 0, achieved: [] });
  const brain = new Brain({
    held: { oak_log: 1, oak_planks: 1, stick: 1, crafting_table: 1, wooden_pickaxe: 3 },
    facts: { "break:oak_log": known({ oak_log: 2 }), "break:stone": known({}, 8), "make:oak_planks": known({ oak_planks: 8 }), "make:stick": known({ stick: 8 }), "make:crafting_table": known({ crafting_table: 2 }), "make:wooden_pickaxe": known({ wooden_pickaxe: 2 }), "put:crafting_table": known({}) },
  });
  const n = pretend(brain, 400, { kit: ["wooden_pickaxe"] });
  assert.ok(n < 100, `took ${n} steps`);
});

test("a tool is worth more the more there is to try it on, even when new things have got rare", () => {
  const known = (gains, secs = 2) => ({ tries: 2, worked: 2, secs, gains, fed: 0, hurt: 0, deaths: 0, kills: 0, achieved: [] });
  const made = [...new Set(book.map((r) => r.item))].filter((i) => !i.startsWith("stone_"));
  const facts = { "break:oak_log": known({ oak_log: 2 }), "put:crafting_table": known({}), ...Object.fromEntries(made.map((i) => [`make:${i}`, known({ [i]: 4 })])) };
  const goal = (stones, now = {}) => {
    const guesses = { break: { n: 552, s: 52 }, go: { n: 1504, s: 50 }, "go:around": { n: 900, s: 45 }, "break:log": { n: 60, s: 3 }, "break:dirt": { n: 60, s: 1 } };
    const all = { ...facts, "break:dirt": known({ dirt: 2 }), ...Object.fromEntries(stones.map((b) => [`break:${b}`, known({}, 8)])) };
    const brain = new Brain({ held: Object.fromEntries(["oak_log", "dirt", "oak_planks", "stick", "crafting_table", "wooden_pickaxe", "wooden_shovel", "wooden_axe"].map((i) => [i, 1])), seen: Object.fromEntries(stones.map((b) => [b, { n: 500, y: 40 }])), facts: all, guesses });
    for (const verb of ["touch", "click", "eat", "put", "use"]) guesses[verb] = { n: 500, s: 5 };
    return brain.decide(state({ near: { oak_log: 3 }, kit: ["wooden_pickaxe"], ...now }), book, () => 0.5).goal;
  };
  const stones = ["stone", "andesite", "tuff", "deepslate", "coal_ore", "iron_ore"];
  assert.match(goal(stones), /\|wooden_pickaxe$/);
  // With one in hand by some stone it gets on with it, rather than going off to make the other tools it has had.
  assert.equal(goal(stones, { inv: { wooden_pickaxe: 1 }, near: { oak_log: 3, stone: 3 }, tools: ["wooden_pickaxe"], kit: ["wooden_pickaxe", "wooden_shovel", "wooden_axe"] }), "break:stone|wooden_pickaxe");
});

test("a tool that did nothing for one hard block is less promising for the rest", () => {
  const f = (gains) => ({ tries: 2, worked: 2, secs: 9, gains });
  const brain = new Brain({ facts: { "break:stone": f({}), "break:tuff": f({}), "break:stone|wooden_hoe": f({}), "break:stone|wooden_pickaxe": f({ cobblestone: 1 }) } });
  const chance = (t) => brain.promise(t, ["stone", "tuff"]).chance;
  assert.ok(chance("wooden_pickaxe") > chance("wooden_hoe"));
});

test("walking never gets the credit for an achievement, not even in an old brain", () => {
  const brain = new Brain();
  brain.record("go:look", { achieved: ["story/mine_stone"] });
  assert.deepEqual(brain.facts["go:look"].achieved, []);
  assert.ok("story/mine_stone" in brain.achieved);
  brain.facts["go:look"].achieved = ["story/mine_stone"];
  const old = new Brain(JSON.parse(JSON.stringify(brain)));
  assert.notEqual(old.decide(state({ near: { oak_log: 3 } }), book, () => 0.5).goal, "go:look");
});

test("it tires of looking for one thing, whatever it wanted it for", () => {
  const known = (gains) => ({ tries: 2, worked: 2, secs: 2, gains, fed: 0, hurt: 0, deaths: 0, kills: 0, achieved: [] });
  const brain = new Brain({ guesses: { go: { n: 1500, s: 50 } }, held: { oak_log: 1 }, seen: { oak_log: { n: 500, y: 64 } }, facts: { "break:oak_log": { ...known({ oak_log: 1 }), achieved: ["story/wood"] } } });
  const step = brain.decide(state(), book, () => 0.5);
  assert.equal(step.look, "oak_log");
  assert.notEqual(brain.decide(state({ failed: { [tiresome(step)]: 9 } }), book, () => 0.5).look, "oak_log");
  assert.equal(brain.decide(state({ failed: { "go:look birch_log": 9 } }), book, () => 0.5).look, "oak_log");
});

test("it doesn't settle for hiding all day, but still hides from real danger", () => {
  const brain = new Brain({ feelings: { day: { work: { n: 740, v: -0.482 }, hide: { n: 408, v: 0.145 } }, "starving, walled in": { work: { n: 5, v: -0.2 }, hide: { n: 660, v: -0.08 } }, "danger close": { work: { n: 9, v: -7 }, hide: { n: 9, v: 0 } } } });
  const works = (situation) => {
    const bored = {};
    return Array.from({ length: 100 }, () => {
      const c = brain.react(situation, ["work", "hide"], () => 0.99, bored);
      brain.tire(bored, c);
      return c;
    }).filter((c) => c === "work").length;
  };
  for (const calm of ["day", "starving, walled in"]) assert.ok(works(calm) > 50, `worked ${works(calm)} times`);
  assert.equal(works("danger close"), 0);
  const bored = {};
  brain.tire(bored, "swim");
  assert.deepEqual(bored, {}); // it never tires of coming up for air
});

test("it learns to avoid what kills it", () => {
  const brain = new Brain();
  for (let i = 0; i < 12; i++) {
    brain.feel("night", "work", -10, null);
    brain.feel("night", "hide", 0, "day");
  }
  const picks = Array.from({ length: 200 }, () => brain.react("night", ["work", "hide"], random));
  assert.ok(picks.filter((p) => p === "hide").length > 170);
  brain.hurtBy("zombie", 3);
  assert.ok(brain.afraidOf("zombie") && !brain.afraidOf("cow"));
});

test("it learns what works against each monster, whatever state it is in", () => {
  const brain = new Brain({ feelings: { "healthy, danger close": { hide: { n: 40, v: 0.3 }, run: { n: 40, v: 0.1 } } } });
  for (let i = 0; i < 3; i++) brain.feel("hurt, danger close", "hide", -10, null, "Creeper close"), brain.feel("hurt, danger close", "run", 0, null, "Creeper close");
  const pick = (foe) => brain.react("healthy, danger close", ["hide", "run"], () => 0.99, {}, foe);
  assert.equal(pick("Creeper close"), "run");
  assert.equal(pick("Zombie close"), "hide");
  assert.deepEqual(new Brain(JSON.parse(JSON.stringify(brain))).foes, brain.foes);
});

test("hunger makes it try eating things, then remember what filled it", () => {
  const brain = new Brain();
  for (let i = 0; i < 60; i++) brain.record(`${["eat", "click", "go"][i % 3]}:thing_${i}`, { worked: false });
  assert.equal(brain.decide(state({ inv: { mutton: 1 }, food: 2 }), book, random).key, "eat:mutton");
  brain.record("eat:mutton", { fed: 2 });
  assert.equal(brain.decide(state({ inv: { mutton: 1, stick: 1 }, food: 2 }), book, random).key, "eat:mutton");
});

test("its brain survives a restart", () => {
  const file = path.join(tmp(), "brain.json"), brain = new Brain();
  brain.record("break:dirt", { gains: { dirt: 1 } });
  brain.save(file);
  assert.deepEqual(Brain.load(file), brain);
});

test("an old brain forgets the cat that never hurt it", () => {
  const brain = new Brain({ fear: { cat: { hurt: 0, times: 0, deaths: 8 }, zombie: { hurt: 9, times: 3, deaths: 1 } } });
  assert.ok(!brain.afraidOf("cat") && brain.afraidOf("zombie"));
});

test("an old brain gives fuels that burnt out another chance", () => {
  const f = (secs, worked) => ({ tries: 1, worked, secs, gains: {}, fed: 0, hurt: 0, deaths: 0, kills: 0, achieved: [] });
  const brain = new Brain({ facts: { "cook:cobblestone|wooden_spear": f(10.5, 0), "cook:melon_slice|coal": f(3.5, 0), "cook:raw_iron|coal": f(30, 1) } });
  assert.deepEqual(Object.keys(brain.facts), ["cook:melon_slice|coal", "cook:raw_iron|coal"]);
});

test("reading what the server says", () => {
  assert.equal(causeOf("GhostController was slain by Zombie Villager", ["zombie", "zombie_villager"]), "zombie_villager");
  assert.equal(causeOf("GhostController hit the ground too hard", ["zombie"]), "fall");
  assert.equal(causeOf("GhostBot drowned", ["drowned"]), "drowning");
  assert.equal(causeOf("GhostBot suffocated in a wall", ["cat"]), "suffocation");
  assert.equal(causeOf("GhostBot was slain by Drowned", ["drowned"]), "drowned");
  const json = { translate: "chat.type.advancement.task", with: ["GhostController", { translate: "chat.square_brackets", with: [{ translate: "advancements.story.mine_stone.title" }] }] };
  assert.equal(achievementIn(json, "GhostController"), "story/mine_stone");
  assert.equal(achievementIn(json, "Dante"), undefined);
});

test("wandering prefers land in sight, but still crosses a sea", () => {
  const me = { x: 0, z: 0 }, patch = (x, z) => [0, 1, 2].map((i) => ({ x: x + i, z }));
  assert.equal(wander(me, 0, patch(10, 0), []), 0); // land ahead
  assert.equal(wander(me, 0, [], patch(10, 0)), 0); // nothing but sea
  const back = wander(me, 0, patch(-12, 0), patch(10, 0)); // sea ahead, a beach behind
  assert.ok(Math.cos(back) < -0.7);
  assert.equal(wander(me, 0, [], []), 0);
});

test("the server is hardcore, private and new each life", () => {
  const p = properties(7, 25565);
  for (const line of ["hardcore=true", "server-ip=127.0.0.1", "level-name=world-0007", "level-seed="]) assert.ok(p.split("\n").includes(line), line);
  const dir = tmp();
  for (let i = 1; i <= 8; i++) fs.mkdirSync(path.join(dir, worldName(i)));
  tidy(dir, 8, [2]);
  assert.deepEqual(fs.readdirSync(dir).sort(), [2, 5, 6, 7, 8].map(worldName));
});

test("a renamed bot keeps its character, and the owner's name is free", () => {
  assert.notEqual(NAME.toLowerCase(), "ghostcontroller");
  assert.equal(playerId("Notch"), "b50ad385-829d-3141-a216-7e7d7539ba7f");
  const dir = tmp(), data = path.join(dir, worldName(2), "playerdata");
  fs.mkdirSync(data, { recursive: true });
  fs.writeFileSync(path.join(data, `${playerId("GhostController")}.dat`), "things");
  assert.equal(rename(dir, 2, "GhostController", NAME), 1);
  assert.deepEqual(fs.readdirSync(data), [`${playerId(NAME)}.dat`]);
});

test("milestones are reported once, in order", () => {
  const life = (n, o = {}) => ({ number: n, seconds: 300, nights: 0, score: 0, text: `${NAME} drowned`, cause: "drowning", ...o }), brain = new Brain(), dir = tmp();
  const death = spot([], life(1), { died: true });
  assert.equal(death[0].type, "death");
  assert.match(death[0].why, /^It drowned\. It had lasted 5 minutes\./);
  assert.deepEqual(spot([life(1)], life(2), { died: true }), []);
  assert.equal(spot([life(1)], life(2), { achieved: ["story/mine_diamond", "husbandry/tame"] })[0].big, "DIAMONDS!");
  write(dir, death, life(1), brain);
  const second = JSON.parse(fs.readFileSync(write(dir, spot([life(1)], life(2), { achieved: ["end/kill_dragon"] }), life(2), brain)));
  assert.equal(second.season.number, 2);
  assert.equal(second.series.final, true);
  assert.deepEqual(fs.readdirSync(path.join(dir, SERIES)), ["season-01", "season-02"]);
});

test("a move that never finishes doesn't freeze the bot", async () => {
  const stuck = new Promise(() => {}), alive = new Promise(() => {});
  assert.equal(await within(0.02, stuck, alive), false); // took too long
  assert.equal(await within(5, stuck, Promise.resolve()), true); // it died
  assert.equal(await within(5, Promise.reject(new Error("oops")), alive), true);
});

test("an achievement earned on the way isn't credited to the action", () => {
  const when = { a: 100, b: 300 };
  assert.deepEqual(during(["a", "b"], when, 200), ["b"]);
  assert.deepEqual(during(["a", "b"], when, null), []); // never got there
});

test("it can't slip into a wall because of rounding", () => {
  touching();
  const wall = new AABB(0, 0, 15, 1, 2, 16), at = (z) => new AABB(0.2, 0, z - 0.301, 0.802, 1.8, z + 0.301);
  assert.ok(at(16.301).minZ < 16); // a hair inside
  assert.ok(Math.abs(wall.computeOffsetZ(at(16.301), -0.1)) < 1e-9);
  assert.equal(wall.computeOffsetZ(at(16.301), 0.1), 0.1); // free to leave
  assert.equal(wall.computeOffsetZ(at(17), -0.1), -0.1);
  assert.equal(wall.computeOffsetY(at(16.301), -0.1), -0.1); // and the wall is no floor
  const on = (z) => new AABB(0.2, 2, z - 0.301, 0.802, 3.8, z + 0.301); // on top of it, at its edge
  assert.equal(wall.computeOffsetY(on(16.2998), -0.1), 0); // the server sees 0.2 mm of it on the block, so it stands
  assert.equal(wall.computeOffsetY(on(16.3002), -0.1), -0.1); // and here it falls
});

test("bamboo leans the way the game makes it lean", () => {
  assert.deepEqual(lean(0, 0, 0.25), [-0.25, -0.25]);
  const all = [];
  for (let x = -20; x < 20; x++) for (let z = -20; z < 20; z++) all.push(lean(x, z, 0.25));
  assert.ok(all.flat().every((v) => v >= -0.25 && v <= 0.25));
  assert.ok(new Set(all.map(String)).size > 200); // all over the place
  assert.ok(lean(7, -9, 0.125).every((v) => Math.abs(v) <= 0.125));
});

test("a boat that's put down wasn't a meal, but a bite is", async () => {
  const eat = async (ms, fed) => {
    const have = { thing: 1 }, bot = { isAlive: true, food: 10, health: 20, activateItem: () => setTimeout(() => ((have.thing = 0), (bot.food += fed)), ms), deactivateItem() {} };
    const body = Object.assign(Object.create(Body.prototype), { bot, inv: () => ({ ...have }), hold: async () => {} });
    const r = await body.act({ key: "eat:thing" });
    return [r.worked, r.reached];
  };
  assert.deepEqual(await eat(60, 0), [false, true]);
  assert.deepEqual(await eat(850, 0), [true, true]);
  assert.deepEqual(await eat(1600, 5), [true, true]);
});

test("it knows what sand would come down, and what is on top of it", () => {
  // From 3 blocks above the floor up. Only sand and gravel fall.
  const look = (...names) => {
    const r = overhead((h) => names[h - 3] && { name: names[h - 3], boundingBox: names[h - 3] === "air" ? "empty" : "block" });
    return [r.lid?.name ?? null, r.falls.length, r.top?.name];
  };
  assert.deepEqual(look("stone", "stone"), [null, 0, "stone"]);
  assert.deepEqual(look("sand", "gravel", "air"), [null, 2, "air"]);
  assert.deepEqual(look("sandstone", "sand", "sand", "lava"), ["sandstone", 2, "lava"]); // the lid has to go first
  assert.deepEqual(look("sand"), [null, 1, undefined]); // can't see that far
});

test("it can plan its way out of deep water, but not over a bank that is too high", () => {
  class Node {
    constructor(x, y, z, remainingBlocks, cost) {
      Object.assign(this, { x, y, z, remainingBlocks, cost });
    }
  }
  // Water from 0 up to its surface at 5, with a bank from x = 1 on.
  const moves = (bank, floor = -9) => {
    const m = {
      getNeighbors: () => [],
      getBlock: (n, dx, dy, dz) => {
        const [x, y] = [n.x + dx, n.y + dy], rock = y <= floor || (x >= 1 && y <= bank), wet = !rock && y <= 5;
        return { liquid: wet, physical: rock, safe: !rock, height: rock ? y + 1 : y };
      },
    };
    outOfWater(m);
    return (y) => m.getNeighbors(new Node(0, y, 0, 0, 0)).map((n) => [n.x, n.y, n.z]);
  };
  assert.deepEqual(moves(5)(3), [[0, 4, 0]]); // up first
  assert.deepEqual(moves(5)(5), [[1, 6, 0]]); // then out
  assert.deepEqual(moves(5, 3)(4), [[0, 5, 0]]); // up from the bottom too
  assert.deepEqual(moves(6)(5), []);
  assert.deepEqual(moves(5)(6), []); // no swimming in the air
});

test("it swims round a ledge to get to air", () => {
  // Water up to y 5 and air above it, with a stone ledge at y 3 that sticks out as far as x 2.
  const what = (x, y) => (y < -3 ? "solid" : y === 3 && x <= 2 ? "solid" : y > 5 ? "air" : "water");
  const path = wayUp([0, 0, 0], what);
  assert.equal(what(...path.at(-1)), "air");
  assert.ok(path.every(([x, y, z]) => what(x, y, z) !== "solid" && what(x, y - 1, z) !== "solid"));
  assert.ok(path.some(([x]) => x > 2));
  assert.equal(wayUp([0, 0, 0], (x, y, z) => (Math.abs(x) + Math.abs(z) < 3 && Math.abs(y) < 3 ? "water" : "solid")), null); // shut in
});

test("a block is only gone when the server says so, and floating makes a dig slower", async () => {
  const { digLikeAPlayer } = await import("../dig.mjs"), { EventEmitter } = await import("node:events"), sent = [];
  let needs = 60, server = () => {};
  const block = { type: 1, position: { offset: () => ({}), toString: () => "(0, 0, 0)" } };
  const bot = Object.assign(new EventEmitter(), { digTime: () => needs, lookAt: async () => {}, swingArm() {}, _nextSequence: () => 1, _client: { write: (_, p) => (sent.push(p.status), p.status === 2 && server()) } });
  digLikeAPlayer(bot, { tick: 5, patience: 40 });
  await assert.rejects(bot.dig(block), /still there/);
  server = () => setTimeout(() => bot.emit("blockUpdate:(0, 0, 0)", block, { type: 0 }), 5);
  await bot.dig(block);
  assert.deepEqual(sent, [0, 2, 0, 2]);
  const start = performance.now();
  setTimeout(() => (needs = 300), 30); // it starts to float halfway
  await bot.dig(block);
  assert.ok(performance.now() - start > 120);
  const cut = assert.rejects(bot.dig(block), /aborted/);
  setTimeout(() => bot.stopDigging(), 15);
  await cut;
  assert.equal(bot.targetDigBlock, null);
});
test("a bite that was cut short, or on a full stomach, doesn't count against the food", () => {
  const f = (secs, worked = 0) => ({ tries: 1, worked, secs, gains: {}, achieved: [] });
  const brain = new Brain({ facts: { "eat:beef": f(0.34), "eat:cod": f(1.36), "eat:stick": f(2.8), "eat:mutton": f(1.9, 1) } });
  assert.deepEqual(Object.keys(brain.facts), ["eat:stick", "eat:mutton"]);
});
test("eating what it knows again and again doesn't make it expect less of new food", () => {
  const f = (fed) => ({ tries: 1, worked: fed ? 1 : 0, secs: 2.8, gains: {}, fed, hurt: 0, deaths: 0, kills: 0, achieved: [] });
  const brain = new Brain({ facts: { "eat:mutton": f(2), "eat:stick": f(0), "eat:leather": f(0) }, guesses: { eat: { n: 505, s: 13 }, "eat:beef": { n: 1, s: 0 } } });
  assert.deepEqual(brain.guesses.eat, { n: 3, s: 1 });
  const hoped = brain.hunch("eat:beef");
  for (let i = 0; i < 50; i++) brain.record("eat:mutton", { secs: 1.9, fed: 2 });
  assert.equal(brain.hunch("eat:beef"), hoped);
  brain.record("eat:coal", { secs: 2.8, worked: false });
  assert.ok(brain.hunch("eat:beef") < hoped);
});
test("food that comes from a monster that keeps killing it is worth less", () => {
  const f = (o) => ({ tries: 1, worked: 1, secs: 5, gains: {}, fed: 0, hurt: 0, deaths: 0, kills: 0, achieved: [], ...o });
  const facts = { "hit:zombie|stone_sword": f({ tries: 6, kills: 5, gains: { rotten_flesh: 5 } }), "hit:zombie": f({ tries: 2 }), "eat:rotten_flesh": f({ fed: 4 }) };
  const brain = new Brain({ facts });
  assert.equal(brain.risk("hit:zombie|stone_sword"), 0);
  brain.regret("hit:zombie");
  brain.regret("hit:zombie");
  assert.equal(brain.risk("hit:zombie|stone_sword"), 0.2);
  assert.equal(brain.risk("eat:rotten_flesh"), 0);
  brain.regret("hit:creeper|bow"); // the first time ever
  assert.ok(brain.risk("hit:creeper") > 0.3);
});
test("a death also counts against what it chose in the minute before", () => {
  const brain = new Brain({ feelings: { night: { work: { n: 50, v: 0.5 }, hide: { n: 50, v: 0.4 } }, day: { work: { n: 50, v: 0.5 } } } });
  brain.feel("day", "work", 0.05, "night", "", 0);
  brain.feel("night", "work", 0.05, "danger close", "", 90000);
  brain.feel("danger close", "run", -10, null, "", 100000);
  const { night, day } = brain.feelings;
  assert.ok(night.work.v < night.hide.v, "working at night led to it");
  assert.ok(day.work.v > 0.4, "what it did long before didn't");
  for (let i = 0; i < 20; i++) brain.feel("day", "work", 0.05, "day", "", 200000 + i * 2000);
  const calm = day.work.v;
  brain.feel("danger close", "run", -10, null, "", 241000);
  assert.ok(day.work.v > calm - 0.3, "one death doesn't spoil ordinary work");
  assert.equal(JSON.stringify(brain).includes("recent"), false);
});
