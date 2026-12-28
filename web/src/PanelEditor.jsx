// Everything about one panel: y quantity and units, energy frames, limits, labels, resonances, residual, series.
import { useEffect, useState } from "react";
import { getJSON } from "./api.js";
import {
  angleText, angularSeries, diffAngle, extrapSeries, FRAME_LABELS, insideAngles, MANY_SETS, sameKey, segmentTies,
  sortSeries, testAngle,
} from "./layout.js";
import { jpiText, keepLevels } from "./levels.js";
import SeriesEditor from "./SeriesEditor.jsx";
import { Btn, Cap, Check, Color, Num, Range, Row, Section, Sel, Text, fmt, times } from "./ui.jsx";
import { anglesOf, cameraAt, cameraAtSize, roundCamera, sizeOf, useViews } from "./view3d.js";

const FRAME_OPTS = ["Ex", "Ecm", "Elab"].map((k) => [k, FRAME_LABELS[k]]);
const LOCS = ["best", "upper right", "upper left", "lower left", "lower right", "right", "center left",
  "center right", "lower center", "upper center", "center"];

// Panel label: the text in a corner of each panel (Fill grid puts the angle there).
// Shapes are matplotlib's BoxStyles; "none" draws the text alone.
const SHAPES = [["none", "none (text only)"], ["square", "rectangle"], ["round", "rounded rectangle"],
  ["round4", "rounded, softer"], ["circle", "circle"], ["ellipse", "ellipse"], ["sawtooth", "sawtooth"],
  ["roundtooth", "wavy"], ["larrow", "arrow pointing left"], ["rarrow", "arrow pointing right"], ["darrow", "double arrow"]];
const PLACES = {
  "top right": { x: 0.95, y: 0.95, ha: "right", va: "top" },
  "top left": { x: 0.05, y: 0.95, ha: "left", va: "top" },
  "top centre": { x: 0.5, y: 0.95, ha: "center", va: "top" },
  "bottom right": { x: 0.95, y: 0.05, ha: "right", va: "bottom" },
  "bottom left": { x: 0.05, y: 0.05, ha: "left", va: "bottom" },
  "bottom centre": { x: 0.5, y: 0.05, ha: "center", va: "bottom" },
  centre: { x: 0.5, y: 0.5, ha: "center", va: "center" },
};
const placeOf = (t) => Object.keys(PLACES).find((k) => Object.entries(PLACES[k]).every(([f, v]) => t[f] === v)) || "custom";
const LABEL_COLORS = ["#000000", "#ffffff", "#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9"];

const GRID_COLORS = ["#ffffff", "#bdbdbd", "#666666", "#000000", "#E69F00", "#56B4E9", "#D55E00"];   // on a surface

function PanelLabel({ t, onChange }) {
  const setT = (patch) => onChange({ ...t, ...patch });
  const boxed = t.shape && t.shape !== "none";
  const shown = t.show !== false;
  const tick = <Row label="Show" title="hide the label and keep its text"><Check value={shown} onChange={(v) => setT({ show: v })} /></Row>;
  if (!shown) return tick;
  return (
    <>
      {tick}
      <Row label="Text"><Text live={400} value={t.s} onChange={(v) => setT({ s: v })} width="17em" placeholder="e.g. $150^\circ$  (empty: no label)" /></Row>
      <p className="hint">LaTeX works with or without $ signs: <code>150^\circ</code>, <code>^{"{11}"}B(p,\alpha_0)</code>. Between $ signs, letters are slanted: <code>$\theta = 150^\circ$</code>.</p>
      <Row label="Place">
        <Sel value={placeOf(t)} options={[...Object.keys(PLACES), ["custom", "custom (below)"]]}
          onChange={(k) => PLACES[k] && setT(PLACES[k])} />
      </Row>
      <Row label="Position" title="anchor point in axes fractions: 0 = left/bottom edge, 1 = right/top edge">
        <Cap label="x (0 to 1)"><Num value={t.x} step={0.01} onChange={(v) => setT({ x: v })} width={60} /></Cap>
        <Cap label="y (0 to 1)"><Num value={t.y} step={0.01} onChange={(v) => setT({ y: v })} width={60} /></Cap>
        <Cap label="anchor, sideways"><Sel value={t.ha} options={["left", "center", "right"]} onChange={(v) => setT({ ha: v })} /></Cap>
        <Cap label="anchor, up/down"><Sel value={t.va} options={["top", "center", "bottom"]} onChange={(v) => setT({ va: v })} /></Cap>
      </Row>
      <Row label="Font">
        <Cap label="size (pt)" title="empty: the figure's axis-title size">
          <Num value={t.fontsize} nullable placeholder="auto" step={1} onChange={(v) => setT({ fontsize: v })} width={60} /></Cap>
        <Cap label="colour"><Color value={t.color} palette={LABEL_COLORS} allowAuto={false} onChange={(v) => setT({ color: v })} /></Cap>
      </Row>
      <Row label="Shape">
        <Sel value={t.shape || "none"} options={SHAPES}
          onChange={(v) => setT({ shape: v, ...(v !== "none" && v !== "square" && !(t.lw > 0) ? { lw: 1 } : {}) })} />
      </Row>
      {boxed && (
        <>
          <Row label="Border" title="width 0: no border">
            <Cap label="width (pt)"><Num value={t.lw} step={0.25} min={0} onChange={(v) => setT({ lw: v })} width={60} /></Cap>
            <Cap label="colour"><Color value={t.edgecolor} palette={LABEL_COLORS} allowAuto={false} onChange={(v) => setT({ edgecolor: v })} /></Cap>
          </Row>
          <Row label="Fill" title="opacity 0: transparent">
            <Cap label="opacity (0 to 1)"><Num value={t.alpha} step={0.1} min={0} max={1} onChange={(v) => setT({ alpha: v })} width={60} /></Cap>
            <Cap label="colour"><Color value={t.facecolor} palette={["#ffffff", "#f2f2f2", "#fff6d5", "#e8f1fb", "#000000"]} allowAuto={false} onChange={(v) => setT({ facecolor: v })} /></Cap>
          </Row>
          <Row label="Padding" title="space between the text and the border, in units of the font size">
            <Num value={t.pad} nullable placeholder="auto" step={0.05} min={0} onChange={(v) => setT({ pad: v })} width={60} />
            <span className="dim">× font size</span>
          </Row>
        </>
      )}
    </>
  );
}

