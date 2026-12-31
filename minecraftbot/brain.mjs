// What the bot believes about Minecraft, and how it decides what to do.
//
// It starts empty. Everything in it was put there by record(), saw(), hurtBy() or feel(), which
// are only told about things that happened to the bot. It carries over from one life to the next.
//
// An action is written "verb:target" or "verb:target|with", such as "break:stone|wooden_pickaxe".
import fs from "node:fs";

export const LOOK = "go:look"; // walk until a certain thing comes into view
export const GO = ["go:around", "go:down", "go:up"];
export const FEELINGS = ["work", "eat", "fight", "run", "hide", "swim", "free"]; // what it can do about a situation
const NEW = 3; // what finding something new is worth
const AGAIN = 4; // what repeating a known achievement in a new life is worth
const PATIENCE = 8; // seconds added to every plan, so tiny jobs don't always win
const LEARN = 0.2, AHEAD = 0.9;

export const parse = (key) => {
  const [verb, rest] = [key.slice(0, key.indexOf(":")), key.slice(key.indexOf(":") + 1)];
  const [target, tool = ""] = rest.split("|");
  return { verb, target, tool };
};
export const actionKey = (verb, target, tool = "") => `${verb}:${target}${tool ? `|${tool}` : ""}`;
// Names are all it has to go on: a stone_pickaxe is probably a bit like a wooden_pickaxe.
const family = (name) => name.split("_").at(-1);
/** What it gets tired of when a step fails. Not finding one thing says nothing about looking for another. */
export const tiresome = (step) => (step.look ? `${step.key} ${step.look}` : step.key);
const plain = (name) => name.replaceAll("_", " ");

const blank = () => ({ tries: 0, worked: 0, secs: 0, gains: {}, fed: 0, hurt: 0, deaths: 0, kills: 0, achieved: [] });
export class Brain {
  constructor(data = {}) {
    this.facts = {}; // action -> what came of it
    this.guesses = {}; // verb, or verb and family -> how often it led to something new
    this.held = {}; // every item it has ever held -> life it first did
    this.seen = {}; // every block and mob it has ever seen -> { n, y }
    this.fear = {}; // cause -> { hurt, deaths }
    this.feelings = {}; // situation -> { option: { n, v } }
    this.foes = {}; // "Creeper close" -> the same, whatever its own state
    this.achieved = {}; // advancement -> life it first got it
    this.lives = 0;
    Object.assign(this, data);
    Object.defineProperty(this, "recent", { value: [], writable: true, enumerable: false }); // its choices of the last minute
    if (this.fear.cat && !this.fear.cat.hurt) delete this.fear.cat; // older versions read "suffocated" as a cat
    // Older versions called a fuel that burnt out just as the item was done "it won't light". What really won't light takes 4 seconds.
    for (const [key, f] of Object.entries(this.facts)) if (parse(key).verb === "cook" && !f.worked && f.secs > 8) delete this.facts[key];
    // A bite takes about two seconds. These were cut short, or it was full, so they never showed whether it's food.
    for (const [key, f] of Object.entries(this.facts)) if (parse(key).verb === "eat" && !f.worked && f.secs < 1.9) delete this.facts[key];
    // Every repeat of a known meal used to count as one more try that found nothing new, so it expected nothing of new food.
    const eaten = Object.entries(this.facts).filter(([key]) => parse(key).verb === "eat");
    if ((this.guesses.eat?.n || 0) > eaten.length) {
      for (const name of Object.keys(this.guesses)) if (/^eat(:|$)/.test(name)) delete this.guesses[name];
      for (const [key, f] of eaten) for (const name of ["eat", `eat:${family(parse(key).target)}`]) {
        const g = (this.guesses[name] ??= { n: 0, s: 0 });
        g.n++;
        g.s += f.fed > 0 ? 1 : 0;
      }
    }
    for (const [key, f] of Object.entries(this.facts)) if (parse(key).verb === "go") f.achieved = []; // older versions gave walking the credit
  }
  static load(path) {
    return new Brain(fs.existsSync(path) ? JSON.parse(fs.readFileSync(path, "utf8")) : {});
  }
  save(path) {
    fs.writeFileSync(`${path}.tmp`, JSON.stringify(this));
    fs.renameSync(`${path}.tmp`, path); // never leaves a half-written brain
  }

