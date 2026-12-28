// Full videos: the cartoon from stage.js in a wide picture, scenes only they use, and cards such as charts.
//
// Python calls shot(spec) once per shot, then shotFrame(seconds) for every frame.
// spec.at holds when each sentence starts, so the parts of a card can appear as they are mentioned.
import * as X from "./stage.js";
const { T, S, R, cam, g2, scenes, prop, mesh, box, mat, sign, coach, us, veteran, look, light, feel, lerp, clamp, ease, hop } = X;
const { sin, cos, abs, PI, min, max, floor, round } = Math;

const W = 1920, H = 1080;
const INK = "#0b0d14", PANEL = "#1c1f2b", LINE = "#3e4352", MUTED = "#a4a8b4", WHITE = "#f4f3ee", MINT = "#7df0be", GOLD = "#ffd23d", RED = "#ff6b6b";

// ---------- scenes ----------
const steel = mat(0x3a3f4e), wood = mat(0x7a4a22), green = mat(0x2a7f5f, { side: T.DoubleSide });

const bricks = new T.InstancedMesh(box(0.96, 0.46, 0.4), mat(0xb5533c), 17 * 10);
const bricksHome = prop();
bricksHome.add(bricks);
bricks.frustumCulled = false;
const M = new T.Matrix4(), Q = new T.Quaternion(), E = new T.Euler(), V = new T.Vector3(), ONE = new T.Vector3(1, 1, 1);
const chance = (i) => abs(sin(i * 127.1) * 43758.5) % 1;
scenes.wall = (k, t) => {
  const hit = 0.8, z = lerp(-9, 1.6, clamp(t / 1.05)), d = max(0, t - hit);
  coach.pose({ z, up: t < 1.05 ? 0.3 * hop(t, 0, 13) : 0, m: "grin", b: 0.3, l: 2.2, r: 2.2, rx: t < 1.05 ? 0.3 : 0 });
  bricksHome.at(0, 0, 0);
  for (let i = 0; i < 170; i++) {
    const r = floor(i / 17), x = (i % 17) - 8 + (r % 2) * 0.5, y = 0.25 + r * 0.5;
    const near = clamp(1.5 - Math.hypot(x, (y - 1.1) * 0.9)) > 0 && Math.hypot(x, (y - 1.1) * 0.9) < 1.5;
    if (near && d > 0) {
      const a = chance(i), b = chance(i + 500);
      V.set(x + (x * 3 + a - 0.5) * d, max(0.2, y + (3 + 4 * b) * d - 9 * d * d), -1 + (4 + 5 * a) * min(d, 0.9));
      Q.setFromEuler(E.set(d * 9 * a, d * 7 * b, d * 5));
    } else {
      V.set(x, y, -1);
      Q.identity();
    }
    bricks.setMatrixAt(i, M.compose(V, Q, ONE));
  }
  bricks.instanceMatrix.needsUpdate = true;
  look(0.8, 1.7, 9.4, 0, 1.5, 0, 46);
  feel(0.3, t > hit && t < hit + 0.3 ? 0.18 : 0);
};

const envelope = prop();
mesh(box(1.25, 0.8, 0.05), mat(0xfffdf2), null, envelope);
for (const s of [-1, 1]) mesh(box(0.74, 0.03, 0.02), mat(0xb9b4a2), [s * 0.31, 0.19, 0.03], envelope).rotation.z = s * 0.56;
mesh(new T.CylinderGeometry(0.11, 0.11, 0.05, 20), mat(0xd63b3b), [0, 0, 0.04], envelope).rotation.x = PI / 2;
scenes.letter = (k, t, v, L) => {
  const f = ease((t - 0.2) / 0.5);
  coach.pose({ ...X.mood(L.mood || "smile", t), l: 0.4, r: 0.4, fx: 0.25 * f });
  envelope.at(lerp(4.5, 0, f), 0.62 + 0.04 * sin(t * 4), 1.05, -0.15, 0, lerp(1.2, 0.06, f));
  look(0.3, 1.8, lerp(6.4, 5.6, k), 0, 1.25, 0);
};

// A sheet of paper that says whatever the shot asks for.
const page = prop();
const pageInk = X.canvasTexture(768, 512, () => {});
mesh(new T.PlaneGeometry(2.1, 1.4), new T.MeshStandardMaterial({ map: pageInk, side: T.DoubleSide }), null, page);
let written = "";
scenes.page = (k, t, v, L) => {
  if (written !== L.text) {
    written = L.text;
    pageInk.paint((g, w, h) => {
      g.fillStyle = "#fffdf2";
      g.fillRect(0, 0, w, h);
      g.fillStyle = "#20232d";
      g.textAlign = "center";
      g.textBaseline = "middle";
      const rows = L.text.split(" / "), size = min(150, 420 / rows.length);
      rows.forEach((row, i) => {
        g.font = `${size}px Anton`;
        const wide = g.measureText(row).width;
        if (wide > w * 0.9) g.font = `${(size * w * 0.9) / wide}px Anton`;
        g.fillText(row, w / 2, h / 2 + (i - (rows.length - 1) / 2) * size * 1.12);
      });
    });
  }
  coach.pose({ ...X.mood(L.mood || "worried", t), x: -1.35, z: -0.4, ry: 0.4 });
  page.at(0.95, 1.45 + 0.03 * sin(t * 3), 0.6, 0, -0.12, 0.04);
  look(0.2, 1.7, lerp(6.6, 6, k), 0, 1.4, 0);
};

