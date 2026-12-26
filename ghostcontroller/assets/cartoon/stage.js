// The cartoon: a stadium, ghosts, and one function per scene.
//
// Python calls setup(spec) once, then frame(seconds) for every frame. Everything is worked
// out from the time alone, so any frame can be drawn on its own, in any order.
//
// To add a scene: write it in `scenes` below and describe it in SCENES in cartoon.py.
import * as T from "./three.min.js";

const W = 720, H = 1280, Z = 1.5; // drawn at 1080x1920
const INK = "#0b0d14", MINT = "#7df0be", WHITE = "#f4f3ee", GOLD = "#ffd23d";
const { sin, cos, abs, PI, min, max } = Math;
const lerp = (a, b, k) => a + (b - a) * k;
const clamp = (x) => min(1, max(0, x));
const ease = (x) => 1 - (1 - clamp(x)) ** 3;
const hop = (t, offset = 0, speed = 9) => abs(sin(t * speed + offset));
let seed = 7;
const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;

// ---------- renderer and light ----------
const out = document.createElement("canvas");
out.width = W * Z;
out.height = H * Z;
const g2 = out.getContext("2d");
g2.scale(Z, Z);
const R = new T.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
R.setPixelRatio(Z);
R.setSize(W, H);
R.setClearColor(0, 0);
R.shadowMap.enabled = true;
R.shadowMap.type = T.PCFShadowMap;
R.toneMapping = T.ACESFilmicToneMapping;
R.toneMappingExposure = 1.15;
const S = new T.Scene();
const cam = new T.PerspectiveCamera(42, W / H, 0.1, 300);
const hemi = new T.HemisphereLight(0xdfeeff, 0x4a7a3a, 1.9);
const sun = new T.DirectionalLight(0xfff2d8, 2.6);
sun.position.set(9, 18, 12);
sun.castShadow = true;
sun.shadow.mapSize.set(1024, 1024);
Object.assign(sun.shadow.camera, { left: -14, right: 14, top: 14, bottom: -14, far: 60 });
sun.shadow.bias = -0.002;
S.add(hemi, sun);

// ---------- building blocks ----------
const mat = (color, o = {}) => new T.MeshStandardMaterial({ color, roughness: 0.65, ...o });
const two = { side: T.DoubleSide };
const black = mat(0x101218, { roughness: 0.3 });
const usMain = mat(0x5b2fc4, two), usTrim = mat(0xf2b632, two), usHat = mat(0x5b2fc4, { ...two, roughness: 0.25, metalness: 0.15 });
const themMain = mat(0xd63b3b, two), themTrim = mat(0xffffff, two), themHat = mat(0xd63b3b, { ...two, roughness: 0.25, metalness: 0.15 });
const themSkin = mat(0xe6eaf2, two), usSkin = mat(WHITE, two);
function mesh(geometry, material, at, parent, shadow = true) {
  const m = new T.Mesh(geometry, material);
  if (at) m.position.set(...at);
  m.castShadow = shadow;
  m.receiveShadow = true;
  parent.add(m);
  return m;
}
const box = (...s) => new T.BoxGeometry(...s);
const ball3 = (r, a = 20, b = 16) => new T.SphereGeometry(r, a, b);
function canvasTexture(w, h, paint) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const t = new T.CanvasTexture(c);
  t.colorSpace = T.SRGBColorSpace;
  t.anisotropy = 8;
  t.paint = (p) => {
    const g = c.getContext("2d");
    g.clearRect(0, 0, w, h);
    p(g, w, h);
    t.needsUpdate = true;
  };
  t.paint(paint);
  return t;
}
function fitText(g, text, x, y, size, room, font = "Anton") {
  g.font = `${size}px ${font}`;
  const wide = g.measureText(text).width;
  if (wide > room) g.font = `${(size * room) / wide}px ${font}`;
  g.fillText(text, x, y);
}
function sign(text, w, h, ink, paper, parent, at) {
  const t = canvasTexture(512, Math.round((512 * h) / w), (g, cw, ch) => {
    g.fillStyle = paper;
    g.fillRect(0, 0, cw, ch);
    g.fillStyle = ink;
    g.textAlign = "center";
    g.textBaseline = "middle";
    fitText(g, text, cw / 2, ch / 2 + 4, ch * 0.62, cw * 0.86);
  });
  return mesh(new T.PlaneGeometry(w, h), new T.MeshStandardMaterial({ map: t, side: T.DoubleSide }), at, parent);
}

// ---------- stadium ----------
const world = new T.Group();
S.add(world);
const turf = canvasTexture(1024, 2048, (g, w, h) => {
  for (let i = 0; i < 20; i++) {
    g.fillStyle = i % 2 ? "#2f9a3c" : "#278a34";
    g.fillRect(0, (i * h) / 20, w, h / 20);
  }
  g.fillStyle = WHITE;
  for (let i = 0; i <= 20; i++) g.fillRect(40, (i * h) / 20 - 3, w - 80, 6);
  for (let i = 0; i < 100; i++) for (const x of [0.03, 0.36, 0.62, 0.95]) g.fillRect(x * w, (i * h) / 100, 24, 3);
  g.fillRect(36, 0, 8, h);
  g.fillRect(w - 44, 0, 8, h);
});
mesh(new T.PlaneGeometry(50, 100), new T.MeshStandardMaterial({ map: turf, roughness: 1 }), [0, 0, 0], world, false).rotation.x = -PI / 2;
mesh(new T.PlaneGeometry(300, 300), mat(0x1d5c28), [0, -0.05, 0], world, false).rotation.x = -PI / 2;
const SEATS = 5200;
const crowd = new T.InstancedMesh(box(0.62, 0.95, 0.5), mat(0xffffff), SEATS);
crowd.frustumCulled = false;
world.add(crowd);
const seats = [];
const wall = mat(0x2a1a5e);
function stand(angle, distance, length) {
  const g = new T.Group();
  g.rotation.y = angle;
  world.add(g);
  mesh(box(length, 2, 0.5), wall, [0, 1, -distance], g, false);
  for (let row = 0; row < 16; row++) {
    mesh(box(length, 1, 1.3), mat(0x4a4f60), [0, 1.4 + row * 0.95, -distance - 1 - row * 1.25], g, false);
    for (let x = -length / 2; x < length / 2; x += 0.95) {
      if (rnd() < 0.1 || seats.length >= SEATS) continue;
      const p = new T.Vector3(x + rnd() * 0.2, 2.4 + row * 0.95, -distance - 1 - row * 1.25);
      seats.push({ p: p.applyAxisAngle(new T.Vector3(0, 1, 0), angle), angle, beat: rnd() * 6, shirt: Math.floor(rnd() * 6) });
    }
  }
}
stand(0, 54, 62);
stand(PI / 2, 29, 95);
stand(-PI / 2, 29, 95);
stand(PI, 54, 62);
crowd.count = seats.length;
for (const z of [-50, 50]) {
  const yellow = mat(0xffd02e);
  mesh(new T.CylinderGeometry(0.16, 0.16, 3.2), yellow, [0, 1.6, z], world);
  mesh(box(6, 0.22, 0.22), yellow, [0, 3.2, z], world);
  for (const x of [-3, 3]) mesh(new T.CylinderGeometry(0.11, 0.11, 8), yellow, [x, 7.2, z], world);
}
const board = new T.Group();
board.position.set(0, 23, -66);
world.add(board);
mesh(box(21, 12, 1), mat(0x232838), [0, 0, 0], board);
const screen = canvasTexture(1024, 560, () => {});
const screenMesh = new T.Mesh(new T.PlaneGeometry(19.6, 10.7), new T.MeshBasicMaterial({ map: screen, toneMapped: false }));
screenMesh.position.z = 0.52;
board.add(screenMesh);
let onScreen = "";
function showBoard(rows, note = "", noteColor = GOLD) {
  const key = JSON.stringify([rows, note]);
  if (key === onScreen) return;
  onScreen = key;
  screen.paint((g, w, h) => {
    g.fillStyle = "#0c0f18";
    g.fillRect(0, 0, w, h);
    g.textBaseline = "middle";
    g.shadowBlur = 16;
    const n = rows.length + (note ? 1 : 0), step = (h - 50) / n, size = min(210, step * 0.86);
    rows.forEach(([name, points], i) => {
      const y = 25 + step * (i + 0.5);
      g.fillStyle = g.shadowColor = WHITE;
      if (points === undefined) {
        g.textAlign = "center";
        g.fillStyle = g.shadowColor = GOLD;
        fitText(g, name, w / 2, y, size * 0.7, w - 90);
        return;
      }
      g.textAlign = "left";
      fitText(g, name, 50, y, size, 660);
      g.textAlign = "right";
      fitText(g, String(points), w - 50, y, size, 240);
    });
    if (note) {
      g.textAlign = "center";
      g.fillStyle = g.shadowColor = noteColor;
      fitText(g, note, w / 2, 25 + step * (n - 0.5), size, w - 90);
    }
  });
}