// Plotly-only channel views: one reaction channel (all angles of an entrance -> exit pair) of one run.
const COLORSCALES = ["Viridis", "Cividis", "Plasma", "Inferno", "Magma", "Turbo", "Blues", "Greys", "YlOrRd", "Jet"];
const CAMERAS = [["default", "oblique"], ["top", "from above (E vs θ)"], ["front", "front (along E)"], ["side", "side (along θ)"]];

// (entrance, exit) pairs of a run with differential data at two or more angles, from /api/runs/{id}/segments
function channelOptions(info) {
  const found = {};
  (info?.segments || []).forEach((s) => {
    if (diffAngle(s) == null) return;
    const k = `${s.entrance},${s.exit}`;
    found[k] = found[k] || { entrance: s.entrance, exit: s.exit, name: s.channel, angles: new Set() };
    found[k].angles.add(`${s.isdiff === 1} ${Math.round(s.angle * 10) / 10}`);        // 90° lab is not 90° c.m.
  });
  // the same order as the server (azplot/plotly_fig.py channel_choices): most angles, then the lower pair
  return Object.values(found).filter((c) => c.angles.size >= 2)
    .sort((a, b) => b.angles.size - a.angles.size || a.entrance - b.entrance || a.exit - b.exit);
}

// what a channel view shows: its settings, its run, the channels to choose from and the data sets of the one in use
function channelOf(p, meta, runs, segs) {
  const C = { ...meta.defaults.panel.channel, ...(p.channel || {}) };
  const runId = C.run || p.series[0]?.run || runs[0]?.id || null;
  const opts = channelOptions(segs[runId]);
  const now = C.entrance == null ? opts[0] : C;
  const sets = (segs[runId]?.segments || []).filter((s) => now && s.entrance === now.entrance && s.exit === now.exit && diffAngle(s) != null)
    .sort(segmentTies);
  const isOn = (s) => !(C.hidden || []).some((k) => sameKey(k, s.segment_key));
  return { C, runId, opts, sets, isOn };
}

// The size and the height of the 3D view on screen. A typed one is kept in the panel, seen from the side it shows now.
function ViewSize({ p, store, onCamera }) {
  const v = useViews(store).find((q) => q.row === p.row && q.col === p.col);
  if (!v) return null;
  // the picture is moved at once: the figure of the server comes later, and the next value typed starts from what is on screen
  const show = (cam) => { store.turn?.(v, cam); onCamera(cam); };
  return (
    <Row label="Size, height" title="typed values are kept in the panel (Camera: kept view)">
      <Cap label="size (%)" title="100: the plot fills its panel at the usual height. The wheel does the same; then Keep this camera"><Num value={sizeOf(v.camera)} step={5} min={15} max={400} clip onChange={(x) => show(cameraAtSize(v.camera, x))} width={62} /></Cap>
      <Cap label="height (°)" title="0: level with the plot; 90: from straight above"><Num value={anglesOf(v.camera).height} step={5} min={-90} max={90} clip onChange={(x) => show(cameraAt(v.camera, { ...anglesOf(v.camera), height: x }))} width={62} /></Cap>
    </Row>
  );
}