  // ---------- learning ----------
  /** One finished try of an action. Returns how much was new. */
  record(key, { secs = 1, gains = {}, fed = 0, hurt = 0, died = false, killed = false, achieved = [], news = 0, worked = true } = {}) {
    const f = (this.facts[key] ??= blank());
    f.tries++;
    if (fed > 0 && !f.fed) news++;
    f.worked += worked ? 1 : 0;
    f.secs += (secs - f.secs) / f.tries;
    f.fed += (fed - f.fed) / f.tries;
    f.hurt += hurt;
    f.deaths += died ? 1 : 0;
    f.kills += killed ? 1 : 0;
    for (const [item, n] of Object.entries(gains)) {
      f.gains[item] = (f.gains[item] || 0) + n;
      if (!(item in this.held)) {
        news += Object.keys(this.held).some((i) => family(i) === family(item)) ? 0.2 : 1; // birch planks are barely news after oak ones
        this.held[item] = this.lives;
      }
    }
    for (const a of achieved) {
      // What it earns by digging through something on a walk isn't down to walking, or it would walk for ever to earn it again.
      if (!key.startsWith("go:") && !f.achieved.includes(a)) f.achieved.push(a);
      if (!(a in this.achieved)) {
        this.achieved[a] = this.lives;
        news++;
      }
    }
    const { verb, target, tool } = parse(key);
    if (verb === "eat" && f.tries > 1 && !news) return news; // a known meal says nothing about new ones
    const names = [verb, `${verb}:${family(target)}`];
    if (news >= 1 && tool) names.push(`make:${family(tool)}`); // the tool deserves some of the credit
    for (const name of names) {
      const g = (this.guesses[name] ??= { n: 0, s: 0 });
      if (!name.startsWith("make:") || verb === "make") g.n++;
      g.s += Math.min(1, news);
    }
    return news;
  }
  /** Something came into view at height y. Returns true the first time ever. */
  saw(name, y) {
    const first = !(name in this.seen), s = (this.seen[name] ??= { n: 0, y: 0 });
    s.n++;
    s.y += (y - s.y) / Math.min(s.n, 200);
    return first;
  }
  hurtBy(cause, amount, died = false) {
    const f = (this.fear[cause] ??= { hurt: 0, times: 0, deaths: 0 });
    f.hurt += amount;
    f.times += amount ? 1 : 0;
    f.deaths += died ? 1 : 0;
  }
  /** Killed by what it had just attacked: attacking it is what went wrong, even if it was running by then. */
  regret(key) {
    const f = (this.facts[key] ??= blank()); // it may never have finished an attack with this in its hand
    f.deaths++;
    f.tries = Math.max(f.tries, f.deaths);
    f.secs ||= 4; // a guess, until one is timed
  }
  afraidOf(mob) {
    return (this.fear[mob]?.times || 0) + (this.fear[mob]?.deaths || 0) > 0;
  }