// ---------- ghosts ----------
const bodyShape = (() => {
  const p = [];
  for (let i = 0; i <= 14; i++) p.push(new T.Vector2(sin((i / 14) * PI / 2) * 0.72, 1.35 + cos((i / 14) * PI / 2) * 0.72));
  for (let i = 1; i <= 10; i++) p.push(new T.Vector2(0.72 + 0.008 * i, 1.35 - 0.12 * i));
  const g = new T.LatheGeometry(p, 64), q = g.attributes.position;
  for (let i = 0; i < q.count; i++) {
    const y = q.getY(i);
    if (y < 0.5) q.setY(i, y - ((0.5 - y) / 0.35) * 0.13 * cos(Math.atan2(q.getZ(i), q.getX(i)) * 7));
  }
  g.computeVertexNormals();
  return g;
})();
let mirror = 1; // -1 swaps left and right for the whole scene

function ghost({ skin = usSkin, main, trim, hat, num, coach, old }) {
  const root = new T.Group(), tilt = new T.Group(), face = new T.Group();
  S.add(root);
  root.add(tilt);
  tilt.add(face);
  face.position.y = 1.42;
  mesh(bodyShape, skin, null, tilt);
  if (main) {
    mesh(new T.CylinderGeometry(0.8, 0.83, 0.62, 48, 1, true), main, [0, 0.68, 0], tilt);
    mesh(new T.CylinderGeometry(0.812, 0.818, 0.07, 48, 1, true), trim, [0, 0.95, 0], tilt);
    const t = canvasTexture(256, 128, (g, w, h) => {
      g.font = "120px Anton";
      g.fillStyle = "#fff";
      g.lineWidth = 12;
      g.strokeStyle = "rgba(10,12,20,.55)";
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.strokeText(num, w / 2, h / 2 + 6);
      g.fillText(num, w / 2, h / 2 + 6);
    });
    mesh(new T.CylinderGeometry(0.825, 0.845, 0.42, 24, 1, true, -0.55, 1.1), new T.MeshStandardMaterial({ map: t, transparent: true }), [0, 0.66, 0], tilt, false);
  }
  if (coach) {
    for (const s of [[0.36, 0.12, 0.1], [0.12, 0.36, 0.1]]) mesh(box(...s), black, [-0.26, 0.06, 0.67], face, false).rotation.y = -0.35;
    mesh(new T.CylinderGeometry(0.17, 0.17, 0.1, 28), black, [0.26, 0.06, 0.66], face, false).rotation.set(PI / 2, 0, -0.35);
    mesh(ball3(0.075), new T.MeshBasicMaterial({ color: MINT }), [0.28, 0.06, 0.72], face, false).scale.z = 0.5;
    const plastic = mat(0x222736);
    mesh(new T.TorusGeometry(0.76, 0.055, 10, 40, PI), plastic, null, face);
    for (const x of [-0.76, 0.76]) mesh(new T.CylinderGeometry(0.19, 0.19, 0.16, 24), plastic, [x, 0, 0], face).rotation.z = PI / 2;
  } else {
    for (const x of [-0.22, 0.22]) mesh(ball3(0.12), black, [x, 0.05, 0.66], face, false).scale.set(0.85, 1.25, 0.45);
  }
  const brows = [-1, 1].map((s) => mesh(box(0.26, 0.06, 0.06), old ? mat(0xbfc3cc) : black, [s * 0.25, 0.33, 0.64], face, false));
  const arc = (r, y) => mesh(new T.TorusGeometry(r, 0.035, 10, 24, PI), black, [0, y, 0.745], face, false);
  const mouths = {
    smile: arc(0.17, -0.2),
    sad: arc(0.15, -0.42),
    o: mesh(ball3(0.12), black, [0, -0.3, 0.72], face, false),
    flat: mesh(box(0.26, 0.05, 0.05), black, [0, -0.3, 0.735], face, false),
    grin: mesh(new T.SphereGeometry(0.2, 20, 14, 0, PI * 2, PI / 2, PI / 2), mat(0x8c2136), [0, -0.17, 0.73], face, false),
  };
  mouths.smile.rotation.z = PI;
  mouths.o.scale.set(1, 1.3, 0.4);
  mouths.grin.scale.set(1.1, 1.1, 0.5);
  if (hat) {
    mesh(new T.SphereGeometry(0.8, 40, 24, PI / 2 + 0.85, PI * 2 - 1.7, 0, 1.95), hat, null, face);
    mesh(new T.SphereGeometry(0.805, 40, 16, 0, PI * 2, 0, 0.98), hat, null, face);
    mesh(new T.TorusGeometry(0.81, 0.06, 8, 40, PI * 0.66), trim, null, face).rotation.y = PI / 2;
    for (const y of [-0.12, -0.42]) mesh(new T.TorusGeometry(0.84, 0.035, 8, 30, 1.7), mat(0xe8e8ee), [0, y, 0.08], face).rotation.set(PI / 2, 0, PI / 2 - 0.85);
  }
  if (old) {
    const hair = mat(0xcfd3da), wood = mat(0x7a4a22);
    for (let i = -4; i <= 4; i++) mesh(ball3(0.15, 12, 10), hair, [i * 0.12, -0.42 - 0.16 * cos(i * 0.4), 0.74 - i * i * 0.022], face);
    for (const x of [-0.22, 0.22]) mesh(new T.TorusGeometry(0.18, 0.025, 8, 24), mat(0xb8892e), [x, 0.06, 0.74], face);
    mesh(new T.CylinderGeometry(0.05, 0.05, 1.2), wood, [1.02, 0.55, 0.45], tilt);
    mesh(new T.TorusGeometry(0.13, 0.05, 8, 16, PI), wood, [0.89, 1.15, 0.45], tilt);
  }
  const arms = [-1, 1].map((s) => {
    const a = new T.Group();
    a.position.set(s * 0.72, 1, 0.08);
    tilt.add(a);
    mesh(ball3(0.2), main || skin, [s * 0.14, -0.18, 0], a).scale.set(0.9, 1.7, 0.9);
    mesh(ball3(0.17), skin, [s * 0.2, -0.5, 0], a);
    return a;
  });
  root.visible = false;
  // x y z: place. ry: facing. rx, rz, spin: lean and turn. up: hop. s: size. q: stretch.
  // m: mouth. b: brows (+ angry, - worried). l, r: arms out. lf, rf: arms forward. fx fy fz: head.
  root.pose = ({ x = 0, y = 0, z = 0, ry = 0, rx = 0, rz = 0, spin = 0, up = 0, s = 1, q = 0, m = "smile", b = 0, l = 0.25, r = 0.25, lf = 0, rf = 0, fx = 0, fy = 0, fz = 0 } = {}) => {
    if (mirror < 0) [l, r, lf, rf] = [r, l, rf, lf];
    root.visible = true;
    root.position.set(x * mirror, y, z);
    root.rotation.y = ry * mirror;
    tilt.rotation.set(rx, spin * mirror, rz * mirror);
    tilt.position.y = up;
    root.scale.set(s * (1 - q * 0.5), s * (1 + q), s * (1 - q * 0.5));
    for (const k in mouths) mouths[k].visible = k === m;
    brows.forEach((e, i) => {
      e.visible = b !== 0;
      e.rotation.z = (i ? 1 : -1) * b;
    });
    arms[0].rotation.set(lf, 0, -l);
    arms[1].rotation.set(rf, 0, r);
    face.rotation.set(fx, fy * mirror, fz * mirror);
  };
  return root;
}
const coach = ghost({ coach: true });
const us = [23, 71, 55, 9, 84, 62, 12].map((num) => ghost({ main: usMain, trim: usTrim, hat: usHat, num }));
const them = [90, 52, 99, 41, 33].map((num) => ghost({ skin: themSkin, main: themMain, trim: themTrim, hat: themHat, num }));
const veteran = ghost({ main: usMain, trim: usTrim, num: 40, old: true });
const referee = ghost({ main: mat(0x15171f, two), trim: mat(0xffffff, two), num: "R" });
const cast = [coach, veteran, referee, ...us, ...them];