function Channel({ p, set, view3d, meta, runs, segs, loadSegs, layoutRuns, dataShown }) {
  const { C, runId, opts, sets, isOn } = channelOf(p, meta, runs, segs);
  // the pull map is made of the data points: with them hidden it is drawn as the fit map, whose settings apply
  const pull = C.heat === "pull" && C.show_data !== false && dataShown !== false;
  useEffect(() => { if (runId && runs.some((r) => r.id === runId)) loadSegs(runId); }, [runId, runs, loadSegs]);
  const setC = (k, v) => set("channel", { ...C, [k]: v });
  const S = { ...meta.defaults.panel.channel.spin, ...(C.spin || {}) };
  const setS = (k, v) => setC("spin", { ...S, [k]: v });
  const runOpts = [[null, "same as first series"], ...Object.keys({ ...layoutRuns, ...Object.fromEntries(runs.map((r) => [r.id, 1])) })
    .map((id) => [id, runs.find((r) => r.id === id)?.label || layoutRuns[id]?.label || id])];
  const chan = C.entrance == null ? null : `${C.entrance},${C.exit}`;
  const view = p.view;
  const off = C.hidden || [];
  const nOn = sets.filter(isOn).length;
  return (
    <>
      <Row label="Run"><Sel value={C.run} options={runOpts} onChange={(v) => set("channel", { ...C, run: v, entrance: null, exit: null, hidden: [] })} /></Row>
      <Row label="Channel" title="entrance → exit pair; only pairs with differential data at two or more angles">
        <Sel value={chan} options={[[null, opts.length ? `automatic (${opts[0].name}, most angles)` : "automatic"],
          ...opts.map((o) => [`${o.entrance},${o.exit}`, `${o.name}  (${o.angles.size} angles)`])]}
          onChange={(v) => { const [e, x] = v ? v.split(",").map(Number) : [null, null]; set("channel", { ...C, entrance: e, exit: x, hidden: [] }); }} />
      </Row>
      <Row label="Angles" title="θ c.m. range in degrees; empty: all angles"><Range value={C.angles === "all" ? null : C.angles} onChange={(v) => setC("angles", v || "all")} /></Row>
      {view !== "slider" && (
        <Row label="Colours">
          <Cap label="scale"><Sel value={C.colorscale} options={COLORSCALES} onChange={(v) => setC("colorscale", v)} /></Cap>
          {view !== "heatmap" || !pull ? <Cap label="log scale" title="log z axis (3D) or log colour (heat map)"><Check value={C.zlog} onChange={(v) => setC("zlog", v)} /></Cap> : null}
          {view !== "stacked" && <Cap label="colour bar" title="the bar at the right that says which value each colour stands for. Without it the plot gets its room"><Check value={C.colorbar !== false} onChange={(v) => setC("colorbar", v)} /></Cap>}
        </Row>
      )}
      {(view === "surface" || (view === "heatmap" && !pull)) && (
        <Row label="Between angles" title="how the values between two angles are filled in. Neither is an R-matrix calculation">
          <Sel value={C.between} options={[["smooth", "smooth"], ["linear", view === "surface" ? "straight lines" : "one row per angle"]]} onChange={(v) => setC("between", v)} />
          {view === "surface" && <Check value={C.note !== false} onChange={(v) => setC("note", v)} label="note on the figure" title="the line “between the angles: …” at the top of the plot" />}
        </Row>
      )}
      {view === "surface" && (
        <Row label="On the surface">
          <Check value={C.grid !== false} onChange={(v) => setC("grid", v)} label="grid lines" title="thin lines at round energies and angles that follow the surface, to see its depth" />
          <Check value={C.curves} onChange={(v) => setC("curves", v)} label="curves" title="the fit and extrapolated curves of the angles" />
        </Row>
      )}
      {view === "surface" && C.grid !== false && (
        <Row label="Grid colour"><Color value={C.grid_color || "#ffffff"} allowAuto={false} palette={GRID_COLORS} onChange={(v) => setC("grid_color", v)} /></Row>
      )}
      {(view === "surface" || view === "stacked") && (
        <Row label="Camera" title="or drag the 3D panel in the Plotly preview to turn it, then Keep this camera">
          <Sel value={C.camera && typeof C.camera === "object" ? "kept" : (C.camera || "default")}
            options={C.camera && typeof C.camera === "object" ? [["kept", "kept view (from the preview)"], ...CAMERAS] : CAMERAS}
            onChange={(v) => { if (v !== "kept") setC("camera", v); }} /></Row>
      )}
      {(view === "surface" || view === "stacked") && (
        <>
          <ViewSize p={p} store={view3d} onCamera={(cam) => setC("camera", roundCamera(cam))} />
          <Row label="Turn by itself" title="around the vertical axis, in the Plotly preview and in the Interactive HTML. It waits while you hold the mouse, and goes on from there">
            <Check value={S.on} onChange={(v) => setS("on", v)} label="turn" />
          </Row>
          {S.on && (
            <>
              <Row label="">
                <Cap label="how"><Sel value={S.mode} options={[["turn", "all around"], ["swing", "back and forth"]]} onChange={(v) => setS("mode", v)} /></Cap>
                {S.mode === "swing" && <Cap label="to each side (°)"><Num value={S.swing} step={5} min={1} max={180} clip onChange={(v) => setS("swing", v)} width={62} /></Cap>}
              </Row>
              <Row label="">
                <Cap label={S.mode === "swing" ? "seconds, both ways" : "seconds per turn"} title="more seconds: slower"><Num value={S.seconds} step={5} min={1} max={3600} clip onChange={(v) => setS("seconds", v)} width={62} /></Cap>
                <Cap label={S.mode === "swing" ? "first to the" : "direction"} title="where the front of the plot goes"><Sel value={S.direction} options={[["left", "left"], ["right", "right"]]} onChange={(v) => setS("direction", v)} /></Cap>
              </Row>
            </>
          )}
        </>
      )}
      {view === "heatmap" && (
        <Row label="Heat map">
          <Cap label="colour shows"><Sel value={C.heat} options={[["fit", "fit"], ["pull", "pull (data − fit)/σ"]]} onChange={(v) => setC("heat", v)} /></Cap>
          {!pull && <Cap label="contours"><Check value={C.contour} onChange={(v) => setC("contour", v)} /></Cap>}
        </Row>
      )}
      {sets.length > 0 && (
        <>
          <div className="row"><span className="row-label">Data sets</span>
            <span className="row-ctl mini"><span className="dim">{nOn} of {sets.length} shown</span>
              <button className="link" onClick={() => setC("hidden", [])}>all</button>
              <button className="link" onClick={() => setC("hidden", sets.map((s) => s.segment_key))}>none</button></span></div>
          <div className="levellist datasets">
            {sets.map((s) => (
              <Check key={s.order} value={isOn(s)} title={`${s.source || ""}\n${s.file}, ${s.n} points`}
                label={`${angleText(s)}  ${s.label.replace(`${s.channel} `, "").replace(/ [\d.]+°$/, "")} (${s.n})`}
                onChange={(v) => setC("hidden", v ? off.filter((k) => !sameKey(k, s.segment_key)) : [...off, s.segment_key])} />
            ))}
          </div>
          <p className="hint">The curve of an angle goes with its last data set. {view === "surface" || view === "heatmap" ? `The ${view === "surface" ? "surface" : "map"} keeps every angle.` : ""}</p>
        </>
      )}
      <Row label="Data">
        <Cap label="show"><Check value={C.show_data} onChange={(v) => setC("show_data", v)} /></Cap>
        {view !== "heatmap" && <Cap label="error bars"><Check value={C.errorbars} onChange={(v) => setC("errorbars", v)} /></Cap>}
        <Cap label="marker"><Sel value={C.marker} options={meta.markers} onChange={(v) => setC("marker", v)} /></Cap>
        <Cap label="size (pt)"><Num value={C.ms} step={0.5} min={0.5} onChange={(v) => setC("ms", v)} width={50} /></Cap>
      </Row>
      {view !== "heatmap" && (
        <>
          <Row label="Data colour"><Color value={C.data_color} palette={meta.palette.slice(0, 6)} onChange={(v) => setC("data_color", v)} /></Row>
          <Row label="Fit line">
            {view !== "stacked" && <Cap label="colour"><Color value={C.fit_color} allowAuto={false} palette={meta.palette.slice(0, 6)} onChange={(v) => setC("fit_color", v)} /></Cap>}
            <Cap label="width (pt)"><Num value={C.fit_lw} step={0.25} min={0} onChange={(v) => setC("fit_lw", v)} width={50} /></Cap>
          </Row>
        </>
      )}
      <p className="hint">
        {view === "surface" && "Between the angles the surface is interpolation, not an R-matrix calculation; the lines on it are the curves of the angles. "}
        {view === "stacked" && "One fit curve per measured angle (colour = angle); click a legend entry to hide that angle. "}
        {view === "heatmap" && (C.between === "linear" || pull ? "Rows sit at the mean θ c.m. of each measured angle; empty cells have no data nearby. " : "Between the angles the map is interpolation, not an R-matrix calculation. ")}
        {view === "slider" && "The slider under the panel steps through the angles; ▶ plays them. "}
        The {view === "heatmap" ? "limits and title of the colours (Y axis)" : "limits and title of the vertical axis"}, and the energy frame and limits, come from the sections below.
      </p>
    </>
  );
}