  // ---------- staying alive ----------
  /**
   * What to do about a situation: whatever has felt best in ones like it, or now and then something else.
   * foe: the monster it fears that is nearest, and whether it's close or near.
   * bored: { option: how tired it is of doing that }, which passes and isn't learned.
   */
  react(situation, options, random = Math.random, bored = {}, foe = "") {
    // The more often it has met this monster, the more it goes by that.
    const met = this.foes[foe] || {}, trust = (o) => (met[o] ? (0.8 * met[o].n) / (met[o].n + 2) : 0);
    const feels = (o) => (1 - trust(o)) * (known[o]?.v || 0) + trust(o) * (met[o]?.v || 0) - (bored[o] || 0);
    const known = this.feelings[situation] || {}, calm = situation.includes("alone");
    if (random() < (calm ? 0.01 : 0.12)) return options[Math.floor(random() * options.length)];
    return options.reduce((best, o) => (feels(o) > feels(best) ? o : best));
  }
  /** Doing the same thing over and over gets dull. Working is always something different, and nobody tires of coming up for air. */
  tire(bored, choice) {
    for (const o in bored) bored[o] *= 0.9;
    if (!["work", "swim", "free"].includes(choice)) bored[choice] = Math.min(1.5, (bored[choice] || 0) + 0.3);
  }
  /** How it went: a reward, and the situation it led to (null when that was death). */
  feel(situation, option, reward, next, foe = "", at = Date.now()) {
    // Where it ended up counts too, at its best there. A place where everything goes badly is worse than one it doesn't know.
    const then = Object.values(this.feelings[next] || {}).map((o) => o.v), after = then.length ? Math.max(...then) : 0;
    const now = [];
    let surprise = 0;
    for (const [book, key] of [[this.feelings, situation], ...(foe ? [[this.foes, foe]] : [])]) {
      const e = ((book[key] ??= {})[option] ??= { n: 0, v: 0 }), wrong = reward + AHEAD * after - e.v;
      e.n++;
      e.v += Math.max(LEARN, 1 / e.n) * wrong;
      if (book === this.feelings) surprise = wrong;
      now.push(e);
    }
    // What it chose in the minute before had a part in this too: less, the longer ago, and once each, however often it chose
    // it. What it has done hundreds of times without harm isn't written off for one bad end.
    if (surprise < -5) {
      const blame = new Map();
      for (const { es, t } of this.recent) for (const e of es) if (!now.includes(e)) blame.set(e, 0.5 ** ((at - t) / 20000));
      for (const [e, share] of blame) e.v += Math.max(0.02, Math.min(LEARN, 1 / e.n)) * share * surprise;
    }
    this.recent = next ? [...this.recent.filter(({ t }) => at - t < 60000), { es: now, t: at }] : [];
  }

  // ---------- deciding ----------
  /** The chance that trying this leads to something new, judged by how similar tries went. */
  hunch(key) {
    const { verb, target } = parse(key), a = this.guesses[verb] || { n: 0, s: 0 }, b = this.guesses[`${verb}:${family(target)}`] || { n: 0, s: 0 };
    return Math.min(1, (b.s + (2 * (a.s + 1)) / (a.n + 2)) / (b.n + 2));
  }
  /** How much it wants to try tools on a block: more, up to 3, the longer that block took by hand for nothing. */
  hopeless(block) {
    const f = this.facts[actionKey("break", block)];
    return f?.worked && !Object.keys(f.gains).length ? Math.max(0, Math.min(3, (f.secs - 3) / 3)) : 0;
  }
  /** Which of those blocks a tool is still to be tried on, and the chance that it does any good. */
  promise(tool, blocks) {
    let none = 1, luck = 1;
    const left = [];
    for (const b of blocks) {
      const f = this.facts[actionKey("break", b, tool)];
      if (!f) left.push(b);
      else luck *= Object.keys(f.gains).length ? 2 : 0.5; // it goes by how the tool did on the others
    }
    for (const b of left) none *= 1 - Math.min(1, luck * this.hopeless(b) * this.hunch(actionKey("break", b)));
    return { left, chance: 1 - none };
  }
  risk(key) {
    const { verb, target } = parse(key);
    // Whatever it held, it was the same monster.
    const all = verb === "hit" ? Object.entries(this.facts).filter(([k]) => parse(k).verb === "hit" && parse(k).target === target).map(([, f]) => f) : [this.facts[key]].filter(Boolean);
    return all.length ? all.reduce((n, f) => n + f.deaths, 0) / (all.reduce((n, f) => n + f.tries, 0) + 2) : 0;
  }
  /** The recipes the game would show it: those whose ingredients it has held. */
  recipes(book) {
    return book.filter((r) => Object.keys(r.needs).every((i) => i in this.held) && (!r.table || "crafting_table" in this.held));
  }

