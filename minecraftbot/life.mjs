// One life, from appearing in a world to dying in it: sense, decide, act, learn.
import { FEELINGS, parse, tiresome } from "./brain.mjs";
import { Body } from "./body.mjs";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
/** Waits for a move to finish, but not for ever: a dig that is cut off by dying never says it's done. */
export async function within(seconds, move, end) {
  let timer;
  const done = await Promise.race([move.then(() => true, () => true), end.then(() => true), new Promise((r) => (timer = setTimeout(r, seconds * 1000, false)))]);
  clearTimeout(timer);
  return done;
}
/** The achievements that came once it was really doing the action. One that came on the way there says nothing about it. */
export const during = (achieved, when, since) => achieved.filter((a) => since && when[a] >= since);
// Damage that doesn't come from a mob, as the game names it.
const CAUSES = { fall: /fell|hit the ground/, lava: /lava/, fire: /burn|flames|fire/, drowning: /drown/, hunger: /starved/, suffocation: /suffocated/, explosion: /blew up|blown up/, cold: /froze/, void: /fell out of the world/ };
export function causeOf(text, mobs) {
  // "GhostBot drowned" is water. "GhostBot was slain by Drowned" is the monster. Whole words only: "suffocated" has a cat in it.
  const said = text.toLowerCase().replace(/^(\S+) drowned/, "$1 drown"), mob = mobs.filter((m) => new RegExp(`\\b${m.replaceAll("_", " ")}\\b`).test(said)).sort((a, b) => b.length - a.length)[0];
  return mob || Object.keys(CAUSES).find((c) => CAUSES[c].test(said)) || "";
}
export function achievementIn(json, name) {
  const text = JSON.stringify(json);
  return text.includes(name) && text.match(/"chat\.type\.advancement\.\w+"/) ? text.match(/advancements\.([\w.]+?)\.title/)?.[1].replaceAll(".", "/") : undefined;
}

/**
 * Plays until death or until `quit()` says to stop. Resolves to true if it died.
 * life: { number, seconds, nights, earned: [], text, cause, score }, kept up to date for saving.
 * frozen(): called when the server has stopped answering.
 * tell(news): called with anything that is a first for the bot. save(): called after each action.
 */