const city = new T.Group();
S.add(city);
{
  const windows = X.canvasTexture(128, 256, (g, w, h) => {
    g.fillStyle = "#171b2e";
    g.fillRect(0, 0, w, h);
    for (let y = 0; y < 16; y++) for (let x = 0; x < 8; x++) {
      g.fillStyle = chance(y * 8 + x) < 0.45 ? "#ffd98a" : "#262c48";
      g.fillRect(x * 16 + 4, y * 16 + 4, 8, 9);
    }
  });
  const glass = new T.MeshBasicMaterial({ map: windows });
  for (let i = 0; i < 34; i++) {
    const back = i % 2, h = 5 + chance(i + 7) * 13 + back * 5;
    mesh(box(2.6 + chance(i) * 1.6, h, 2.5), glass, [(i - 17) * 2.1, h / 2, -11 - back * 6], city, false);
  }
  mesh(new T.PlaneGeometry(200, 60), mat(0x2b2f3d), [0, 0, 0], city, false).rotation.x = -PI / 2;
}
scenes.city = (k, t, v, L) => {
  light("night");
  X.world.visible = false;
  city.visible = true;
  const f = clamp(t / 1.6);
  coach.pose({ ...X.mood(L.mood || "happy", t), x: lerp(-4, -0.9, f), ...(f < 1 ? { up: 0.12 * hop(t, 0, 7), ry: 0.8, m: "smile" } : {}) });
  X.suitcase.at(lerp(-3, 0.1, f), 0.32, 0.2);
  look(0.6, 1.3, 7.6, 0, lerp(3.6, 1.9, ease(k * 1.6)), 0, 48);
};

const stop = prop();
mesh(new T.CylinderGeometry(0.05, 0.05, 2.6), steel, [0, 1.3, 0], stop);
sign("BUS", 0.95, 0.6, WHITE, "#2754c5", stop, [0, 2.45, 0.06]);
mesh(box(2.6, 0.12, 0.6), wood, [-1.9, 0.5, -0.4], stop);
for (const x of [-3, -0.8]) mesh(box(0.12, 0.5, 0.5), steel, [x, 0.25, -0.4], stop);
const cups = [...Array(24)].map(() => {
  const p = prop();
  p.add(X.trophy.clone());
  p.children[0].visible = true;
  return p;
});
scenes.bus = (k, t, v, L) => {
  light("gloom");
  stop.at(1.4, 0, -0.6);
  coach.pose({ x: -0.55, z: -0.1, m: "sad", b: -0.4, fy: 0.5 * sin(t * 0.9), fx: 0.1 });
  X.suitcase.at(0.45, 0.28, 0.5);
  [-1.6, -2.15, -2.7].slice(0, L.titles ?? 3).forEach((x, i) => {
    X.dressTrophy(cups[i]);
    cups[i].at(x, 0, 0.35);
  });
  look(0, 1.6, lerp(7.6, 7, k), -0.3, 1.35, 0);
  feel(0);
};

const shelves = prop();
for (const y of [0.9, 2.35, 3.8]) mesh(box(6.4, 0.12, 0.8), wood, [0, y, 0], shelves);
for (const x of [-3.2, 3.2]) mesh(box(0.14, 4.9, 0.8), wood, [x, 2.45, 0], shelves);
mesh(box(6.4, 4.9, 0.08), mat(0x2b3042), [0, 2.45, -0.4], shelves);
// The titles so far. The newest one lands on the shelf.
scenes.shelf = (k, t, v, L) => {
  light("arena");
  shelves.at(0.9, 0, -1.2);
  const n = min(L.count || 1, cups.length), wide = n > 15 ? 8 : 5, size = n > 15 ? 0.72 : 0.88;
  for (let i = 0; i < n; i++) {
    const last = i === n - 1 && !L.still, f = last ? clamp((t - 0.25) / 0.35) : 1;
    X.dressTrophy(cups[i]);
    cups[i].at(0.9 + ((i % wide) - (wide - 1) / 2) * (5.9 / wide), 3.86 - floor(i / wide) * 1.45 + (1 - f * f) * 4, -1.15, 0, last ? t * 2 : 0);
    cups[i].scale.setScalar(size);
  }
  coach.pose({ x: -3.1, z: 0.2, ry: 0.5, ...X.mood(L.mood || "happy", t) });
  if (!L.still && t > 0.6) X.confetti(t);
  look(-0.4, 2.4, lerp(12.2, 11.6, k), -0.15, 2.35, -1);
  feel(0, t > 0.6 && t < 0.8 && !L.still ? 0.06 : 0);
};

