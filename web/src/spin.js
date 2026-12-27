// A 3D plot that turns by itself. The page uses it (PlotlyPreview.jsx), and azplot/plotly_fig.py writes this file into the
// exported HTML as it is: so it imports nothing, and "export" stands only at the start of a function.

// The camera moved `degrees` around the vertical line through the point it looks at: same height, same distance.
// Seen from above it goes against the clock, so the front of the plot moves to the left.
export function turnBy(cam, degrees) {
  const a = (degrees * Math.PI) / 180, x = cam.eye.x - cam.center.x, y = cam.eye.y - cam.center.y;
  return { ...cam, eye: { ...cam.eye, x: cam.center.x + x * Math.cos(a) - y * Math.sin(a), y: cam.center.y + x * Math.sin(a) + y * Math.cos(a) } };
}

// Turns scenes of the Plotly graph `gd` until the function it returns is called. list(): [[scene id, settings], ...], read for
// every picture, as is paused(). settings: { seconds, direction: "left" | "right", mode: "turn" | "swing", swing: degrees }.
// `seconds` is one full turn, or once there and back. Each step starts from the camera on screen, so a drag or the wheel counts.
export function spinScenes(gd, list, paused = () => false) {
  const number = (v, lo, hi, usual) => (typeof v === "number" && v >= lo && v <= hi ? v : usual);
  const state = {};
  let last = null, held = false, raf = 0;

  const turn = (sid, spin, dt) => {
    const fl = gd._fullLayout?.[sid], scene = fl?._scene;
    if (!scene?.glplot) return;
    const seconds = number(spin.seconds, 1, 3600, 30), sign = spin.direction === "right" ? -1 : 1;
    const wide = spin.mode === "swing" ? number(spin.swing, 1, 180, 30) : 0, key = `${seconds} ${sign} ${wide}`;
    if (state[sid]?.key !== key) state[sid] = { key, time: 0, sum: 0, stuck: false };      // new settings: from here on
    const st = state[sid], w = (2 * Math.PI) / seconds;
    let way = sign, by = (sign * dt * 360) / seconds;
    if (wide) {
      st.time = (st.time + dt) % seconds;
      way = sign * Math.cos(w * st.time) < 0 ? -1 : 1;
      by = sign * wide * Math.sin(w * st.time) - st.sum;
      if (by * way <= 0) return;                    // ahead of itself after a step over a bad angle (below)
    }
    const from = scene.getCamera();
    const put = (degrees) => {
      const camera = { ...turnBy(from, degrees), projection: fl.camera?.projection || { type: "perspective" } };
      scene.setViewport({ camera, aspectratio: fl.aspectratio });
      scene.glplot.redraw();
      fl.camera = camera;                           // the pictures saved from the page are drawn from these
      if (gd.layout?.[sid]) gd.layout[sid].camera = camera;
    };
    // An axis title at the back corner is cut. plotly.js 3.1 puts it there within about 2 degrees of a quarter turn, and says so in
    // lastCubeProps (4: an upper edge): step over those angles. Seen from low it is there most of the time: then nothing helps.
    const atBack = () => { const e = scene.glplot.axes?.lastCubeProps?.cubeEdges; return !!e && ((e[0] | e[1]) & 4) > 0; };
    put(by);
    if (!atBack()) st.stuck = false;
    else if (!st.stuck) {
      let more = 0;
      while (more < 5 && atBack()) { more += 0.25; put(by + way * more); }
      if (atBack()) { st.stuck = true; put(by); } else by += way * more;
    }
    st.sum += by;
  };

  const tick = (now) => {
    raf = requestAnimationFrame(tick);
    const dt = last === null ? 0 : Math.min(100, now - last) / 1000;      // no jump after the tab was hidden
    last = now;
    if (!held && dt > 0 && !paused()) list().forEach(([sid, spin]) => turn(sid, spin || {}, dt));
  };
  const down = () => { held = true; }, up = () => { held = false; };
  const ends = ["pointerup", "pointercancel", "blur"];
  gd.addEventListener("pointerdown", down);
  ends.forEach((k) => addEventListener(k, up));
  raf = requestAnimationFrame(tick);
  return () => {
    cancelAnimationFrame(raf);
    gd.removeEventListener("pointerdown", down);
    ends.forEach((k) => removeEventListener(k, up));
  };
}
