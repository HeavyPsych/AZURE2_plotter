// Interactive Plotly preview. The server builds the figure from the same layout as the matplotlib preview
// (azplot/plotly_fig.py); this component draws it, re-labels the top energy axis after a zoom, selects a
// panel on click and can keep a zoom as the panel's limits, and a 3D view turned with the mouse as its camera.
import { useEffect, useRef, useState } from "react";
import { postJSON } from "./api.js";
import { askDelay, turningPanels, withoutSpin } from "./layout.js";
import { followLegend } from "./marks.js";
import { CONFIG, axisKey, axisRange, loadPlotly, topTicks, uprightTitles } from "./plotlyLib.js";
import { spinScenes } from "./spin.js";
import { roundCamera } from "./view3d.js";
import { Btn } from "./ui.jsx";

let SEQ = 0;
const CLIENT = Math.random().toString(36).slice(2); // one id per page load: the server orders requests per page

const differs = (a, b) => !!a && !!b && a.some((v, i) => Math.abs(v - b[i]) > 1e-9 * Math.max(1, Math.abs(v), Math.abs(b[i])));

// 3D cameras: what the figure asked for (Plotly's defaults fill the parts a preset leaves out) and what is shown
const CAM_DEFAULT = { eye: { x: 1.25, y: 1.25, z: 1.25 }, center: { x: 0, y: 0, z: 0 }, up: { x: 0, y: 0, z: 1 } };
const fullCam = (c) => Object.fromEntries(["eye", "center", "up"].map((k) => [k, { ...CAM_DEFAULT[k], ...(c?.[k] || {}) }]));
// The live camera, not the layout's: plotly.js 3.1 stores a turned camera in the layout (and fires
// plotly_relayout) only on a mouseup on the 3D canvas, so a drag released outside the scene is never stored,
// and after a wheel zoom it stores the camera from before the zoom.
const shownCam = (g, sid) => {
  const fl = g?._fullLayout?.[sid];
  let c = null;
  try { c = fl?._scene?.getCamera?.(); } catch { c = null; }
  c = c || fl?.camera;
  return c ? fullCam({ eye: c.eye, center: c.center, up: c.up }) : null;
};
// 1e-4: finer than a kept camera is stored (4 decimals, roundCamera) is not a turn; a turn by the mouse is far larger
const camDiffers = (a, b) => !!a && !!b && ["eye", "center", "up"].some((k) => "xyz".split("").some((x) => Math.abs(a[k][x] - b[k][x]) > 1e-4));
// A panel's content without its cell, to follow a panel that moved (a swap) from one figure to the next
const stable = (v) => (Array.isArray(v) ? `[${v.map(stable).join(",")}]`
  : v && typeof v === "object" ? `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${stable(v[k])}`).join(",")}}`
    : JSON.stringify(v ?? null));
const panelSigs = (lay) => Object.fromEntries((lay?.panels || []).map(({ row, col, ...rest }) => [`${row},${col}`, stable(rest)]));

export default function PlotlyPreview({ layout, stamp, quantityOverride, selected, onSelect, onKeepZoom, onKeepCamera, fit, active = true, version, switcher, view3d }) {
  const box = useRef(null);
  const gd = useRef(null);
  const [width, setWidth] = useState(0);
  const [res, setRes] = useState(null);         // { figure, meta }
  const [lib, setLib] = useState(window.Plotly || null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [zoomed, setZoomed] = useState(false);
  const [turned, setTurned] = useState(false);  // a 3D view shows another camera than its figure asks for
  const figCams = useRef({});                   // scene id -> the camera the figure on screen asked for
  // the 3D panels on screen, by cell "r,c": their scene id, the camera asked for, and every panel's content
  const drawn = useRef({ sid: {}, asked: {}, sigs: {} });
  const [size, setSize] = useState(null);       // plot-area geometry, for the selection outline
  const initial = useRef({});
  const metaRef = useRef(null);
  const failed = useRef(null);                  // the figure that could not be built or drawn
  const ctrl = useRef(null);

  useEffect(() => {
    if (!active || lib) return;
    loadPlotly(version).then(setLib).catch((e) => { failed.current = "library"; setError(e); });
  }, [active, lib, version]);

  useEffect(() => {
    const el = box.current;
    if (!el) return undefined;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    setWidth(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  // "fit to window": the server scales every size (fonts, lines, figure) by the same factor
  const natural = (layout.figure?.width_in || 7.5) * 96;
  // the canvas has 8 px padding on each side; steps of 2% so a small resize does not rebuild the figure
  const scale = fit && width ? Math.max(0.2, Math.min(4, Math.floor(((width - 20) / natural) * 50) / 50)) : 1;
  const body = JSON.stringify({ layout: withoutSpin(layout), quantity_override: quantityOverride || null, scale });

  const shown = useRef({});                    // body and stamp of the figure that the server built last
  const askedAt = useRef(0);
  const wanted = useRef(body);                  // the figure of the layout as it is now
  const onScreen = useRef(null);                // the figure that is drawn, cameras included
  const look = useRef(0);                       // counts the figures, without those that are drawn again after new output
  wanted.current = body;
  useEffect(() => {
    if (!active) return undefined;
    if (shown.current.body === body && shown.current.stamp === stamp) {
      // back to the figure on screen (e.g. undo) while another one is being built: drop that build, or it
      // would arrive later and replace the right figure with the wrong one
      ctrl.current?.abort();
      SEQ += 1;
      setBusy(false);
      return undefined;
    }
    const t = setTimeout(async () => {
      ctrl.current?.abort();
      const c = new AbortController();
      ctrl.current = c;
      const seq = ++SEQ;
      askedAt.current = Date.now();
      setBusy(true);
      try {
        const r = await postJSON("/api/plotly", { ...JSON.parse(body), seq, client: CLIENT }, { signal: c.signal });
        if (r.superseded || seq !== SEQ) return;
        setRes({ ...r, body, sigs: panelSigs(JSON.parse(body).layout) });
        setError(null);
        shown.current = { body, stamp };
      } catch (e) {
        if (e.name !== "AbortError") { failed.current = body; setError(e); }
      } finally {
        if (seq === SEQ) setBusy(false);
      }
    }, askDelay(shown.current.body !== body, Date.now() - askedAt.current));
    return () => clearTimeout(t);
  }, [body, stamp, active]);

  // the 3D views on screen, for the Export box (view3d.js); asked for by it, a view is turned like by the mouse
  const tellViews = () => view3d?.set((metaRef.current?.panels || []).filter((p) => p.scene).map((p) => {
    const camera = shownCam(gd.current, p.scene);
    return camera && { row: p.row, col: p.col, camera: roundCamera(camera), turned: camDiffers(camera, figCams.current[p.scene]) };
  }).filter(Boolean));
  const readTurn = () => {
    if (!gd.current) return;
    setTurned(Object.entries(figCams.current).some(([sid, a]) => camDiffers(shownCam(gd.current, sid), a)));
    tellViews();
  };
  // plotly.js moves the camera a little after its last event (it eases out), so read it again when it is still
  const still = useRef(null);
  const sawTurn = () => {
    readTurn();
    clearTimeout(still.current);
    still.current = setTimeout(readTurn, 250);
  };
  useEffect(() => {
    if (!view3d) return undefined;
    view3d.turn = ({ row, col }, camera) => {
      const p = (metaRef.current?.panels || []).find((q) => q.scene && q.row === row && q.col === col);
      if (p && gd.current && window.Plotly) window.Plotly.relayout(gd.current, { [`${p.scene}.camera`]: camera }).then(sawTurn);
    };
    view3d.read = tellViews;
    // an export right after an edit would take the cameras of the old figure, by cell: wait for the new one
    view3d.ready = async () => {
      for (const t0 = Date.now(); onScreen.current !== wanted.current; await new Promise((r) => { setTimeout(r, 50); })) {
        if ([wanted.current, "library"].includes(failed.current)) return;      // its error is shown; there is no view to take
        if (Date.now() - t0 > 60000) throw new Error("The preview is still being drawn. Export again when it is done.");
      }
    };
    return () => { clearTimeout(still.current); view3d.turn = null; view3d.read = null; view3d.ready = null; view3d.set([]); };
  }, [view3d]); // eslint-disable-line react-hooks/exhaustive-deps

  // 3D panels that turn by themselves (Channel: Turn by itself). Only on the screen: the figure on the server knows nothing of it.
  const turning = turningPanels(layout, res?.meta?.panels);
  const turns = active && !!lib && turning.length > 0;
  const spins = useRef([]);
  spins.current = turning;
  const [paused, setPaused] = useState(() => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches || false);
  const waits = useRef(paused);
  waits.current = paused;
  const wasOn = useRef(null);
  useEffect(() => {
    const on = turning.length > 0;
    if (res && wasOn.current === false && on) setPaused(false);      // just switched on: go, whatever was paused before
    if (res) wasOn.current = on;
  }, [res, turning.length]);
  useEffect(() => {
    if (!turns || !gd.current) return undefined;
    const stop = spinScenes(gd.current, () => spins.current, () => waits.current);
    const say = setInterval(() => { if (!waits.current) tellViews(); }, 250);      // the angles shown in the side panes
    return () => { stop(); clearInterval(say); readTurn(); };
  }, [turns]); // eslint-disable-line react-hooks/exhaustive-deps
  const pause = () => { setPaused(!paused); readTurn(); };

  const relabelTop = () => {
    const g = gd.current;
    const meta = metaRef.current;
    if (!g || !meta || !lib) return;
    const upd = {};
    meta.panels.filter((p) => p.top).forEach((p) => {
      const r = axisRange(g, p.x);
      if (!r) return;
      const { pos, text } = topTicks(p, Math.min(...r), Math.max(...r));
      upd[`${axisKey(p.top)}.tickvals`] = pos;
      upd[`${axisKey(p.top)}.ticktext`] = text;
    });
    if (Object.keys(upd).length) lib.relayout(g, upd);
  };

  const currentRanges = () => {
    const out = {};
    (metaRef.current?.panels || []).filter((p) => p.view === "2d" && p.x).forEach((p) => {
      out[`${p.row},${p.col}`] = { x: axisRange(gd.current, p.x), y: axisRange(gd.current, p.y), p };
    });
    return out;
  };

  // what the user changed on screen by hand, to put it back when the same figure is drawn again because its run wrote new output
  const byHand = () => {
    const g = gd.current, ranges = {};
    Object.entries(currentRanges()).forEach(([k, v]) => ["x", "y"].forEach((a) => {
      const key = axisKey(v.p[a]);
      if (differs(v[a], initial.current[k]?.[a])) ranges[`${key}.range`] = [...g._fullLayout[key].range];
    }));
    const steps = (g._fullLayout.sliders || []).map((s) => (s.active > 0 ? s.steps[s.active]?.args : null)).filter(Boolean);
    return { ranges, steps };
  };

  useEffect(() => {
    const g = gd.current;
    if (!lib || !res || !g) return undefined;
    let cancelled = false;
    const f = res.figure;
    const again = g._fullLayout && onScreen.current === res.body ? byHand() : null;
    if (!again) look.current += 1;
    f.layout.legend = { ...f.layout.legend, uirevision: look.current };           // entries hidden by a click stay hidden while it is the same
    metaRef.current = res.meta;
    const fig = { data: f.data, layout: f.layout, frames: f.frames || [], config: CONFIG };
    // cameras: copied before drawing (plotly.js changes the objects it is given)
    const now3d = (res.meta.panels || []).filter((p) => p.scene);
    const scenes = now3d.map((p) => p.scene);
    const asked = Object.fromEntries(scenes.map((sid) => [sid, fullCam(f.layout[sid]?.camera)]));
    // What each 3D panel on screen shows, by cell: scene ids follow grid order, so they move to another panel
    // when a 3D panel comes, goes or changes view earlier in the grid.
    const prev = drawn.current;
    const before = Object.fromEntries(Object.entries(prev.sid).map(([cell, sid]) => [cell, { shown: shownCam(g, sid), asked: prev.asked[cell] }]));
    const sigs = res.sigs || {};
    // where a 3D panel of the new figure was: its own cell, or the one it moved from (same content, and that
    // cell's panel changed); a panel edited in place stays in its cell
    const from = (cell) => {
      if (before[cell] && prev.sigs[cell] === sigs[cell]) return cell;
      const moved = Object.keys(before).filter((o) => o !== cell && prev.sigs[o] === sigs[cell] && sigs[o] !== prev.sigs[o]);
      if (moved.length === 1) return moved[0];
      return before[cell] ? cell : null;
    };
    // frames (angle sliders) are replaced whole by newPlot; react otherwise. (newPlot on every draw broke 3D:
    // a pick on the new WebGL canvas threw inside gl-plot3d's render loop, which then stops for good.)
    uprightTitles(lib, f.layout).then(() => {
      if (cancelled) return null;
      const draw = f.frames?.length || g.__azFrames ? lib.newPlot(g, fig) : lib.react(g, fig);
      g.__azFrames = !!f.frames?.length;
      return draw;
    }).then(async () => {
      if (cancelled) return;
      figCams.current = asked;
      drawn.current = { sid: Object.fromEntries(now3d.map((p) => [`${p.row},${p.col}`, p.scene])),
        asked: Object.fromEntries(now3d.map((p) => [`${p.row},${p.col}`, asked[p.scene]])), sigs };
      // Plotly's "Reset camera to last save" returns to scene.viewInitial, which plotly.js 3.1 records only when
      // the scene is created: make it the camera this figure asks for (the panel's preset or kept view)
      scenes.forEach((sid) => {
        const sc = g._fullLayout[sid]?._scene;
        // plotly.js keeps the numbers 18 px and the axis titles 30 px more from the 3D box at any figure size, which
        // pushed the titles out of a preview drawn at 40%: scale these gaps with everything else
        const ax = sc?.axesOptions, k = res.meta?.scale || 1;
        if (ax?._defaultTickPad && ax._defaultLabelPad) {
          ax.tickPad = ax._defaultTickPad.map((v) => v * k);
          ax.labelPad = ax._defaultLabelPad.map((v) => v * k);
          ax.azGaps?.(g._fullLayout);           // distances chosen under "Axes": already at this scale
          sc.glplot?.redraw?.();
        }
        if (sc?.viewInitial) sc.viewInitial = { ...sc.viewInitial, ...JSON.parse(JSON.stringify(asked[sid])) };
      });
      // a turned 3D view stays through redraws, unless the figure now asks for another camera (a preset was
      // chosen, or a view kept). react keeps it by itself only if plotly.js stored it (each scene has a
      // uirevision); newPlot always forgets it. Put back what was shown where it was lost.
      const back = {};
      now3d.forEach((p) => {
        const b = before[from(`${p.row},${p.col}`)];
        if (b?.shown && b.asked && !camDiffers(b.asked, asked[p.scene]) && camDiffers(b.shown, shownCam(g, p.scene))) back[`${p.scene}.camera`] = b.shown;
      });
      if (Object.keys(back).length) await lib.relayout(g, back);
      if (cancelled) return;
      sawTurn();
      onScreen.current = res.body;
      // double-click and "Reset axes" go back to ranges plotly.js 3.1 records only on the first draw into an
      // empty graph (_doPlot: saveRangeInitial). After a react they were the old figure's (an old linear range
      // on a new log axis). Record this figure's, as plotly.js's own saveRangeInitial(gd, true) does.
      const fl = g._fullLayout;
      Object.keys(fl).filter((k) => /^[xy]axis\d*$/.test(k)).forEach((k) => {
        const ax = fl[k];
        if (!ax || !Array.isArray(ax.range)) return;
        const a = ax.autorange;
        ax._rangeInitial0 = a === "min" || a === "max reversed" ? undefined : ax.range[0];
        ax._rangeInitial1 = a === "max" || a === "min reversed" ? undefined : ax.range[1];
        ax._autorangeInitial = a;
      });
      initial.current = currentRanges();
      setZoomed(false);
      setSize({ ...g._fullLayout._size });
      g.removeAllListeners?.("plotly_relayout");
      g.removeAllListeners?.("plotly_relayouting");
      g.removeAllListeners?.("plotly_restyle");
      g.on("plotly_restyle", () => followLegend(lib, g));             // a click on an entry of the legend
      // fired while a 3D view is being turned or zoomed, wherever the mouse is released
      g.on("plotly_relayouting", (ev) => {
        if (Object.keys(ev || {}).some((k) => /^scene\d*\.camera/.test(k))) sawTurn();
      });
      g.on("plotly_relayout", (ev) => {
        const keys = Object.keys(ev || {});
        if (!keys.length || keys.every((k) => /tickvals|ticktext/.test(k))) return;   // our own relabel
        if (keys.some((k) => /^scene\d*\.camera/.test(k))) sawTurn();
        if (keys.some((k) => /range|autorange/.test(k))) {
          relabelTop();
          const now = currentRanges();
          setZoomed(Object.entries(now).some(([k, v]) => differs(v.x, initial.current[k]?.x) || differs(v.y, initial.current[k]?.y)));
        }
      });
      await followLegend(lib, g);             // entries that a click hid stay hidden through a redraw
      if (again && Object.keys(again.ranges).length) await lib.relayout(g, again.ranges);
      for (const [names, how] of again?.steps || []) await lib.animate(g, names, { ...how, mode: "immediate", transition: { duration: 0 }, frame: { duration: 0, redraw: true } });
    }).catch((e) => { if (!cancelled) { failed.current = res.body; setError(e); } });
    return () => { cancelled = true; };
  }, [lib, res]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const el = gd.current;      // React clears gd.current before this cleanup runs
    return () => { if (el && window.Plotly) window.Plotly.purge(el); };   // frees the graph and its WebGL contexts
  }, []);

  const onClick = (e) => {
    const g = gd.current;
    const fl = g?._fullLayout;
    if (!fl || !res) return;
    const rect = g.getBoundingClientRect();
    const { l, t, w, h } = fl._size;
    const fx = (e.clientX - rect.left - l) / w;
    const fy = 1 - (e.clientY - rect.top - t) / h;
    const p = res.meta.panels.find((q) => fx >= q.domain[0] && fx <= q.domain[1] && fy >= q.domain[2] && fy <= q.domain[3]);
    if (p) onSelect({ row: p.row, col: p.col });
  };

  const keep = () => {
    const now = currentRanges();
    const items = [];
    Object.entries(now).forEach(([k, v]) => {
      const was = initial.current[k];
      const it = { row: v.p.row, col: v.p.col };
      if (differs(v.x, was?.x)) it.xlim = v.x;
      if (differs(v.y, was?.y)) it.ylim = v.y;
      if (it.xlim || it.ylim) items.push(it);
    });
    if (items.length) onKeepZoom(items);
  };

  const keepCamera = () => {
    const items = [];
    (metaRef.current?.panels || []).filter((p) => p.scene).forEach((p) => {
      const now = shownCam(gd.current, p.scene);
      if (camDiffers(now, figCams.current[p.scene])) items.push({ row: p.row, col: p.col, camera: roundCamera(now) });
    });
    if (items.length) onKeepCamera(items);
  };

  const selP = res && selected ? res.meta.panels.find((q) => q.row === selected[0] && q.col === selected[1]) : null;
  const meta = res?.meta;
  return (
    <div className="preview">
      <div className="preview-bar">
        {switcher}
        <div className="preview-say">
          {busy || (active && !lib && !error) ? <span className="tag run">{lib ? "building…" : "loading Plotly…"}</span>
            : meta && <span className="dim">{Math.round(meta.width)} × {Math.round(meta.height)} px{meta.scale !== 1 ? ` (shown at ${Math.round(meta.scale * 100)}%)` : ""}</span>}
          {zoomed && <Btn kind="primary" onClick={keep} title="write the zoomed x/y ranges into the panels' limits (undo brings them back)">Keep this zoom</Btn>}
          {turns && <Btn onClick={pause} title="stop the turning plot where it is, or let it go on. Its speed and direction: Channel, in the panel editor">{paused ? "Turn" : "Pause"}</Btn>}
          {turned && !(turns && !paused) && onKeepCamera && <Btn kind="primary" onClick={keepCamera} title="store the turned 3D view in the panel (Channel: Camera), so a reload, a saved layout and the command line use it (exports from this page save what is on screen anyway); undo brings the old one back">Keep this camera</Btn>}
          <span className="dim">Hover for values, drag to zoom, double-click to reset. Drag a 3D panel to turn it, wheel to zoom it. Click a legend entry to hide it, or a panel to edit it.</span>
        </div>
      </div>
      {error && <div className="error"><pre>{String(error.message || error)}</pre></div>}
      {meta?.warnings?.length > 0 && (
        <ul className="warnlist">{meta.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
      )}
      <div className="preview-canvas plotly-host" ref={box}>
        <div className="preview-stack" onClick={onClick}>
          <div ref={gd} className="plotly-gd" />
          {selP && size && (
            <div className="sel-box" style={{
              left: size.l + selP.domain[0] * size.w, top: size.t + (1 - selP.domain[3]) * size.h,
              width: (selP.domain[1] - selP.domain[0]) * size.w, height: (selP.domain[3] - selP.domain[2]) * size.h,
            }} />
          )}
        </div>
      </div>
    </div>
  );
}