const bus = prop();
{
  const y = mat(0xffc12e);
  mesh(box(4.6, 2.3, 1.8), y, [0, 1.65, 0], bus);
  for (let i = 0; i < 4; i++) mesh(box(0.75, 0.7, 0.05), mat(0xbfe3ff, { roughness: 0.2 }), [-1.7 + i * 0.95, 2.1, 0.91], bus);
  mesh(box(0.7, 1.7, 0.05), mat(0x3a3f4e), [1.85, 1.4, 0.91], bus);
  for (const x of [-1.4, 1.3]) mesh(new T.CylinderGeometry(0.45, 0.45, 0.3, 24), mat(0x15171f), [x, 0.45, 0.85], bus).rotation.x = PI / 2;
  sign("MIAMI", 1.5, 0.42, "#11131a", "#fffdf2", bus, [-0.6, 1.25, 0.93]);
}
const nameplates = ["GENO SMITH", "PRESTON SMITH"].map((name) => {
  const p = prop();
  sign(name, 1.45, 0.4, "#11131a", GOLD, p, [0, 0, 0]);
  return p;
});
scenes.smiths = (k, t, v, L) => {
  const go = L.leave ? ease((t - 0.7) / 1.6) : 0, x = lerp(-1, 2.6, go);
  us[3].pose({ x, z: lerp(0, -0.6, go), ry: go ? 0.9 * (1 - go) : 0, m: go ? "o" : "smile", up: go > 0 && go < 1 ? 0.15 * hop(t, 0, 10) : 0 });
  us[4].pose({ x: L.leave ? -1.4 : 1, m: "smile", r: go ? 2.3 + 0.3 * sin(t * 12) : 0.3 });
  nameplates[0].at(x, 2.55, lerp(0, -0.6, go));
  nameplates[1].at(L.leave ? -1.4 : 1, 2.55, 0);
  if (L.leave) bus.at(2.1, 0, -2.2);
  coach.pose({ x: L.leave ? -3.1 : -2.9, z: -0.6, ry: 0.6, m: go > 0.9 ? "o" : "flat", b: -0.3, r: 1.6 });
  look(L.leave ? 0.3 : -0.4, 1.8, 9.6, L.leave ? 0.2 : -0.5, 1.6, 0, 46);
  feel(0.05);
};

const cake = prop();
const flames = [];
{
  mesh(new T.CylinderGeometry(1.5, 1.5, 0.1, 40), wood, [0, 0.5, 0], cake);
  mesh(new T.CylinderGeometry(0.25, 0.4, 0.5, 20), wood, [0, 0.25, 0], cake);
  mesh(new T.CylinderGeometry(1.1, 1.1, 0.45, 40), mat(0xf7c6d4), [0, 0.78, 0], cake);
  mesh(new T.CylinderGeometry(1.13, 1.13, 0.12, 40), mat(0xffffff), [0, 1.02, 0], cake);
  for (let i = 0; i < 41; i++) {
    const r = i < 24 ? 0.95 : i < 37 ? 0.6 : 0.22, a = i * (i < 24 ? PI / 12 : i < 37 ? (2 * PI) / 13 : PI / 2);
    const at = [r * cos(a), 1.2, r * sin(a)];
    mesh(new T.CylinderGeometry(0.025, 0.025, 0.28, 6), mat([0x7aa8ff, 0xffd23d, 0x7df0be][i % 3]), at, cake, false);
    flames.push(mesh(X.ball3(0.055, 8, 8), new T.MeshBasicMaterial({ color: 0xffa52a }), [at[0], 1.42, at[2]], cake, false));
  }
}
scenes.cake = (k, t) => {
  light("arena");
  const wet = t > 2.2;
  veteran.pose({ x: 0, z: -1.7, y: 0.3, m: wet ? "o" : "grin", b: wet ? -0.4 : 0, l: wet ? 1.8 : 0.4, r: wet ? 1.8 : 0.4 });
  coach.pose({ x: 2.3, z: -0.7, ry: -0.5, m: wet ? "o" : "grin", l: 1.4 });
  cake.at(0, 0, 0.3);
  flames.forEach((f, i) => {
    f.visible = !wet;
    f.scale.set(1, 1.6 + 0.5 * sin(t * 17 + i), 1);
  });
  if (wet) X.rain(t);
  look(0.4, 2.3, lerp(7.4, 6.8, k), 0.3, 1.35, 0);
  feel(0);
};

const shop = prop();
for (const y of [0.6, 1.5, 2.4]) mesh(box(5.4, 0.08, 0.7), mat(0xcfd3da), [0, y, 0], shop);
mesh(box(5.4, 3.3, 0.06), mat(0x55607a), [0, 1.65, -0.38], shop);
for (let i = 0; i < 33; i++) {
  if (i === 16) continue; // the gap where the football goes
  mesh(box(0.34, 0.5 + chance(i) * 0.15, 0.3), mat([0xd63b3b, 0xffd23d, 0x2754c5, 0x7df0be, 0xe8742a][i % 5]), [-2.4 + (i % 11) * 0.48, 0.92 + floor(i / 11) * 0.9, 0], shop);
}
const clerk = X.ghost({ main: green, trim: mat(0xffffff, { side: T.DoubleSide }), num: "19" });
X.cast.push(clerk);
scenes.store = (k, t) => {
  light("arena");
  const f = ease((t - 0.9) / 0.9);
  shop.at(0, 0, -1.9);
  clerk.pose({ x: 1.15, z: -0.6, ry: lerp(-0.3, -2.4, f), m: "smile", l: 1.1, r: 0.9, lf: lerp(0, -0.8, f) });
  X.ball.at(lerp(0.4, 0, f), lerp(1.0, 1.9, f) + 0.2 * sin(f * PI), lerp(0.2, -1.8, f));
  look(0, 1.8, lerp(7, 6.3, k), 0.2, 1.45, -0.6);
  feel(0);
};