  /**
   * Picks a goal and the first step towards it.
   * now: { inv, near: {block: secs}, mobs: {mob: secs}, y, food, earned: Set, failed: {action: n}, tools: [items], kit: [tools it has ever held], blocks: Set, open: Set, liquid: Set }
   */
  decide(now, book, random = Math.random) {
    const world = new Plan(this, now, this.recipes(book));
    let best = null;
    const consider = (key, value, why) => {
      const step = world.first(key);
      if (!step) return;
      const tired = 0.5 ** ((now.failed[key] || 0) + (step.key === key ? 0 : now.failed[tiresome(step)] || 0));
      const score = (value * tired * (1 - Math.max(this.risk(key), this.risk(step.key))) ** 3 * (0.85 + 0.3 * random())) / (world.secs(key) + PATIENCE);
      if (score > (best?.score || 0)) best = { goal: key, score, why, ...step };
    };
    const fresh = (key, times = 1, keen = 1) => {
      const tries = this.facts[key]?.tries || 0;
      if (tries < times) consider(key, keen * NEW * this.hunch(key) * 0.4 ** tries, "new");
    };
    // Things that earned an achievement in an earlier life
    for (const [key, f] of Object.entries(this.facts)) {
      const left = f.achieved.filter((a) => !now.earned.has(a)).length;
      if (left) consider(key, (AGAIN * left * f.worked) / f.tries, "again");
      if (now.food < 14 && parse(key).verb === "eat" && f.fed > 0) consider(key, (NEW * (20 - now.food)) / 10, "hungry");
    }
    const held = Object.keys(now.inv);
    for (const b of Object.keys(now.near)) {
      if (!now.liquid?.has(b)) {
        fresh(actionKey("break", b), 2);
        if (!this.hopeless(b)) for (const t of now.tools) fresh(actionKey("break", b, t));
        fresh(actionKey("touch", b));
      }
      if (now.open.has(b)) fresh(actionKey("enter", b));
    }
    // What gave nothing by hand might with a tool, so a tool is worth having, even making again, for all it can be tried on.
    const hopeless = Object.keys(this.facts).filter((key) => key.startsWith("break:") && !key.includes("|")).map((key) => parse(key).target).filter((b) => this.hopeless(b) && !now.liquid?.has(b));
    for (const t of new Set([...now.tools, ...(now.kit || [])])) {
      const { left, chance } = this.promise(t, hopeless);
      for (const b of left) consider(actionKey("break", b, t), NEW * chance, "new");
    }
    for (const r of new Set(world.recipes.map((r) => r.item))) fresh(actionKey("make", r));
    for (const i of held) {
      if (now.blocks.has(i)) fresh(actionKey("put", i));
      else {
        if (now.food < 20) fresh(actionKey("eat", i), 1, (20 - now.food) / 2); // the hungrier, the more it will try
        fresh(actionKey("click", i));
        for (const b of Object.keys(now.near)) if (random() < 0.3) fresh(actionKey("use", b, i));
      }
      if ("furnace" in this.held) for (const fuel of world.fuels(i)) fresh(actionKey("cook", i, fuel));
    }
    for (const m of Object.keys(now.mobs)) fresh(actionKey("hit", m, this.weapon(now)), 3);
    for (const key of GO) consider(key, NEW * this.hunch(key) * 0.5 + 0.05, "explore");
    return best || { goal: "go:around", key: "go:around", why: "explore", score: 0 };
  }
  /** The held tool that has done best against anything alive; otherwise any tool, to find out. */
  weapon(now) {
    let top = "", rate = -1;
    for (const t of now.tools) {
      let n = 0, sum = 0;
      for (const [key, f] of Object.entries(this.facts)) if (key.startsWith("hit:") && parse(key).tool === t) (n += f.tries), (sum += f.kills);
      const r = (sum + 1) / (n + 2);
      if (r > rate) [top, rate] = [t, r];
    }
    return top;
  }
  /** The held tool that has worked best on a block, or "" for bare hands. */
  toolFor(block, tools) {
    let top = "", rate = 0;
    for (const t of ["", ...tools]) {
      const f = this.facts[actionKey("break", block, t)];
      if (!f) continue;
      const r = (Object.values(f.gains).reduce((a, b) => a + b, 0) / f.tries + 0.01) / f.secs;
      if (r > rate) [top, rate] = [t, r];
    }
    return top;
  }
}

