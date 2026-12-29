// Downloads Minecraft's server and records that its terms were accepted. Used by setup.sh.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { download } from "./server.mjs";

const data = process.env.GHOST_DATA || path.join(path.dirname(fileURLToPath(import.meta.url)), "data"), folder = path.join(data, "server");
fs.mkdirSync(folder, { recursive: true });
const java = await download(folder);
fs.writeFileSync(path.join(data, "java-version"), String(java));
if (process.argv.includes("--accept-eula")) fs.writeFileSync(path.join(folder, "eula.txt"), "# https://aka.ms/MinecraftEULA\neula=true\n");
console.log(`The server is ready. It needs Java ${java} or newer.`);