// The same as in Shorts, seen from further away.
const closeLineup = scenes.lineup;
scenes.lineup = (k, ...rest) => {
  closeLineup(k, ...rest);
  look(lerp(9.5, 8, k), 3.4, lerp(8.5, 7.5, k), 0, 0.9, 0.2, 46);
};

// The same as in Shorts, and then around the shooter to see who made the save.
const closeSave = scenes.save;
scenes.save = (k, t, ...rest) => {
  closeSave(k, t, ...rest);
  const f = ease((t - 0.8) / 0.7);
  look(lerp(-1.2, 2.6, f), lerp(2.4, 1.9, f), X.NET + lerp(10.5, 6.2 - 0.6 * k, f), lerp(0.2, 0.3, f), lerp(1.1, 1.35, f), X.NET + 0.7, 46);
};

// The coach alone in an empty stadium.
scenes.alone = (k, t, v, L) => {
  light(L.gloomy ? "gloom" : "sunset");
  X.crowd.visible = false;
  coach.pose({ z: lerp(-3, 0, k), up: 0.05 * hop(t, 0, 4), m: L.gloomy ? "flat" : "smile", b: L.gloomy ? -0.3 : 0, fx: -0.12 });
  look(lerp(2.4, 1.4, k), 1.1, lerp(12, 10, k), 0, 2.3, -4, 48);
  feel(0);
};

// Old friends along the side line, watching.
scenes.legends = (k, t) => {
  light("night");
  veteran.pose({ x: 0.2, z: 0, m: "flat", ry: 0.3, r: 0.3 });
  [-3.4, -2.2, -1, 1.5, 2.7, 3.9].forEach((x, i) => us[i].pose({ x, z: -0.3 - (i % 2) * 0.5, ry: 0.3, m: ["flat", "o", "smile"][i % 3], fx: -0.2, up: 0.02 * sin(t * 3 + i) }));
  look(lerp(-1.6, 1.8, k), 1.7, 7.4, lerp(-1.3, 1.5, k), 1.4, 0);
  feel(0.02);
};

const bench = prop();
mesh(box(3.6, 0.14, 0.8), wood, [0, 0.42, 0], bench);
for (const x of [-1.5, 1.5]) mesh(box(0.14, 0.4, 0.7), steel, [x, 0.2, 0], bench);
scenes.bench = (k, t, v, L) => {
  light("sunset");
  X.crowd.visible = false;
  bench.at(0, 0, -0.2);
  const f = clamp((t - (L.wait ?? 1.2)) / 1.6), sit = clamp((f - 0.8) / 0.2);
  coach.pose({ x: -0.75, y: 0.4, z: -0.1, m: sit === 1 ? "smile" : "flat", fy: sit === 1 ? 0.5 : 0, fx: sit === 1 ? 0 : 0.2 });
  X.trophy.at(-1.85, 0.5, -0.1);
  if (f > 0) us[6].pose({ x: lerp(5.5, 0.85, f), y: 0.4 * sit, z: lerp(0.5, -0.1, sit), ry: -0.7 * (1 - sit), fy: -0.3 * sit, m: "smile", up: f < 1 ? 0.1 * hop(t, 0, 8) : 0 });
  look(0.2, 1.7, lerp(8.2, 7.2, k), -0.1, 1.35, 0);
  feel(0);
};

// A field goal in slow motion. The ball is still in the air when the shot ends.
scenes.slowkick = (k, t, v, L) => {
  const f = clamp((k - 0.12) / 0.88);
  (L.old ? veteran : us[2]).pose({ x: -0.5, z: -30, ry: PI, rx: f > 0 ? -0.35 : 0.3 });
  X.ball.at(lerp(0, 0.4, f), lerp(0.4, 6.6, f) + 3 * sin(f * PI), lerp(-31, -47, f), t * 5);
  look(lerp(3, 2.2, k), 2.2, -19.5, 0, lerp(2.4, 5.4, ease(k * 1.3)), -46, lerp(50, 44, k));
  feel(0);
};

const stage = prop();
{
  const red = mat(0x9c1f33, { roughness: 0.9 });
  for (let i = -9; i <= 9; i++) mesh(new T.CylinderGeometry(0.34, 0.34, 7, 12), red, [i * 0.56, 3.5, 0], stage, false);
  mesh(box(12, 0.2, 7), wood, [0, -0.08, 3], stage);
}
const bulbs = [...Array(22)].map((_, i) => mesh(X.ball3(0.09, 10, 8), new T.MeshBasicMaterial({ color: 0xffd23d }), [-5 + i * 0.48, 3.35, 0.5], stage, false));
const tie = prop();
for (const s of [-1, 1]) mesh(new T.ConeGeometry(0.17, 0.3, 4), mat(0xd63b3b), [s * 0.14, 0, 0], tie).rotation.z = (s * PI) / 2;
scenes.gameshow = (k, t, v, L) => {
  light("arena");
  stage.at(0, 0, -2);
  bulbs.forEach((b, i) => b.material.color.set((i + floor(t * 4)) % 2 ? 0xffd23d : 0x7a5a10));
  const p = X.mood(L.mood || "bold", t);
  coach.pose({ ...p, rz: 0, fz: 0, x: -0.9 });
  tie.at(-0.9, 0.93 + (p.up || 0), 0.86);
  if (L.gold) X.confetti(t);
  look(0.5, 1.6, lerp(6.6, 6.1, k), 0, 1.5, 0);
  feel(0);
};
const pinkSlip = prop();
// For the thumbnail: a title in one hand, the sack in the other.
scenes.cover = (k, t, v, L) => {
  if (!pinkSlip.children.length) sign(L.sign, 1.5, 0.95, "#ffffff", "#d63b3b", pinkSlip, [0, 0, 0]);
  coach.pose({ x: 1.25, m: "o", b: -0.35, l: 2.3, r: 2.3, fz: 0.08 });
  X.trophy.at(0.25, 1.62, 0.35, 0, 0.5, 0.15);
  pinkSlip.at(2.15, 2.5, 0.1, 0, -0.1, -0.08);
  look(0.1, 1.7, 7.2, 0.05, 1.65, 0);
};
city.visible = false;