const LS = [["--", "dashed"], ["-", "solid"], [":", "dotted"], ["-.", "dash-dot"]];

// Every .extrap curve of a run, to put any of them in a 2D panel: at an angle without data too. Each one is a series.
function ExtrapCurves({ p, meta, runs, segs, loadSegs, mode, style, onSeries }) {
  const [pick, setPick] = useState({});                 // the run and channel chosen here; null: those of the panel
  const C = (p.view || "2d") !== "2d" ? p.channel : null;
  const own = [C?.run, ...p.series.map((s) => s.run)].find((id) => runs.some((r) => r.id === id));
  const runId = runs.some((r) => r.id === pick.run) ? pick.run : own || runs[0]?.id;
  useEffect(() => { if (runId) loadSegs(runId); }, [runId, loadSegs]);
  const info = segs[runId];
  // by channel, then increasing angle; angle-integrated curves last
  const all = [...(info?.extrap || [])].sort((a, b) => a.entrance - b.entrance || a.exit - b.exit
    || (testAngle(a) ?? 1e3) - (testAngle(b) ?? 1e3) || a.index - b.index);
  const channels = [...new Set(all.map((t) => t.channel))];
  const exits = p.series.filter((s) => s.run === runId).map((s) => (s.test != null ? all.find((t) => t.index === s.test)
    : info?.segments?.find((g) => (s.segment_key ? sameKey(g.segment_key, s.segment_key) : g.order === s.segment)))?.channel);
  if (C?.exit != null) exits.unshift(all.find((t) => t.entrance === C.entrance && t.exit === C.exit)?.channel);
  const channel = channels.includes(pick.channel) || pick.channel === "all" ? pick.channel : exits.find((c) => channels.includes(c)) || "all";
  const ofChannel = all.filter((t) => channel === "all" || t.channel === channel), list = ofChannel.filter((t) => insideAngles(t, style));
  const isOf = (s, t) => s.kind === "extrap" && s.run === runId && s.test === t.index;
  const isOn = (t) => mode !== "none" && p.series.some((s) => isOf(s, t));
  const nOn = list.filter(isOn).length;
  const add = (ts) => onSeries((series) => ts.filter((t) => !series.some((s) => isOf(s, t)))
    .reduce((out, t) => [...out, extrapSeries(meta, out, runId, t, style)], series));
  const remove = (ts) => onSeries((series) => series.filter((s) => !ts.some((t) => isOf(s, t))));
  if (!runs.length) return null;
  return (
    <>
      {runs.length > 1 && <Row label="Curves of"><Sel value={runId} options={runs.map((r) => [r.id, r.label])} onChange={(v) => setPick({ run: v })} width="15em" /></Row>}
      {!info ? <p className="dim">loading curves…</p> : !all.length ? (
        <p className="hint">This run has no .extrap file. Run AZURE2 without data (menu choice 3) to write one.</p>
      ) : (
        <>
          {channels.length > 1 && <Row label="Channel"><Sel value={channel} options={[["all", "all channels"], ...channels.map((c) => [c, c])]} onChange={(v) => setPick({ run: runId, channel: v })} /></Row>}
          <div className="row"><span className="row-label" title="any calculated curve, at an angle without data too. Each one is added under Series">Add curves</span>
            <span className="row-ctl mini"><span className="dim">{nOn} of {list.length} added</span>
              <button className="link" onClick={() => add(list)}>all</button>
              <button className="link" onClick={() => remove(list)}>none</button></span></div>
          <div className="levellist datasets">
            {list.map((t) => <Check key={t.index} value={isOn(t)} label={t.label.replace(" extrap", "")} title={`${t.n} energies`} onChange={(v) => (v ? add : remove)([t])} />)}
          </div>
          {list.length < ofChannel.length && <p className="hint">{ofChannel.length - list.length} more outside the angle range.</p>}
          {nOn > 0 && <p className="hint">Change the colour, line and legend label of an added curve under Series.</p>}
        </>
      )}
    </>
  );
}

