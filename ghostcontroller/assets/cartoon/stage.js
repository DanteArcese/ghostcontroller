// The cartoon: a stadium, ghosts, and one function per scene.
//
// Python calls setup(spec) once, then frame(seconds) for every frame. Everything is worked
// out from the time alone, so any frame can be drawn on its own, in any order.
//
// To add a scene: write it in `scenes` below and describe it in SCENES in script.py.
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
// One stadium; the floor and what stands on it change with the sport (spec.sport).
const world = new T.Group();
S.add(world);
const venues = { football: new T.Group(), basketball: new T.Group(), baseball: new T.Group(), hockey: new T.Group(), chess: new T.Group(), pokemon: new T.Group() };
for (const v of Object.values(venues)) world.add(v);
let sport = "football";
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
mesh(new T.PlaneGeometry(50, 100), new T.MeshStandardMaterial({ map: turf, roughness: 1 }), [0, 0, 0], venues.football, false).rotation.x = -PI / 2;
const groundMat = mat(0x1d5c28);
mesh(new T.PlaneGeometry(300, 300), groundMat, [0, -0.05, 0], world, false).rotation.x = -PI / 2;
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
  mesh(new T.CylinderGeometry(0.16, 0.16, 3.2), yellow, [0, 1.6, z], venues.football);
  mesh(box(6, 0.22, 0.22), yellow, [0, 3.2, z], venues.football);
  for (const x of [-3, 3]) mesh(new T.CylinderGeometry(0.11, 0.11, 8), yellow, [x, 7.2, z], venues.football);
}

// Basketball: a court along z, hoops at both ends. The far rim is where dunks and shots go.
const RIM = { y: 3.05, z: -12.72 };
const court = canvasTexture(1024, 1920, (g, w, h) => {
  const u = w / 16; // pixels per unit; the court is 16 by 30
  for (let i = 0; i < 32; i++) {
    g.fillStyle = ["#d9a864", "#cf9c58", "#d4a25e", "#c99552"][i % 4];
    g.fillRect((i * w) / 32, 0, w / 32 + 1, h);
  }
  g.strokeStyle = WHITE;
  g.lineWidth = 8;
  g.strokeRect(0.65 * u, 0.65 * u, w - 1.3 * u, h - 1.3 * u);
  g.beginPath();
  g.moveTo(0.65 * u, h / 2);
  g.lineTo(w - 0.65 * u, h / 2);
  g.stroke();
  g.beginPath();
  g.arc(w / 2, h / 2, 1.8 * u, 0, PI * 2);
  g.stroke();
  for (const end of [0, 1]) {
    const y = end ? h - 0.65 * u : 0.65 * u, dir = end ? -1 : 1;
    g.fillStyle = "#7a2f2f";
    g.fillRect(w / 2 - 2.45 * u, end ? y - 5.8 * u : y, 4.9 * u, 5.8 * u);
    g.strokeRect(w / 2 - 2.45 * u, end ? y - 5.8 * u : y, 4.9 * u, 5.8 * u);
    g.beginPath();
    g.arc(w / 2, y + dir * 5.8 * u, 1.8 * u, 0, PI * 2);
    g.stroke();
    g.beginPath();
    g.arc(w / 2, y + dir * 1.6 * u, 6.75 * u, end ? PI + 0.2 : 0.2, end ? -0.2 : PI - 0.2);
    g.stroke();
  }
});
mesh(new T.PlaneGeometry(16, 30), new T.MeshStandardMaterial({ map: court, roughness: 0.45 }), [0, 0.005, 0], venues.basketball, false).rotation.x = -PI / 2;
function hoopModel(parent) {
  const g = new T.Group(), steel = mat(0x3a3f4e, { metalness: 0.4, roughness: 0.4 });
  parent.add(g);
  mesh(box(0.25, 3.7, 0.25), steel, [0, 1.85, -1.6], g);
  mesh(box(0.2, 0.2, 1.6), steel, [0, 3.55, -0.8], g);
  mesh(box(1.8, 1.05, 0.06), new T.MeshStandardMaterial({ color: 0xffffff, transparent: true, opacity: 0.75, roughness: 0.2 }), [0, 3.4, 0], g);
  mesh(box(0.6, 0.45, 0.07), new T.MeshBasicMaterial({ color: 0xd63b3b, wireframe: true }), [0, 3.25, 0.01], g, false);
  mesh(new T.TorusGeometry(0.23, 0.025, 8, 28), mat(0xff6a1f), [0, RIM.y, 0.38], g).rotation.x = PI / 2;
  mesh(new T.CylinderGeometry(0.23, 0.15, 0.45, 14, 3, true), new T.MeshBasicMaterial({ color: 0xffffff, wireframe: true }), [0, RIM.y - 0.24, 0.38], g, false);
  return g;
}
const farHoop = hoopModel(venues.basketball);
farHoop.position.z = RIM.z - 0.38;
hoopModel(venues.basketball).position.z = -RIM.z + 0.38;
venues.basketball.children.at(-1).rotation.y = PI;

// Baseball: home plate at the middle, the pitcher's mound towards the far stand.
const MOUND = -12, BASE = 24;
const diamond = canvasTexture(2048, 2048, (g, w, h) => {
  const u = w / 80, X = (x) => w / 2 + x * u, Y = (z) => (z + 72) * u; // 80 by 80, from z = -72 to 8
  for (let i = 0; i < 16; i++) {
    g.fillStyle = i % 2 ? "#2f9a3c" : "#2a8e37";
    g.fillRect(0, (i * h) / 16, w, h / 16 + 1);
  }
  const d = BASE / Math.SQRT2, dirt = "#b9814f";
  g.fillStyle = dirt;
  g.beginPath();
  g.arc(X(0), Y(MOUND), 22 * u, 0, PI * 2);
  g.fill();
  g.fillStyle = "#2f9a3c";
  g.beginPath();
  const inset = 2.2;
  g.moveTo(X(0), Y(-inset * 1.4));
  g.lineTo(X(d - inset), Y(-d));
  g.lineTo(X(0), Y(-2 * d + inset * 1.4));
  g.lineTo(X(-d + inset), Y(-d));
  g.closePath();
  g.fill();
  g.fillStyle = dirt;
  for (const [x, z, r] of [[0, 0, 3.6], [0, MOUND, 2.6], [d, -d, 1.6], [0, -2 * d, 1.6], [-d, -d, 1.6]]) {
    g.beginPath();
    g.arc(X(x), Y(z), r * u, 0, PI * 2);
    g.fill();
  }
  g.strokeStyle = g.fillStyle = WHITE;
  g.lineWidth = 7;
  for (const s of [-1, 1]) {
    g.beginPath();
    g.moveTo(X(0), Y(0));
    g.lineTo(X(s * 72), Y(-72));
    g.stroke();
  }
  for (const [x, z] of [[d, -d], [0, -2 * d], [-d, -d]]) g.fillRect(X(x) - 0.45 * u, Y(z) - 0.45 * u, 0.9 * u, 0.9 * u);
  g.beginPath();
  g.moveTo(X(-0.45), Y(-0.45));
  g.lineTo(X(0.45), Y(-0.45));
  g.lineTo(X(0.45), Y(0));
  g.lineTo(X(0), Y(0.45));
  g.lineTo(X(-0.45), Y(0));
  g.closePath();
  g.fill();
  g.lineWidth = 5;
  for (const s of [-1, 1]) g.strokeRect(X(s * 1.05 - 0.6), Y(-1.2), 1.2 * u, 2.4 * u);
  g.fillRect(X(-0.5), Y(MOUND) - 0.12 * u, u, 0.24 * u);
});
mesh(new T.PlaneGeometry(80, 80), new T.MeshStandardMaterial({ map: diamond, roughness: 1 }), [0, 0.005, -32], venues.baseball, false).rotation.x = -PI / 2;
mesh(new T.CylinderGeometry(2.4, 2.8, 0.25, 32), mat(0xb9814f, { roughness: 1 }), [0, 0, MOUND], venues.baseball, false);
mesh(box(80, 2.6, 0.5), mat(0x1f5a32), [0, 1.3, -53], venues.baseball, false);

// Hockey: ice along z with boards around it and a goal at each end.
const NET = -26.5;
const ice = canvasTexture(1040, 2400, (g, w, h) => {
  const u = w / 26, Y = (z) => (z + 30) * u; // 26 by 60
  g.fillStyle = "#eef5fb";
  g.fillRect(0, 0, w, h);
  g.fillStyle = "#d63b3b";
  g.fillRect(0, Y(0) - 0.15 * u, w, 0.3 * u);
  for (const z of [NET, -NET]) g.fillRect(0, Y(z) - 0.05 * u, w, 0.1 * u);
  g.fillStyle = "#2754c5";
  for (const z of [-9, 9]) g.fillRect(0, Y(z) - 0.15 * u, w, 0.3 * u);
  g.lineWidth = 0.1 * u;
  g.strokeStyle = "#2754c5";
  g.beginPath();
  g.arc(w / 2, Y(0), 4.5 * u, 0, PI * 2);
  g.stroke();
  g.strokeStyle = g.fillStyle = "#d63b3b";
  for (const z of [-20.5, 20.5])
    for (const x of [-6.7, 6.7]) {
      g.beginPath();
      g.arc(w / 2 + x * u, Y(z), 4.5 * u, 0, PI * 2);
      g.stroke();
      g.beginPath();
      g.arc(w / 2 + x * u, Y(z), 0.3 * u, 0, PI * 2);
      g.fill();
    }
  g.fillStyle = "rgba(120,170,230,0.55)";
  for (const z of [NET, -NET]) {
    g.beginPath();
    g.arc(w / 2, Y(z), 1.8 * u, z < 0 ? 0 : PI, z < 0 ? PI : 0);
    g.fill();
  }
});
mesh(new T.PlaneGeometry(26, 60), new T.MeshStandardMaterial({ map: ice, roughness: 0.15, metalness: 0.05 }), [0, 0.005, 0], venues.hockey, false).rotation.x = -PI / 2;
{
  const boards = mat(0xf4f3ee), kick = mat(0xffd02e), glass = new T.MeshStandardMaterial({ color: 0xcfe6ff, transparent: true, opacity: 0.18, roughness: 0.1 });
  for (const [w, d, x, z] of [[0.3, 60, -13, 0], [0.3, 60, 13, 0], [26, 0.3, 0, -30], [26, 0.3, 0, 30]]) {
    mesh(box(w, 1.1, d), boards, [x, 0.55, z], venues.hockey, false);
    mesh(box(w + 0.02, 0.2, d + 0.02), kick, [x, 0.1, z], venues.hockey, false);
    mesh(box(w, 1.8, d), glass, [x, 2, z], venues.hockey, false);
  }
}
function goalModel(parent) {
  const g = new T.Group(), red = mat(0xd63b3b), net = new T.MeshBasicMaterial({ color: 0xffffff, wireframe: true, transparent: true, opacity: 0.8 });
  parent.add(g);
  for (const x of [-0.92, 0.92]) mesh(new T.CylinderGeometry(0.05, 0.05, 1.22), red, [x, 0.61, 0], g);
  mesh(new T.CylinderGeometry(0.05, 0.05, 1.9), red, [0, 1.22, 0], g).rotation.z = PI / 2;
  mesh(box(1.84, 1.22, 1.0, 8, 5, 4), net, [0, 0.61, -0.5], g, false);
  return g;
}
goalModel(venues.hockey).position.z = NET;
goalModel(venues.hockey).position.z = -NET;
venues.hockey.children.at(-1).rotation.y = PI;
const lampMat = new T.MeshStandardMaterial({ color: 0x7a1010, emissive: 0xff2a2a, emissiveIntensity: 0 });
mesh(ball3(0.28), lampMat, [0, 3.3, NET - 3.6], venues.hockey);