// ---------- drawing on top ----------
const font = (size, face = "Anton") => (g2.font = face === "Anton" ? `${size}px Anton` : `${face} ${size}px Inter`);
function text(words, x, y, size, color = WHITE, { align = "left", face = "Anton", room = W, base = "middle" } = {}) {
  g2.textAlign = align;
  g2.textBaseline = base;
  font(size, face);
  const wide = g2.measureText(words).width;
  if (wide > room) font((size * room) / wide, face);
  g2.fillStyle = color;
  g2.fillText(words, x, y);
  return min(wide, room);
}
function wrapped(words, x, y, size, color, room, align = "left", face = "Anton", tall = Infinity) {
  font(size, face);
  const lines = [];
  for (const w of words.split(" ")) {
    if (lines.length && g2.measureText(`${lines.at(-1)} ${w}`).width <= room) lines[lines.length - 1] += ` ${w}`;
    else lines.push(w);
  }
  if (lines.length * size * 1.2 > tall && size > 40) return wrapped(words, x, y, size - 6, color, room, align, face, tall);
  const step = size * 1.2;
  lines.forEach((l, i) => text(l, x, y + (i - (lines.length - 1) / 2) * step, size, color, { align, face, room }));
}
function pill(x, y, w, h, r, fill, stroke) {
  g2.beginPath();
  g2.roundRect(x, y, w, h, min(r, abs(w) / 2, abs(h) / 2));
  if (fill) {
    g2.fillStyle = fill;
    g2.fill();
  }
  if (stroke) {
    g2.lineWidth = 4;
    g2.strokeStyle = stroke;
    g2.stroke();
  }
}
function backdrop(t, tint) {
  g2.fillStyle = INK;
  g2.fillRect(0, 0, W, H);
  const g = g2.createRadialGradient(W * (0.5 + 0.1 * sin(t * 0.3)), H * 0.35, 60, W / 2, H / 2, W * 0.62);
  g.addColorStop(0, tint);
  g.addColorStop(1, "rgba(11,13,20,0)");
  g2.globalAlpha = 0.34;
  g2.fillStyle = g;
  g2.fillRect(0, 0, W, H);
  g2.globalAlpha = 1;
}
// The coach on a clear background, standing at the bottom of a card.
function peek(name, t, x, size) {
  X.cast.forEach((g) => (g.visible = false));
  X.world.visible = city.visible = false;
  coach.parent.children.forEach((g) => g.isGroup && !X.cast.includes(g) && g !== X.world && (g.visible = false));
  light("arena");
  S.background = null;
  const rise = ease((t - 0.3) / 0.5);
  coach.pose({ ...X.mood(name, t) });
  cam.zoom = 1;
  look(0, 1.5, 6, 0, 1.1, 0, 34);
  R.setClearColor(0, 0);
  R.clear();
  R.render(S, cam);
  const h = size * 1.35, w = (h * W) / H;
  g2.drawImage(R.domElement, x - w / 2, H - h * 0.86 * rise, w, h);
  coach.parent.children.forEach((g) => g.isGroup && (g.visible = true));
  X.cast.forEach((g) => (g.visible = false));
  city.visible = false;
  cam.zoom = 1.6;
}
// When part i of a card appears: with sentence i, or the sentences listed in spec.when.
const since = (s, t, i) => t - (s.at[s.when ? s.when[i] ?? s.when.at(-1) : i] ?? s.at.at(-1) ?? 0) - 0.05;