/** Works out what things cost to get, in seconds, from what the brain knows and what is around. */
class Plan {
  constructor(brain, now, recipes) {
    Object.assign(this, { brain, now, recipes });
    this.sources = {}; // item -> [{ key, per }]
    const add = (item, key, per) => (this.sources[item] ??= []).push({ key, per });
    for (const [key, f] of Object.entries(brain.facts)) {
      const { verb } = parse(key);
      if (["break", "hit", "cook"].includes(verb)) for (const [item, n] of Object.entries(f.gains)) if (n / f.tries >= 0.1) add(item, key, n / f.tries);
    }
    this.byItem = {};
    for (const r of recipes) (this.byItem[r.item] ??= []).push(r);
    for (const item in this.byItem) add(item, actionKey("make", item), Math.max(...this.byItem[item].map((r) => r.count)));
    // Costs depend on each other, so start from "impossible" and improve until nothing changes.
    this.cost = {};
    for (let round = 0, changed = true; changed && round < 14; round++) {
      changed = false;
      for (const item in this.sources)
        for (const s of this.sources[item]) {
          const c = this.total(s.key) / s.per;
          if (c < (this.cost[item] ?? Infinity) - 0.01) [this.cost[item], changed] = [c, true];
        }
    }
  }
  price(item, n = 1) {
    const missing = n - (this.now.inv[item] || 0);
    return missing <= 0 ? 0 : missing * (this.cost[item] ?? Infinity);
  }
  place(name) {
    const known = this.now.near[name] ?? this.now.mobs[name];
    if (known !== undefined) return known;
    const s = this.brain.seen[name];
    return s ? 60 + 240 / (1 + s.n / 20) : Infinity;
  }
  station(name) {
    return this.now.near[name] ?? (this.now.inv[name] ? 2 : this.price(name) + 2);
  }
  recipe(item) {
    let top = null, least = Infinity;
    for (const r of this.byItem[item] || []) {
      let c = r.table ? this.station("crafting_table") : 0;
      for (const [i, n] of Object.entries(r.needs)) c += this.price(i, n);
      if (c < least) [top, least] = [r, c];
    }
    return top && { ...top, secs: least };
  }
  fuels(item) {
    const burns = (f) => Object.entries(this.brain.facts).some(([k, v]) => k.startsWith("cook:") && parse(k).tool === f && v.worked);
    const held = Object.keys(this.now.inv).filter((i) => i !== item), good = held.filter(burns);
    return good.length ? good.slice(0, 1) : held.slice(0, 8);
  }
  /** Seconds to do an action once, with everything it needs first. */
  total(key) {
    const { verb, target, tool } = parse(key), own = this.brain.facts[key]?.secs || 4;
    if (verb === "make") return own + (this.recipe(target)?.secs ?? Infinity);
    if (verb === "cook") return own + this.price(target) + this.price(tool) + this.station("furnace");
    if (["put", "eat", "click"].includes(verb)) return own + this.price(target);
    if (verb === "go") return own;
    return own + this.place(target) + (tool ? this.price(tool) : 0);
  }
  secs(key) {
    return this.total(key);
  }
  /** The first thing to do on the way to an action: { key, look }. */
  first(key, depth = 0) {
    if (depth > 14 || !Number.isFinite(this.total(key))) return null;
    const { verb, target, tool } = parse(key);
    const get = (item) => {
      const from = (this.sources[item] || []).reduce((a, s) => (!a || this.total(s.key) / s.per < this.total(a.key) / a.per ? s : a), null);
      return from && this.first(from.key, depth + 1);
    };
    const have = (item, n = 1) => (this.now.inv[item] || 0) >= n;
    const reach = (name) => (name in this.now.near || name in this.now.mobs ? null : { key: LOOK, look: name });
    const station = (name) => (name in this.now.near ? null : have(name) ? { key: actionKey("put", name) } : get(name));
    if (verb === "make") {
      const r = this.recipe(target);
      for (const [i, n] of Object.entries(r.needs)) if (!have(i, n)) return get(i);
      return (r.table && station("crafting_table")) || { key, recipe: r };
    }
    if (verb === "cook") {
      for (const i of [target, tool]) if (!have(i)) return get(i);
      return station("furnace") || { key };
    }
    if (["put", "eat", "click"].includes(verb)) return have(target) ? { key } : get(target);
    if (verb === "go") return { key };
    if (tool && !have(tool)) return get(tool);
    return reach(target) || { key };
  }
}