// Chess: a giant board with one square for each ghost. Its far edge is the rivals' home row,
// where their pieces wait; a few of ours have already moved up. Files run a to h from the left.
const SQUARE = 2.6;
const fileX = (f) => (f - 3.5) * SQUARE; // 0 is the a-file
const rankZ = (r) => 2.5 - r * SQUARE; // 0 is our home row, 7 is theirs
const chessboard = canvasTexture(2048, 2048, (g, w, h) => {
  const u = w / 10; // eight squares and a border one square wide
  g.fillStyle = "#3b2114";
  g.fillRect(0, 0, w, h);
  g.strokeStyle = "#d9a441";
  g.lineWidth = 0.07 * u;
  g.strokeRect(0.9 * u, 0.9 * u, 8.2 * u, 8.2 * u);
  g.strokeRect(0.15 * u, 0.15 * u, 9.7 * u, 9.7 * u);
  for (let r = 0; r < 8; r++)
    for (let f = 0; f < 8; f++) {
      g.fillStyle = (r + f) % 2 ? "#efdcb4" : "#6f3f20"; // a1 is dark
      g.fillRect((1 + f) * u, (8 - r) * u, u + 1, u + 1);
    }
  g.fillStyle = "#e8b95a";
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.font = `${0.5 * u}px Anton`;
  for (let i = 0; i < 8; i++) {
    for (const y of [0.52, 9.52]) g.fillText("ABCDEFGH"[i], (1.5 + i) * u, y * u);
    for (const x of [0.5, 9.5]) g.fillText(String(i + 1), x * u, (8.52 - i) * u);
  }
});
mesh(new T.PlaneGeometry(10 * SQUARE, 10 * SQUARE), new T.MeshStandardMaterial({ map: chessboard, roughness: 0.4 }), [0, 0.005, (rankZ(0) + rankZ(7)) / 2], venues.chess, false).rotation.x = -PI / 2;
const lathe = (...points) => new T.LatheGeometry(points.map((p) => new T.Vector2(...p)), 36);
const horseHead = (() => {
  const s = new T.Shape();
  s.moveTo(-0.5, 0);
  s.lineTo(0.45, 0);
  s.quadraticCurveTo(0.42, 0.35, 0.18, 0.62);
  s.quadraticCurveTo(0.4, 0.66, 0.62, 0.5);
  s.quadraticCurveTo(0.92, 0.5, 0.86, 0.78);
  s.lineTo(0.42, 1.2);
  s.lineTo(0.22, 1.3);
  s.lineTo(0.1, 1.62);
  s.lineTo(-0.06, 1.34);
  s.quadraticCurveTo(-0.7, 1.1, -0.5, 0);
  return new T.ExtrudeGeometry(s, { depth: 0.3, bevelEnabled: true, bevelThickness: 0.08, bevelSize: 0.06, bevelSegments: 3, curveSegments: 10 }).translate(0, 0, -0.15).rotateY(-PI / 2);
})();
// The part that tells a piece apart. It tops the big pieces, and the ghosts wear it as a hat.
const TOPS = {
  pawn(g, main, trim) {
    mesh(new T.CylinderGeometry(0.42, 0.5, 0.12, 32), trim, [0, 0.06, 0], g);
    mesh(ball3(0.4, 28, 20), main, [0, 0.46, 0], g);
  },
  rook(g, main, trim) {
    mesh(new T.CylinderGeometry(0.52, 0.52, 0.12, 32), trim, [0, 0.06, 0], g);
    mesh(new T.CylinderGeometry(0.62, 0.5, 0.42, 32), main, [0, 0.33, 0], g);
    for (let i = 0; i < 6; i++) {
      const a = (i * PI) / 3;
      mesh(box(0.34, 0.26, 0.2), main, [0.5 * sin(a), 0.65, 0.5 * cos(a)], g).rotation.y = a;
    }
  },
  knight(g, main, trim) {
    mesh(new T.CylinderGeometry(0.52, 0.55, 0.12, 32), trim, [0, 0.06, 0], g);
    mesh(horseHead, main, [0, 0.08, 0], g);
    for (const x of [-0.24, 0.24]) mesh(ball3(0.07, 12, 8), black, [x, 1.1, 0.3], g, false);
  },
  bishop(g, main, trim) {
    mesh(new T.CylinderGeometry(0.42, 0.5, 0.12, 32), trim, [0, 0.06, 0], g);
    mesh(lathe([0.3, 0.1], [0.44, 0.3], [0.45, 0.5], [0.34, 0.8], [0.14, 1.06], [0, 1.12]), main, null, g);
    mesh(ball3(0.12, 16, 12), trim, [0, 1.18, 0], g);
    mesh(box(0.07, 0.42, 0.3), black, [0.16, 0.74, 0.27], g, false).rotation.z = -0.55;
  },
  queen(g, main, trim) {
    mesh(new T.CylinderGeometry(0.48, 0.52, 0.12, 32), trim, [0, 0.06, 0], g);
    mesh(lathe([0.42, 0.1], [0.46, 0.35], [0.66, 0.72], [0.5, 0.66], [0, 0.9]), main, null, g);
    for (let i = 0; i < 8; i++) mesh(ball3(0.11, 12, 10), trim, [0.62 * sin((i * PI) / 4), 0.78, 0.62 * cos((i * PI) / 4)], g);
    mesh(ball3(0.15, 16, 12), trim, [0, 1, 0], g);
  },
  king(g, main, trim) {
    mesh(new T.CylinderGeometry(0.48, 0.52, 0.12, 32), trim, [0, 0.06, 0], g);
    mesh(lathe([0.42, 0.1], [0.46, 0.35], [0.62, 0.7], [0.5, 0.82], [0, 0.95]), main, null, g);
    mesh(box(0.14, 0.62, 0.14), trim, [0, 1.2, 0], g);
    mesh(box(0.44, 0.14, 0.14), trim, [0, 1.26, 0], g);
  },
};
const STEMS = { pawn: 1.35, rook: 1.6, knight: 1.1, bishop: 1.9, queen: 2.4, king: 2.6 };
const PIECE = 1.1; // how much bigger than a ghost's hat
function piece(kind, main, trim, parent) {
  const g = new T.Group(), body = new T.Group(), top = new T.Group(), h = STEMS[kind];
  parent.add(g);
  g.add(body);
  body.scale.setScalar(PIECE);
  mesh(lathe([0.86, 0], [0.88, 0.16], [0.74, 0.3], [0.62, 0.46], [0.36, 0.75], [0.3, h - 0.25], [0.46, h]), main, null, body);
  mesh(new T.CylinderGeometry(0.76, 0.8, 0.1, 36), trim, [0, 0.27, 0], body);
  top.position.y = h;
  body.add(top);
  TOPS[kind](top, main, trim);
  return g;
}
const HOME_ROW = ["rook", "knight", "bishop", "queen", "king", "bishop", "knight", "rook"];
const army = [];
HOME_ROW.forEach((kind, f) => {
  for (const [k, r] of [[kind, 7], ["pawn", 6]]) {
    const p = piece(k, themMain, themTrim, venues.chess);
    p.position.set(fileX(f), 0, rankZ(r));
    army.push(p);
  }
});
for (const [kind, f, r] of [["knight", 6, 4], ["bishop", 1, 3], ["pawn", 0, 1], ["rook", 7, 2], ["pawn", 1, 4], ["pawn", 7, 3]]) {
  const p = piece(kind, usMain, usTrim, venues.chess);
  p.position.set(fileX(f), 0, rankZ(r));
  p.rotation.y = PI;
}
// Pokémon: a battle court cut into a meadow, with tall grass, trees and boulders around it.
const TYPES = {
  normal: 0xcdbb95, fire: 0xf2803a, water: 0x4f94ea, grass: 0x62bd56, electric: 0xf7cf3c, ice: 0x9fe0e6, fighting: 0xc4513f, poison: 0xa764bd, ground: 0xd6b365,
  flying: 0x9fb2f2, psychic: 0xf4719a, bug: 0xa6b932, rock: 0xb09a62, ghost: 0x7a66a6, dragon: 0x6f5be0, dark: 0x5d5062, steel: 0xb4bccb,
}; // prettier-ignore
const meadow = canvasTexture(1024, 1024, (g, w) => {
  const u = w / 40, line = (width) => ((g.lineWidth = width * u), g.stroke()); // 40 by 40
  for (let i = 0; i < 1600; i++) {
    g.fillStyle = ["#5fae4c", "#58a546", "#66b653", "#549f43"][i % 4];
    g.fillRect((i % 40) * u, Math.floor(i / 40) * u, u + 1, u + 1);
  }
  g.fillStyle = "#d8bd7c";
  g.beginPath();
  g.roundRect(13 * u, 10 * u, 14 * u, 20 * u, 2 * u);
  g.fill();
  g.strokeStyle = WHITE;
  g.beginPath();
  g.roundRect(14 * u, 11 * u, 12 * u, 18 * u, 1.2 * u);
  g.moveTo(14 * u, 20 * u);
  g.lineTo(26 * u, 20 * u);
  line(0.16);
  g.beginPath();
  g.arc(20 * u, 20 * u, 2.6 * u, 0, PI * 2);
  line(0.16);
});
mesh(new T.PlaneGeometry(40, 40), new T.MeshStandardMaterial({ map: meadow, roughness: 1 }), [0, 0.005, 0], venues.pokemon, false).rotation.x = -PI / 2;
{
  // Its own random numbers, so the other sports keep looking exactly as they did.
  let n = 11;
  const any = (a, b) => lerp(a, b, (n = (n * 16807) % 2147483647) / 2147483647);
  const blade = new T.ConeGeometry(0.13, 1, 4).translate(0, 0.5, 0);
  const grass = new T.InstancedMesh(blade, mat(0xffffff, { roughness: 1 }), 5200);
  const place = new T.Object3D(), greens = ["#2f8a3a", "#3b9b45", "#277a33"].map((c) => new T.Color(c));
  for (let i = 0; i < grass.count; i++) {
    // Patches on both sides and one behind the court.
    const side = i % 5 < 2 ? -1 : i % 5 < 4 ? 1 : 0;
    place.position.set(side ? side * any(7.6, 13) : any(-7, 7), 0, side ? any(-17, 5) : any(-17, -10.5));
    place.rotation.set(any(-0.3, 0.3), any(0, 3), any(-0.3, 0.3));
    place.scale.setScalar(any(0.7, 1.3));
    place.updateMatrix();
    grass.setMatrixAt(i, place.matrix);
    grass.setColorAt(i, greens[i % 3]);
  }
  grass.frustumCulled = false;
  grass.receiveShadow = true;
  venues.pokemon.add(grass);
  const bark = mat(0x7a4f2c), leaves = [mat(0x2f8f45), mat(0x3fa552)], stone = mat(0x9aa0a8, { roughness: 1 });
  for (let i = 0; i < 26; i++) {
    const x = i < 16 ? (i % 2 ? 1 : -1) * any(15, 24) : any(-13, 13), z = i < 16 ? any(-34, 6) : any(-34, -20), h = any(0.9, 1.4);
    mesh(new T.CylinderGeometry(0.3, 0.42, 2 * h, 10), bark, [x, h, z], venues.pokemon, false);
    for (const [dx, y, r] of [[0, 3.1, 1.7], [0.9, 2.5, 1.2], [-0.9, 2.6, 1.25]]) mesh(ball3(r * h, 16, 12), leaves[i % 2], [x + dx * h, y * h, z], venues.pokemon, false);
  }
  for (const [x, z, r] of [[-6.9, -9.4, 0.8], [-6.2, -8.6, 0.45], [7, -9.2, 0.9], [6.9, 6, 0.6], [-7, 5.4, 0.7]]) mesh(new T.DodecahedronGeometry(r), stone, [x, r * 0.6, z], venues.pokemon, false).rotation.set(x, z, r);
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
const gear = [];
// What the players wear on their heads in each sport.
function wear(name) {
  for (const { helmet, mask, brim, band, top, digits, shirt, dress } of gear) {
    top.visible = name === "chess";
    digits.visible = name !== "chess" && name !== "pokemon";
    shirt.visible = name !== "pokemon"; // the band around it stays, in the team's colour
    dress(null);
    helmet.forEach((m, i) => (m.visible = name === "football" || name === "hockey" || (name === "baseball" && i < 2)));
    mask.forEach((m) => (m.visible = name === "football"));
    brim.visible = name === "baseball";
    band.visible = name === "basketball";
  }
}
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
const typeMats = Object.fromEntries(Object.entries(TYPES).map(([k, c]) => [k, mat(c, two)]));
const glowing = new T.MeshBasicMaterial({ color: 0xffffff });
// What each type wears on its head. The top of the head is at 0.
const PERKS = (() => {
  const cone = (r, h, sides = 16) => new T.ConeGeometry(r, h, sides), bar = (r, h) => new T.CylinderGeometry(r, r, h, 10), pair = [-1, 1];
  const add = (g, shape, color, at, turn = [0, 0, 0], size = [1, 1, 1], o = {}) => {
    const m = mesh(shape, mat(color, o), at, g);
    m.rotation.set(...turn);
    m.scale.set(...size);
  };
  return {
    normal: (g) => pair.forEach((s) => add(g, ball3(0.22), 0xa98f63, [s * 0.45, 0, 0], [0, 0, -s * 0.4], [0.9, 1.7, 0.5])),
    fire(g) {
      for (const [x, h, r] of [[0, 1, 0.3], [-0.26, 0.62, 0.2], [0.26, 0.7, 0.2]]) add(g, cone(r, h), 0xff4f1f, [x, h / 2 - 0.05, 0], [0, 0, -x * 0.7], [1, 1, 1], { emissive: 0x9a2200 });
      add(g, cone(0.17, 0.62), 0xffd23d, [0, 0.27, 0.2], [0, 0, 0], [1, 1, 1], { emissive: 0xa86a00 });
    },
    water(g) {
      add(g, ball3(0.28), 0x1f63d6, [0, 0.24, 0], [0, 0, 0], [1, 1, 1], { roughness: 0.15 });
      add(g, cone(0.25, 0.5), 0x1f63d6, [0, 0.58, 0], [0, 0, 0], [1, 1, 1], { roughness: 0.15 });
    },
    grass(g) {
      add(g, bar(0.05, 0.4), 0x2c7a35, [0, 0.2, 0]);
      pair.forEach((s) => add(g, ball3(0.3), 0x2f9a3c, [s * 0.32, 0.5, 0], [0, 0, s * 0.5], [1.25, 0.4, 0.7]));
    },
    electric(g) {
      const s = new T.Shape();
      [[0.12, 0], [-0.22, 0.48], [0, 0.48], [-0.1, 0.95], [0.3, 0.36], [0.08, 0.36]].forEach(([x, y], i) => (i ? s.lineTo(x, y) : s.moveTo(x, y)));
      add(g, new T.ExtrudeGeometry(s, { depth: 0.14, bevelEnabled: false }), 0xff9d00, [-0.05, 0, -0.07], [0, 0, 0], [1.15, 1.15, 1], { emissive: 0x8a4a00 });
    },
    ice(g) {
      for (const [x, y, r] of [[0, 0.38, 0.32], [-0.34, 0.18, 0.2], [0.34, 0.2, 0.22]]) add(g, new T.OctahedronGeometry(r), 0xe6fbff, [x, y, 0], [0, 0.4, -x], [0.7, 1.5, 0.7], { roughness: 0.1 });
    },
    fighting(g) {
      add(g, new T.TorusGeometry(0.62, 0.08, 10, 40), 0xf4f3ee, [0, -0.2, 0], [PI / 2, 0, 0]);
      pair.forEach((s) => add(g, box(0.14, 0.5, 0.05), 0xf4f3ee, [0.62 + s * 0.08, -0.4, -0.1], [0, 0, 0.35 + s * 0.2]));
    },
    poison(g) {
      for (const [x, y, r] of [[0, 0.2, 0.27], [-0.32, 0.1, 0.18], [0.3, 0.24, 0.2], [0.1, 0.62, 0.13]]) add(g, ball3(r), 0x6d2f8a, [x, y, 0], [0, 0, 0], [1, 1, 1], { roughness: 0.15 });
    },
    ground: (g) => [-0.4, 0, 0.4].forEach((x) => add(g, cone(0.22, x ? 0.42 : 0.65, 5), 0x8a5f2c, [x, x ? 0.1 : 0.28, 0], [0, 0, -x * 0.8])),
    flying: (g) => pair.forEach((s) => [0, 1, 2].forEach((i) => add(g, ball3(0.3), 0xf4f7ff, [s * (0.62 + i * 0.06), -0.12 + i * 0.2, -0.1], [0, 0, s * (0.35 + i * 0.35)], [1.3 - i * 0.2, 0.3, 0.5]))),
    psychic(g) {
      add(g, new T.TorusGeometry(0.42, 0.05, 10, 40), 0xffe27a, [0, 0.4, 0], [PI / 2 - 0.25, 0, 0], [1, 1, 1], { emissive: 0x8a6a10 });
      add(g, ball3(0.14), 0xb0206a, [0, 0.42, 0], [0, 0, 0], [1, 1, 1], { roughness: 0.1 });
    },
    bug: (g) =>
      pair.forEach((s) => {
        add(g, bar(0.035, 0.6), 0x3c4413, [s * 0.3, 0.28, 0], [0, 0, -s * 0.45]);
        add(g, ball3(0.11), 0x3c4413, [s * 0.44, 0.56, 0]);
      }),
    rock(g) {
      for (const [x, y, r] of [[0, 0.16, 0.34], [-0.4, 0, 0.22], [0.4, 0.02, 0.25]]) add(g, new T.DodecahedronGeometry(r), 0x7d6c45, [x, y, 0], [x, 1 + x, r]);
    },
    ghost: (g) => [-0.3, 0, 0.3].forEach((x) => add(g, cone(0.15, x ? 0.5 : 0.8), 0x3f2f6b, [x, x ? 0.18 : 0.34, 0], [0, 0, x ? -x * 1.6 : 0.25])),
    dragon(g) {
      pair.forEach((s) => add(g, cone(0.13, 0.75), 0xf3ead0, [s * 0.4, 0.22, -0.1], [-0.5, 0, -s * 0.45]));
      add(g, cone(0.16, 0.4, 4), 0xf0a030, [0, 0.2, 0]);
    },
    dark: (g) => pair.forEach((s) => add(g, cone(0.17, 0.75, 4), 0x1c1822, [s * 0.42, 0.2, 0], [0, 0, -s * 0.3])),
    steel(g) {
      add(g, new T.CylinderGeometry(0.4, 0.4, 0.22, 6), 0x79839a, [0, 0.12, 0], [0, 0, 0], [1, 1, 1], { metalness: 0.5, roughness: 0.3 });
      add(g, bar(0.16, 0.34), 0xdfe5f0, [0, 0.2, 0], [0, 0, 0], [1, 1, 1], { metalness: 0.5, roughness: 0.3 });
    },
  };
})();
let mirror = 1; // -1 swaps left and right for the whole scene

function ghost({ skin = usSkin, main, trim, hat, num, coach, old, chess = "pawn" }) {
  let digits, shirt;
  const root = new T.Group(), tilt = new T.Group(), face = new T.Group();
  S.add(root);
  root.add(tilt);
  tilt.add(face);
  face.position.y = 1.42;
  const body = mesh(bodyShape, skin, null, tilt);
  if (main) {
    shirt = mesh(new T.CylinderGeometry(0.8, 0.83, 0.62, 48, 1, true), main, [0, 0.68, 0], tilt);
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
    digits = mesh(new T.CylinderGeometry(0.825, 0.845, 0.42, 24, 1, true, -0.55, 1.1), new T.MeshStandardMaterial({ map: t, transparent: true }), [0, 0.66, 0], tilt, false);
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
    // A helmet with a face mask for football; set by wear() for the other sports.
    const helmet = [
      mesh(new T.SphereGeometry(0.8, 40, 24, PI / 2 + 0.85, PI * 2 - 1.7, 0, 1.95), hat, null, face),
      mesh(new T.SphereGeometry(0.805, 40, 16, 0, PI * 2, 0, 0.98), hat, null, face),
    ];
    const stripe = mesh(new T.TorusGeometry(0.81, 0.06, 8, 40, PI * 0.66), trim, null, face);
    stripe.rotation.y = PI / 2;
    const mask = [-0.12, -0.42].map((y) => {
      const m = mesh(new T.TorusGeometry(0.84, 0.035, 8, 30, 1.7), mat(0xe8e8ee), [0, y, 0.08], face);
      m.rotation.set(PI / 2, 0, PI / 2 - 0.85);
      return m;
    });
    const brim = mesh(new T.CylinderGeometry(0.58, 0.58, 0.04, 28, 1, false, -PI / 2, PI), hat, [0, 0.43, 0.42], face);
    brim.rotation.x = 0.12;
    const band = mesh(new T.TorusGeometry(0.52, 0.06, 8, 40), trim, [0, 0.45, 0], face);
    band.rotation.x = PI / 2;
    const top = new T.Group();
    top.position.y = 0.52;
    top.scale.setScalar(0.85);
    face.add(top);
    TOPS[chess](top, hat, trim);
    // In Pokémon the ghosts are the Pokémon: a colour and headgear for each type. null is the team kit.
    const perks = {};
    const dress = (type, glow) => {
      for (const k in perks) perks[k].visible = false;
      const color = glow || typeMats[type];
      body.material = color || skin;
      arms.forEach((a) => a.children.forEach((m, i) => (m.material = color || (i ? skin : main))));
      if (!type) return;
      if (!perks[type]) {
        perks[type] = new T.Group();
        perks[type].position.y = 0.56;
        face.add(perks[type]);
        PERKS[type](perks[type]);
      }
      perks[type].visible = !glow;
    };
    root.dress = dress;
    gear.push({ helmet: [...helmet, stripe], mask, brim, band, top, digits, shirt, dress });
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
// The last word is the piece each one plays in chess.
const us = [[23, "pawn"], [71, "knight"], [55, "rook"], [9, "bishop"], [84, "queen"], [62, "pawn"], [12, "king"]].map(([num, chess]) => ghost({ main: usMain, trim: usTrim, hat: usHat, num, chess }));
const them = [[90, "king"], [52, "rook"], [99, "knight"], [41, "queen"], [33, "bishop"]].map(([num, chess]) => ghost({ skin: themSkin, main: themMain, trim: themTrim, hat: themHat, num, chess }));
const veteran = ghost({ main: usMain, trim: usTrim, num: 40, old: true });
const referee = ghost({ main: mat(0x15171f, two), trim: mat(0xffffff, two), num: "R" });
// The people we battle in Pokémon: gym leaders, and the Elite Four. The first one is the leader.
const trainers = [0, 1, 2, 3].map((i) => {
  const t = ghost({ skin: themSkin, main: themMain, trim: themTrim, num: "" }), tilt = t.children[0], face = tilt.children[0];
  mesh(new T.CylinderGeometry(0.86, 1.15, 1.3, 32, 1, true, PI / 2 + 0.35, PI - 0.7), themHat, [0, 0.72, 0], tilt); // cape
  const hair = mat([0x2b2230, 0xb5482a, 0xe8c25a, 0x6d7fa8][i]), at = (shape, p, turn = [0, 0, 0]) => mesh(shape, i ? hair : themHat, p, face).rotation.set(...turn);
  if (i !== 2) at(new T.SphereGeometry(0.78, 32, 16, 0, PI * 2, 0, 1.05), [0, 0.02, -0.03]);
  if (i === 0) at(new T.CylinderGeometry(0.55, 0.55, 0.05, 28, 1, false, -PI / 2, PI), [0, 0.42, 0.45], [0.15, 0, 0]); // a cap
  if (i === 1) for (const s of [-1, 1]) at(ball3(0.3), [s * 0.62, 0.55, -0.1]); // buns
  if (i === 2) for (let k = -2; k <= 2; k++) at(new T.ConeGeometry(0.24, 0.85, 8), [k * 0.27, 0.8 - abs(k) * 0.13, 0], [0, 0, -k * 0.35]); // spikes
  if (i === 3) at(ball3(0.34), [0, 0.92, -0.1]); // a topknot
  return t;
});
const cast = [coach, veteran, referee, ...us, ...them, ...trainers];
// In Pokémon scenes with the whole team, everyone keeps their own type.
const US_TYPES = ["grass", "fire", "water", "electric", "rock", "flying", "psychic"], THEM_TYPES = ["rock", "poison", "dragon", "ice", "fighting"];
const WHOLE_TEAM = new Set(["team", "herd", "lineup", "win", "lose", "trophy", "rival_trophy", "celebrate", "badge", "elite", "talk", "rivals"]);
function dressTypes(L) {
  const one = !WHOLE_TEAM.has(L.scene);
  us.forEach((g, i) => g.dress((one && L.type) || US_TYPES[i]));
  them.forEach((g, i) => g.dress((one && L.foe) || THEM_TYPES[i]));
}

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
const balls = {
  football: [mesh(ball3(0.26, 24), mat(0x8a4a22), null, ball), mesh(box(0.32, 0.03, 0.05), mat(0xffffff), [0, 0.25, 0], ball)],
  basketball: [mesh(ball3(0.3, 24), mat(0xe8742a, { roughness: 0.8 }), null, ball)],
  baseball: [mesh(ball3(0.17, 20), mat(0xf7f4ea), null, ball)],
  hockey: [mesh(new T.CylinderGeometry(0.22, 0.22, 0.09, 24), mat(0x111111, { roughness: 0.4 }), null, ball)],
};
balls.football[0].scale.set(1.6, 1, 1);
for (const [r, a] of [[0.302, 0], [0.302, PI / 2]]) mesh(new T.TorusGeometry(r, 0.012, 6, 32), black, null, ball).rotation.y = a;
balls.basketball.push(...ball.children.slice(-2));
mesh(new T.TorusGeometry(0.172, 0.012, 6, 28), mat(0xd63b3b), null, ball).rotation.x = 1.1;
balls.baseball.push(ball.children.at(-1));
{
  // In chess, a pawn is what gets carried around and sent flying.
  const small = new T.Group(), pawn = piece("pawn", mat(0xf7ecd0), mat(0xe0b04a), small);
  pawn.position.y = -0.4;
  pawn.scale.setScalar(0.42);
  ball.add(small);
  balls.chess = [small];
}
// A capsule that opens, for throwing at Pokémon.
function capsuleModel(parent, r) {
  const lid = new T.Group();
  lid.position.z = -r;
  parent.add(lid);
  mesh(new T.SphereGeometry(r, 28, 12, 0, PI * 2, 0, PI / 2), usHat, [0, 0, r], lid);
  mesh(new T.SphereGeometry(r, 28, 12, 0, PI * 2, PI / 2, PI / 2), mat(0xf4f3ee, two), null, parent);
  mesh(new T.CylinderGeometry(r * 1.02, r * 1.02, r * 0.16, 28, 1, true), black, null, parent);
  mesh(ball3(r * 0.24, 14, 10), mat(0xffd23d, { emissive: 0x6a4a00 }), [0, 0, r * 0.98], parent);
  return lid;
}
{
  const small = new T.Group();
  capsuleModel(small, 0.28);
  ball.add(small);
  balls.pokemon = [small];
}
const capsules = [prop(), prop()];
const lids = capsules.map((c) => capsuleModel(c, 0.34));
const grave = prop();
{
  const stone = mat(0x9ba3ae, { roughness: 1 });
  mesh(box(1, 0.95, 0.26), stone, [0, 0.47, 0], grave);
  mesh(new T.CylinderGeometry(0.5, 0.5, 0.26, 28, 1, false, -PI / 2, PI), stone, [0, 0.95, 0], grave).rotation.x = -PI / 2;
  sign("R.I.P.", 0.8, 0.4, "#2c313b", "#9ba3ae", grave, [0, 0.85, 0.135]);
  mesh(ball3(0.8, 24, 12), mat(0x6b4a2c, { roughness: 1 }), [0, -0.05, 0.75], grave).scale.set(0.75, 0.25, 1);
  for (const [x, c] of [[-0.42, 0xff6b8a], [0.42, 0xffd23d], [0.25, 0xffffff]]) {
    mesh(new T.CylinderGeometry(0.02, 0.02, 0.35, 6), mat(0x2f8a3a), [x, 0.17, 0.4], grave);
    mesh(ball3(0.1, 10, 8), mat(c), [x, 0.38, 0.4], grave);
  }
}
const halo = prop();
mesh(new T.TorusGeometry(0.42, 0.05, 10, 40), new T.MeshBasicMaterial({ color: GOLD }), null, halo).rotation.x = PI / 2;
const steps = prop();
mesh(box(4.6, 0.95, 2.6), mat(0x3a4056), [0, 0.47, 0.3], steps);
mesh(box(4, 0.95, 1.9), mat(0x4a5270), [0, 1.42, -0.05], steps);
const badge = prop();
{
  const gold = mat(0xffc83a, { metalness: 0.7, roughness: 0.25 });
  mesh(new T.CylinderGeometry(0.62, 0.62, 0.12, 8), gold, null, badge).rotation.x = PI / 2;
  for (const s of [-1, 1]) mesh(new T.OctahedronGeometry(0.36), themHat, [0, 0, s * 0.06], badge).scale.z = 0.4;
}
const tuft = prop();
for (let i = 0; i < 44; i++) {
  const a = i * 2.4, r = 0.21 * Math.sqrt(i), b = mesh(new T.ConeGeometry(0.13, 1.1 + 0.3 * sin(i * 5), 4), mat([0x2f8a3a, 0x3b9b45, 0x277a33][i % 3], { roughness: 1 }), [r * cos(a), 0.5, 0.55 * r * sin(a)], tuft);
  b.rotation.set(0.25 * sin(i), i, 0.25 * cos(i * 3));
}
const sparkMat = new T.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffffff, emissiveIntensity: 0.6 });
const sparks = [...Array(14)].map((_, i) => {
  const p = prop();
  mesh(new T.IcosahedronGeometry(0.16 + 0.05 * (i % 4)), sparkMat, null, p);
  return p;
});
const bat = prop();
mesh(new T.CylinderGeometry(0.06, 0.028, 1.05, 14), mat(0xc28a4e, { roughness: 0.5 }), [0, 0.52, 0], bat);
// A hockey stick stands on its blade. Lean it with rz < 0; ry = PI turns it to face the other way.
const stick = prop();
mesh(new T.CylinderGeometry(0.035, 0.035, 1.5, 10), mat(0x2b2f3d), [0, 0.75, 0], stick);
mesh(box(0.45, 0.12, 0.05), mat(0x15171f), [-0.2, 0.06, 0], stick);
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
  // A football on top, a round ball, a big silver cup, or a king's crown.
  const top = (...sports) => (m) => ((m.name = `top ${sports.join(" ")}`), m);
  top("football")(mesh(ball3(0.3, 24), gold, [0, 0.95, 0], trophy)).scale.set(1.0, 1.35, 1.0);
  top("basketball", "baseball", "pokemon")(mesh(ball3(0.36, 24), gold, [0, 0.98, 0], trophy));
  const silver = mat(0xd5dde8, { metalness: 0.1, roughness: 0.3 });
  for (const [r1, r2, h, y] of [[0.3, 0.33, 0.42, 0.39], [0.2, 0.28, 0.22, 0.71], [0.37, 0.2, 0.3, 0.97], [0.4, 0.4, 0.05, 1.13]]) top("hockey")(mesh(new T.CylinderGeometry(r1, r2, h, 28), silver, [0, y, 0], trophy));
  const king = new T.Group();
  king.position.y = 0.6;
  king.scale.setScalar(0.72);
  trophy.add(king);
  TOPS.king(king, gold, gold);
  top("chess")(king);
  for (const y of [0.3, 0.45]) top("hockey")(mesh(new T.CylinderGeometry(0.335, 0.335, 0.03, 28), gold, [0, y, 0], trophy));
}
function dressTrophy(root) {
  root.traverse((m) => m.name.startsWith("top ") && (m.visible = m.name.split(" ").includes(sport)));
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
// ---- chess: pieces that move, a table to play at and a clock ----
const men = { us: {}, them: {} };
for (const kind of ["knight", "queen", "rook", "pawn", "bishop", "king"])
  for (const [side, main, trim] of [["us", usMain, usTrim], ["them", themMain, themTrim]]) piece(kind, main, trim, (men[side][kind] = prop()));
const table = prop();
mesh(box(1.7, 0.12, 1.1), mat(0x5a3420), [0, 0.62, 0], table);
mesh(new T.CylinderGeometry(0.12, 0.3, 0.6, 20), mat(0x3b2114), [0, 0.3, 0], table);
mesh(box(0.98, 0.05, 0.98), new T.MeshStandardMaterial({ map: chessboard, roughness: 0.5 }), [0, 0.7, 0], table);
for (const [kind, x, z] of [["king", -0.34, 0.34], ["rook", 0.1, 0.24], ["pawn", 0.34, 0.1], ["pawn", -0.12, 0.1]])
  for (const [main, trim, side] of [[usMain, usTrim, 1], [themMain, themTrim, -1]]) {
    const p = piece(kind, main, trim, table);
    p.position.set(x * side, 0.72, z * side);
    p.scale.setScalar(0.105);
  }
const clock = prop();
mesh(box(3.5, 1.75, 0.7), mat(0x6b3f22, { roughness: 0.4 }), [0, 0.9, 0], clock);
mesh(box(3.7, 0.14, 0.9), mat(0x3b2114), [0, 0.07, 0], clock);
const dial = canvasTexture(256, 256, (g, w) => {
  g.fillStyle = "#fffdf2";
  g.fillRect(0, 0, w, w);
  g.strokeStyle = INK;
  g.translate(w / 2, w / 2);
  for (let i = 0; i < 12; i++) {
    g.lineWidth = i % 3 ? 5 : 11;
    g.beginPath();
    g.moveTo(0, -112);
    g.lineTo(0, i % 3 ? -98 : -86);
    g.stroke();
    g.rotate(PI / 6);
  }
  g.setTransform(1, 0, 0, 1, 0, 0);
});
// Each side of the clock: its hands, the flag that drops at zero, and the button on top.
const sides = [-0.85, 0.85].map((x, i) => {
  const add = (y, z) => {
    const g = new T.Group();
    g.position.set(x, y, z);
    clock.add(g);
    return g;
  };
  mesh(new T.CircleGeometry(0.7, 40), new T.MeshStandardMaterial({ map: dial }), [x, 0.95, 0.36], clock, false);
  mesh(new T.TorusGeometry(0.7, 0.05, 10, 40), mat(0xd9a441, { metalness: 0.5, roughness: 0.3 }), [x, 0.95, 0.36], clock, false);
  const minute = add(0.95, 0.4), hour = add(0.95, 0.38), flag = add(1.6, 0.43), button = add(1.77, 0);
  mesh(box(0.06, 0.58, 0.02), black, [0, 0.27, 0], minute, false);
  mesh(box(0.09, 0.38, 0.02), black, [0, 0.17, 0], hour, false);
  mesh(box(0.13, 0.4, 0.03), mat(0xe02b2b, { emissive: 0x7a1010 }), [0, -0.2, 0], flag, false);
  mesh(new T.CylinderGeometry(0.22, 0.22, 0.3, 24), i ? themMain : usMain, [0, 0.1, 0], button);
  return { minute, hour, flag, button };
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
function confetti(t, z = 0) {
  bits.visible = true;
  bits.position.z = z;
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
const SKIES = { arena: [0x12141d, 1.6, 2.3, 0xfff6e8], day: [0x8fd0f5, 1.9, 2.6, 0xfff2d8], sunset: [0xf7a873, 1.5, 2.4, 0xffc48a], night: [0x20264d, 1.0, 2.1, 0xd4dcff], gloom: [0x344a60, 0.95, 1.7, 0xb9c8ff] };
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
    if (sport === "chess") table.at(0, -0.2, 1.35);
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
    ball.at(0, { hockey: 0.05, chess: 0.42 }[sport] ?? 0.3, 0.5);
    look(lerp(8.6, 7.4, k), 1.9, lerp(3.4, 2.6, k), 0, 1, 0.2, 50);
  },
  run(k, t, v) {
    const z = lerp(-7, 2.5, k), x = v % 2 ? 1.2 * sin(k * 9) : 0, up = 0.35 * hop(t, 0, 13);
    us[v % 3].pose({ x, z, up, rx: 0.25, m: "grin", b: 0.3, l: 1, r: 0.9, rz: 0.12 * sin(t * 13) });
    if (sport === "football" || sport === "chess") ball.at(x + 0.95, 1.05 + up, z + 0.35);
    if (sport === "basketball") ball.at(x + 0.95, 0.3 + 0.75 * hop(t, 0, 10), z + 0.45);
    if (sport === "hockey") {
      ball.at(x + 1, 0.05, z + 0.75);
      stick.at(x + 0.6, 0.02, z + 0.7, 0, PI, -0.55);
    }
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
    us[(v % 3) + 4].pose({ x: 1.3, z: -3.2, ry: -0.35, m: hit ? "o" : "grin", l: hit ? 0.3 : 2.4, r: hit ? 0.3 : 2.4, rz: -1.45 * d, y: 0.7 * d });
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
  // ---- basketball: the far hoop's rim is at RIM ----
  dunk(k, t, v, L) {
    const good = L.mood !== "sad", f = ease(t / 0.55), rise = clamp((t - 0.25) / 0.5), fall = clamp((t - 1.05) / 0.25);
    const y = t < 1.05 ? 1.55 * sin((rise * PI) / 2) : 1.55 * (1 - fall * fall);
    const x = lerp(3.2, 0.35, f), z = lerp(-8, -12.25, f), hang = t > 0.75 && t < 1.05 && good;
    us[(v + 1) % 7].pose({ x, y, z, ry: -0.5 + 0.5 * f, m: "grin", b: 0.35, l: t > 0.3 ? 2.7 : 0.9, r: t > 0.3 ? 2.7 : 1.4, rx: hang ? -0.15 : 0.1 });
    them[v % 5].pose({ x: -1, z: -11.4, ry: 0.6, m: "o", b: -0.3, l: 1.6, r: 1.6, up: 0.4 * hop(t, 0, 6) * (t < 0.8) });
    const out = clamp((t - 0.78) / 0.5);
    if (t < 0.75) ball.at(x + 0.15, y + 2.55, z - 0.1, t * 3);
    else if (good) ball.at(0, max(0.3, RIM.y - 0.1 - 9 * (t - 0.75) ** 2), RIM.z, t * 6);
    else ball.at(lerp(0, 2.6, out), RIM.y + 0.3 + 1.8 * sin(out * PI), lerp(RIM.z, -10.5, out), t * 9);
    farHoop.rotation.z = t > 0.75 ? 0.06 * sin(t * 45) * max(0, 1 - (t - 0.75) * 2) : 0;
    look(4.8, 2.4, -6.4, 0.3, 2.4, -12.2, 50);
    shake = t > 0.75 && t < 0.95 ? 0.08 : 0;
    excite = t > 0.75 ? (good ? 1 : 0.1) : 0.4;
  },
  shot(k, t, v, L) {
    const good = L.mood !== "sad", f = clamp((t - 0.35) / 0.8), after = clamp((t - 1.15) / 0.6);
    const jump = 0.6 * sin(clamp((t - 0.05) / 0.45) * PI);
    us[(v + 1) % 7].pose({ x: 0.4, y: jump, z: -4.2, ry: PI, l: 0.6, r: t < 0.5 ? 2.6 : 2.2, m: "grin", up: t > 1.2 && good ? 0.4 * hop(t, 0, 8) : 0 });
    them[v % 5].pose({ x: -0.6, y: 0.55 * sin(clamp((t - 0.15) / 0.45) * PI), z: -6.6, m: "o", b: 0.4, l: 2.6, r: 2.6 });
    if (t < 0.35) ball.at(0.55, 2.75 + jump, -4.4);
    else if (f < 1) ball.at(lerp(0.55, 0, f), lerp(2.9, RIM.y + 0.1, f) + 3.2 * sin(f * PI), lerp(-4.4, RIM.z, f), t * 8);
    else if (good) ball.at(0, max(0.3, RIM.y - 9 * (t - 1.15) ** 2 + abs(sin(after * 9)) * 0.6 * (1 - after) * (t > 1.4)), RIM.z, t * 6);
    else ball.at(lerp(0, 1.9, after), RIM.y + 0.25 + 1.3 * sin(after * PI), lerp(RIM.z, -10.8, after), t * 9);
    look(1.3, 2.4, 3.5, 0, 1.7, -9, 46);
    excite = f >= 1 ? (good ? 1 : 0.05) : 0.4;
  },
  block(k, t, v) {
    const hit = 0.45, up = sin(clamp((t - 0.05) / 0.6) * PI), d = clamp((t - hit) / 0.7);
    them[v % 5].pose({ x: 0.5, y: 0.9 * up, z: -1, m: t > hit ? "o" : "flat", b: 0.3, l: 2.7, r: 2.7 });
    us[(v + 2) % 7].pose({ x: lerp(-2.4, -0.3, ease(t / hit)), y: 1.1 * sin(clamp(t / 0.8) * PI), z: -0.2, ry: 0.4, m: "grin", b: 0.45, r: 2.9, l: 0.8, rz: -0.15 });
    if (t < hit) ball.at(0.5, 2.95 + 0.9 * up, -0.9);
    else ball.at(lerp(0.4, -5, d), max(0.3, 3.6 + 2.2 * sin(d * PI) - 4 * d), lerp(-0.9, 2, d), t * 12);
    look(0.3, 1.9, 7.6, 0, 2, -0.5, 50);
    shake = t > hit && t < hit + 0.2 ? 0.14 : 0;
    excite = t > hit ? 0.9 : 0.3;
  },
  // ---- baseball: home plate at 0, the mound at MOUND ----
  homer(k, t, v) {
    const pitch = clamp((t - 0.1) / 0.35), hit = 0.45, f = clamp((t - hit) / 1.1), swing = clamp((t - 0.38) / 0.16);
    them[v % 5].pose({ z: MOUND, y: 0.25, m: t > hit ? "o" : "flat", b: 0.4, r: t < 0.1 ? 2.4 : 0.4, rf: t < 0.2 ? 0 : 1.2, l: t > hit ? 1.6 : 0.3 });
    us[v % 7].pose({ x: -0.9, z: 0.25, ry: PI / 2, m: t > hit ? "grin" : "flat", b: 0.3, l: 0.9, rf: 1.1, up: t > 1 ? 0.3 * hop(t, 0, 7) : 0 });
    if (t < 1) bat.at(-0.55, 1.05, 0.45, 0, -PI * ease(swing), 0.6 + (PI / 2 - 0.6) * clamp(swing * 3));
    else bat.at(0.4, 0.05, 0.9, 0, 0.5, PI / 2);
    if (t < hit) ball.at(lerp(0.2, 0, pitch), lerp(1.7, 1.0, pitch), lerp(MOUND + 0.4, 0, pitch), t * 20);
    else ball.at(lerp(0, 7, f), 1 + 26 * f - 8 * f * f, lerp(0, -80, f), t * 20);
    // Follow the ball up and away, then come back to the batter's trot.
    const follow = ease((t - hit) / 0.6) * (1 - ease((t - 1.75) / 0.5));
    look(1.2, 1.9, 7.5, lerp(-0.6, 2, follow), lerp(1.3, 8, follow), lerp(-4, -40, follow), 50);
    shake = t > hit && t < hit + 0.15 ? 0.1 : 0;
    excite = t > hit + 0.3 ? 1 : 0.2;
  },
  strikeout(k, t, v, L) {
    const ours = L.mood !== "sad", pitcher = ours ? us[v % 7] : them[v % 5], batter = ours ? them[v % 5] : us[(v + 3) % 7];
    const pitch = clamp((t - 0.2) / 0.38), swing = clamp((t - 0.45) / 0.16), spin = clamp((t - 0.6) / 0.4), fall = ease((t - 0.95) / 0.3);
    pitcher.pose({ z: MOUND, y: 0.25, ry: PI, m: t > 0.7 ? (ours ? "grin" : "smile") : "flat", b: 0.4, l: t > 0.7 ? 2.6 : 0.3, r: t < 0.2 ? 2.4 : 0.5, rf: t < 0.25 ? 0 : 1.2, up: t > 0.7 ? 0.3 * hop(t, 0, 8) : 0 });
    batter.pose({ x: -0.9, z: 0.25, y: 0.55 * fall, ry: PI / 2, spin: spin * PI * 3, rz: 1.4 * fall, m: t > 0.6 ? "o" : "flat", b: -0.3, l: 0.9, rf: 1.1 });
    if (t < 0.95) bat.at(-0.55, 1.05, 0.45, 0, -PI * ease(swing) - spin * PI * 3, 0.6 + (PI / 2 - 0.6) * clamp(swing * 3));
    else bat.at(0.3, 0.05, 0.9, 0, 0.6, PI / 2);
    if (pitch < 1) ball.at(lerp(0.3, 0.1, pitch), lerp(1.75, 0.85, pitch), lerp(MOUND + 0.5, 1.4, pitch), t * 20);
    look(1.5, 2.6, MOUND - 7, -0.5, 1.1, -2, 30);
    excite = t > 0.7 ? (ours ? 0.9 : 0.05) : 0.25;
  },
  // ---- hockey: the far goal line is at NET ----
  goal(k, t, v, L) {
    const ours = L.mood !== "sad", shooter = ours ? us[(v + 1) % 7] : them[v % 5], goalie = ours ? them[(v + 2) % 5] : us[(v + 4) % 7];
    const skate = ease(t / 0.5), f = clamp((t - 0.5) / 0.22), dive = ease((t - 0.45) / 0.3);
    const x = lerp(3.2, 1.3, skate), z = lerp(NET + 7.5, NET + 4.4, skate);
    shooter.pose({ x, z, ry: -0.4, rx: 0.2, m: t > 0.8 ? "grin" : "flat", b: 0.35, l: t > 0.8 ? 2.6 : 0.6, r: t > 0.8 ? 2.6 : 0.6, up: t > 0.85 ? 0.35 * hop(t, 0, 8) : 0 });
    goalie.pose({ x: 0.7 * dive, y: 0.4 * dive, z: NET + 0.55, rx: 0.15, rz: -1.1 * dive, s: 1.05, m: t > 0.75 ? "o" : "flat", b: 0.4, l: 1.3, r: 1.3 + dive });
    if (t < 0.8) stick.at(x - 0.8, 0.02, z + lerp(0.7, -0.3, clamp((t - 0.38) / 0.12)), 0, 0, -0.55);
    if (t < 0.5) ball.at(x - 1, 0.05, z + 0.4);
    else ball.at(lerp(x - 1, -0.6, f), lerp(0.05, 0.95, f) - 0.6 * clamp((t - 0.75) / 0.2), lerp(z, NET - 0.7, f), t * 25);
    lampMat.emissiveIntensity = t > 0.8 ? 2 + sin(t * 18) : 0;
    look(2.6, 2.4, NET + 10, -0.2, 0.9, NET, 46);
    excite = t > 0.8 ? (ours ? 1 : 0.05) : 0.4;
  },
  save(k, t, v) {
    const skate = ease(t / 0.5), f = clamp((t - 0.5) / 0.25), caught = t > 0.75;
    const x = lerp(-3.2, -1.3, skate), z = lerp(NET + 7.5, NET + 4.4, skate);
    them[v % 5].pose({ x, z, ry: 0.4, rx: 0.2, m: caught ? "o" : "flat", b: 0.35, l: caught ? 2 : 0.6, r: caught ? 2 : 0.6 });
    us[(v + 4) % 7].pose({ x: 0.15, z: NET + 0.55, rx: 0.15, s: 1.05, m: caught ? "grin" : "flat", b: 0.4, l: 1.3, r: lerp(1.3, 2.5, ease((t - 0.45) / 0.25)), up: t > 0.95 ? 0.15 * hop(t, 0, 6) : 0 });
    if (t < 0.8) stick.at(x + 0.8, 0.02, z + lerp(0.7, -0.3, clamp((t - 0.38) / 0.12)), 0, PI, -0.55);
    if (t < 0.5) ball.at(x + 1, 0.05, z + 0.4);
    else if (!caught) ball.at(lerp(x + 1, 0.95, f), lerp(0.05, 2.1, f), lerp(z, NET + 0.7, f), t * 25);
    else ball.at(0.95, 2.1 + (t > 0.95 ? 0.15 * hop(t, 0, 6) : 0), NET + 0.7);
    look(-1.2, 2.4, NET + 10.5, 0.2, 1.1, NET + 1, 46);
    shake = caught && t < 0.9 ? 0.06 : 0;
    excite = caught ? 0.9 : 0.4;
  },
  // ---- chess: `mood: sad` turns each of these against us ----
  capture(k, t, v, L) {
    // A knight with a rider jumps onto a piece and takes its square.
    const ours = L.mood !== "sad", land = 0.6, f = clamp(t / land), d = clamp((t - land) / 0.55), hit = t > land;
    const y = 2.6 * sin(f * PI) + (hit ? 0.12 * hop(t - land, 0, 9) * (1 - d) : 0), x = lerp(4.4, 0.4, f), z = lerp(-2.6, rankZ(1), f);
    men[ours ? "us" : "them"].knight.at(x, y, z, 0, -0.75, 0.25 * sin(f * PI * 2));
    (ours ? us[(v % 3) * 2] : them[[0, 1, 3, 4][v % 4]]).pose({ x: x + 0.45, y: y + 1.35, z: z - 0.55, s: 0.78, ry: -0.4, m: "grin", b: 0.35, l: hit ? 2.6 : 1.2, r: hit ? 2.6 : 1.9, up: hit ? 0.2 * hop(t, 0, 8) : 0 });
    men[ours ? "them" : "us"][["bishop", "rook", "pawn"][v % 3]].at(lerp(0, -3.4, d), 2 * sin(d * PI), lerp(rankZ(1), 1.2, d), 0, 0, 1.6 * d + (hit ? 0 : 0.03 * sin(t * 40)));
    (ours ? them[(v + 2) % 5] : us[(v + 1) % 7]).pose({ x: -1.5, z: -2.9, m: hit ? "o" : "flat", b: -0.35, l: hit ? 1.7 : 0.3, r: hit ? 1.7 : 0.3 });
    look(-0.4, 1.9, lerp(9.4, 8.8, k), 0, 1.95, 0, 46);
    shake = hit && t < land + 0.25 ? 0.18 : 0;
    excite = hit ? (ours ? 0.9 : 0.05) : 0.25;
  },
  checkmate(k, t, v, L) {
    // A king is cornered by a queen and a rook, trembles, and falls over.
    const ours = L.mood !== "sad", [win, lose] = ours ? [men.us, men.them] : [men.them, men.us];
    const slide = ease(t / 0.45), f = clamp((t - 0.85) / 0.4), fall = f * f, down = t > 1.25;
    win.queen.at(lerp(-5, -1.8, slide), 0, -1.6);
    win.rook.at(lerp(5, 2.1, ease((t - 0.2) / 0.45)), 0, -2.4);
    // It tips over the edge of its base, not its middle.
    const lean = fall * 1.5 - (down ? 0.12 * sin(clamp((t - 1.25) / 0.25) * PI) : 0) + (t > 0.45 && t < 0.85 ? 0.05 * sin(t * 50) : 0), foot = 0.77;
    lose.king.scale.setScalar(0.85);
    lose.king.at(1.35 - foot + foot * cos(lean), foot * sin(abs(lean)), 0.6, 0, 0, lean);
    (ours ? us : them).slice(0, 2).forEach((g, i) => g.pose({ x: i ? 1.75 : -1.75, z: -4.4, m: "grin", l: down ? 2.6 : 0.5, r: down ? 2.6 : 0.5, up: down ? 0.6 * hop(t, i, 8) : 0 }));
    coach.pose({ x: 0, z: -3.4, m: ours ? (down ? "grin" : "flat") : "sad", b: ours ? 0.35 : -0.45, l: ours && down ? 2.5 : 0.4, r: ours && down ? 2.5 : 0.4, up: ours && down ? 0.4 * hop(t, 0, 8) : 0 });
    if (ours && down) confetti(t);
    look(-0.4, 2.2, lerp(10, 9.2, k), 0, 1.9, -0.6, 46);
    shake = down && t < 1.45 ? 0.16 : 0;
    excite = down ? (ours ? 1 : 0.05) : 0.2;
  },
  promote(k, t, v, L) {
    // On the real last row: a pawn hops in and turns into a queen.
    const ours = L.mood !== "sad", side = ours ? men.us : men.them, x = fileX(3), z = rankZ(7), up = 0.95, d = ease((t - up) / 0.35);
    army.forEach((p) => (p.visible = p.position.z < rankZ(6) - 1 && abs(p.position.x) > 5));
    if (t < up) {
      const step = min(1.999, t / 0.4), h = clamp((step % 1) * 1.3);
      side.pawn.at(x, step >= 1.99 ? 0 : 0.8 * sin(h * PI), lerp(rankZ(5), z, (Math.floor(step) + ease(h)) / 2));
    } else {
      side.queen.at(x, 0.5 * sin(clamp((t - up) / 0.4) * PI), z, 0, (1 - d) * 5);
      side.queen.scale.setScalar(0.3 + 0.7 * d);
      stars.forEach((s, i) => s.at(x + (1.1 + d) * cos(t * 3 + i * 1.26), 3.1 + 0.4 * sin(t * 5 + i * 2), z + 0.6 + (1 + d) * sin(t * 3 + i * 1.26), t * 3, t * 4));
      if (ours) confetti(t, z + 2);
    }
    const wow = t > up;
    [x - 1.8, x + 1.8].forEach((at, i) => (ours ? us[[2, 5][i]] : them[i + 1]).pose({ x: at, z: z - 1.3, ry: i ? -0.4 : 0.4, m: wow ? "grin" : "smile", l: wow ? 2.5 : 0.4, r: wow ? 2.5 : 0.4, up: wow ? 0.5 * hop(t, i, 8) : 0 }));
    look(x, 2, z + lerp(10, 9.2, k), x, 1.9, z, 46);
    excite = wow ? (ours ? 0.9 : 0.05) : 0.3;
  },
  clock(k, t, v, L) {
    // The last seconds run out and the flag drops, on the rivals' side unless the mood is sad.
    const ours = L.mood !== "sad", late = ours ? 1 : 0, gone = t > 1, left = max(0, 1 - t);
    clock.at(0, 0, 0.2);
    // The clock isn't mirrored by itself, so swap its two sides when the picture is.
    sides.forEach((s, i) => {
      const loses = (mirror < 0 ? 1 - i : i) === late;
      s.minute.rotation.z = loses ? Math.ceil(left * 5) * 0.12 : 2.1;
      s.hour.rotation.z = loses ? 0.03 : 0.7;
      s.flag.rotation.z = loses ? (gone ? 0.12 * sin(t * 30) * max(0, 1.4 - t) : 1.45) : 1.45;
      s.button.position.y = loses ? 1.77 : 1.65;
      s.button.children[0].material = (mirror < 0 ? 1 - i : i) ? themMain : usMain;
    });
    const act = (won) => (won ? { m: gone ? "grin" : "smile", l: gone ? 2.6 : 0.4, r: gone ? 2.6 : 0.4, up: gone ? 0.5 * hop(t, 0, 8) : 0 } : { m: gone ? "sad" : "o", b: -0.4, l: gone ? 0.3 : 1.8, r: gone ? 0.3 : 1.8, up: gone ? 0 : 0.15 * hop(t, 0, 16), fx: gone ? 0.25 : 0 });
    us[(v * 2 + 6) % 7].pose({ x: -1.05, z: -1.5, y: 1.2, ...act(ours) });
    them[v % 5].pose({ x: 1.05, z: -1.5, y: 1.2, ...act(!ours) });
    look(0.3, 1.8, lerp(8.8, 8, k), 0, 1.9, 0, 44);
    shake = gone && t < 1.15 ? 0.08 : 0;
    excite = gone ? (ours ? 0.8 : 0.05) : 0.1;
  },
  handshake(k, t, v) {
    // Nobody won: the players shake hands behind the board.
    const near = ease(t / 0.55), grip = t > 0.55 ? 0.12 * sin(t * 13) : 0;
    table.at(0, -0.3, 1.5);
    coach.pose({ x: lerp(-1.8, -1.08, near), z: 0, ry: 0.35, m: "flat", b: 0.25, r: 1.65 + grip, rf: -0.3, up: 0.15 * hop(t, 0, 11) * (1 - near) });
    them[v % 5].pose({ x: lerp(1.8, 1.08, near), z: 0, ry: -0.35, m: "flat", b: 0.25, l: 1.65 + grip, lf: -0.3, up: 0.15 * hop(t, 1, 11) * (1 - near) });
    look(0, 2.2, lerp(8.8, 8, k), 0, 1.5, 0, 44);
    excite = 0.25;
  },
  // ---- Pokémon: our ghosts and the rivals are the Pokémon, dressed by L.type and L.foe ----
  battle(k, t, v) {
    // Both trainers throw, and the Pokémon pop out facing each other.
    const send = (g, who, i, side, at) => {
      const f = clamp((t - 0.1 - i * 0.2) / 0.4), out = ease((t - at) / 0.3);
      who.pose({ x: side * 1.55, z: -3.2, y: 0.35, ry: -side * 0.3, m: out ? "grin" : "flat", b: 0.35, l: side > 0 ? 2.2 - f : 0.4, r: side > 0 ? 0.4 : 2.2 - f });
      if (f < 1) capsules[i].at(lerp(side * 1.2, side * 1.02, f), lerp(2.2, 0.5, f) + 1.1 * sin(f * PI), lerp(-2.7, 0.4, f), t * 14);
      if (out > 0) g.pose({ x: side * 1.02, z: 0.4, s: 0.3 + 0.75 * out, ry: -side * 0.75, b: 0.5, m: "flat", up: 0.12 * hop(t, i * 2, 7), q: 0.2 * (1 - out), l: 0.8, r: 0.8 });
    };
    send(us[v % 7], coach, 0, -1, 0.5);
    send(them[v % 5], trainers[0], 1, 1, 0.7);
    look(0, 2, lerp(11, 10.2, k), 0, 1.75, 0, 46);
    excite = 0.5;
  },
  attack(k, t, v, L) {
    // A blast in the attacker's colour. The attacker is ours unless the mood is sad.
    const ours = L.mood !== "sad", a = v % (ours ? 7 : 5), hitter = ours ? us[a] : them[a], victim = ours ? them[(v + 1) % 5] : us[(v + 2) % 7];
    const wind = clamp(t / 0.35), f = clamp((t - 0.35) / 0.35), hit = t > 0.7, d = ease((t - 0.7) / 0.45);
    hitter.pose({ x: -1.15 + 0.25 * sin(clamp((t - 0.25) / 0.3) * PI), z: 0.5, ry: 0.85, rx: t < 0.35 ? -0.25 * wind : 0.15, m: t > 0.35 ? "o" : "flat", b: 0.5, l: 1.2, r: 1.2, lf: -0.8, rf: -0.8, up: hit ? 0.15 * hop(t, 0, 8) : 0 });
    victim.pose({ x: 1.05 - 0.8 * d, y: 0.65 * d + 0.7 * sin(clamp((t - 0.7) / 0.5) * PI), z: 0.1 - 0.4 * d, ry: -0.7 * (1 - d), rz: -1.45 * d, m: hit ? "o" : "flat", b: hit ? -0.35 : 0.4, l: hit ? 1.6 : 0.6, r: hit ? 1.6 : 0.6 });
    sparkMat.color.set(TYPES[(ours ? L.type : L.foe) || (ours ? US_TYPES : THEM_TYPES)[a]]);
    sparkMat.emissive.copy(sparkMat.color);
    sparks.forEach((s, i) => {
      if (!hit && t > 0.3) {
        const at = clamp(f * 1.35 - i * 0.025);
        s.at(lerp(-0.6, 0.9, at), 1.15 + 0.3 * sin(i * 2 + t * 22) * at, 0.9 + 0.25 * cos(i * 2 + t * 22) * at, t * 9, i);
      } else if (hit && d < 0.98) s.at(0.9 + 2 * d * cos(i * 0.9), 1.2 + 2 * d * sin(i * 0.9), 0.8 + 0.4 * sin(i * 3), t * 9, i);
    });
    (ours ? coach : trainers[0]).pose({ x: -1.5, z: -3.2, y: 0.35, ry: 0.3, m: hit ? "grin" : "flat", b: 0.35, r: 1.9, l: hit ? 2.4 : 0.4 });
    (ours ? trainers[0] : coach).pose({ x: 1.5, z: -3.2, y: 0.35, ry: -0.3, m: hit ? "o" : "flat", b: -0.35, l: hit ? 1.7 : 0.4, r: hit ? 1.7 : 0.4 });
    look(0, 1.9, lerp(9.8, 9.2, k), 0, 1.7, 0, 46);
    shake = hit && t < 0.95 ? 0.18 : 0;
    excite = hit ? (ours ? 0.9 : 0.05) : 0.35;
  },
  faint(k, t, v) {
    // It drops, a grave appears, and it floats off with a halo.
    light("gloom");
    const f = ease((t - 0.2) / 0.3), rise = clamp((t - 0.95) / 2.4), up = rise > 0, x = up ? -0.75 : lerp(-0.75, -1.5, f), y = up ? 0.3 + 2.3 * ease(rise) : 0.75 * f;
    us[(v + 1) % 7].pose({ x: x + (up ? 0.12 * sin(t * 2.5) : 0), y, z: 0.6, rz: up ? 0.08 * sin(t * 2.5) : -1.5 * f, s: up ? 0.72 : 1, m: up ? "smile" : t > 0.2 ? "o" : "flat", b: -0.3, l: up ? 1.5 + 0.3 * sin(t * 6) : 0.5, r: up ? 1.5 - 0.3 * sin(t * 6) : 0.5 });
    if (up) halo.at(x + 0.12 * sin(t * 2.5), y + 2, 0.6, 0.2);
    grave.at(1.05, lerp(-1.6, 0, ease((t - 0.8) / 0.35)), 0.3, 0, -0.2);
    coach.pose({ x: 0.15, z: -1.7, m: t > 0.2 ? "sad" : "o", b: -0.45, fx: up ? -0.2 : 0.2, ry: -0.1, l: 0.3, r: 0.3 });
    look(0, 1.9, lerp(9.2, 8.6, k), 0, 1.75, 0, 46);
    shake = t > 0.45 && t < 0.6 ? 0.1 : 0;
    excite = 0;
  },
  wild(k, t, v, L) {
    const out = clamp((t - 0.45) / 0.5), wow = out > 0.2, g = them[v % 5];
    if (L.type && !L.foe) g.dress(L.type);
    tuft.at(0.45, 0, 0.3, 0, 0, t < 0.5 ? 0.06 * sin(t * 45) : 0);
    g.pose({ x: 0.45, y: out < 1 ? lerp(-2.4, 0.25, out) + 1.7 * sin(out * PI) : 0.25, z: -0.35, m: "grin", b: 0.35, l: 2.2, r: 2.2, up: out < 1 ? 0 : 0.25 * hop(t, 0, 7) });
    coach.pose({ x: -1.1, z: 1.2, s: 0.75, ry: 0.9, m: wow ? "o" : "smile", b: wow ? -0.3 : 0, l: wow ? 1.8 : 0.3, r: wow ? 1.8 : 0.3, up: wow && out < 1 ? 0.3 * sin(out * PI) : 0 });
    look(0, 1.7, lerp(8.8, 8, k), 0, 1.5, 0, 46);
    excite = 0.1;
  },
  caught(k, t, v, L) {
    const good = L.mood !== "sad", g = them[v % 5], f = clamp((t - 0.1) / 0.4), shrink = ease((t - 0.5) / 0.25), drop = clamp((t - 0.7) / 0.18), free = !good && t > 1.45, done = t > 1.55;
    if (L.type && !L.foe) g.dress(L.type);
    const wobble = [0.9, 1.2].reduce((sum, at) => sum + (t > at && t < at + 0.22 ? 0.5 * sin(((t - at) / 0.22) * PI * 2) : 0), 0);
    coach.pose({ x: -1.1, z: 1.1, ry: 0.7, s: 0.8, r: t < 0.15 ? 2.6 : done && good ? 2.5 : 0.8, l: done && good ? 2.5 : 0.4, m: done ? (good ? "grin" : "o") : "flat", b: done && !good ? -0.35 : 0.25, up: done && good ? 0.35 * hop(t, 0, 8) : 0 });
    if (f < 1) capsules[0].at(lerp(-0.9, 0.75, f), lerp(2, 1.5, f) + 0.8 * sin(f * PI), lerp(1.2, 0.5, f), t * 14);
    else capsules[0].at(0.75, lerp(1.5, 0.34, drop * drop), 0.6, 0, 0, wobble);
    if (free || (t > 0.45 && t < 0.75)) lids[0].rotation.x = -1.3;
    if (shrink < 1 || free) {
      const back = ease((t - 1.45) / 0.25), s = free ? 0.1 + 0.9 * back : max(0.02, 1 - shrink);
      g.pose({ x: 0.75, y: free ? 0.7 * sin(back * PI) : 1.3 * shrink, z: free ? -0.7 : -0.1, s, m: free ? "grin" : f > 0.7 ? "o" : "smile", b: free ? 0.45 : 0, l: free ? 2 : 0.4, r: free ? 2 : 0.4 });
    }
    if (good && done) stars.forEach((s, i) => s.at(0.75 + (0.5 + 0.6 * ease((t - 1.55) / 0.4)) * cos(i * 1.26 + t), 0.9 + 0.5 * sin(i * 1.26 + t), 0.7, t * 3, t * 4));
    look(0, 1.7, lerp(8.8, 8, k), 0, 1.45, 0, 46);
    excite = done ? (good ? 0.7 : 0.05) : 0.2;
  },
  badge(k, t, v) {
    const show = ease(t / 0.35);
    coach.pose({ x: -0.35, z: 0.4, m: "grin", l: 2.7, r: 2.7, up: 0.2 * hop(t, 0, 7) });
    badge.at(-0.35, lerp(1.6, 3.05, show) + 0.2 * hop(t, 0, 7), 0.5, 0, (1 - show) * 8 + 0.5 * sin(t * 2.5));
    badge.scale.setScalar(0.3 + 0.95 * show);
    trainers[0].pose({ x: 1.45, z: -1.1, ry: -0.4, m: "sad", b: -0.45, fx: 0.2, l: 0.3, r: 0.3 });
    [0, 1, 2].forEach((i) => us[(v + i * 2) % 7].pose({ x: [-1.75, 0.35, -0.75][i], z: [-1.6, -2.9, -3.6][i], m: "grin", l: 2.5, r: 2.5, up: 0.5 * hop(t, i, 8) }));
    confetti(t + 1);
    look(0, 1.6, lerp(9, 8.2, k), 0, 1.9, 0, 46);
    excite = 1;
  },
  evolve(k, t, v, L) {
    const n = (v + 1) % 7, g = us[n], done = t > 1, grow = ease((t - 0.95) / 0.3), pulse = 0.5 + 0.5 * sin(t * t * 30);
    if (!done) g.dress(L.type || US_TYPES[n], glowing);
    g.pose({ s: done ? 1 + 0.35 * grow : 0.72 + 0.16 * pulse * clamp(t * 2), spin: done ? 0 : t * t * 6, m: done ? "grin" : "flat", b: done ? 0.35 : 0, l: done ? 2.3 : 0.3, r: done ? 2.3 : 0.3, up: done ? 0.25 * hop(t - 1, 0, 6) : 0 });
    stars.forEach((s, i) => {
      const r = done ? 1.3 + 0.3 * grow : 2 - t;
      s.at(r * cos(t * 4 + i * 1.26), 1.3 + 0.9 * sin(t * 3 + i * 2), r * sin(t * 4 + i * 1.26), t * 3, t * 4);
    });
    coach.pose({ x: -1.5, z: -2.6, ry: 0.4, m: done ? "grin" : "o", l: done ? 2.4 : 0.8, r: done ? 2.4 : 0.8, up: done ? 0.4 * hop(t, 0, 8) : 0 });
    if (done) confetti(t);
    look(0, 1.6, lerp(8.6, 7.6, k), 0, 1.6, 0, 46);
    shake = t > 0.95 && t < 1.15 ? 0.1 : 0;
    excite = done ? 0.8 : 0.1;
  },
  elite(k, t) {
    // Four trainers step out of the dark, one after the other.
    light("gloom");
    steps.at(0, 0, -3.4);
    trainers.forEach((p, i) => {
      const at = t - 0.1 - i * 0.3, back = i > 1;
      if (at > 0) p.pose({ x: (i % 2 ? 1 : -1) * (back ? 0.85 : 1.3), y: back ? 1.9 : 0, z: back ? -3.4 : -1, s: 1.15 + 0.25 * (1 - ease(at / 0.25)), b: 0.55, m: i % 2 ? "smile" : "flat", rz: 0.03 * sin(t * 3 + i), l: 0.5, r: 0.5 });
    });
    coach.pose({ x: 0, z: 2.9, s: 0.62, ry: PI, up: 0.02 * hop(t, 0, 14) });
    look(0, 1.5, lerp(10, 9, k), 0, 2, -1, 46);
    shake = (t - 0.1) % 0.3 < 0.1 && t > 0.1 && t < 1.1 ? 0.07 : 0;
    excite = 0;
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
    us[[0, 2, 3, 4, 5, 6][(v + 5) % 6]].pose({ x: 0.7, s: 0.62, m: "grin", up: 0.35 * hop(t, 0, 10), l: 1.6 + 0.5 * sin(t * 12), r: 1.6 - 0.5 * sin(t * 12) });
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
  farHoop.rotation.z = 0;
  lampMat.emissiveIntensity = 0;
  army.forEach((p) => (p.visible = true));
  lids.forEach((l) => (l.rotation.x = 0));
  if (sport === "pokemon") dressTypes(L);
  for (const side of [men.us, men.them]) for (const k of ["queen", "king"]) side[k].scale.setScalar(1);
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
  g2.drawImage(R.domElement, 0, 0, width, height);
}
const GROUND = { football: 0x1d5c28, basketball: 0x2a2320, baseball: 0x1d5c28, hockey: 0x23262f, chess: 0x35161f, pokemon: 0x4c9440 };
window.setup = (s) => {
  spec = s;
  if (s.wide) widen(...s.wide);
  sport = s.sport in venues ? s.sport : "football";
  for (const k in venues) venues[k].visible = k === sport;
  for (const k in balls) balls[k].forEach((m) => (m.visible = k === sport));
  groundMat.color.set(GROUND[sport]);
  wear(sport);
  dressTrophy(trophy);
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
// The scenes are framed for a tall picture. For a wide one, move in so the ghosts fill it.
let width = W, height = H;
function widen(w, h) {
  [width, height] = [w, h];
  out.width = w;
  out.height = h;
  R.setPixelRatio(1);
  R.setSize(w, h);
  cam.aspect = w / h;
  cam.zoom = 1.6;
}
// One frame without words, for full videos.
window.plain = (time) => {
  let L = spec.lines[0];
  for (const l of spec.lines) if (l.start <= time + 1e-6) L = l;
  draw(L, time - L.start);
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
// What film.js, which draws full videos, builds on.
export const feel = (crowdHeight, wobble = 0) => ([excite, shake] = [crowdHeight, wobble]);
export { T, S, R, cam, g2, out, world, crowd, scenes, draw, widen, ghost, cast, coach, us, them, veteran, prop, mesh, box, ball3, mat, sign };
export { ball, trophy, dressTrophy, NET, suitcase, light, look, confetti, rain, mood, mirror, lerp, clamp, ease, hop, canvasTexture, usMain, usTrim };