// AZURE2's .extrap curves at the angles of this panel (2D: of its segments; channel views: of the whole channel).
// flat: the picture shown now is made of the panel's series (a 2D panel, or any panel in matplotlib)
function Extrapolation({ p, set, meta, view, flat, mode, shown, onShow, onRangeAll, children }) {
  const X = { ...meta.defaults.panel.extrap, ...(p.extrap || {}) };
  const setX = (k, v) => set("extrap", { ...X, [k]: v });
  // the energy the limits are in is written down with them: another bottom axis later does not move the range
  const frame = X.eframe || (p.x_bottom === "angle" ? "Ex" : p.x_bottom);
  const setE = (k, v) => set("extrap", { ...X, eframe: frame, [k]: v });
  const limited = X.emin != null || X.emax != null, angles = X.amin != null || X.amax != null;
  const byHand = p.series.some((s) => s.kind === "extrap" || s.kind === "calc");
  return (
    <>
      <Row label="Show" title="the curve calculated without data that continues each fit, over its whole energy range">
        <Check value={shown} onChange={onShow} label={flat ? "at the angles of the data" : undefined} /></Row>
      {mode !== "panel" && <p className="hint">Now set for the whole figure ({mode === "all" ? "in every panel" : "nowhere"}). Changing it here makes every panel keep its own choice.</p>}
      {children}
      {(shown || (flat && byHand && mode !== "none")) && (
        <>
          <Row label="Energy range" title="only this part of the extrapolated curves is used, in this panel. An empty box is open: from the lowest, or up to the highest, calculated energy">
            <Num value={X.emin} nullable placeholder="lowest" width={76} onChange={(v) => setE("emin", v)} /> to
            <Num value={X.emax} nullable placeholder="highest" width={76} onChange={(v) => setE("emax", v)} /></Row>
          <Row label="Range is in"><Sel value={frame} options={FRAME_OPTS} onChange={(v) => setX("eframe", v)} /> MeV</Row>
          <Row label="Angle range" title="only the extrapolated curves at these c.m. angles are used, in this panel; an angular distribution is cut at them. An empty box is open. Curves without an angle, such as angle-integrated ones, stay">
            <Num value={X.amin} nullable placeholder="lowest" width={76} step={5} min={0} max={180} onChange={(v) => setX("amin", v)} /> to
            <Num value={X.amax} nullable placeholder="highest" width={76} step={5} min={0} max={180} onChange={(v) => setX("amax", v)} /> ° c.m.</Row>
          {onRangeAll && <Btn onClick={() => onRangeAll({ emin: X.emin, emax: X.emax, eframe: frame, amin: X.amin, amax: X.amax })}>{limited || angles ? "Use these ranges in every panel" : "Use all energies and angles in every panel"}</Btn>}
          {!flat && (limited || angles) && (view === "surface" || view === "heatmap") && <p className="hint">The {view === "surface" ? "surface" : "map"} covers only these ranges where it is made of extrapolated curves.</p>}
        </>
      )}
      {shown && (
        <>
          <Row label="Fit curve" title="the fit is known only at the measured energies; the extrapolated curve covers them too, in finer steps">
            <Sel value={X.fit !== false} options={[[true, "keep it too"], [false, "replace it"]]} onChange={(v) => setX("fit", v)} /></Row>
          {(flat || view !== "heatmap") && (
            <>
              <Row label="Colour" title={!flat && view === "stacked" ? "auto: the colour of the angle" : "auto: the colour of the fit it continues"}>
                <Color value={X.color} palette={meta.palette.slice(0, 6)} onChange={(v) => setX("color", v)} /></Row>
              <Row label="Line">
                <Cap label="style"><Sel value={X.ls} options={LS} onChange={(v) => setX("ls", v)} /></Cap>
                <Cap label="width (pt)"><Num value={X.lw} step={0.25} min={0} onChange={(v) => setX("lw", v)} width={55} /></Cap></Row>
              <Row label="Legend label"><Text live={400} value={X.label} onChange={(v) => setX("label", v)} width="13em" /></Row>
            </>
          )}
          {!flat && (view === "surface" || view === "heatmap") && <p className="hint">The {view === "surface" ? "surface" : "map"} is made of the extrapolated curves where an angle has one.</p>}
        </>
      )}
    </>
  );
}

// The angular distribution of a channel at any energy, made of the run's calculated curves at single angles
function AtOneEnergy({ p, meta, runs, segs, loadSegs, onChange }) {
  const [pick, setPick] = useState({ eframe: "Elab", points: true, window: 0.02 });
  const own = p.series.map((s) => s.run).find((id) => runs.some((r) => r.id === id));
  const runId = runs.some((r) => r.id === pick.run) ? pick.run : own || runs[0]?.id;
  useEffect(() => { if (runId) loadSegs(runId); }, [runId, loadSegs]);
  if (!runs.length) return <p className="hint">Add a run in the Runs tab first.</p>;
  const channels = segs[runId]?.angular, ch = channels?.find((c) => `${c.entrance}-${c.exit}` === pick.channel) || channels?.[0];
  const set = (more) => setPick((s) => ({ ...s, ...more }));
  const fits = !p.series.length || p.x_bottom === "angle";
  const [lo, hi] = ch ? ch.range[pick.eframe] : [0, 0], E = pick.energy, inside = E != null && E >= lo - 1e-9 && E <= hi + 1e-9;
  const add = () => onChange({
    ...p, ...(p.x_bottom === "angle" ? {} : { x_bottom: "angle", xlim: null, xlog: false, xlabel: "auto" }),
    series: [...p.series, ...angularSeries(meta, p.series, runId, ch, { energy: E, eframe: pick.eframe, window: pick.points ? pick.window : 0 })],
  });
  return (
    <>
      <Row label="Run"><Sel value={runId} options={runs.map((r) => [r.id, r.label])} onChange={(v) => set({ run: v, channel: null })} width="15em" /></Row>
      {!channels ? <p className="dim">loading curves…</p> : !ch ? (
        <p className="hint">This run has no channel with calculated curves at three or more angles. Add test segments at more angles to the deck and run AZURE2 without data (menu choice 3).</p>
      ) : (
        <>
          <Row label="Channel"><Sel value={`${ch.entrance}-${ch.exit}`} options={channels.map((c) => [`${c.entrance}-${c.exit}`, `${c.channel} (${c.angles} angles)`])} onChange={(v) => set({ channel: v })} /></Row>
          <Row label="Energy"><Num value={E ?? null} nullable step={0.1} width={76} placeholder="MeV" onChange={(v) => set({ energy: v })} />
            <Sel value={pick.eframe} options={FRAME_OPTS} onChange={(v) => set({ eframe: v })} /> MeV</Row>
          <p className="hint">Calculated from {fmt(lo, 4)} to {fmt(hi, 4)} MeV, at {ch.angles} angles from {fmt(ch.theta[0], 3)}° to {fmt(ch.theta[1], 4)}°. Between them the curve is interpolated.</p>
          <Row label="Data points" title="the points of this channel measured this close to the energy, from every data set">
            <Check value={pick.points} onChange={(v) => set({ points: v })} label="within" />
            {pick.points && <><Num value={pick.window} step={0.01} min={0} width={64} onChange={(v) => set({ window: v })} /> MeV</>}</Row>
          {!fits && <p className="hint">This panel is drawn against energy. Use an empty panel, or choose Angle (c.m.) under Bottom axis.</p>}
          {E != null && !inside && <p className="warn">This energy was not calculated.</p>}
          <Btn kind="primary" onClick={add} disabled={!fits || !inside}>Add the distribution</Btn>
        </>
      )}
    </>
  );
}

