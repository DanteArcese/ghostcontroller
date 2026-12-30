// Life after life until you press Ctrl-C: start a world, play it, learn from it, start the next.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { Brain, notes } from "./brain.mjs";
import { live } from "./life.mjs";
import { spot, write } from "./milestones.mjs";
import { NAME, Server, VERSION, rename, tidy } from "./server.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const data = process.env.GHOST_DATA || path.join(here, "data"), inbox = process.env.GHOST_INBOX || path.join(here, "../inbox");
const port = Number(process.env.GHOST_PORT || 25565), most = Number(process.env.GHOST_LIVES || Infinity);
const file = (n) => path.join(data, n), serverFolder = file("server");
fs.mkdirSync(data, { recursive: true });
const log = (text) => {
  const line = `${new Date().toLocaleTimeString("en-US", { hour12: false })} ${text}`;
  console.log(line);
  fs.appendFileSync(file("log.txt"), line + "\n");
};
const brain = Brain.load(file("brain.json"));
const past = fs.existsSync(file("lives.jsonl")) ? fs.readFileSync(file("lives.jsonl"), "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l)) : [];
// A life that was cut off by Ctrl-C or a crash carries on where it was.
let life = fs.existsSync(file("life.json")) ? JSON.parse(fs.readFileSync(file("life.json"), "utf8")) : null;
let quitting = false, trouble = 0, won = past.some((l) => l.won);
// A hiccup in the connection shouldn't end the run; the life carries on or reconnects.
for (const kind of ["uncaughtException", "unhandledRejection"]) process.on(kind, (e) => log(`hiccup: ${e?.stack || e}`));
for (const signal of ["SIGINT", "SIGTERM", "SIGHUP"])
  process.on(signal, () => {
    if (quitting) process.exit(1);
    quitting = true;
    console.log("\nFinishing this action, then saving the world. Press Ctrl-C again to quit at once.");
  });
const save = () => {
  brain.save(file("brain.json"));
  if (life) fs.writeFileSync(file("life.tmp"), JSON.stringify(life)), fs.renameSync(file("life.tmp"), file("life.json"));
};
const tell = (news) => {
  if (news.achieved?.includes("end/kill_dragon")) life.won = won = true;
  const report = write(inbox, spot(past, life, news), life, brain);
  if (report) (life.special = true), log(`milestone: ${report}`);
};

for (let played = 0; played < most && !quitting && !won; ) {
  if (!life) {
    life = { number: past.length + 1, name: NAME, started: new Date().toISOString(), seconds: 0, nights: 0, earned: [], items: [], score: 0, text: "", cause: "" };
    brain.lives = life.number;
    save();
  }
  tidy(serverFolder, life.number, past.filter((l) => l.special).map((l) => l.number));
  log(`--- life ${life.number} ---`);
  const server = new Server(serverFolder, { port, java: process.env.GHOST_JAVA || "java" });
  let died = false;
  try {
    await server.clear();
    const name = life.name || "GhostController"; // what it was called before it had its own name
    if (name !== NAME) log(`renamed ${name} to ${NAME}: ${rename(serverFolder, life.number, name, NAME)} files`);
    life.name = NAME;
    save();
    await server.start(life.number);
    const play = () => live({ brain, life, tell, save, log, frozen: () => server.kill(), quit: () => quitting || won, options: { host: "127.0.0.1", port, username: NAME, version: VERSION, auth: "offline" } });
    died = await play();
    // Dropped but not dead: join again, without closing the world on anyone watching.
    for (let i = 0; i < 5 && !died && !quitting && !won && server.running; i++) {
      log("dropped, joining again");
      await new Promise((r) => setTimeout(r, 3000));
      died = await play();
    }
    trouble = 0;
  } catch (e) {
    log(`trouble: ${e.message}`);
    if (++trouble >= 5) quitting = true;
  }
  save();
  await server.stop();
  if (!died) continue;
  tell({ died: true });
  log(`life ${life.number} ended after ${Math.round(life.seconds)} seconds: ${life.text || "died"}`);
  delete life.told;
  delete life.rising;
  fs.appendFileSync(file("lives.jsonl"), JSON.stringify(life) + "\n");
  past.push(life);
  life = null;
  fs.rmSync(file("life.json"), { force: true });
  save();
  fs.writeFileSync(file("notes.md"), notes(brain));
  played++;
}
if (won) log("The Ender Dragon is beaten. The run is over.");
process.exit(0);