const cards = {
  // The name of a chapter.
  chapter(s, t) {
    backdrop(t, s.colors[0]);
    const f = ease(t / 0.5);
    text(s.small || "", W / 2, H * 0.36, 58, MINT, { align: "center" });
    text(s.big, W / 2, H * 0.5, 190 * lerp(0.8, 1, f), WHITE, { align: "center", room: 1640 });
    g2.fillStyle = s.colors[1];
    g2.fillRect(W / 2 - 260 * f, H * 0.625, 520 * f, 10);
    if (s.years) text(s.years, W / 2, H * 0.7, 64, MUTED, { align: "center" });
  },
  // The start of a segment about the real players.
  real(s, t) {
    backdrop(t, "#7aa8ff");
    const f = ease(t / 0.45);
    text("MEANWHILE,", W / 2, H * 0.4, 130, WHITE, { align: "center" });
    text("IN REAL LIFE", W / 2, H * 0.58, 210 * lerp(0.7, 1, f), GOLD, { align: "center" });
  },
  words(s, t) {
    if (s.plain) {
      g2.fillStyle = "#000";
      g2.fillRect(0, 0, W, H);
    } else backdrop(t, s.colors[0]);
    const lines = s.items;
    lines.forEach((l, i) => {
      const a = since(s, t, i);
      if (a < 0) return;
      const size = min(190, 640 / lines.length), f = ease(a / 0.25);
      text(l, W / 2, H / 2 + (i - (lines.length - 1) / 2) * size * 1.25, size * lerp(1.2, 1, f), i === lines.length - 1 && !s.plain ? GOLD : WHITE, { align: "center", room: 1700 });
    });
    if (s.mood) peek(s.mood, t, W * 0.86, 460);
  },
  // Every season as a square: gold for a title, light for a lost final.
  seasons(s, t) {
    backdrop(t, s.colors[0]);
    const cols = 16, size = 88, gap = 12, left = (W - cols * (size + gap) + gap) / 2, top = 300;
    text(s.big, W / 2, 130, 92, WHITE, { align: "center" });
    const shown = s.upto ?? s.results.length, fresh = s.from ?? 0;
    s.results.forEach((r, i) => {
      const x = left + (i % cols) * (size + gap), y = top + floor(i / cols) * (size + gap);
      const f = i < fresh ? 1 : ease((t - 0.3 - ((i - fresh) / max(1, shown - fresh)) * min(2.4, s.dur * 0.5)) / 0.2);
      const seen = i < shown && f > 0;
      pill(x, y, size, size, 14, PANEL, LINE);
      if (seen) {
        const grow = lerp(0.4, 1, f), fill = r === "title" ? GOLD : r === "final" ? "#cfd3da" : LINE;
        pill(x + (size * (1 - grow)) / 2, y + (size * (1 - grow)) / 2, size * grow, size * grow, 14, fill);
        text("’" + s.years[i].slice(2), x + size / 2, y + size / 2 + 2, 34, r === "title" || r === "final" ? INK : MUTED, { align: "center" });
      } else if (i === shown && s.blink && sin(t * 7) > 0) pill(x, y, size, size, 14, null, GOLD);
    });
    let x = W / 2 - 430;
    for (const [c, name] of [[GOLD, "Won the title"], ["#cfd3da", "Lost the final"], [LINE, "Everything else"]]) {
      pill(x, 772, 40, 40, 8, c);
      text(name, x + 56, 794, 34, WHITE, { face: 600 });
      x += 310;
    }
    if (s.note) text(s.note, W / 2, 920, 84, GOLD, { align: "center", room: 1500 });
  },
  // Bars, up for good and down for bad.
  bars(s, t) {
    backdrop(t, s.colors[0]);
    text(s.big, 150, 130, 84, WHITE, { room: 1300 });
    if (s.small) text(s.small, 150, 212, 38, MUTED, { face: 600 });
    const v = s.values, hi = max(0, ...v), lo = min(0, ...v), top = 310, h = 540, zero = top + (h * hi) / (hi - lo || 1);
    const many = v.length > 20, step = (many ? 1620 : 1240) / v.length, w = min(150, step * 0.7), gap = min(0.16, 1.6 / v.length);
    v.forEach((n, i) => {
      const f = ease((t - 0.35 - i * gap) / 0.4), len = ((h * n) / (hi - lo || 1)) * f, x = 150 + i * step + (step - w) / 2;
      g2.beginPath();
      if (len >= 0) g2.roundRect(x, zero - len, w, len, [10, 10, 0, 0]);
      else g2.roundRect(x, zero, w, -len, [0, 0, 10, 10]);
      g2.fillStyle = n < 0 ? RED : MINT;
      g2.fill();
      // Too many bars for a number each: only the best gets one, and every tenth year.
      if (f > 0.5 && (!many || i === v.indexOf(hi))) text(s.texts[i], x + w / 2, len >= 0 ? zero - len - 34 : zero - len + 36, 42, WHITE, { align: "center" });
      if (!many || Number(s.names[i]) % 10 === 0) text(s.names[i], x + w / 2, 960, 36, MUTED, { align: "center", face: 600 });
    });
    g2.fillStyle = MUTED;
    g2.fillRect(150, zero - 2, many ? 1620 : 1240, 4);
    if (s.mood) peek(s.mood, t, 1640, 560);
  },
  // A line that draws itself, two points a year.
  line(s, t) {
    backdrop(t, s.colors[0]);
    text(s.big, 170, 120, 84, WHITE);
    if (s.small) text(s.small, 170, 200, 38, MUTED, { face: 600 });
    const v = s.values, hi = 150, lo = -150, L = 230, w = 1540, top = 270, h = 640;
    const X0 = (i) => L + (w * i) / (v.length - 1), Y = (n) => top + (h * (hi - n)) / (hi - lo);
    for (const n of [100, 0, -100]) {
      g2.fillStyle = n ? "rgba(62,67,82,.6)" : MUTED;
      g2.fillRect(L, Y(n) - 1, w, n ? 2 : 3);
      text(String(n).replace("-", "−"), L - 24, Y(n), 34, MUTED, { align: "right", face: 600 });
    }
    s.names.forEach((n, i) => n !== "-" && text(n, X0(i), 965, 34, MUTED, { align: "center", face: 600 }));
    const upto = ease(clamp((t - 0.3) / max(1, s.dur * 0.62)) * 0.75) / ease(0.75) * (v.length - 1);
    g2.beginPath();
    let y = Y(v[0]);
    g2.moveTo(X0(0), y);
    for (let i = 1; i <= floor(upto); i++) g2.lineTo(X0(i), (y = Y(v[i])));
    const part = upto - floor(upto), i = floor(upto);
    if (part > 0 && i + 1 < v.length) g2.lineTo(X0(upto), (y = Y(lerp(v[i], v[i + 1], part))));
    g2.lineWidth = 7;
    g2.lineJoin = "round";
    g2.strokeStyle = MINT;
    g2.stroke();
    g2.beginPath();
    g2.arc(X0(upto), y, 13, 0, PI * 2);
    g2.fillStyle = WHITE;
    g2.fill();
    (s.marks || []).forEach(([i, note]) => upto >= i && text(note, X0(i), Y(v[i]) + (v[i] < 0 ? 46 : -44), 44, GOLD, { align: "center" }));
  },
  // Two columns: our league and real life.
  versus(s, t) {
    backdrop(t, "#7aa8ff");
    text(s.big, W / 2, 130, 110, WHITE, { align: "center", room: 1700 });
    [[s.heads?.[0] ?? "MY LEAGUE", s.left, 130, MINT], [s.heads?.[1] ?? "REAL LIFE", s.right, 990, GOLD]].forEach(([head, rows, x, c], side) => {
      const f = ease((t - 0.15 - side * 0.12) / 0.4), y = 240 + (1 - f) * 300;
      g2.globalAlpha = f;
      pill(x, y, 800, 640, 34, PANEL, c);
      pill(x + 40, y + 36, 720, 88, 20, c);
      text(head, x + 400, y + 82, 60, INK, { align: "center" });
      g2.globalAlpha = 1;
      rows.forEach((row, i) => {
        const a = since(s, t, side === (s.first ?? 0) ? 0 : 1);
        if (a < i * 0.25) return;
        const pop = ease((a - i * 0.25) / 0.25), size = rows.length === 1 ? 130 : rows.length === 2 ? 104 : 80;
        g2.globalAlpha = pop;
        wrapped(row, x + 400, y + 380 + (i - (rows.length - 1) / 2) * (430 / rows.length) - 10, size * lerp(0.7, 1, pop), WHITE, 720, "center", "Anton", 460 / rows.length);
        g2.globalAlpha = 1;
      });
    });
    if (s.mood) peek(s.mood, t, W / 2, 330);
  },
  // One page of the calendar of misery, with the earlier ones beside it.
  calendar(s, t) {
    backdrop(t, "#ff6b6b");
    const n = s.pages.length, wide = n > 1;
    s.pages.forEach(([year, who, what], i) => {
      const a = wide ? t - 0.12 - i * 0.12 : t, f = ease(a / 0.35);
      if (a < 0) return;
      const w = wide ? 500 : 860, h = wide ? 390 : 780, x = wide ? 150 + (i % 3) * 560 : (s.mood ? 330 : 530), y = wide ? (n > 3 ? 120 : 345) + floor(i / 3) * 440 : 150;
      g2.save();
      g2.translate(x + w / 2, y);
      g2.scale(1, lerp(0.05, 1, f));
      pill(-w / 2, 0, w, h, 26, "#fffdf2");
      pill(-w / 2, 0, w, h * 0.3, 26, "#d63b3b");
      text(year, 0, h * 0.155, h * 0.24, "#fffdf2", { align: "center" });
      wrapped(who, 0, h * 0.53, h * 0.165, INK, w * 0.88, "center");
      wrapped(what, 0, h * 0.83, h * 0.085, "#4a4f60", w * 0.88, "center", 700);
      g2.restore();
    });
    if (s.mood) peek(s.mood, t, wide ? W / 2 : 1500, wide ? 420 : 640);
  },
  // A picture from the game, moving in on the part that matters.
  screen(s, t) {
    backdrop(t, s.colors[0]);
    const im = pictures[s.picture], [fx, fy, fw, fh] = s.focus, f = ease((t - (s.hold ?? 0.5)) / 1.3) * 0.96 + 0.04 * (t / s.dur);
    const bw = 1680, bh = 880, x = (W - bw) / 2, y = 60, shape = bw / bh;
    // From the top of the page to the part in focus, with some room around it.
    let w0 = im.width, h0 = w0 / shape;
    if (h0 > im.height) [w0, h0] = [im.height * shape, im.height];
    const w1 = min(w0, max(fw * im.width * 1.12, fh * im.height * 1.16 * shape)), h1 = w1 / shape;
    const cx = (fx + fw / 2) * im.width, cy = (fy + fh / 2) * im.height;
    const x1 = min(max(0, cx - w1 / 2), im.width - w1), y1 = min(max(0, cy - h1 / 2), im.height - h1);
    const a = clamp(f), sw = lerp(w0, w1, a), sh = sw / shape, sx = lerp(0, x1, a), sy = lerp(0, y1, a);
    g2.save();
    pill(x, y, bw, bh, 24, "#fff");
    g2.clip();
    g2.imageSmoothingQuality = "high";
    g2.drawImage(im, sx, sy, sw, sh, x, y, bw, bh);
    (s.boxes || []).forEach((b, i) => {
      const k = ease((since(s, t, i) - 0.4) / 0.3);
      if (k <= 0) return;
      const z = bw / sw, pad = 8;
      g2.lineWidth = 9;
      g2.strokeStyle = "#ff3d6e";
      g2.beginPath();
      g2.roundRect(x + (b[0] * im.width - sx) * z - pad, y + (b[1] * im.height - sy) * z - pad, (b[2] * im.width * z + 2 * pad) * k, b[3] * im.height * z + 2 * pad, 14);
      g2.stroke();
    });
    g2.restore();
    pill(x, y, bw, bh, 24, null, LINE);
    if (s.mood) peek(s.mood, t, 1690, 380);
  },
  // A numbered list; each part comes with its sentence.
  steps(s, t) {
    backdrop(t, s.colors[0]);
    text(s.big, 140, 140, 100, GOLD, { room: 1500 });
    s.items.forEach((item, i) => {
      const a = i < (s.old ?? 0) ? 9 : since(s, t, i - (s.old ?? 0));
      if (a < 0) return;
      const f = ease(a / 0.35), y = 330 + i * 205;
      g2.globalAlpha = f;
      pill(140 - (1 - f) * 200, y - 78, 1180, 160, 26, PANEL, i === s.items.length - 1 || !s.fade ? MINT : LINE);
      text(String(i + 1), 230 - (1 - f) * 200, y + 6, 110, MINT, { align: "center" });
      wrapped(item, 320 - (1 - f) * 200, y + 4, 62, WHITE, 960);
      g2.globalAlpha = 1;
    });
    if (s.mood) peek(s.mood, t, 1610, 620);
  },
  // The last seconds of a game.
  clock(s, t) {
    backdrop(t, "#d63b3b");
    const f = clamp((t - 0.3) / max(0.5, s.dur * 0.75)), left = lerp(s.values[0], s.values[1], f);
    const whole = round(left);
    text(`${floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`, W / 2, 430, 480, whole < 20 ? RED : WHITE, { align: "center" });
    text(s.big, W / 2, 800, 120, GOLD, { align: "center", room: 1600 });
  },
  // Big numbers, one per sentence.
  totals(s, t) {
    backdrop(t, s.colors[0]);
    s.items.forEach((row, i) => {
      const [n, name] = row.split("|"), a = since(s, t, i);
      if (a < 0) return;
      const f = ease(a / 0.3), x = W * (0.27 + 0.46 * (i % 2)), y = 330 + floor(i / 2) * 420;
      text(n, x, y, 230 * lerp(0.6, 1, f), GOLD, { align: "center", room: 800 });
      text(name, x, y + 155, 56, WHITE, { align: "center" });
    });
  },
  end(s, t) {
    backdrop(t, "#7df0be");
    text("GHOST CONTROLLER", W / 2, 250, 170, WHITE, { align: "center" });
    text(s.big || "", W / 2, 420, 80, GOLD, { align: "center" });
    peek(s.mood || "happy", t, W / 2, 620);
  },
};