function Resonances({ p, set, meta, runs, layoutRuns }) {
  const R = p.resonances;
  const runId = R.run || p.series[0]?.run || null;
  const [levels, setLevels] = useState(null);
  const [err, setErr] = useState(null);
  const known = runs.some((r) => r.id === runId);
  useEffect(() => {
    setLevels(null);
    setErr(null);
    if (!runId || !known) return undefined;
    let live = true;
    getJSON(`/api/runs/${runId}/levels?observed=0`).then((r) => { if (live) setLevels(r.levels || []); }).catch((e) => { if (live) setErr(e); });
    return () => { live = false; };           // a late answer of the run chosen before is not this run's
  }, [runId, known]);
  const setR = (k, v) => set("resonances", { ...R, [k]: v });
  const chosen = Array.isArray(R.levels) ? R.levels : null;
  // the chosen levels stay the same levels when the deck gains or loses one
  useEffect(() => {
    if (!levels || !chosen) return;
    const k = keepLevels({ levels: chosen, keys: R.level_keys }, levels);
    if (k.levels !== chosen || k.keys !== (R.level_keys || null)) set("resonances", { ...R, levels: k.levels, level_keys: k.keys });
  }, [levels, chosen]); // eslint-disable-line react-hooks/exhaustive-deps
  const runOpts = [[null, "same as first series"], ...Object.keys({ ...layoutRuns, ...Object.fromEntries(runs.map((r) => [r.id, 1])) })
    .map((id) => [id, runs.find((r) => r.id === id)?.label || layoutRuns[id]?.label || id])];
  return (
    <>
      <Row label="Show levels"><Check value={R.show} onChange={(v) => setR("show", v)} /></Row>
      {R.show && (
        <>
          <Row label="From run"><Sel value={R.run} options={runOpts} onChange={(v) => setR("run", v)} /></Row>
          <Row label="Which">
            <Sel value={chosen ? "list" : "in_range"} options={[["in_range", "all inside the x range"], ["list", "chosen below"]]}
              onChange={(v) => setR("levels", v === "list" ? (levels || []).map((l) => l.index) : "in_range")} />
          </Row>
          {chosen && (
            <div className="levellist">
              {!levels && !err && <span className="dim">loading levels…</span>}
              {err && <span className="bad">{String(err.message)}</span>}
              {levels && (
                <>
                  <span className="mini">
                    <button className="link" onClick={() => setR("levels", levels.map((l) => l.index))}>all</button>
                    <button className="link" onClick={() => setR("levels", [])}>none</button>
                  </span>
                  {levels.map((l) => (
                    <Check key={l.index} value={chosen.includes(l.index)}
                      label={`${jpiText(l)}  E_x = ${l.E.toFixed(3)} MeV  (Γ ${fmt(times(l.total_width, 1e3), 3)} keV)`}
                      onChange={(v) => setR("levels", v ? [...chosen, l.index] : chosen.filter((x) => x !== l.index))} />
                  ))}
                </>
              )}
            </div>
          )}
          <Row label="Line colour"><Color value={R.color} allowAuto={false} palette={["#666666", "black", ...meta.palette.slice(0, 4)]} onChange={(v) => setR("color", v)} /></Row>
          <Row label="Line">
            <Cap label="style"><Sel value={R.ls} options={[["--", "dashed"], [":", "dotted"], ["-.", "dash-dot"], ["-", "solid"]]} onChange={(v) => setR("ls", v)} /></Cap>
            <Cap label="width (pt)"><Num value={R.lw} step={0.25} min={0} onChange={(v) => setR("lw", v)} width={55} /></Cap>
            <Cap label="opacity (0 to 1)"><Num value={R.alpha} step={0.05} min={0} max={1} onChange={(v) => setR("alpha", v)} width={55} /></Cap></Row>
          <Row label="Label"><Sel value={R.label} options={[["jpi", "Jπ"], ["jpi+E", "Jπ and E_x"], ["none", "none"]]} onChange={(v) => setR("label", v)} /></Row>
          {R.label !== "none" && (
            <Row label="Label place">
              <Cap label="position"><Sel value={R.label_pos} options={[["top", "top"], ["bottom", "bottom"]]} onChange={(v) => setR("label_pos", v)} /></Cap>
              <Cap label="direction"><Sel value={R.rotation} options={[[90, "vertical"], [0, "horizontal"]]} onChange={(v) => setR("rotation", v)} /></Cap>
              <Cap label="font size (pt)"><Num value={R.fontsize} step={1} min={4} onChange={(v) => setR("fontsize", v)} width={50} /></Cap>
            </Row>
          )}
          <Row label="Width shading" title="band E_R ± Γ_tot/2">
            <Cap label="show"><Check value={R.width_shade} onChange={(v) => setR("width_shade", v)} /></Cap>
            {R.width_shade && <Cap label="opacity (0 to 1)"><Num value={R.shade_alpha} step={0.05} min={0} max={1} onChange={(v) => setR("shade_alpha", v)} width={55} /></Cap>}</Row>
        </>
      )}
    </>
  );
}