export async function live({ brain, life, options, tell, save, log, quit, frozen }) {
  const body = new Body(options), { bot } = body;
  body.brain = brain;
  body.rising = life.rising ?? null; // it may have been on its way out of a mountain
  const failed = {}, bored = {};
  let fought = null; // the last thing it attacked
  let dips = 0, dipped = null; // swims in a row from the same spot
  let jams = 0, jammed = null, pushed = null; // walks in a row that went wrong, and where that began
  life.told ??= []; // firsts already reported
  let finish;
  const end = new Promise((ok) => (finish = ok)), when = {};
  let over = "", began = Date.now() - life.seconds * 1000, health = 20, achieved = [], wasDark = false, news = 0;
  let gone = false; // it can have died just before the program stopped, and then it comes back dead
  await new Promise((ok, no) => {
    const timer = setTimeout(() => no(new Error("couldn't join: took too long")), 60000);
    bot.once("spawn", () => ok(clearTimeout(timer)));
    bot.once("death", () => ok(clearTimeout(timer), (gone = true)));
    bot.once("error", no);
    bot.once("end", (why) => no(new Error(`couldn't join: ${why}`)));
    bot.once("kicked", (why) => no(new Error(`couldn't join: ${JSON.stringify(why)}`)));
  });
  if (gone) {
    life.text ||= `${bot.username} died`; // the server said what killed it before this start
    bot.quit();
    return true;
  }
  bot.on("error", (e) => log(`connection trouble: ${e.message}`));
  bot.on("end", () => ((over ||= "lost"), body.stop(), finish()));
  body.ready();
  const mobs = bot.registry.entitiesArray.map((e) => e.name);
  bot.on("message", (m) => {
    const got = achievementIn(m.json, bot.username);
    if (got && !life.earned.includes(got)) {
      life.earned.push(got);
      achieved.push(got);
      when[got] = Date.now();
      log(`achievement: ${got}`);
    }
    const text = m.toString();
    if (text.startsWith(`${bot.username} `) && (m.json?.translate || "").startsWith("death.")) life.text = text;
  });
  let hitBy = null;
  bot.on("entityHurt", (who, by) => {
    if (who === bot.entity) hitBy = by?.name || null;
  });
  bot.on("health", () => {
    const lost = health - bot.health;
    health = bot.health;
    if (lost <= 0) return;
    const close = body.creatures(4)[0]?.name, hunger = !hitBy && bot.food === 0 && lost <= 1;
    brain.hurtBy(hitBy || (close && brain.afraidOf(close) ? close : "surroundings"), Math.round(lost * 10) / 10);
    hitBy = null;
    if (lost >= 1 && !hunger && body.shaken(lost)) body.stop(); // starving, it would never get to finish anything
  });
  bot.on("death", () => ((over = "died"), body.stop(), finish()));
  await bot.waitForChunksToLoad().catch(() => {});

  const situation = () => {
    const feared = body.creatures(10).find((e) => brain.afraidOf(e.name));
    return [
      bot.health > 13 ? "healthy" : bot.health > 6 ? "hurt" : "nearly dead",
      bot.food > 14 ? "full" : bot.food > 6 ? "hungry" : "starving",
      body.dark() ? "night" : "day",
      feared ? (feared.position.distanceTo(bot.entity.position) < 5 ? "danger close" : "danger near") : "alone",
      body.buried() ? "buried" : body.under() ? (body.breathless() ? "out of breath" : "underwater") : body.sheltered() ? "walled in" : "in the open",
    ].join(", ");
  };
  const foe = () => {
    const e = body.creatures(10).find((e) => brain.afraidOf(e.name));
    return e ? `${e.name} ${e.position.distanceTo(bot.entity.position) < 5 ? "close" : "near"}` : "";
  };
  const sense = () => {
    for (const [name, spots] of body.look()) if (brain.saw(name, [...spots.values()][0].y)) news++;
    const near = {};
    for (const e of body.creatures()) {
      if (!(e.name in near) && !(e.name in brain.seen)) news += brain.saw(e.name, e.position.y) ? 1 : 0;
      near[e.name] ??= e.position.distanceTo(bot.entity.position) / 3 + 1;
    }
    return near;
  };
  // Stops whatever it is doing when something it fears comes close.
  let jumpy = "", wasGasping = false;
  const watch = setInterval(() => {
    if (!bot.isAlive || !bot.entity) return;
    const close = body.creatures(8).find((e) => brain.afraidOf(e.name));
    if (close && jumpy !== close.id && !body.fleeing && body.fighting !== close.name) body.stop();
    jumpy = close?.id ?? "";
    // Seeing its air run low makes it stop too.
    const gasping = body.breathless();
    if (gasping && !wasGasping) body.stop();
    wasGasping = gasping;
  }, 400);
  // The server tells the time every second. When it goes quiet it has frozen, and nothing the bot does counts.
  let quiet = 0;
  bot.on("time", () => (quiet = 0));
  const pulse = setInterval(() => {
    if (++quiet !== 12 || over === "died") return;
    log("the server froze, so it starts again from the last save");
    frozen?.();
  }, 5000);

  let s = situation(), f = foe();
  try {
    while (!over && !quit()) {
      const start = Date.now(), before = bot.health, food = brain.facts;
      const snack = body.items().map((i) => i.name).filter((i) => food[`eat:${i}`]?.fed > 0).sort((a, b) => food[`eat:${b}`].fed - food[`eat:${a}`].fed)[0];
      const threat = body.creatures(16)[0];
      const choices = FEELINGS.filter((f) => f === "work" || (f === "hide" && !bot.entity.isInWater) || (f === "swim" && body.under()) || (f === "free" && body.buried()) || (f === "eat" && snack && bot.food < 20) || ((f === "fight" || f === "run") && threat));
      // Coming up for air is a reflex. It took too many lives to learn, and it unlearned it in calm water.
      const choice = body.breathless() ? "swim" : brain.react(s, choices, Math.random, bored, f), mobsNear = sense();
      brain.tire(bored, choice);
      let found = news;
      news = 0;
      const now = {
        inv: body.inv(), near: body.near(), mobs: mobsNear, food: bot.food, earned: new Set(life.earned), failed, tools: body.tools(), kit: Object.keys(brain.held).filter((i) => bot.registry.itemsByName[i]?.maxDurability), blocks: body.blockNames,
        open: new Set([...body.spots.keys()].filter((b) => bot.registry.blocksByName[b]?.boundingBox === "empty")),
        liquid: new Set(["water", "lava", "bubble_column"]), // the crosshair goes straight through these
      };
      let step;
      if (choice === "work") {
        step = brain.decide(now, body.book);
        if (step.look) step.height = brain.seen[step.look]?.y;
      } else if (choice === "eat") step = { key: `eat:${snack}` };
      else if (choice === "fight") step = { key: `hit:${threat.name}${brain.weapon(now) ? `|${brain.weapon(now)}` : ""}` };
      if (step) {
        const r = await body.act(step);
        const again = step.goal && step.goal !== step.key ? ` (for ${step.goal})` : "";
        const items = Object.keys(r.gains).filter((i) => !(i in brain.held));
        if (bot.isAlive && !over) sense(); // going somewhere is judged by what came into view
        // Being interrupted halfway says nothing about the action, unless something came of it.
        const counts = r.reached && (!r.interrupted || over === "died" || Object.keys(r.gains).length || achieved.length), looking = parse(step.key).verb === "go";
        if (parse(step.key).verb === "hit") fought = { key: step.key, at: Date.now(), counted: over === "died" && counts };
        const mine = during(achieved, when, r.since), stray = achieved.filter((a) => !mine.includes(a) && !(a in brain.achieved)).length;
        if (counts) found += brain.record(step.key, { ...r, gains: r.own, achieved: mine, died: over === "died", news: (looking ? news : 0) + stray + items.filter((i) => !(i in r.own)).length });
        // It did what earned something once, and this time it earned nothing: a little less keen, or it would do it all day.
        if (step.why === "again" && step.goal === step.key && r.worked && !mine.length) failed[step.goal] = (failed[step.goal] || 0) + 0.5;
        if (!r.worked) {
          // Cut short counts half: something there may be hurting it, and it would go back to the same thing until it died.
          for (const k of new Set([tiresome(step), step.goal])) if (k) failed[k] = (failed[k] || 0) + (r.interrupted ? 0.5 : 1);
        } else if (step.goal && step.goal !== step.key) failed[step.goal] = Math.max(0, (failed[step.goal] || 0) - 0.1);
        // Went looking and still can't see it: a little less keen each time, or it would look forever.
        if (step.look && bot.isAlive && !(step.look in body.near()) && !body.creatures().some((e) => e.name === step.look)) for (const k of [tiresome(step), step.goal]) failed[k] = (failed[k] || 0) + 0.25;
        for (const i of items) brain.held[i] ??= life.number;
        const here = bot.entity.position;
        if (jammed && here.distanceTo(jammed) > 12) [jams, jammed] = [0, null];
        if (/stuck|got nowhere|No path|decide path|too far|took too long/.test(r.problem || "")) jams++, (jammed ??= here.clone());
        life.score += Object.keys(r.gains).filter((i) => !life.items.includes(i)).length + 3 * achieved.length;
        life.items = [...new Set([...life.items, ...Object.keys(r.gains)])];
        life.seconds = (Date.now() - began) / 1000;
        if (items.length) tell({ items });
        log(`${step.key}${step.look ? ` ${step.look}` : ""}${again}: ${r.worked ? "ok" : r.problem || "nothing"}${Object.keys(r.gains).length ? `, got ${Object.entries(r.gains).map(([i, n]) => `${n} ${i}`).join(", ")}` : ""}`);
        if (jams >= 4 && bot.isAlive && !over) {
          const was = body.whereabouts(), again = pushed && bot.entity.position.distanceTo(pushed) < 12, from = bot.entity.position.clone();
          await within(again ? 180 : 40, again ? body.climb() : body.wriggle(), end);
          log(`can't get away (${was}), so it ${again ? "cut steps" : "pushed off"} by hand and moved ${bot.entity.position.distanceTo(from).toFixed(1)} blocks`);
          pushed = again && !body.underground() ? null : bot.entity.position.clone(); // if pushing off isn't enough, next time it climbs
          [jams, jammed] = [0, null];
        }
      } else {
        log(`${choice} (${s}${f ? `, ${f}` : ""})`);
        if (!(await within(45, body[choice](), end))) {
          log(`${choice}: took too long`);
          body.stop();
        }
        if (choice === "swim" && (body.under() || !bot.isAlive)) for (const line of body.swam.slice(-12)) log(`  swim ${line}`);
        if (choice === "swim" && bot.isAlive) log(`swim: ${body.under() ? "still under" : "came up"}, air ${bot.oxygenLevel ?? 20} of 20, ${bot.entity.isInWater ? "in the water" : "on land"}`);
        if (choice === "swim" && bot.isAlive) {
          // Up for a breath and back down in the same hole: it can't get over the edge, so it cuts steps.
          const here = bot.entity.position.clone();
          dips = !bot.entity.isInWater ? 0 : dipped && here.distanceTo(dipped) < 2.5 ? dips + 1 : 1;
          dipped = here;
          if (dips >= 2 && !over) {
            await within(40, body.climb(38), end);
            body.stop();
            log(`it kept sinking back into the same hole, so it cut steps by hand and moved ${bot.entity.position.distanceTo(here).toFixed(1)} blocks`);
            dips = 0;
          }
        }
      }
      found += news;
      news = 0;
      const got = achieved, first = got.filter((a) => !life.told.includes(a) && (brain.achieved[a] ?? life.number) === life.number);
      achieved = [];
      for (const a of first) brain.achieved[a] ??= life.number;
      life.told.push(...first);
      if (first.length) tell({ achieved: first });
      life.seconds = (Date.now() - began) / 1000;
      life.rising = body.rising;
      const dark = bot.isAlive ? body.dark() : wasDark;
      if (wasDark && !dark && !over) {
        life.nights++;
        if (!brain.night) {
          brain.night = life.number;
          tell({ night: true });
        }
      }
      wasDark = dark;
      const next = over === "died" ? null : over ? s : situation();
      brain.feel(s, choice, found + 2 * got.length - 0.3 * Math.max(0, before - bot.health) - 0.01 * ((Date.now() - start) / 1000) - (over === "died" ? 10 : 0), next, f);
      s = next || s;
      f = over ? "" : foe();
      save();
      await sleep(50);
    }
  } finally {
    clearInterval(watch);
    clearInterval(pulse);
  }
  if (over === "died") {
    await sleep(1000); // the server says what killed it
    life.cause = causeOf(life.text || "", mobs);
    if (life.cause) brain.hurtBy(life.cause, 0, true);
    if (fought && !fought.counted && parse(fought.key).target === life.cause && Date.now() - fought.at < 20000) brain.regret(fought.key);
  }
  bot.quit();
  return over === "died";
}
