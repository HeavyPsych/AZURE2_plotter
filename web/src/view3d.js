// The 3D views on screen, shared by the Plotly preview (which draws and turns them) and the Export box (which shows
// their angles, turns them to typed angles, and saves them). A camera is Plotly's: eye, center and up.
import { useSyncExternalStore } from "react";

const DEG = 180 / Math.PI;
const round = (v, d) => { const r = Math.round(v * 10 ** d) / 10 ** d; return r === 0 ? 0 : r; };

// Where the eye is, seen from the point it looks at. Around: 0 is the "front" camera (along E), 90 the "side" one
// (along θ). Height: 0 is level with the box, 90 straight above.
export function anglesOf(cam) {
  const [x, y, z] = ["x", "y", "z"].map((k) => cam.eye[k] - cam.center[k]);
  const flat = Math.hypot(x, y);
  return { around: round(Math.atan2(x, -y) * DEG, 1), height: round(Math.atan2(z, flat) * DEG, 1), distance: round(Math.hypot(flat, z), 2) };
}

// The camera at these angles, looking at the same point. Not quite 90° up or down: there "around" has no meaning.
export function cameraAt(cam, { around, height, distance }) {
  const a = around / DEG;
  const h = Math.max(-89.9, Math.min(89.9, height)) / DEG;
  const d = Math.max(0.2, Math.min(20, distance));
  const c = cam.center;
  return { ...cam, eye: { x: c.x + d * Math.cos(h) * Math.sin(a), y: c.y - d * Math.cos(h) * Math.cos(a), z: c.z + d * Math.sin(h) } };
}

// As it is kept in a layout
export const roundCamera = (cam) => Object.fromEntries(["eye", "center", "up"].map((k) => [k, Object.fromEntries(Object.entries(cam[k]).map(([x, n]) => [x, Math.round(n * 1e4) / 1e4]))]));

// The size of the plot in its panel, in percent. 100: as far away as the "default" camera (CAMERAS in azplot/plotly_fig.py),
// for which the server makes the 3D box fill the panel.
const USUAL_DISTANCE = 2.7575;
export const sizeOf = (cam) => Math.round((100 * USUAL_DISTANCE) / Math.hypot(...["x", "y", "z"].map((k) => cam.eye[k] - cam.center[k])));
export const cameraAtSize = (cam, size) => cameraAt(cam, { ...anglesOf(cam), distance: (100 * USUAL_DISTANCE) / Math.max(15, Math.min(400, size)) });

// views: [{ row, col, camera, turned }] of the 3D panels on screen. Set by the preview while it is shown: `turn` (show
// this camera), `read` (look at the screen now) and `ready` (wait until the screen shows the layout as it is now).
export function createView3d() {
  let views = [];
  const subs = new Set();
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  return {
    turn: null,
    read: null,
    ready: null,
    get: () => views,
    async now() { await this.ready?.(); this.read?.(); return views; },
    set(next) { if (!same(views, next)) { views = next; subs.forEach((f) => f()); } },
    subscribe(f) { subs.add(f); return () => subs.delete(f); },
  };
}

export const useViews = (store) => useSyncExternalStore(store.subscribe, store.get);