function overlay(s, t) {
  if (s.year && !s.card) {
    font(58);
    const w = g2.measureText(s.year).width + 56;
    pill(56, 48, w, 92, 16, "rgba(11,13,20,.82)");
    text(s.year, 84, 97, 58, WHITE);
  }
  if (s.titles !== undefined && !s.card) {
    const grow = s.titlesNew ? 1 + 0.5 * max(0, 1 - max(0, t - 0.6) / 0.4) * (t > 0.6) : 1, n = s.titlesNew && t < 0.6 ? s.titles - 1 : s.titles;
    g2.save();
    g2.translate(W - 170, 94);
    g2.scale(grow, grow);
    pill(-114, -46, 228, 92, 16, "rgba(11,13,20,.82)");
    text("TITLES", -92, 3, 40, MUTED);
    text(String(n), 92, 3, 62, GOLD, { align: "right" });
    g2.restore();
  }
  if (s.label && t > 0.25) {
    const f = ease((t - 0.25) / 0.25);
    font(76);
    const wide = min(1500, g2.measureText(s.label).width), y = H - 170;
    g2.save();
    g2.translate(80 - (1 - f) * 300, y);
    g2.rotate(-0.02);
    g2.globalAlpha = f;
    pill(6, 8, wide + 72, 116, 18, INK);
    pill(0, 0, wide + 72, 116, 18, MINT, INK);
    text(s.label, 36, 62, 76, INK, { room: 1500 });
    g2.restore();
  }
}

// ---------- what Python calls ----------
const pictures = {};
let now = null;
X.widen(W, H);
window.shot = async (s) => {
  now = s;
  window.setup({ ...s, wide: null, lines: [] });
  R.setSize(W, H);
  if (s.picture && !pictures[s.picture]) {
    const im = new Image();
    im.src = "media/" + s.picture;
    await im.decode();
    pictures[s.picture] = im;
  }
};
window.shotFrame = (t) => {
  X.world.visible = X.crowd.visible = true;
  city.visible = false;
  cups.forEach((c) => c.scale.setScalar(1));
  g2.globalAlpha = 1;
  if (now.card) cards[now.card](now, t);
  else X.draw({ ...now, start: 0 }, t);
  overlay(now, t);
  return X.out.toDataURL("image/jpeg", 0.92);
};
window.filmScenes = Object.keys(scenes);
window.filmCards = Object.keys(cards);