// ---------- props ----------
const props = new T.Group();
S.add(props);
const prop = () => {
  const g = new T.Group();
  props.add(g);
  g.at = (x, y, z, rx = 0, ry = 0, rz = 0) => {
    g.visible = true;
    g.position.set(x * mirror, y, z);
    g.rotation.set(rx, ry * mirror, rz * mirror);
  };
  return g;
};
const ball = prop();
mesh(ball3(0.26, 24), mat(0x8a4a22), null, ball).scale.set(1.6, 1, 1);
mesh(box(0.32, 0.03, 0.05), mat(0xffffff), [0, 0.25, 0], ball);
const paper = prop();
sign("CONTRACT", 0.95, 0.62, "#20232d", "#fffdf2", paper, [0, 0, 0]);
const suitcase = prop();
mesh(box(0.8, 0.55, 0.28), mat(0x8a5a30), [0, 0, 0], suitcase);
mesh(new T.TorusGeometry(0.14, 0.035, 8, 20, PI), mat(0x3a2514), [0, 0.28, 0], suitcase);
const podium = prop();
mesh(box(1.7, 1.05, 0.7), mat(0x2b3042), [0, 0.52, 0], podium);
sign("DRAFT", 1.4, 0.5, "#ffd23d", "#161a26", podium, [0, 0.6, 0.36]);
const trophy = prop();
{
  const gold = mat(0xffc83a, { metalness: 0.75, roughness: 0.25 });
  mesh(box(0.5, 0.18, 0.5), mat(0x2b2f3d), [0, 0.09, 0], trophy);
  mesh(new T.CylinderGeometry(0.07, 0.16, 0.5, 20), gold, [0, 0.42, 0], trophy);
  mesh(ball3(0.3, 24), gold, [0, 0.95, 0], trophy).scale.set(1.0, 1.35, 1.0);
}
const pink = prop();
sign("YOU'RE FIRED", 2.3, 0.85, "#ffffff", "#d63b3b", pink, [0, 0, 0]);
const caution = prop();
sign("WARNING!", 2.3, 0.85, "#11131a", "#ffd23f", caution, [0, 0, 0]);
const dummy = prop();
mesh(new T.CylinderGeometry(0.45, 0.45, 1.9, 28), mat(0xd63b3b), [0, 0.95, 0], dummy);
mesh(new T.CylinderGeometry(0.46, 0.46, 0.5, 28), mat(0xf4f3ee), [0, 1.15, 0], dummy);
const medic = prop();
mesh(box(0.9, 0.62, 0.36), mat(0xf4f3ee), [0, 0.31, 0], medic);
mesh(box(0.36, 0.11, 0.02), mat(0xd63b3b), [0, 0.31, 0.19], medic);
mesh(box(0.11, 0.36, 0.02), mat(0xd63b3b), [0, 0.31, 0.19], medic);
const arrows = [prop(), prop()];
for (const a of arrows) {
  mesh(box(1.1, 0.2, 0.12), mat(0x7df0be, { emissive: 0x2a7f5f }), [0, 0, 0], a);
  mesh(new T.ConeGeometry(0.32, 0.5, 3), mat(0x7df0be, { emissive: 0x2a7f5f }), [0.75, 0, 0], a).rotation.z = -PI / 2;
}
const stars = [...Array(5)].map(() => {
  const s = prop();
  mesh(new T.OctahedronGeometry(0.16), new T.MeshBasicMaterial({ color: GOLD }), null, s);
  return s;
});
const moths = [...Array(3)].map(() => {
  const m = prop();
  for (const s of [-1, 1]) mesh(new T.CircleGeometry(0.1, 12), mat(0xe9dcb4, two), [s * 0.09, 0, 0], m);
  return m;
});
const bills = [...Array(26)].map(() => {
  const b = prop();
  mesh(box(0.62, 0.02, 0.3), mat(0x6fc67a), null, b);
  b.r = [rnd(), rnd(), rnd()];
  return b;
});
const M = new T.Matrix4(), Q = new T.Quaternion(), E = new T.Euler(), V = new T.Vector3(), ONE = new T.Vector3(1, 1, 1);
const bits = new T.InstancedMesh(box(0.16, 0.16, 0.03), new T.MeshBasicMaterial(), 260);
const drops = new T.InstancedMesh(box(0.02, 0.55, 0.02), new T.MeshBasicMaterial({ color: 0xaac4e8, transparent: true, opacity: 0.55 }), 400);
bits.r = [...Array(260)].map(() => [rnd(), rnd(), rnd(), rnd()]);
bits.r.forEach((_, i) => bits.setColorAt(i, new T.Color([GOLD, MINT, "#ff6b6b", "#ffffff", "#7aa8ff"][i % 5])));
drops.r = [...Array(400)].map(() => [rnd(), rnd(), rnd()]);
for (const m of [bits, drops]) {
  m.frustumCulled = false;
  props.add(m);
}
function confetti(t) {
  bits.visible = true;
  bits.r.forEach((r, i) => {
    V.set((r[0] - 0.5) * 9, 7 - ((r[1] * 7 + t * 2.6) % 7.5), (r[2] - 0.6) * 7);
    bits.setMatrixAt(i, M.compose(V, Q.setFromEuler(E.set(t * 5 * r[3], r[0] * 9 + t * 4, r[1] * 6)), ONE));
  });
  bits.instanceMatrix.needsUpdate = true;
}
function rain(t) {
  drops.visible = true;
  drops.r.forEach((r, i) => drops.setMatrixAt(i, M.makeTranslation((r[0] - 0.5) * 10, 7 - ((r[1] * 7 + t * 11) % 7), (r[2] - 0.5) * 8)));
  drops.instanceMatrix.needsUpdate = true;
}