// ---------- notes a person can read ----------
export function notes(brain) {
  const out = [`# What the bot has learned`, "", `After ${brain.lives} ${brain.lives === 1 ? "life" : "lives"}. Everything here comes from its own experience.`, ""];
  const list = (title, lines) => lines.length && out.push(`## ${title}`, "", ...lines.map((l) => `- ${l}`), "");
  const facts = Object.entries(brain.facts).map(([k, f]) => ({ ...parse(k), ...f }));
  const by = (tool) => (tool ? `with a ${plain(tool)}` : "by hand");
  const top = (g) => Object.entries(g).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([i]) => plain(i)).join(", ");
  list("Dangers", Object.entries(brain.fear).sort((a, b) => b[1].deaths - a[1].deaths || b[1].hurt - a[1].hurt).map(([c, f]) => `${plain(c)}: hurt it ${f.times} times${f.deaths ? ` and killed it ${f.deaths} times` : ""}.`));
  list("Breaking things", facts.filter((f) => f.verb === "break").sort((a, b) => b.tries - a.tries).slice(0, 60).map((f) => `${plain(f.target)} ${by(f.tool)}: ${Object.keys(f.gains).length ? `gives ${top(f.gains)}` : "gives nothing"} (${f.tries} tries, ${f.secs.toFixed(1)} seconds each).`));
  list("Things it can make", facts.filter((f) => f.verb === "make" && f.worked).map((f) => plain(f.target)));
  list("Food", facts.filter((f) => f.verb === "eat" && f.fed > 0).map((f) => `${plain(f.target)} fills ${f.fed.toFixed(1)} hunger${f.hurt ? " but it can hurt" : ""}.`));
  list("Cooking", facts.filter((f) => f.verb === "cook" && Object.keys(f.gains).length).map((f) => `${plain(f.target)} with ${plain(f.tool)} gives ${top(f.gains)}.`));
  list("Fighting", facts.filter((f) => f.verb === "hit").map((f) => `${plain(f.target)} ${by(f.tool)}: beat it in ${f.kills} of ${f.tries} tries${Object.keys(f.gains).length ? `, and got ${top(f.gains)}` : ""}.`));
  list("What it does when", Object.entries(brain.feelings).filter(([, o]) => Object.values(o).reduce((a, x) => a + x.n, 0) >= 5).map(([s, o]) => `${s}: ${Object.entries(o).sort((a, b) => b[1].v - a[1].v)[0][0]}.`));
  list("Achievements", Object.entries(brain.achieved).map(([a, life]) => `${a.split("/").at(-1).replaceAll("_", " ")}, first in life ${life}.`));
  return out.join("\n");
}
