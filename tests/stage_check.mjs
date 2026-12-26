// Runs stage.js without Chrome: a stand-in renderer checks every frame for broken positions
// and records where the players are. Used by test_sports.py when Node is installed.
// Usage: node stage_check.mjs <copy of stage.js> <specs.json> <out.json>
import fs from "fs";
import { pathToFileURL } from "url";

const ctx = new Proxy({}, { get: (o, k) => (k in o ? o[k] : k === "measureText" ? (t) => ({ width: String(t).length * 20 }) : () => {}), set: (o, k, v) => ((o[k] = v), true) });
globalThis.fakeCanvas = () => ({ width: 1, height: 1, getContext: () => ctx, toDataURL: () => "data:,", style: {} });
globalThis.document = { createElement: () => fakeCanvas() };
globalThis.window = globalThis;
let last = null;
globalThis.onRender = (scene, cam, T) => {
  scene.updateMatrixWorld(true);
  cam.updateMatrixWorld(true);
  let broken = 0;
  scene.traverse((o) => o.matrixWorld.elements.every(Number.isFinite) || broken++);
  const v = new T.Vector3(), seen = [];
  for (const c of scene.children)
    if (c.visible && c.type === "Group" && c.children.length === 1 && c.children[0].type === "Group") {
      c.getWorldPosition(v);
      v.y += 1.1 + c.children[0].position.y;
      const p = v.project(cam);
      seen.push([p.x, p.y]);
    }
  last = { broken, seen };
};
const [stage, specsPath, outPath] = process.argv.slice(2);
await import(pathToFileURL(stage).href);
const out = [];
for (const spec of JSON.parse(fs.readFileSync(specsPath))) {
  setup(spec);
  for (const L of spec.lines)
    for (const k of [0.05, 0.3, 0.6, 0.95]) {
      frame(L.start + L.dur * k);
      out.push({ sport: spec.sport, scene: L.scene, version: L.version, k, ...last });
    }
  still(0.6);
}
fs.writeFileSync(outPath, JSON.stringify(out));