// ---------- mood of the picture ----------
const SKIES = { day: [0x8fd0f5, 1.9, 2.6, 0xfff2d8], sunset: [0xf7a873, 1.5, 2.4, 0xffc48a], night: [0x20264d, 1.0, 2.1, 0xd4dcff], gloom: [0x344a60, 0.95, 1.7, 0xb9c8ff] };
let sky = "day", excite = 0.15, shake = 0;
function light(name) {
  const [back, h, s, c] = SKIES[name];
  S.background = new T.Color(back);
  hemi.intensity = h;
  sun.intensity = s;
  sun.color.set(c);
}
const look = (x, y, z, a, b, c, fov = 42) => {
  cam.fov = fov;
  cam.updateProjectionMatrix();
  cam.position.set(x * mirror, y, z);
  cam.lookAt(a * mirror, b, c);
};
const MOODS = {
  smile: (t) => ({ m: "smile", fz: 0.1 * sin(t * 2.4), q: 0.03 * sin(t * 8) }),
  happy: (t) => ({ m: "grin", up: 0.12 * hop(t), l: 1.4 + 0.3 * sin(t * 9), r: 1.4 - 0.3 * sin(t * 9) }),
  smug: (t) => ({ m: "smile", b: -0.3, fz: 0.18, r: 1.2, fy: -0.25, q: 0.04 * sin(t * 7) }),
  worried: (t) => ({ m: "flat", b: -0.3, fy: 0.35 * sin(t * 3.2), up: 0.02 * sin(t * 6) }),
  angry: (t) => ({ m: "flat", b: 0.5, rz: 0.03 * sin(t * 34), l: 0.9, r: 0.9 }),
  shocked: (t) => ({ m: "o", b: -0.25, q: 0.12 * (1 - ease(t / 0.4)), l: 1.7, r: 1.7 }),
  sad: (t) => ({ m: "sad", b: -0.4, fx: 0.22, rz: 0.04 * sin(t * 2) }),
  bold: (t) => ({ m: t > 0.5 ? "grin" : "smile", b: 0.3, fz: 0.12 * sin(t * 2), l: 1.5 * ease(t / 0.6), r: 1.5 * ease(t / 0.6), q: 0.05 * sin(t * 9) }),
};
const mood = (name, t) => MOODS[name](t);
const row = (list, gap, pose) => list.forEach((g, i) => g.pose({ x: (i - (list.length - 1) / 2) * gap, ...pose(i) }));

