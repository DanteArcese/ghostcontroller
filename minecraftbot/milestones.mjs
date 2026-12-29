// Spots the moments worth a Short and writes them as reports for the video pipeline.
// Everything in a report comes from what happened in the game.
import fs from "node:fs";
import path from "node:path";
import { notes } from "./brain.mjs";
import { NAME } from "./server.mjs";

export const SERIES = "ghost-minecraft";
const ROUND = new Set([10, 25, 50, 100, 250, 500, 1000]);
// Achievement -> [type, what happened, the milestone in a few words, thumbnail words, importance, mood]
const BIG = {
  "story/mine_stone": ["stone", "Dig up stone for the first time", "first stone", "STONE", 6, "happy"],
  "story/smelt_iron": ["iron", "Make iron for the first time", "first iron", "IRON!", 8, "happy"],
  "story/mine_diamond": ["diamonds", "Find diamonds", "found diamonds", "DIAMONDS!", 10, "shocked"],
  "story/enter_the_nether": ["nether", "Step into the Nether", "entered the Nether", "THE NETHER", 10, "worried"],
  "story/follow_ender_eye": ["stronghold", "Find a stronghold", "found a stronghold", "STRONGHOLD", 10, "shocked"],
  "story/enter_the_end": ["the_end", "Enter the End", "entered the End", "THE END", 10, "worried"],
  "end/kill_dragon": ["dragon", "Beat the Ender Dragon", "beat the Ender Dragon", "DRAGON DOWN", 10, "happy"],
};
const many = (n, one, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;
export function clock(seconds) {
  const m = Math.round(seconds / 60);
  return m < 1 ? "under a minute" : m < 120 ? many(m, "minute") : many(Math.round(m / 60), "hour");
}
const lower = (t) => t.replaceAll("_", " ").toLowerCase();

/**
 * past: finished lives, oldest first. life: the one being played or just ended.
 * news: { achieved: [ids], items: [names], night: bool, died: bool }, all of them firsts for the bot.
 * A life is { number, seconds, nights, score, cause, text }.
 */
export function spot(past, life, news) {
  const out = [], add = (type, headline, why, text, big, importance, mood) => out.push({ type, headline, why, text, big, importance, mood });
  const when = `It happened in life ${life.number}, ${clock(life.seconds)} after the world began.`;
  const before = past.length ? ` It had died ${many(past.length, "time")} before this.` : "";
  for (const a of news.achieved || []) if (BIG[a]) add(BIG[a][0], BIG[a][1], when + before, ...BIG[a].slice(2));
  if (news.items?.includes("ender_eye")) add("ender_eye", "Get an Eye of Ender", when + before, "first Eye of Ender", "ENDER EYE", 9, "smug");
  if (news.night) add("night", "Survive a night for the first time", when + before, "survived the first night", "NIGHT 1", 9, "bold");
  if (news.died) {
    const how = life.text ? life.text.replace(NAME, "it").replace(/^it /, "It ").replace(/\.?$/, ".") : "Nobody saw what happened.";
    if (!past.length) add("death", "Die for the first time", `${how} It had lasted ${clock(life.seconds)}. A new world starts, and it keeps what it learned.`, "the first death", "DEAD", 8, "shocked");
    else {
      const best = Math.max(...past.map((l) => l.seconds));
      if (past.length >= 3 && life.seconds > best * 1.5 && life.seconds > 600) add("record", `Survive for ${clock(life.seconds)}, a new record`, `The old best was ${clock(best)}. ${how}`, `survived ${clock(life.seconds)}`, "NEW RECORD", 7, "smug");
    }
    if (ROUND.has(life.number)) {
      const all = [...past, life], causes = {};
      for (const l of all) if (l.cause) causes[l.cause] = (causes[l.cause] || 0) + 1;
      const [worst, n] = Object.entries(causes).sort((a, b) => b[1] - a[1])[0] || [];
      add("count", `Die for the ${life.number}th time`, worst ? `The biggest killer so far is ${lower(worst)}, with ${many(n, "death")}.` : "", `${life.number} deaths`, `${life.number} DEATHS`, 6, "sad");
    }
  }
  return out;
}

export function lesson(brain) {
  const [cause, f] = Object.entries(brain.fear).sort((a, b) => b[1].hurt - a[1].hurt)[0] || [];
  const made = Object.keys(brain.facts).filter((k) => k.startsWith("make:") && brain.facts[k].worked).length;
  if (!cause || !f.times) return null;
  return {
    type: "lesson",
    headline: `What it fears most: ${lower(cause)}`,
    why: `Nobody warned it. It has been hurt that way ${many(f.times, "time")}. So far it has worked out how to make ${many(made, "thing")}.`,
    importance: 5,
    data: { items_ever_held: Object.keys(brain.held).length, things_made: made },
  };
}

/** One report for everything that happened at this moment. season.json goes last so it's never half there. */
export function write(folder, moments, life, brain) {
  if (!moments.length) return null;
  const root = path.join(folder, SERIES);
  fs.mkdirSync(root, { recursive: true });
  const taken = fs.readdirSync(root).filter((d) => /^season-\d+$/.test(d) && fs.existsSync(path.join(root, d, "season.json"))).map((d) => Number(d.slice(7)));
  const number = Math.max(0, ...taken) + 1, out = path.join(root, `season-${String(number).padStart(2, "0")}`);
  fs.mkdirSync(out, { recursive: true });
  const main = moments.reduce((a, m) => (m.importance > a.importance ? m : a)), learned = lesson(brain);
  const data = { life: life.number, seconds: Math.round(life.seconds), nights: life.nights, ...(life.cause ? { cause: life.cause } : {}) };
  const report = {
    format: 1,
    game: "minecraft",
    series: { id: SERIES, title: "AI Learns Minecraft", final: moments.some((m) => m.type === "dragon") },
    season: { number, label: `Life ${life.number}` },
    team: "GhostController",
    result: { text: main.text, big: main.big },
    events: [...moments.map(({ type, headline, why, importance, mood }) => ({ type, headline, why, importance, mood, data })), ...(learned ? [learned] : [])],
  };
  fs.writeFileSync(path.join(out, "notes.md"), notes(brain));
  fs.writeFileSync(path.join(out, "season.tmp"), JSON.stringify(report, null, 1) + "\n");
  fs.renameSync(path.join(out, "season.tmp"), path.join(out, "season.json"));
  return path.join(out, "season.json");
}
