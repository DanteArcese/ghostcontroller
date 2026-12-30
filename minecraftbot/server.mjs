// Runs Minecraft's own server on this computer, one hardcore world per life. Nobody else can connect:
// it only listens to this machine.
import { execFileSync, spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { EventEmitter } from "node:events";
import fs from "node:fs";
import path from "node:path";

export const VERSION = "26.1"; // the newest version Mineflayer 4.39 is tested with
export const NAME = "GhostBot"; // must not be the name of anyone who joins to watch: the server allows one player per name
const MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json";
const KEEP = 3; // old worlds kept on disk, besides the one being played

const get = async (url) => {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url} answered ${r.status}`);
  return r;
};
/** Downloads the server from Mojang and checks it arrived whole. Returns the Java version it needs. */
export async function download(folder) {
  const entry = (await (await get(MANIFEST)).json()).versions.find((v) => v.id === VERSION);
  if (!entry) throw new Error(`Mojang doesn't list version ${VERSION}`);
  const about = await (await get(entry.url)).json(), { url, sha1 } = about.downloads.server, jar = path.join(folder, "server.jar");
  const sum = (b) => createHash("sha1").update(b).digest("hex");
  if (!fs.existsSync(jar) || sum(fs.readFileSync(jar)) !== sha1) {
    const bytes = Buffer.from(await (await get(url)).arrayBuffer());
    if (sum(bytes) !== sha1) throw new Error("The server download was damaged. Run setup again.");
    fs.mkdirSync(folder, { recursive: true });
    fs.writeFileSync(jar, bytes);
  }
  return about.javaVersion.majorVersion;
}

export const worldName = (life) => `world-${String(life).padStart(4, "0")}`;
/** The id a server without account checks gives a player, which is worked out from the name. */
export function playerId(name) {
  const h = createHash("md5").update(`OfflinePlayer:${name}`).digest();
  h[6] = (h[6] & 0x0f) | 0x30;
  h[8] = (h[8] & 0x3f) | 0x80;
  return h.toString("hex").replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5");
}
/** Hands a character, with its place and belongings, to a new name. Only while the server is off. */
export function rename(folder, life, from, to) {
  const world = path.join(folder, worldName(life)), [old, now] = [playerId(from), playerId(to)];
  if (from === to || !fs.existsSync(world)) return 0;
  const files = fs.readdirSync(world, { recursive: true }).filter((f) => path.basename(f).startsWith(old));
  for (const f of files) fs.renameSync(path.join(world, f), path.join(world, path.dirname(f), path.basename(f).replace(old, now)));
  return files.length;
}
export function properties(life, port) {
  return Object.entries({
    "level-name": worldName(life),
    "level-seed": "", // a new random world every time
    hardcore: true,
    difficulty: "hard",
    gamemode: "survival",
    "server-ip": "127.0.0.1", // this computer only
    "server-port": port,
    "online-mode": false, // lets the bot in without a second account; safe because nobody else can connect
    "enforce-secure-profile": false,
    "enable-rcon": false,
    "enable-query": false,
    "spawn-protection": 0,
    "max-players": 4,
    "view-distance": 8,
    "simulation-distance": 6,
    "max-tick-time": -1, // don't give up if the Mac naps
    motd: `Ghost Controller, life ${life}`,
  }).map(([k, v]) => `${k}=${v}`).join("\n") + "\n";
}
/** Deletes worlds from past lives, except the latest few and any in `special`. */
export function tidy(folder, life, special = []) {
  const worlds = fs.readdirSync(folder).filter((f) => /^world-\d{4,}$/.test(f)).sort();
  const old = worlds.filter((w) => Number(w.slice(6)) < life && !special.includes(Number(w.slice(6))));
  for (const w of old.slice(0, Math.max(0, old.length - KEEP))) fs.rmSync(path.join(folder, w), { recursive: true, force: true });
}

export class Server extends EventEmitter {
  constructor(folder, { port = 25565, java = "java", memory = "2G" } = {}) {
    super();
    Object.assign(this, { folder, port, java, memory });
  }
  async start(life) {
    const eula = path.join(this.folder, "eula.txt");
    if (!fs.existsSync(eula) || !/^eula=true$/m.test(fs.readFileSync(eula, "utf8"))) throw new Error("Minecraft's server terms haven't been accepted. See minecraftbot/README.md.");
    await this.clear();
    fs.writeFileSync(path.join(this.folder, "server.properties"), properties(life, this.port));
    this.child = spawn(this.java, [`-Xmx${this.memory}`, "-jar", "server.jar", "nogui"], { cwd: this.folder, stdio: ["pipe", "pipe", "inherit"], detached: true });
    if (this.child.pid) fs.writeFileSync(path.join(this.folder, "server.pid"), String(this.child.pid));
    const child = this.child, end = () => child.kill();
    process.once("exit", end); // never left running on its own
    this.gone = new Promise((done) => this.child.once("exit", done));
    let rest = "";
    this.child.stdout.on("data", (d) => {
      const lines = (rest + d).split("\n");
      rest = lines.pop();
      for (const l of lines) this.line(l);
    });
    await new Promise((ok, no) => {
      this.once("ready", ok);
      this.child.once("error", no);
      this.child.once("exit", (code) => no(new Error(`The server stopped while starting (code ${code}). See ${path.join(this.folder, "logs/latest.log")}`)));
    });
    // Minecraft can freeze for good while it adds a building to the map just after someone joins. Keeping one corner of
    // the map loaded beforehand prevents it: 11 of 12 joins beside an igloo froze without this, and none of 12 with it.
    await new Promise((ok) => {
      const timer = setTimeout(ok, 15000);
      this.once("kept", () => ok(clearTimeout(timer)));
      this.say("forceload add 0 0");
    });
  }
  /** Closes a server left behind by a crash. It would still hold the port and the world. */
  async clear() {
    const file = path.join(this.folder, "server.pid"), pid = fs.existsSync(file) && Number(fs.readFileSync(file, "utf8"));
    const alive = () => {
      try {
        return execFileSync("ps", ["-o", "command=", "-p", String(pid)], { encoding: "utf8" }).includes("server.jar nogui");
      } catch {
        return false;
      }
    };
    for (let i = 0; pid && i < 40 && alive(); i++) {
      process.kill(pid, i < 30 ? "SIGTERM" : "SIGKILL");
      await new Promise((r) => setTimeout(r, 1000));
    }
    fs.rmSync(file, { force: true });
  }
  line(text) {
    if (/\]: Done \(/.test(text)) this.emit("ready");
    if (/\]: (Marked chunk|No chunks were marked)/.test(text)) this.emit("kept");
    const joined = text.match(/\]: (\w{1,16}) joined the game$/)?.[1];
    if (joined && joined !== NAME) {
      // Someone came to watch: see through the bot's eyes, and stay out of its way.
      this.say(`gamemode spectator ${joined}`);
      setTimeout(() => this.say(`spectate ${NAME} ${joined}`), 3000);
    }
  }
  get running() {
    return Boolean(this.child) && this.child.exitCode === null && this.child.signalCode === null;
  }
  say(command) {
    if (this.child?.stdin.writable) this.child.stdin.write(`${command}\n`);
  }
  /** For a server that has frozen and won't listen. */
  kill() {
    if (this.running) this.child.kill("SIGKILL");
  }
  async stop() {
    if (!this.child || this.child.exitCode !== null) return;
    this.say("stop");
    const timer = setTimeout(() => this.child.kill("SIGKILL"), 60000);
    await this.gone;
    clearTimeout(timer);
  }
}