// ---------- scenes ----------
// k: 0 to 1 through the line. t: seconds into it. v: which version, so repeats differ. L: the line.
const scenes = {
  talk(k, t, v, L) {
    coach.pose(mood(L.mood || "smile", t));
    const c = [[-0.9, 1.5, 5, 0], [0.6, 1.1, 4.6, 0.1], [1.7, 1.9, 5, 0], [0, 1.6, 6.4, -0.15]][v % 4];
    look(c[0], c[1], lerp(c[2], c[2] - 0.8, k), 0, 1.35 + c[3], 0);
    if (v % 4 === 3) us.slice(0, 4).forEach((u, i) => u.pose({ x: [-2, 2, -3.4, 3.4][i], z: -2.6, m: "o", fy: 0.5 * sin(t * 2 + i) }));
  },
  think(k, t, v, L) {
    const picked = (L.options || []).length && k > 0.5;
    coach.pose({ m: picked ? "grin" : "flat", b: picked ? 0.25 : -0.3, fx: picked ? 0 : -0.25, fy: picked ? 0 : 0.3 * sin(t * 2.5), r: picked ? 2.4 : 0.9, rf: picked ? 0 : -1.2 });
    const far = L.options?.length ? 2.6 : 0; // leave room for the options above
    look(0.5, 1.4, lerp(6.6, 6.2, k) + far, 0, far ? 1.86 : 1.3, 0);
  },
  scoreboard(k, t, v, L) {
    showBoard(L.score || [[spec.name]], L.note || "", L.mood === "sad" ? "#ff5b5b" : GOLD);
    look([0, 6, -5][v % 3], 7, lerp(-14, -20, k), 0, 21, -66, 40);
    excite = L.mood === "sad" ? 0.03 : 0.35;
  },
  lineup(k, t) {
    row(us.slice(0, 5), 1.75, (i) => ({ z: 1.7, ry: PI, fx: 0.25, m: "flat", up: 0.03 * sin(t * 9 + i) }));
    row(them, 1.75, (i) => ({ z: -1.1, fx: 0.2, b: 0.45, m: "flat", up: 0.03 * sin(t * 8 + i * 2) }));
    ball.at(0, 0.3, 0.5);
    look(lerp(8.6, 7.4, k), 1.9, lerp(3.4, 2.6, k), 0, 1, 0.2, 50);
  },
  run(k, t, v) {
    const z = lerp(-7, 2.5, k), x = v % 2 ? 1.2 * sin(k * 9) : 0, up = 0.35 * hop(t, 0, 13);
    us[v % 3].pose({ x, z, up, rx: 0.25, m: "grin", b: 0.3, l: 1, r: 0.9, rz: 0.12 * sin(t * 13) });
    ball.at(x + 0.95, 1.05 + up, z + 0.35);
    row(them, 1.5, (i) => ({ z: z - 2.4 - (i % 2) * 1.2, up: 0.3 * hop(t, i, 12), rx: 0.35, l: 1.9, r: 1.9, b: 0.5, m: "o" }));
    look(1.3, 1.1, 7.2, 0, 1.3, z, 52);
    shake = 0.05;
    excite = 0.6;
  },
  tackle(k, t, v) {
    const hit = 0.45, f = clamp(t / hit), d = ease((t - hit) / 0.4), z = -1;
    us[(v + 1) % 5].pose({ x: lerp(-3.5, -0.4, f) - d * 0.6, z, y: 0.6 * d + 0.9 * sin(clamp((t - hit) / 0.5) * PI), rz: 1.5 * d, m: "o", ry: 0.5, l: 1.8, r: 1.8 });
    them[v % 5].pose({ x: lerp(3.5, 0.6, f), z, rz: 0.35 * (1 - d), b: 0.5, m: d > 0.5 ? "grin" : "flat", ry: -0.5 * (1 - d), l: 1.6, r: 1.6 });
    ball.at(-0.4 + d * 2, 0.4 + abs(1.6 * sin((t - hit) * 4)) * d, 0.6, t * 9);
    look(0, 1.5, 8.6, 0, 1.3, 0, 46);
    shake = t > hit && t < hit + 0.25 ? 0.2 : 0;
  },
  crush(k, t, v) {
    const hit = 0.45, f = clamp(t / hit), d = ease((t - hit) / 0.4), z = -1;
    them[(v + 1) % 5].pose({ x: lerp(-3.5, -0.4, f) - d * 0.6, z, y: 0.6 * d + 0.9 * sin(clamp((t - hit) / 0.5) * PI), rz: 1.5 * d, m: "o", ry: 0.5, l: 1.8, r: 1.8 });
    us[v % 5].pose({ x: lerp(3.5, 0.6, f), z, rz: 0.35 * (1 - d), b: 0.4, m: "grin", ry: -0.5 * (1 - d), l: 1.6 + d, r: 1.6 + d, up: d < 1 ? 0 : 0.3 * hop(t, 0, 8) });
    ball.at(-0.4 + d * 2, 0.4 + abs(1.6 * sin((t - hit) * 4)) * d, 0.6, t * 9);
    look(0, 1.5, 8.6, 0, 1.3, 0, 46);
    shake = t > hit && t < hit + 0.25 ? 0.2 : 0;
    excite = t > hit ? 0.8 : 0.2;
  },
  catch(k, t, v) {
    const land = 0.75, f = clamp(t / land), got = t > land;
    us[(v + 4) % 7].pose({ x: 0.3, y: got ? 0 : 1.2 * sin(f * PI), z: -0.5, m: "grin", l: got ? 1 : 2.6, r: got ? 1 : 2.6, up: got ? 0.35 * hop(t - land, 0, 8) : 0 });
    them[v % 5].pose({ x: 2.2, z: -1.6, m: got ? "sad" : "flat", b: got ? -0.4 : 0.4, l: 2.2, r: 2.2 });
    if (got) ball.at(1.25, 1 + 0.35 * hop(t - land, 0, 8), 0);
    else ball.at(lerp(-5, 0.5, f), lerp(1.5, 3.2, f) + 1.2 * sin(f * PI), lerp(4, 0, f), t * 14);
    look(-0.8, 1.6, 7.4, 0.2, 1.8, 0, 46);
    excite = got ? 0.8 : 0.2;
  },
  drop(k, t, v) {
    const land = 1.1, f = clamp((t - 0.4) / (land - 0.4)), hit = t > land, d = ease((t - land) / 0.35);
    us[3].pose({ x: -1.7, z: 1.4, ry: PI * 0.8, l: t < 0.5 ? 2.6 : 0.9, m: "flat" });
    us[(v % 3) + 4].pose({ x: 1.3, z: -3.2, ry: -0.35, m: hit ? "o" : "grin", l: hit ? 0.3 : 2.4, r: hit ? 0.3 : 2.4, rx: -1.45 * d, y: 0.6 * d });
    if (!hit) ball.at(lerp(-1.9, 1.2, f), lerp(1.9, 1.6, f) + 1.5 * sin(f * PI), lerp(0.8, -2.5, f), t * 18);
    else ball.at(1.2 + (t - land) * 2.5, abs(1.7 * cos((t - land) * 5)) + 0.3, -2.3, t * 18);
    look(-0.5, 2.3, 8.4, -0.1, 1.4, -1.6, 46);
  },
  kick(k, t, v, L) {
    const f = clamp((t - 0.3) / 1.0), good = L.mood !== "sad";
    us[2].pose({ x: -0.5, z: -30, ry: PI, rx: t < 0.3 ? 0.3 : -0.35 });
    ball.at(good ? 0 : lerp(0, 4.6, f), lerp(0.4, 7, f) + 2.5 * sin(f * PI), lerp(-31, -52, f), t * 16);
    if (good && t > 1.2) us[5].pose({ x: 1.6, z: -31, m: "grin", l: 2.6, r: 2.6, up: 0.6 * hop(t, 0, 8) });
    look(1.2, 2, -24, 0, 4.4, -50, 44);
    excite = good && t > 1.2 ? 0.9 : 0.15;
  },
  herd(k, t) {
    const z = lerp(-9, 1, k);
    us.forEach((u, i) => u.pose({ x: (((i * 2) % 7) - 3) * 1.25, z: z - (i % 3) * 1.8, up: 0.4 * hop(t, i, 13), rx: 0.25, m: "grin", b: 0.35, l: 1.1 + 0.5 * sin(t * 13 + i), r: 1.1 - 0.5 * sin(t * 13 + i) }));
    look(0, 0.9, 7, 0, 1.6, z, 54);
    shake = 0.09;
    excite = 0.6;
  },
  celebrate(k, t, v) {
    us[v % 3].pose({ y: 1.3 * hop(t, 0, 5), spin: t * 7, m: "grin", l: 2.5, r: 2.5 });
    us.slice(3, 7).forEach((u, i) => u.pose({ x: [-2.2, 2.2, -3.6, 3.6][i], z: -1.4, up: 0.6 * hop(t, i, 8), l: 2.4, r: 2.4, m: "grin" }));
    them.slice(0, 2).forEach((d, i) => d.pose({ x: i ? 2.3 : -2.3, y: 0.6, z: 1.6, s: 0.8, rz: i ? 1.5 : -1.5, m: "sad", b: -0.4 }));
    confetti(t);
    look(0, 1.4, 8.2, 0, 1.9, 0, 48);
    excite = 1;
    shake = t < 0.2 ? 0.15 : 0;
  },
  team(k, t, v) {
    const clumsy = 1 + (v % 5);
    row(us, 1.55, (i) => {
      const f = i === clumsy ? ease((t - 0.75) / 0.35) : 0;
      return { z: -abs(i - 3) * 0.3, m: i === clumsy ? "o" : i % 3 === 1 ? "flat" : "smile", rz: f * -1.45, y: f * 0.75, fy: 0.2 * sin(t * 2 + i), up: 0.05 * hop(t, i, 5), r: i === 0 ? 2.2 + 0.4 * sin(t * 14) : 0.25 };
    });
    look(lerp(-1.3, 1.3, k), 1.9, 9.6, 0, 1.2, 0, 50);
  },
  player(k, t, v, L) {
    const p = { happy: { m: "grin" }, sad: { m: "sad", b: -0.4 }, angry: { m: "flat", b: 0.5 }, shocked: { m: "o" } }[L.mood] || { m: "grin" };
    us[(v + 1) % 7].pose({ ...p, fz: 0.2 * sin(t * 5), rz: 0.08 * sin(t * 7), fy: 0.25 * sin(t * 3), l: 0.4, r: 2.3 + 0.35 * sin(t * 15) });
    look([0.4, -1.6, 1.4][v % 3], 1.5, lerp(5, 4.2, k), 0, 1.3, 0);
  },
  veteran(k, t) {
    const x = lerp(-1.6, 0.1, clamp(k * 1.4));
    veteran.pose({ x, m: "flat", ry: 0.25, rx: 0.14, rz: 0.05 * sin(t * 5), up: 0.05 * hop(t, 0, 4), r: 0.35, rf: -0.7 });
    us[4].pose({ x: 2.4, z: -1.6, ry: -0.6, m: "o" });
    look(0.2, 1.7, lerp(5.8, 4.6, k), lerp(-0.6, 0.1, k), 1.15, 0);
  },
  rookie(k, t, v) {
    us[(v + 6) % 7].pose({ x: 0.7, s: 0.62, m: "grin", up: 0.35 * hop(t, 0, 10), l: 1.6 + 0.5 * sin(t * 12), r: 1.6 - 0.5 * sin(t * 12) });
    us[1].pose({ x: -1, z: -0.6, s: 1.25, m: "flat", fx: 0.3, fy: 0.5 });
    look(0.3, 1.1, lerp(6, 5.2, k), 0, 1.15, 0);
  },
  signing(k, t, v) {
    const x = lerp(3.6, 0.88, ease(t / 0.6)), near = t > 0.6;
    coach.pose({ x: -0.88, ry: 0.45, m: "grin", r: near ? 1.2 + 0.2 * sin(t * 14) : 0.4, rf: -0.6 });
    us[(v + 2) % 7].pose({ x, ry: -0.55, m: "grin", up: near ? 0 : 0.2 * hop(t, 0, 12), l: near ? 1.2 + 0.2 * sin(t * 14) : 0.4, lf: -0.6 });
    paper.at(0, 0.55 + 0.05 * sin(t * 14), 1, -0.1, 0, 0.06 * sin(t * 5));
    look(0, 1.6, lerp(8.8, 8, k), 0, 1.3, 0);
  },
  trade(k, t, v) {
    const f = ease((t - 0.35) / 0.8);
    us[(v + 2) % 7].pose({ x: lerp(-1.05, 1.05, f), z: 0.7, m: f < 0.5 ? "o" : "sad", b: -0.3, up: 0.25 * hop(t, 0, 11) * (f < 1) });
    them[v % 5].pose({ x: lerp(1.05, -1.05, f), z: -0.7, m: f < 0.5 ? "o" : "grin", up: 0.25 * hop(t, 1, 11) * (f < 1) });
    arrows[0].at(0, 2.75 + 0.05 * sin(t * 7), 0);
    arrows[1].at(0, 3.25 - 0.05 * sin(t * 7), 0, 0, 0, PI);
    look(0, 1.9, lerp(9.8, 9, k), 0, 1.7, 0);
  },
  goodbye(k, t, v) {
    const x = lerp(0, 1.5, ease((k - 0.25) / 1.1));
    us[(v + 3) % 7].pose({ x, ry: 0.7 * clamp(k * 3), m: "sad", b: -0.4, up: 0.08 * hop(t, 0, 7), l: k < 0.5 ? 2.2 + 0.4 * sin(t * 13) : 0.3 });
    suitcase.at(x + 0.95, 0.42 + 0.08 * hop(t, 0, 7), 0.3);
    coach.pose({ x: -1.25, z: -1.4, ry: 0.4, m: "flat", r: 2 + 0.4 * sin(t * 11) });
    look(0.2, 1.7, 9.2, 0.2, 1.35, 0);
  },
  draft(k, t, v) {
    podium.at(-0.85, 0, 0.6);
    coach.pose({ x: -0.85, y: 0.55, z: -0.4, m: "grin", r: 1.9, up: 0.08 * hop(t) });
    us[(v + 5) % 7].pose({ x: lerp(4, 0.95, ease(t / 0.7)), z: 0, m: "grin", l: 2.3, r: 2.3, up: 0.3 * hop(t, 0, 9) });
    if (t > 0.7) confetti(t);
    look(0, 1.8, lerp(9.2, 8.5, k), 0, 1.5, 0);
    excite = 0.5;
  },
  money(k, t, v, L) {
    if (L.mood === "sad") {
      const f = clamp(k * 1.5);
      coach.pose({ m: "flat", b: -0.4, fx: lerp(-0.25, 0.25, f), l: 0.9, r: 0.9 });
      bills[0].at(0.9 * sin(t * 2.5), lerp(4, 0.5, f), 1.3, 0.5 * sin(t * 3), 0, 0.4 * sin(t * 2.5));
      look(0, 1.6, 5.4, 0, 1.5, 0);
      return;
    }
    coach.pose({ m: "grin", l: 2.4 + 0.3 * sin(t * 12), r: 2.4 - 0.3 * sin(t * 12), up: 0.15 * hop(t) });
    bills.forEach((b, i) => b.at((b.r[0] - 0.5) * 5, 5.2 - ((b.r[1] * 5 + t * 2) % 5.2), (b.r[2] - 0.6) * 2.4 - (b.r[2] > 0.6 ? 0 : 0.8), t * 3 + i, i, t * 2 + i));
    look(0, 1.6, 5.4, 0, 1.5, 0);
  },
  broke(k, t) {
    coach.pose({ m: "sad", b: -0.45, l: 1.3, r: 1.3, fx: 0.15 });
    moths.forEach((m, i) => m.at(0.85 * sin(t * (1.5 + i * 0.4) + i * 2), 1.4 + 0.5 * i + 0.25 * sin(t * 5 + i), 1, 0, 0.9 * sin(t * 30 + i)));
    look(0, 1.5, lerp(5.2, 5.8, k), 0, 1.4, 0);
  },
  practice(k, t, v) {
    const f = clamp(t / 0.6), d = ease((t - 0.6) / 0.4);
    us[(v + 1) % 7].pose({ x: lerp(-4, -0.35, f), y: 0.6 * d, rz: -1.2 * d, m: d ? "o" : "grin", b: 0.3, up: 0.3 * hop(t, 0, 12) * (1 - d) });
    dummy.at(0.8, 0, 0, 0, 0, -0.25 * d + 0.1 * sin(t * 20) * (1 - clamp((t - 0.6) / 0.6)) * (t > 0.6));
    coach.pose({ x: 2.9, z: -1.4, ry: -0.6, m: "flat", b: -0.3 });
    look(0.4, 1.6, 7.6, 0.4, 1.2, 0);
    excite = 0;
  },
  injury(k, t, v, L) {
    (L.scene === "injury" ? us[(v + 2) % 7] : them[v % 5]).pose({ x: 0.9, y: 0.75, rz: 1.5, m: "o", b: -0.35, l: 0.8, r: 0.5 + 0.3 * sin(t * 6) });
    stars.forEach((s, i) => s.at(-0.95 + 0.9 * cos(t * 4 + i * 1.26), 1.8 + 0.1 * sin(t * 6 + i), 0.75 * sin(t * 4 + i * 1.26), t * 3, t * 4));
    medic.at(1.25, 0, 1);
    referee.pose({ x: 1.2, z: -2, ry: -0.3, m: "o", b: -0.3 });
    look(0, 2.2, lerp(7.8, 7.2, k), 0, 1.2, 0);
    excite = 0.02;
  },
  rival_injury: (...a) => scenes.injury(...a),
  flag(k, t) {
    referee.pose({ m: "o", b: 0.45, l: 2.6, r: 2.6, up: 0.1 * hop(t, 0, 8) });
    us[1].pose({ x: -1.7, z: -2.4, m: "o", l: 1.7, r: 1.7, ry: 0.5 });
    them[1].pose({ x: 1.7, z: -2.4, m: "grin", ry: -0.5 });
    look(0.4, 1.5, lerp(7.2, 6.4, k), 0, 1.4, 0);
  },
  rivals(k, t) {
    light("gloom");
    them.forEach((p, i) => p.pose({ x: [0, -2.1, 2.1, -4, 4][i], z: lerp(-6, -1.5, k) - [0, 1, 1, 2, 2][i], s: 1.45, b: 0.5, m: "flat", up: 0.1 * hop(t, i, 5), rz: 0.06 * sin(t * 5 + i) }));
    look(0, 0.8, 7, 0, 2.2, -2, 48);
    excite = 0.1;
  },
  rival(k, t, v) {
    light("gloom");
    them[v % 5].pose({ s: 1.5, b: 0.6, m: v % 2 ? "grin" : "flat" });
    look(0, 1.9, lerp(8, 5, ease(k * 2)), 0, 1.9, 0);
    shake = 0.04;
  },
  win(k, t) {
    coach.pose({ y: 1.1 + 0.5 * hop(t, 0, 6), m: "grin", l: 2.6, r: 2.6, fz: 0.15 * sin(t * 8) });
    row(us, 1.15, (i) => ({ z: -0.3 - abs(i - 3) * 0.4 - (i === 3 ? 1 : 0), up: 0.5 * hop(t, i, 7), l: 2.5, r: 2.5, m: "grin" }));
    confetti(t + 1);
    look(0, 1.6, 8.4, 0, 2.3, 0, 48);
    excite = 1;
  },
  lose(k, t, v) {
    light("gloom");
    rain(t);
    if (v % 2) {
      row(us.slice(0, 5), 1.5, (i) => ({ z: -abs(i - 2) * 0.4, m: "sad", b: -0.4, fx: 0.35, rz: 0.05 * sin(t * 2 + i) }));
      look(lerp(-0.6, 0.6, k), 1.9, 8, 0, 1.3, 0);
    } else {
      const f = ease((t - 0.05) / 0.3);
      coach.pose({ m: "sad", b: -0.4, rz: 1.5 * f, y: 0.75 * f, x: 0.9 * f, fy: 0.3 });
      look(0, 2.2, lerp(5, 5.8, k), 0, 0.8, 0);
    }
    excite = 0;
  },
  trophy(k, t) {
    coach.pose({ m: "grin", l: 2.7, r: 2.7, up: 0.3 * hop(t, 0, 7) });
    trophy.at(0, 2.35 + 0.3 * hop(t, 0, 7), 0.1, 0, t * 2);
    us.slice(0, 4).forEach((u, i) => u.pose({ x: [-1.9, 1.9, -3.3, 3.3][i], z: -1.4, m: "grin", l: 2.5, r: 2.5, up: 0.5 * hop(t, i, 8) }));
    confetti(t + 1);
    look(0, 1.5, lerp(8.4, 7.6, k), 0, 1.75, 0, 46);
    excite = 1;
  },
  rival_trophy(k, t, v) {
    them[v % 5].pose({ m: "grin", l: 2.7, r: 2.7, up: 0.3 * hop(t, 0, 7) });
    trophy.at(0, 2.45 + 0.3 * hop(t, 0, 7), 0.1, 0, t * 2);
    [1, 2].forEach((n, i) => them[(v + n) % 5].pose({ x: i ? 3.3 : -3.3, z: -1.6, m: "grin", l: 2.5, r: 2.5, up: 0.5 * hop(t, i, 8) }));
    coach.pose({ x: 1.4, z: 0.9, s: 0.72, ry: -0.5, m: "sad", b: -0.45, l: 0.3, r: 0.3 });
    confetti(t + 1);
    look(0.3, 1.5, lerp(8.6, 7.9, k), 0.25, 1.75, 0, 46);
    excite = 0.5;
  },
  warning(k, t) {
    light("gloom");
    coach.pose({ m: "o", b: -0.45, fx: -0.15, l: 1.3, r: 1.3, rz: 0.03 * sin(t * 40) });
    caution.at(0, 3 - 0.5 * ease(t / 0.3), 0.4, 0, 0, 0.05 * sin(t * 4));
    look(0, 1.7, lerp(6.6, 6, k), 0, 1.6, 0);
    shake = t < 0.3 ? 0.1 : 0;
    excite = 0;
  },
  fired(k, t) {
    light("gloom");
    coach.pose({ m: "sad", b: -0.45, fx: 0.2, l: 0.9 });
    pink.at(0, 3 - 0.5 * ease(t / 0.3), 0.4, 0, 0, 0.05 * sin(t * 4));
    suitcase.at(1.25, 0.28, 0.4);
    look(0, 1.7, lerp(6.6, 6, k), 0, 1.6, 0);
    excite = 0;
  },
};