export default function PanelEditor({ p, index, meta, runs, segs, loadSegs, layoutRuns, renderer, view3d, dataShown, extrapMode, extrapShown, onExtrapShow, onExtrapRange, onExtrapSeries, onFlatten,
  onChange, onAddSeries, onClear, onDelete }) {
  const set = (k, v) => onChange({ ...p, [k]: v });
  const view = p.view || "2d", angle = view === "2d" && p.x_bottom === "angle";
  const setView = (v) => {
    const C = { ...meta.defaults.panel.channel, ...(p.channel || {}) };
    // a channel view needs a run: take the first series' run, else the first registered one
    if (v !== "2d" && !C.run && !p.series.length && runs.length) C.run = runs[0].id;
    onChange({ ...p, view: v, channel: C });
  };
  // a title typed for one quantity or unit is wrong for another
  const ownLabel = ["auto", "", null, undefined].includes(p.ylabel) ? {} : { ylabel: "auto" };
  const units = p.quantity === "S" ? meta.s_units : meta.xs_units;
  const setSeries = (series) => onChange({ ...p, series });
  // in the channel views this is the first thing under Channel (it is what the height or the colour shows)
  const quantity = (
    <>
      <Row label="Quantity">
        <span className="seg">
          <button className={p.quantity === "xs" ? "on" : ""} onClick={() => p.quantity !== "xs" && onChange({ ...p, quantity: "xs", y_unit: null, ylim: null, ...ownLabel })}>Cross section</button>
          <button className={p.quantity === "S" ? "on" : ""} onClick={() => p.quantity !== "S" && onChange({ ...p, quantity: "S", y_unit: null, ylim: null, ...ownLabel })}>S-factor</button>
        </span>
      </Row>
      <Row label="Unit"><Sel value={p.y_unit} options={[[null, `default (${units[p.quantity === "S" ? 0 : 1]})`], ...units]} onChange={(v) => onChange({ ...p, y_unit: v, ylim: null, ...ownLabel })} /></Row>
    </>
  );
  const flat = view === "2d" || renderer !== "plotly";
  const X = { ...meta.defaults.panel.extrap, ...(p.extrap || {}) };
  const extrapolation = (
    <Section title="Extrapolated curves (.extrap)">
      <Extrapolation p={p} set={set} meta={meta} view={view} flat={flat} mode={extrapMode} shown={extrapShown} onShow={onExtrapShow} onRangeAll={onExtrapRange}>
        {flat && <ExtrapCurves p={p} meta={meta} runs={runs} segs={segs} loadSegs={loadSegs} mode={extrapMode} style={X} onSeries={onExtrapSeries} />}
      </Extrapolation>
    </Section>
  );
  const chan = view !== "2d" && renderer !== "plotly" ? channelOf(p, meta, runs, segs) : null;
  const chosen = chan ? chan.sets.filter(chan.isOn) : [];
  return (
    <div className="panel-editor">
      <div className="pe-head">
        <b>Panel ({p.row + 1}, {p.col + 1})</b>
        <span className="grow" />
        <Btn onClick={onClear} title="remove all series">Clear</Btn>
        <Btn kind="danger" onClick={onDelete}>Delete panel</Btn>
      </div>
      <Row label="View" title="2D is the normal panel; the others show a whole reaction channel and are drawn only by the Plotly view">
        <Sel value={view} options={Object.entries(meta.views || { "2d": "2D" })} onChange={setView} />
      </Row>
      {view !== "2d" && (
        <>
          {chan && (
            <div className="warn">
              <p>This view is drawn only in the Plotly preview (switch above the figure). matplotlib draws this panel's 2D series.</p>
              {!p.series.length && chosen.length > 0 && (
                <>
                  <p>It has none yet, so the picture is empty.{chosen.length > MANY_SETS ? " With this many data sets the button hides the panel's legend." : ""}{chan.C.angles !== "all" ? " The button takes every angle: it does not know the angle limits of the view." : ""}</p>
                  <Btn onClick={() => onFlatten(chan.runId, chosen)} title="data and fit of every data set ticked under Channel, one colour each. The view stays as it is in Plotly">
                    Draw {chosen.length === 1 ? "its data set" : `its ${chosen.length} data sets`} as 2D curves</Btn>
                </>
              )}
            </div>
          )}
          <Section title="Channel (Plotly view)">
            {quantity}
            <Channel p={{ ...p, view }} set={set} view3d={view3d} meta={meta} runs={runs} segs={segs} loadSegs={loadSegs} layoutRuns={layoutRuns} dataShown={dataShown} />
          </Section>
          {extrapolation}
        </>
      )}
      <Section title={`Series (${p.series.length})`} open={view === "2d"} right={<>
        {p.series.length > 1 && <Btn onClick={() => setSeries(sortSeries(p.series, segs, meta.palette))} title="by increasing emission angle; angle-integrated sets last. Each fit stays with its data, and colours do not change">Sort by angle</Btn>}
        <Btn kind="primary" onClick={onAddSeries}>+ Add</Btn></>}>
        {view !== "2d" && <p className="hint">The channel view above ignores these series; matplotlib and the 2D view draw them.</p>}
        {!p.series.length && <p className="hint">Empty panel. Use “+ Add” to put data, fits or extrapolations in it.</p>}
        {p.series.map((s, i) => (
          <SeriesEditor key={i} s={s} i={i} n={p.series.length} meta={meta} runs={runs} segs={segs}
            onChange={(ns) => setSeries(p.series.map((x, k) => (k === i ? ns : x)))}
            onMove={(d) => { const a = p.series.slice(); [a[i], a[i + d]] = [a[i + d], a[i]]; setSeries(a); }}
            onRemove={() => setSeries(p.series.filter((_, k) => k !== i))}
            onDuplicate={() => setSeries([...p.series.slice(0, i + 1), { ...s }, ...p.series.slice(i + 1)])} />
        ))}
      </Section>
      {view === "2d" && (
        <Section title="Angular distribution at an energy" open={false}>
          <AtOneEnergy p={p} meta={meta} runs={runs} segs={segs} loadSegs={loadSegs} onChange={onChange} />
        </Section>
      )}
      {view === "2d" && extrapolation}
      <Section title="Title" right={<span className="dim">{p.title_show === false ? "hidden" : p.title ? "" : "none"}</span>}>
        <Row label="Show" title="the text is kept while it is hidden"><Check value={p.title_show !== false} onChange={(v) => set("title_show", v)} /></Row>
        {p.title_show !== false && (
          <>
            <Row label="Text"><Text live={400} value={p.title} onChange={(v) => set("title", v)} width="16em" placeholder="no title" /></Row>
            <p className="hint">LaTeX works, with or without $ signs: <code>{"^{11}B(p,\\alpha_0)^{8}Be"}</code></p>
          </>
        )}
      </Section>
      <Section title="Panel label" right={<span className="dim">{p.text.show === false ? "hidden" : p.text.s ? "" : "none"}</span>}>
        <PanelLabel t={p.text} onChange={(t) => set("text", t)} />
      </Section>
      <Section title="Y axis">
        {view === "2d" && quantity}
        <Row label="Limits"><Range value={p.ylim} onChange={(v) => set("ylim", v)} /></Row>
        {(view === "2d" || view === "slider") && <Row label="Log scale"><Check value={p.ylog} onChange={(v) => set("ylog", v)} /></Row>}
        <Row label="Label"><Text live={400} value={p.ylabel} onChange={(v) => set("ylabel", v || "auto")} width="16em" placeholder="auto" /></Row>
      </Section>
      <Section title="X axes">
        <Row label="Bottom axis" title="an energy, or the angle for angular distributions (measured at one energy)">
          <Sel value={view !== "2d" && p.x_bottom === "angle" ? "Ex" : p.x_bottom} options={view === "2d" ? [...FRAME_OPTS, ["angle", FRAME_LABELS.angle]] : FRAME_OPTS}
            onChange={(v) => onChange({ ...p, x_bottom: v, xlim: null })} /></Row>
        {!angle && <Row label="Top axis"><Sel value={p.x_top} options={[[null, "none"], ...FRAME_OPTS]} onChange={(v) => set("x_top", v)} /></Row>}
        <Row label="Limits" title="in the bottom-axis frame"><Range value={p.xlim} onChange={(v) => set("xlim", v)} /></Row>
        <Row label="Log scale"><Check value={p.xlog} onChange={(v) => set("xlog", v)} /></Row>
        <Row label="Bottom label"><Text live={400} value={p.xlabel} onChange={(v) => set("xlabel", v || "auto")} width="16em" placeholder="auto" /></Row>
        {p.x_top && !angle && <Row label="Top label"><Text live={400} value={p.toplabel} onChange={(v) => set("toplabel", v || "auto")} width="16em" placeholder="auto" /></Row>}
      </Section>
      <Section title="Panel legend" open={false}>
        <Row label="Panel legend" title="used when the figure's Legend is set to 'in each panel'">
          <Cap label="show"><Check value={p.legend.show} onChange={(v) => set("legend", { ...p.legend, show: v })} /></Cap>
          <Cap label="position"><Sel value={p.legend.loc} options={LOCS} onChange={(v) => set("legend", { ...p.legend, loc: v })} /></Cap>
          <Cap label="columns"><Num value={p.legend.ncol} step={1} min={1} onChange={(v) => set("legend", { ...p.legend, ncol: v })} width={52} /></Cap>
        </Row>
        <p className="hint">Legend entries: click a series above and edit its “Legend label”.</p>
      </Section>
      {!angle && (
        <Section title="Resonance markers" open={p.resonances.show}>
          <Resonances p={p} set={set} meta={meta} runs={runs} layoutRuns={layoutRuns} />
        </Section>
      )}
      <Section title="Residual strip" open={p.residual.show}>
        <Row label="Show"><Check value={p.residual.show} onChange={(v) => set("residual", { ...p.residual, show: v })} /></Row>
        {p.residual.show && (
          <>
            <Row label="Kind"><Sel value={p.residual.kind} options={[["pull", "(data − fit)/σ"], ["ratio", "data / fit"]]} onChange={(v) => set("residual", { ...p.residual, kind: v })} /></Row>
            <Row label="Height ratio"><Num value={p.residual.height_ratio} step={0.05} min={0.05} onChange={(v) => set("residual", { ...p.residual, height_ratio: v })} /></Row>
            <Row label="Limits"><Range value={p.residual.ylim} onChange={(v) => set("residual", { ...p.residual, ylim: v })} /></Row>
            <Row label="Label"><Text live={400} value={p.residual.ylabel} onChange={(v) => set("residual", { ...p.residual, ylabel: v || "auto" })} placeholder="auto" /></Row>
          </>
        )}
      </Section>
    </div>
  );
}