// ---------- words on top ----------
function rounded(x, y, w, h, r) {
  g2.beginPath();
  g2.roundRect(x, y, w, h, r);
}
function outlined(text, x, y, fill, width) {
  g2.lineJoin = "round";
  g2.lineWidth = width;
  g2.strokeStyle = INK;
  g2.strokeText(text, x, y + width / 5);
  g2.fillStyle = fill;
  g2.fillText(text, x, y);
}
function captions(t, L) {
  // One or two words at a time, swapped as the voice says them.
  let current = null, group = [];
  const flush = () => {
    if (group.length && group[0].t <= t + 0.03) current = group;
    group = [];
  };
  for (const w of L.words) {
    const joined = [...group, w].map((x) => x.w).join(" ");
    if (group.length && (group.length > 1 || joined.length > 13 || /[.,!?:;]$/.test(group.at(-1).w))) flush();
    group.push(w);
  }
  flush();
  if (!current) return;
  const shown = current.map((w) => w.w.replace(/[.,:;]$/, "").toUpperCase());
  g2.save();
  g2.translate(W / 2, H * 0.665);
  g2.font = "900 78px Inter";
  g2.textAlign = "left";
  g2.textBaseline = "middle";
  const wide = g2.measureText(shown.join(" ")).width;
  const size = lerp(0.6, 1, ease((t + 0.03 - current[0].t) / 0.12)) * min(1, 640 / wide);
  g2.scale(size, size);
  let x = -wide / 2;
  shown.forEach((word, i) => {
    outlined(word, x, 0, current[i].hot ? GOLD : "#fff", 20);
    x += g2.measureText(word + " ").width;
  });
  g2.restore();
}
function label(text) {
  g2.save();
  g2.translate(W / 2, H * 0.165);
  g2.rotate(-0.045);
  g2.font = "54px Anton";
  g2.textAlign = "center";
  g2.textBaseline = "middle";
  const full = g2.measureText(text).width + 56, s = min(1, 640 / full);
  g2.scale(s, s);
  g2.fillStyle = INK;
  rounded(-full / 2 - 3, -42, full + 12, 94, 14);
  g2.fill();
  g2.fillStyle = MINT;
  rounded(-full / 2, -45, full, 86, 12);
  g2.fill();
  g2.lineWidth = 5;
  g2.strokeStyle = INK;
  g2.stroke();
  g2.fillStyle = INK;
  g2.fillText(text, 0, 2);
  g2.restore();
}
function options(list, k, t) {
  list.forEach(({ label: text, chosen }, i) => {
    const show = ease((t - i * 0.18) / 0.2), picked = k > 0.5 && chosen;
    if (show <= 0) return;
    g2.save();
    g2.globalAlpha = show * (k > 0.5 && !chosen ? 0.6 : 1);
    g2.translate(W / 2 + (1 - show) * 200, H * 0.245 + i * 92);
    if (picked) g2.scale(1.05, 1.05);
    g2.fillStyle = picked ? MINT : "#f4f3ee";
    rounded(-300, -38, 600, 76, 16);
    g2.fill();
    g2.lineWidth = 5;
    g2.strokeStyle = INK;
    g2.stroke();
    g2.fillStyle = INK;
    g2.textAlign = "center";
    g2.textBaseline = "middle";
    fitText(g2, text, 0, 2, 38, 556);
    g2.restore();
  });
}

// ---------- what Python calls ----------
let spec = null;
const paintTeam = (m, h, tr, colors) => {
  m.color.set(colors[0]);
  h.color.set(colors[0]);
  tr.color.set(colors[1]);
};
function draw(L, t) {
  cast.forEach((g) => (g.visible = false));
  props.children.forEach((g) => (g.visible = false));
  mirror = L.version % 2 ? -1 : 1;
  excite = 0.15;
  shake = 0;
  light(spec.sky);
  showBoard([[spec.name]]);
  paintTeam(themMain, themHat, themTrim, L.rival);
  themSkin.color.set(L.rival[0]).lerp(new T.Color(WHITE), 0.72);
  scenes[L.scene](t / L.dur, t, L.version >> 1, L);
  const now = L.start + t;
  cam.position.x += shake * sin(now * 71);
  cam.position.y += shake * sin(now * 93);
  seats.forEach((s, i) => {
    M.makeRotationY(s.angle);
    crowd.setMatrixAt(i, M.setPosition(s.p.x, s.p.y + excite * abs(sin(now * 7 + s.beat)), s.p.z));
  });
  crowd.instanceMatrix.needsUpdate = true;
  R.render(S, cam);
  g2.drawImage(R.domElement, 0, 0, W, H);
}
window.setup = (s) => {
  spec = s;
  paintTeam(usMain, usHat, usTrim, s.colors);
  wall.color.set(s.colors[0]).multiplyScalar(0.45);
  const shirts = [s.colors[0], s.colors[1], WHITE, s.colors[0], s.colors[1], "#d9d5ca"].map((c) => new T.Color(c));
  seats.forEach((seat, i) => crowd.setColorAt(i, shirts[seat.shirt]));
  crowd.instanceColor.needsUpdate = true;
};
window.frame = (time) => {
  let L = spec.lines[0];
  for (const l of spec.lines) if (l.start <= time + 1e-6) L = l;
  const t = time - L.start;
  draw(L, t);
  if (L.scene === "think" && L.options?.length) options(L.options, t / L.dur, t);
  if (L.label && t > min(0.35, L.dur * 0.25)) label(L.label);
  captions(time, L);
  return out.toDataURL("image/jpeg", 0.93);
};
// A picture without words, for thumbnails.
window.still = (k) => {
  draw(spec.thumb, spec.thumb.dur * k);
  return out.toDataURL("image/jpeg", 0.95);
};
// The coach alone on a clear background, for the corner of full videos.
window.sprite = (name, t, size) => {
  cast.forEach((g) => (g.visible = false));
  props.children.forEach((g) => (g.visible = false));
  world.visible = false;
  mirror = 1;
  light("day");
  S.background = null;
  R.setPixelRatio(1);
  R.setSize(size, size);
  cam.aspect = 1;
  coach.pose(mood(name, t));
  look(0, 1.5, 5.4, 0, 1.1, 0, 34);
  R.render(S, cam);
  return R.domElement.toDataURL("image/png");
};
window.sceneNames = Object.keys(scenes);
window.moodNames = Object.keys(MOODS);
window.staged = true;
