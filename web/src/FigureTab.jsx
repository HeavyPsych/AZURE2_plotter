import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { getJSON, postBlob, postJSON, sendJSON, downloadBlob, downloadText } from "./api.js";
import { tabStorage, useHistory, useLocalStorage, useTabStorage } from "./hooks.js";
import {
  MANY_SETS, freeName, startOf, addRunFits, angleColors, anyExtrap, applyGrid, aroundCell, axisOfSets, cellEnergy, clone, completeLayout, copyToAll, cornerText, dataSets, diffAngle, drawable, embedRuns, energyTag, energyText, extrapMode, extrapShown, filledPanels, inGrid,
  legendsTooWide, nameBesideEnergy,
  newLayout, newPanel, newSeries, oneLegend, outputStamp, panelIndexAt, removeRunFits, runFits, setExtrapRange, setOf, setPanelExtrap, styleRunFits, suggestGrids, updatePanel,
} from "./layout.js";
import AddSeries from "./AddSeries.jsx";
import GridSuggestions from "./GridSuggestions.jsx";
import PanelEditor from "./PanelEditor.jsx";
import Preview from "./Preview.jsx";
import PlotlyPreview from "./PlotlyPreview.jsx";
import { plotlyPictures } from "./plotlyFiles.js";
import ExportView from "./ExportView.jsx";
import { FigureRuns, useSameData } from "./RunFits.jsx";
import { createView3d } from "./view3d.js";
import { Btn, Cap, Check, ErrorBox, Num, Row, Section, Sel, Text } from "./ui.jsx";
import ScrollPane from "./ScrollPane.jsx";

// figure legends: placed outside the axes under automatic spacing ("best" and "center" are not valid there)
const LOCS = [["lower center", "below (lower center)"], ["upper center", "above (upper center)"], ["right", "right"],
  ["center right", "center right"], ["center left", "center left"], ["upper right", "upper right"],
  ["upper left", "upper left"], ["lower right", "lower right"], ["lower left", "lower left"]];

// Map layout run ids onto registry ids when the same folder and deck are already registered.
function remapRuns(layout, registry) {
  const map = {};
  Object.entries(layout.runs || {}).forEach(([id, spec]) => {
    if (registry.some((r) => r.id === id)) return;
    const hit = registry.find((r) => r.output_dir === spec.output_dir && r.deck === spec.deck);
    if (hit) map[id] = hit.id;
  });
  if (!Object.keys(map).length) return layout;
  const m = (id) => map[id] || id;
  const runs = {};
  Object.entries(layout.runs).forEach(([id, spec]) => { runs[m(id)] = spec; });
  return {
    ...layout, runs,
    panels: layout.panels.map((p) => ({
      ...p,
      resonances: { ...p.resonances, run: p.resonances?.run ? m(p.resonances.run) : p.resonances?.run ?? null },
      series: p.series.map((s) => ({ ...s, run: m(s.run) })),
      ...(p.channel?.run ? { channel: { ...p.channel, run: m(p.channel.run) } } : {}),   // 3D and heat-map views
    })),
  };
}

function GridMap({ layout, sel, onPick, onSwap, segs }) {
  const { rows, cols } = layout.figure;
  const cells = [];
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const i = panelIndexAt(layout, r, c);
      const p = i >= 0 ? layout.panels[i] : null;
      const first = p?.series.find((s) => s.kind === "data") || p?.series[0];
      const energy = p ? cellEnergy(p.series, segs) : "", lab = first ? nameBesideEnergy(first.label, energyTag(setOf(first, segs))) || "" : "";
      cells.push(
        <button key={`${r},${c}`} className={"cell" + (i === sel && i >= 0 ? " on" : "") + (p ? "" : " empty")}
          title={p ? p.series.map((s) => `${s.kind}: ${s.label || ""}`).join("\n") : "empty: click to create"}
          onClick={(e) => (e.shiftKey ? onSwap(r, c) : onPick(r, c))}>
          <span className="cell-rc">{r + 1},{c + 1}</span>
          {p && <span className="cell-n">{p.series.length} · {p.quantity === "S" ? "S" : "σ"}{energy && ` · ${energy}`}</span>}
          <span className="cell-lab">{lab}</span>
        </button>
      );
    }
  }
  return <div className="gridmap" style={{ gridTemplateColumns: `repeat(${cols}, 1fr)` }}>{cells}</div>;
}

function LabelSel({ value, onChange }) {
  const mode = value == null || value === "" ? "none" : value === "auto" ? "auto" : "custom";
  return (
    <span>
      <Sel value={mode} options={[["none", "none"], ["auto", "auto"], ["custom", "custom…"]]}
        onChange={(m) => onChange(m === "none" ? null : m === "auto" ? "auto" : "")} />
      {mode === "custom" && <Text value={value} onChange={onChange} width="10em" />}
    </span>
  );
}

// Numbers and titles of the axes in the Plotly view: sizes and distances in pt, lengths of the 3D box in times the usual.
// An empty box shows, in grey, what is used then.
const is3D = (v) => v === "surface" || v === "stacked";
const PT = 74;      // width of the boxes for sizes in points: "12.5" and the arrows, which are widest in Firefox

function AxesRows({ F, PL, set, reset, views }) {
  const three = views.some(is3D);
  const kinds = [...(views.some((v) => !is3D(v)) || !three ? ["axes2d"] : []), ...(three ? ["axes3d"] : [])];
  const usual = {
    axes2d: { tick_size: F.tick_size, title_size: F.label_size, tick_gap: 0, title_gap: 4 },
    axes3d: { tick_size: F.tick_size, title_size: +(0.8 * F.label_size).toFixed(1), tick_gap: 13.5, title_gap: 31.5 },
  };
  const box = (kind, k, label, title, more = {}) => (
    <Cap key={k} label={label} title={title}>
      <Num value={PL[kind]?.[k] ?? null} nullable placeholder={String(usual[kind][k] ?? 1)} width={PT} step={1} min={0} {...more} onChange={(v) => set(kind, k, v)} />
    </Cap>
  );
  const changed = kinds.some((kind) => Object.values(PL[kind] || {}).some((v) => v !== null && v !== undefined));
  return (
    <>
      {kinds.map((kind) => {
        const name = kind === "axes3d" ? "3D" : "2D";
        return (
          <Fragment key={kind}>
            <Row wide label={`${name} text size (pt)`}>
              {box(kind, "tick_size", "numbers", "the numbers along the axes, and those of the colour bar", { min: 1 })}
              {box(kind, "title_size", "titles", "axis titles such as E c.m. (MeV)", { min: 1 })}
            </Row>
            <Row wide label={`${name} distance (pt)`}>
              {box(kind, "tick_gap", "plot to numbers", "from the axis to its numbers", kind === "axes2d" ? { min: -50 } : {})}
              {box(kind, "title_gap", "numbers to title", kind === "axes2d" ? "from the numbers to the axis title. Plotly keeps the title clear of the numbers, so very small values change nothing" : "from the numbers to the axis title")}
            </Row>
            {kind === "axes3d" && (
              <Row wide label="3D axis length" title="1 is the usual length. The whole box is made smaller if a longer axis does not fit its panel">
                {[["len_x", "energy"], ["len_y", "angle"], ["len_z", "height"]].map(([k, l]) => box(kind, k, l, "times the usual length (0.2 to 5)", { step: 0.1, min: 0.2, max: 5 }))}
              </Row>
            )}
          </Fragment>
        );
      })}
      <Btn disabled={!changed} onClick={() => reset(kinds)}>Back to usual</Btn>
      <p className="hint">Only the Plotly view uses these; empty boxes follow <b>Text sizes</b>.{kinds.includes("axes2d") && <> The length of 2D axes follows from <b>Size and grid</b>.</>}{three && " To make the whole 3D box larger, turn the wheel over it."}</p>
    </>
  );
}

export default function FigureTab({ meta, runs, active = true }) {
  const saved = useMemo(() => {
    try { return completeLayout(meta, tabStorage.get("azplot.layout")); } catch { return null; }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const hist = useHistory(saved || newLayout(meta));
  const lay = hist.value;
  const setLay = hist.set;
  const [sel, setSel] = useTabStorage("azplot.sel", 0);
  const [segs, setSegs] = useState({});
  const [adding, setAdding] = useState(false);
  const [err, setErr] = useState(null);
  const [msg, setMsg] = useState(null);
  const [view3d] = useState(createView3d);      // the 3D views on screen: the preview tells, the Export box reads and turns
  const [pdpi, setPdpi] = useLocalStorage("azplot.previewDpi", 80);
  const [fitView, setFitView] = useLocalStorage("azplot.fit", true);
  const [layName, setLayName] = useTabStorage("azplot.layName", "figure");
  const [savedAs, setSavedAs] = useTabStorage("azplot.savedAs", null);      // {name, start}: the file that Save may replace without asking
  const [layouts, setLayouts] = useState([]);
  const [exp, setExp] = useLocalStorage("azplot.export", { formats: ["pdf"], dpi: 300, both: false, legend: false, folder: "" });
  const [busy, setBusy] = useState(null);
  const [copyGroups, setCopyGroups] = useState(["axes"]);
  // which preview draws the figure: a viewing choice of this browser, not part of the layout
  const [renderer, setRenderer] = useLocalStorage("azplot.renderer", "matplotlib");
  const pending = useRef(new Set());

  useEffect(() => { tabStorage.set("azplot.layout", lay); }, [lay]);
  const refreshLayouts = useCallback(() => getJSON("/api/layouts").then(setLayouts).catch(() => {}), []);
  useEffect(() => { refreshLayouts(); }, [refreshLayouts]);
  // ?layout=<name> in the address opens that saved layout (bookmarkable figures)
  useEffect(() => {
    const name = new URLSearchParams(window.location.search).get("layout");
    if (name && runs.length) loadLayout(name);
  }, [runs.length > 0]); // eslint-disable-line react-hooks/exhaustive-deps

  // the segments and .extrap curves of a run, read again when AZURE2 has written new files
  const loadSegs = useCallback(async (id) => {
    const at = runs.find((r) => r.id === id)?.status?.updated ?? null;
    if (!id || (segs[id] && segs[id].at === at) || pending.current.has(id)) return;
    pending.current.add(id);
    try {
      const r = await getJSON(`/api/runs/${id}/segments`);
      setSegs((s) => ({ ...s, [id]: { ...r, at } }));
    } catch { /* run not in registry: segment names unavailable */ }
    pending.current.delete(id);
  }, [segs, runs]);
  useEffect(() => {
    new Set(lay.panels.flatMap((p) => p.series.map((s) => s.run))).forEach((id) => {
      if (runs.some((r) => r.id === id)) loadSegs(id);
    });
  }, [lay, runs, loadSegs]);

  // keyboard undo / redo
  useEffect(() => {
    if (!active) return undefined;
    const h = (e) => {
      if (!(e.ctrlKey || e.metaKey) || ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
      if (e.key.toLowerCase() === "z" && !e.shiftKey) { e.preventDefault(); hist.undo(); }
      if ((e.key.toLowerCase() === "z" && e.shiftKey) || e.key.toLowerCase() === "y") { e.preventDefault(); hist.redo(); }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [hist, active]);

  const F = lay.figure;
  const setF = (k, v) => setLay((L) => ({ ...L, figure: { ...L.figure, [k]: v } }));
  const setLeg = (k, v) => setLay((L) => ({ ...L, figure: { ...L.figure, legend: { ...L.figure.legend, [k]: v } } }));
  const PL = { ...meta.defaults.figure.plotly, ...(F.plotly || {}) };
  const setPL = (k, v) => setLay((L) => ({ ...L, figure: { ...L.figure, plotly: { ...meta.defaults.figure.plotly, ...(L.figure.plotly || {}), [k]: v } } }));
  // the text sizes of the view on screen. Plotly's own ones are empty until typed: then they are those of matplotlib
  const inPlotly = renderer === "plotly";
  const setText = (k, v) => (inPlotly ? setPL("text", { ...(PL.text || {}), [k]: v }) : k === "legend_size" ? setLeg("fontsize", v) : setF(k, v));
  const textBox = (k, label, title) => {
    const base = k === "legend_size" ? F.legend.fontsize : F[k];
    return (
      <Cap label={label} title={title}>
        <Num key={inPlotly ? "plotly" : "mpl"} value={inPlotly ? PL.text?.[k] ?? null : base} nullable={inPlotly} placeholder={inPlotly ? String(base) : undefined}
          step={1} min={1} onChange={(v) => setText(k, v)} width={PT} />
      </Cap>
    );
  };
  const ownText = inPlotly && Object.values(PL.text || {}).some((v) => v != null);
  const shownF = inPlotly ? { ...F, ...Object.fromEntries(["tick_size", "label_size"].map((k) => [k, PL.text?.[k] ?? F[k]])) } : F;
  const setAxes = (kind, k, v) => setPL(kind, { ...(PL[kind] || {}), [k]: v });
  const panel = lay.panels[sel] && inGrid(lay, lay.panels[sel]) ? lay.panels[sel] : null;
  const cell = panel ? [panel.row, panel.col] : [0, 0];
  const drawn = useMemo(() => embedRuns(drawable(lay), runs), [lay, runs]);
  const outside = lay.panels.filter((p) => !inGrid(lay, p)).length;
  const missingRuns = [...new Set(lay.panels.flatMap((p) => p.series.map((s) => s.run)))]
    .filter((id) => id && !runs.some((r) => r.id === id) && !lay.runs[id]);

  const pick = (r, c) => {
    const i = panelIndexAt(lay, r, c);
    if (i >= 0) { setSel(i); return; }
    setLay((L) => ({ ...L, panels: [...L.panels, newPanel(meta, r, c)] }), { coalesce: false });
    setSel(lay.panels.length);
  };
  const swap = (r, c) => {
    if (!panel) return;
    const j = panelIndexAt(lay, r, c);
    setLay((L) => {
      const panels = L.panels.slice();
      const a = { ...panels[sel] };
      if (j >= 0) panels[j] = { ...panels[j], row: a.row, col: a.col };
      panels[sel] = { ...a, row: r, col: c };
      return { ...L, panels };
    }, { coalesce: false });
  };

  const styleFor = (k, kind) => {
    const pal = meta.palette.filter((c) => c.toLowerCase() !== "#000000"); // black is kept for fit curves
    const color = pal[k % pal.length];
    if (kind === "data") return { color, marker: meta.markers[k % meta.markers.length] };
    return { color };
  };
  const makeSeries = (runId, seg, kinds, k, nData) => {
    const out = [];
    const st = styleFor(k, "data");
    if (kinds.data) out.push(newSeries(meta, { run: runId, kind: "data", segment: seg.order, segment_key: seg.segment_key, label: seg.legend || seg.label, ...st }));
    if (kinds.fit) out.push(newSeries(meta, { run: runId, kind: "fit", segment: seg.order, segment_key: seg.segment_key, label: "R-matrix fit", color: nData > 1 ? st.color : "#000000", ls: "-", lw: 2 }));
    if (kinds.band) out.push(newSeries(meta, { run: runId, kind: "band", segment: seg.order, segment_key: seg.segment_key, label: "uncertainty band", color: nData > 1 ? st.color : "#000000" }));
    return out;
  };
  // the fits of several runs on the same data (RunFits.jsx)
  const names = Object.fromEntries([...Object.entries(lay.runs || {}), ...runs.map((r) => [r.id, r])].map(([id, r]) => [id, r?.label || id]));
  const same = useSameData(lay.runs, useMemo(() => dataSets(lay), [lay]), [...new Set([...runs.map((r) => r.id), ...runFits(lay).map((f) => f.run)])],
    runs.map((r) => r.status?.updated).join(), active);
  const toggleRun = (id, on) => setLay((L) => (on ? addRunFits : removeRunFits)(meta, L, id, same.found, names), { coalesce: false });
  const withRuns = (L, { also = [], found }, only) => also.reduce((N, id) => addRunFits(meta, N, id, found, names, only), L);

  const addToPanel = (runId, chosen, tests, kinds, more = {}) => {
    if (!panel) return;
    const k0 = panel.series.filter((s) => s.kind === "data").length;
    const n = k0 + chosen.length;
    const add = chosen.flatMap((g, k) => makeSeries(runId, g, kinds, k0 + k, n));
    tests.forEach((t) => add.push(newSeries(meta, { run: runId, kind: "extrap", test: t.index, label: t.dist ? `R-matrix ${energyText(t)}` : "R-matrix", color: "#000000", lw: 2 })));
    // an empty panel takes the axis of what it gets
    const suited = (p) => (p.series.length || (p.view || "2d") !== "2d" ? p : axisOfSets(p, [...chosen, ...tests], meta.defaults.panel.x_bottom));
    setLay((L) => withRuns(updatePanel(L, sel, (p) => ({ ...suited(p), series: [...p.series, ...add] })), more, (p) => p.row === panel.row && p.col === panel.col), { coalesce: false });
    setAdding(false);
  };
  // curves of the .extrap file ticked in the panel editor. With the figure's switch on "nowhere" they would stay hidden
  const setExtrapSeries = (change) => setLay((L) => updatePanel(
    extrapMode(L) === "none" ? setPanelExtrap(meta, L, sel, false) : L, sel, (p) => ({ ...p, series: change(p.series) })), { coalesce: false });
  // the data sets of a channel view as 2D series, for matplotlib: one colour for each angle, one legend entry for the
  // fits. A legend of more than MANY_SETS would cover the panel, so it starts hidden
  const flatten = (runId, sets) => {
    const angles = [...new Set(sets.map(diffAngle))].sort((a, b) => a - b);
    const colors = angleColors(angles.length, meta.palette);
    const add = sets.flatMap((g, k) => makeSeries(runId, g, { data: true, fit: true }, k, sets.length)
      .map((s) => ({ ...s, color: colors[angles.indexOf(diffAngle(g))], in_legend: s.kind === "data" || k === 0 })));
    setLay((L) => updatePanel(L, sel, (p) => ({ ...p, series: [...p.series, ...add],
      ...(sets.length > MANY_SETS ? { legend: { ...p.legend, show: false } } : {}) })), { coalesce: false });
  };
  const fillGrid = (runId, chosen, kinds, { angleText, grow, shape, also = [], found }) => {
    // the panels of the grid from number `start` on are new: they get the other runs, and one legend if each panel says its angle
    const compare = (L, start) => {
      if (!also.length) return L;
      const isNew = (p) => { const k = p.row * L.figure.cols + p.col - start; return p.col < L.figure.cols && k >= 0 && k < chosen.length; };
      const N = withRuns(L, { also, found }, isNew);
      return chosen.length > 1 && angleText && chosen.every((g) => cornerText(g)) 
        ? oneLegend(meta, N, isNew, (s) => chosen.find((g) => g.order === s.segment)?.who) : N;
    };
    // the new panels show one data set each: a 3D or heat-map panel lends them its axes, not its view
    const FLAT = { view: "2d", channel: clone(meta.defaults.panel.channel), title: "" };
    const made = (base, g, at) => ({
      ...axisOfSets(base, [g], meta.defaults.panel.x_bottom), ...((base.view || "2d") !== "2d" ? FLAT : {}), ...at, xlim: null, ylim: null, series: makeSeries(runId, g, kinds, 0, 1),
      // the base panel's own text (its angle) must not be stamped on every panel
      text: { ...base.text, s: angleText ? cornerText(g) : "", ...(angleText ? { show: true } : {}) },
    });
    if (shape) {                                   // a suggested grid: everything in the figure is placed again
      const [before, after] = aroundCell(lay, cell);
      const base = panel ? clone(panel) : newPanel(meta, 0, 0);
      setLay((L) => compare(applyGrid(L, shape, [...before, ...chosen.map((g) => made(base, g, {})), ...after]), before.length), { coalesce: false });
      setSel(before.length);
      setAdding(false);
      return;
    }
    setLay((L) => {
      let { rows, cols } = L.figure;
      const start = cell[0] * cols + cell[1];
      const need = start + chosen.length;
      if (grow && need > rows * cols) rows = Math.ceil(need / cols);
      let panels = L.panels.slice();
      const base = panel ? clone(panel) : newPanel(meta, 0, 0);
      chosen.forEach((g, k) => {
        const idx = start + k;
        const r = Math.floor(idx / cols), c = idx % cols;
        if (r >= rows) return;
        const i = panels.findLastIndex((p) => p.row === r && p.col === c);
        const q = made(base, g, { row: r, col: c });
        if (i >= 0) panels[i] = q; else panels.push(q);
      });
      return compare({ ...L, figure: { ...L.figure, rows }, panels }, start);
    }, { coalesce: false });
    setAdding(false);
  };

  const atAxes = (L, ax, f) => {
    const i = panelIndexAt(L, ax.row, ax.col);
    return i < 0 ? L : updatePanel(L, i, f);
  };
  // grid shapes for the panels that hold something; the shape in use is not offered again
  const filled = filledPanels(lay);
  const suggested = suggestGrids(filled.length, F, filled.some((p) => ["surface", "stacked"].includes(p.view)))
    .filter((g) => !(g.rows === F.rows && g.cols === F.cols && g.width_in === F.width_in && g.height_in === F.height_in && g.text.tick_size === F.tick_size));
  const useShape = (g) => {
    const at = filled.indexOf(panel);
    setLay((L) => applyGrid(L, g), { coalesce: false });
    setSel(Math.max(0, at));
  };
  const selectAxes = (ax) => { const i = panelIndexAt(lay, ax.row, ax.col); if (i >= 0) setSel(i); };
  const zoom = (ax, xr, yr) => setLay((L) => atAxes(L, ax, (p) => ({ ...p, xlim: xr || p.xlim, ylim: yr || p.ylim })), { coalesce: false });
  const resetZoom = (ax) => setLay((L) => atAxes(L, ax, (p) => ({ ...p, xlim: null, ylim: null })), { coalesce: false });
  // Plotly: "Keep this zoom" writes every zoomed panel's ranges in one undo step
  const keepZoom = (items) => setLay((L) => items.reduce((acc, it) => atAxes(acc, it, (p) => ({
    ...p, xlim: it.xlim || p.xlim, ylim: it.ylim || p.ylim,
  })), L), { coalesce: false });
  const withCameras = (L, items) => items.reduce((acc, it) => atAxes(acc, it, (p) => ({
    ...p, channel: { ...(p.channel || {}), camera: it.camera },
  })), L);
  const keepCamera = (items) => setLay((L) => withCameras(L, items), { coalesce: false });
  // what the exports draw: the layout, with every 3D panel as it is turned on screen now
  const latest = useRef(drawn);
  latest.current = drawn;
  const asSeen = async () => {
    const views = await view3d.now();
    return withCameras(latest.current, views.filter((v) => v.turned));
  };
  // y limits are in the old quantity's units, so switching drops them
  const allTo = (q) => setLay((L) => ({ ...L, panels: L.panels.map((p) => (p.quantity === q ? p : { ...p, quantity: q, y_unit: null, ylim: null })) }), { coalesce: false });
  const applyPreset = (pr) => setLay((L) => {
    const { name, ...f } = pr; // eslint-disable-line no-unused-vars
    return { ...L, figure: { ...L.figure, ...f } };
  }, { coalesce: false });

  const run = async (label, fn) => {
    setBusy(label); setErr(null); setMsg(null);
    try { await fn(); } catch (e) { setErr(e); }
    setBusy(null);
  };
  // The files of the view on screen, for the zip and for the folder. The server makes those of matplotlib and every HTML; the pictures
  // of the Plotly view are drawn here.
  const exportRequest = async () => {
    const ask = { layout: await asSeen(), name: layName, formats: exp.formats, dpi: exp.dpi, both: exp.both, legend: exp.legend };
    if (renderer !== "plotly") return [ask, []];
    const { pictures, warnings } = await plotlyPictures({ ...ask, version: meta.plotly_version });
    return [{ ...ask, pictures }, warnings];
  };
  const warned = (...lists) => { const w = [...new Set(lists.flat())]; return w.length ? "Warnings:\n" + w.join("\n") : ""; };
  const doExport = () => run("export", async () => {
    const [ask, w] = await exportRequest();
    const { blob, filename, warnings } = await postBlob("/api/export", ask);
    downloadBlob(blob, filename);
    setMsg(warned(w, warnings) || null);
  });
  const doSave = () => run("save", async () => {
    const [ask, w] = await exportRequest();
    const r = await postJSON("/api/export/save", { ...ask, folder: exp.folder });
    setMsg(["Wrote:", ...r.written, warned(w, r.warnings)].filter(Boolean).join("\n"));
  });
  const saveLayout = () => run("saveLayout", async () => {
    const own = savedAs?.name === layName && savedAs.start === lay.start;
    const put = async (replace) => (await sendJSON(`/api/layouts?name=${encodeURIComponent(layName)}&replace=${replace}`, embedRuns(lay, runs), "PUT")).json();
    let r;
    try { r = await put(own ? 1 : 0); } catch (e) {
      if (e.status !== 409) throw e;
      if (!confirm(`${e.message}\n\nReplace it with the figure on screen? The saved one cannot be brought back. Cancel keeps it: then type another name.`)) return;
      r = await put(1);
    }
    setLayName(r.name);
    setSavedAs({ name: r.name, start: lay.start });
    refreshLayouts();
    setMsg(`Saved layout “${r.name}” in azure2_plotter/layouts/.`);
  });
  const loadLayout = (name) => run("load", async () => {
    const L = await getJSON(`/api/layouts/${encodeURIComponent(name)}`);
    const opened = startOf(remapRuns(L, runs), "open");
    hist.set(opened, { coalesce: false });
    setLayName(name);
    setSavedAs({ name, start: opened.start });
    setSel(0);
    // opened from the address: take it out, or a reload would put the saved figure over the edits made since
    const at = new URL(window.location.href);
    if (at.searchParams.has("layout")) { at.searchParams.delete("layout"); window.history.replaceState(null, "", at); }
  });
  const download = () => run("downloadLayout", async () =>       // share: with ~ for the home folder
    downloadText(JSON.stringify(await postJSON("/api/normalize?share=1", embedRuns(lay, runs)), null, 1), `${layName}.layout.json`, "application/json"));
  const upload = (file) => run("upload", async () => {
    const L = await postJSON("/api/normalize", JSON.parse(await file.text()));
    hist.set(startOf(remapRuns(L, runs), "upload"), { coalesce: false });
    setLayName(file.name.replace(/(\.layout)?\.json$/, ""));
    setSel(0);
  });

  // the tick over the figure: off hides every extrapolated curve, on brings back what was shown before
  const extrapOn = anyExtrap(lay);
  const lastExtrap = useRef("panel");
  const setExtrap = (v) => {
    const m = extrapMode(lay);
    if (!v) lastExtrap.current = m;
    const back = lastExtrap.current;
    setF("extrap", !v ? "none" : back === "panel" && !anyExtrap({ ...lay, figure: { ...F, extrap: "panel" } }) ? "all" : back);
  };

  // the bar over the figure, shared by both previews
  const switcher = (
    <>
      <span className="seg renderer-switch" title="matplotlib: the thesis figure, exactly as exported. Plotly: interactive (hover, zoom, 3D views)">
        <button className={renderer !== "plotly" ? "on" : ""} aria-pressed={renderer !== "plotly"} onClick={() => setRenderer("matplotlib")}>matplotlib</button>
        <button className={renderer === "plotly" ? "on" : ""} aria-pressed={renderer === "plotly"} onClick={() => setRenderer("plotly")}>Plotly</button>
      </span>
      <span className="pairbtns">
        <Btn onClick={hist.undo} disabled={!hist.canUndo} title="Ctrl+Z">Undo</Btn>
        <Btn onClick={hist.redo} disabled={!hist.canRedo} title="Ctrl+Shift+Z">Redo</Btn>
      </span>
      <Check value={fitView} onChange={setFitView} label="Fit to window" />
      <Check value={extrapOn} onChange={setExtrap} label="Extrapolation (.extrap)"
        title="AZURE2's extrapolated curves (the .extrap files, written by a run without data) at the angles drawn. Colour, style and single panels: Extrapolated curves, in the panel editor" />
      {renderer !== "plotly" && (
        <label className="check">Preview dpi <Sel value={pdpi} options={[50, 65, 80, 100, 130, 160]} onChange={setPdpi} /></label>
      )}
    </>
  );

  return (
    <div className="figure-tab">
      <ScrollPane as="aside" className="left">
        <Section title="Layout file">
          <Row label="Name"><Text value={layName} onChange={setLayName} width="12em" /></Row>
          <div className="btns">
            <Btn onClick={saveLayout} busy={busy === "saveLayout"}>Save</Btn>
            <Sel value="" options={[["", "Open…"], ...layouts.map((l) => [l.name, l.name])]} onChange={(v) => v && loadLayout(v)} />
            <Btn onClick={download} busy={busy === "downloadLayout"}>Download</Btn>
            <label className="btn">Upload<input type="file" accept=".json" hidden onChange={(e) => { const f = e.target.files[0]; e.target.value = ""; if (f) upload(f); }} /></label>
          </div>
          <div className="btns">
            <Btn kind="danger" onClick={() => { if (confirm("Start a new empty figure? (Undo can bring this one back.)")) { setLay(startOf(newLayout(meta), "new"), { coalesce: false }); setLayName(freeName(layouts.map((l) => l.name))); setSel(0); } }}>New</Btn>
            {layouts.some((l) => l.name === layName) && (
              <Btn kind="danger" onClick={() => run("del", async () => {
                if (!confirm(`Delete saved layout “${layName}”?`)) return;
                await fetch(`/api/layouts/${encodeURIComponent(layName)}`, { method: "DELETE" }); refreshLayouts();
              })}>Delete saved</Btn>
            )}
          </div>
          {missingRuns.length > 0 && <p className="bad">This layout uses runs that are not registered: {missingRuns.join(", ")}</p>}
        </Section>
        <Section title="Size and grid">
          <Row label="Preset">
            <Sel value="" options={[["", "choose…"], ...meta.presets.map((p, i) => [i, p.name])]} onChange={(i) => i !== "" && applyPreset(meta.presets[i])} />
          </Row>
          <Row label="Size (in)"><Num value={F.width_in} step={0.1} min={1} onChange={(v) => setF("width_in", v)} width={60} /> ×
            <Num value={F.height_in} step={0.1} min={1} onChange={(v) => setF("height_in", v)} width={60} /></Row>
          <Row label="Grid"><Num value={F.rows} step={1} min={1} max={12} onChange={(v) => setF("rows", Math.max(1, Math.round(v)))} width={46} /> rows ×
            <Num value={F.cols} step={1} min={1} max={12} onChange={(v) => setF("cols", Math.max(1, Math.round(v)))} width={46} /> cols</Row>
          {suggested.length > 0 && (
            <>
              <Row label="Suggested" title="figures in their true size on a page (16 cm wide) or a slide, with text that can be read there. A click sets the grid, the size and the text sizes of both views, and places the panels row by row"><span className="dim">for {filled.length} panels</span></Row>
              <GridSuggestions n={filled.length} list={suggested} onPick={useShape} />
            </>
          )}
          <GridMap layout={lay} sel={sel} onPick={pick} onSwap={swap} segs={segs} />
          {legendsTooWide(lay) && (
            <p className="warn">Some legend entries are wider than the panels, which pushes the columns apart.{" "}
              <button className="link" onClick={() => setLeg("mode", "none")}>no legends</button>{" "}
              <button className="link" onClick={() => setLeg("mode", "figure")}>one for the figure</button></p>
          )}
          <p className="hint">Click a cell to edit it; shift-click moves the selected panel there (swapping).</p>
          {outside > 0 && (
            <p className="warn">{outside} panel(s) lie outside the grid and are not drawn.
              <button className="link" onClick={() => setLay((L) => ({ ...L, panels: L.panels.filter((p) => inGrid(L, p)) }), { coalesce: false })}>remove them</button></p>
          )}
        </Section>
        {lay.panels.some((p) => p.series.some((s) => s.kind === "data" || s.kind === "fit")) && (
          <Section title="Runs in this figure">
            <FigureRuns layout={lay} runs={runs} names={names} same={same} palette={meta.palette} onToggle={toggleRun}
              onStyle={(id, patch) => setLay((L) => styleRunFits(L, id, patch))} />
          </Section>
        )}
        <Section title="Shared axes and spacing">
          <Row label="Share x"><Sel value={F.sharex} options={[["none", "no"], ["all", "all"], ["col", "per column"]]} onChange={(v) => setF("sharex", v)} /></Row>
          <Row label="Share y"><Sel value={F.sharey} options={[["none", "no"], ["all", "all"], ["row", "per row"]]} onChange={(v) => setF("sharey", v)} /></Row>
          <Row label="Common x label"><LabelSel value={F.supxlabel} onChange={(v) => setF("supxlabel", v)} /></Row>
          <Row label="Common y label"><LabelSel value={F.supylabel} onChange={(v) => setF("supylabel", v)} /></Row>
          <Row label="Top-axis labels"><Sel value={F.top_labels} options={[["all", "every panel"], ["top_row", "top row only"]]} onChange={(v) => setF("top_labels", v)} /></Row>
          <Row label="Spacing"><Sel value={F.layout} options={[["constrained", "automatic"], ["manual", "manual margins"]]} onChange={(v) => setF("layout", v)} /></Row>
          <Row label="Gaps" title="space between panels, as a fraction of the panel size">
            <Cap label="between columns"><Num value={F.wspace} step={0.01} min={0} onChange={(v) => setF("wspace", v)} width={70} /></Cap>
            <Cap label="between rows"><Num value={F.hspace} step={0.01} min={0} onChange={(v) => setF("hspace", v)} width={70} /></Cap></Row>
          {F.layout === "manual" && (
            <Row label="Margins" title="edges of the panel area, as a fraction of the figure (0 to 1)">
              {["left", "right", "bottom", "top"].map((k) => (
                <Cap key={k} label={k}>
                  <Num value={F.margins[k]} step={0.01} min={0} max={1} clip width={52} onChange={(v) => setF("margins", { ...F.margins, [k]: v })} />
                </Cap>
              ))}
            </Row>
          )}
        </Section>
        <Section title="Text sizes">
          <Row wide label={inPlotly ? "Plotly view (pt)" : "matplotlib view (pt)"}>
            {textBox("font_size", "base text", "panel titles and the common x/y labels (both drawn 1.2 times this size), and any other text without its own size")}
            {textBox("tick_size", "tick numbers", "the numbers on the axes")}
            {textBox("label_size", "axis titles", "axis titles such as E x (MeV); also the panel label unless it has its own size")}</Row>
          {inPlotly && (
            <p className="hint">For the Plotly view only. An empty box follows matplotlib, whose size it shows in grey.
              {ownText && <>{" "}<button className="link" onClick={() => setPL("text", { ...meta.defaults.figure.plotly.text })}>all as in matplotlib</button></>}</p>
          )}
          <ul className="hint fontkey">
            <li><b>base text</b>: panel titles and the common x and y labels (drawn 1.2 times this size)</li>
            <li><b>tick numbers</b>: the numbers along the axes</li>
            <li><b>axis titles</b>: E<sub>x</sub> (MeV), S-factor (MeV b) and the like, and panel labels whose size is “auto”</li>
            <li>The legend text and the resonance labels have their own sizes (Legend below; Resonance markers in the panel editor).</li>
          </ul>
        </Section>
        {renderer === "plotly" && (
          <Section title="Axes (Plotly view)">
            <AxesRows F={shownF} PL={PL} set={setAxes} reset={(kinds) => setLay((L) => {
              const plotly = { ...(L.figure.plotly || {}) };
              kinds.forEach((k) => { delete plotly[k]; });
              return { ...L, figure: { ...L.figure, plotly } };
            }, { coalesce: false })} views={lay.panels.filter((p) => inGrid(lay, p)).map((p) => p.view || "2d")} />
          </Section>
        )}
        <Section title="Show and hide">
          <Row label="Grid lines"><Check value={F.grid} onChange={(v) => setF("grid", v)} />
            {F.grid && <Sel value={F.grid_style} options={[[":", "dotted"], ["--", "dashed"], ["-", "solid"]]} onChange={(v) => setF("grid_style", v)} />}</Row>
          <Row label="Hide empty cells"><Check value={F.hide_empty} onChange={(v) => setF("hide_empty", v)} /></Row>
          <Row label="Show data points" title="off: fit curves only. Data series, the data of channel views and residual strips are hidden, in matplotlib and Plotly, and the axes fit the curves">
            <Check value={F.show_data !== false} onChange={(v) => setF("show_data", v)} /></Row>
          <Row label="Extrapolated curves" title="AZURE2's .extrap files, in matplotlib and Plotly. Nowhere also hides the ones added by hand as series">
            <Sel value={extrapMode(lay)} options={[["panel", "as each panel says"], ["all", "in every panel"], ["none", "nowhere"]]} onChange={(v) => setF("extrap", v)} /></Row>
          {renderer === "plotly" && (
            <>
              <Row label="Plotly hover" title="what the hover box shows (Plotly view only)">
                <Sel value={PL.hovermode} options={[["closest", "nearest point"], ["x unified", "all series at that x"]]} onChange={(v) => setPL("hovermode", v)} /></Row>
              <Row label="Plotly extras" title="Plotly view only; matplotlib ignores these">
                <Check value={PL.spikes} onChange={(v) => setPL("spikes", v)} label="spike lines" title="dotted lines from the cursor to the axes" />
                <Check value={PL.rangeslider} onChange={(v) => setPL("rangeslider", v)} label="range slider" title="a small overview under the x axis (one-row grids)" />
                <Check value={PL.background === "transparent"} onChange={(v) => setPL("background", v ? "transparent" : "white")} label="transparent background" />
              </Row>
            </>
          )}
        </Section>
        <Section title="Legend">
          <Row label="Place"><Sel value={F.legend.mode} options={[["panel", "in each panel"], ["figure", "one for the figure"], ["none", "none"]]} onChange={(v) => setLeg("mode", v)} /></Row>
          {F.legend.mode === "figure" && (
            <Row label="Figure legend">
              <Cap label="position"><Sel value={F.legend.loc} options={LOCS} onChange={(v) => setLeg("loc", v)} /></Cap>
              <Cap label="columns"><Num value={F.legend.ncol} step={1} min={1} onChange={(v) => setLeg("ncol", v)} width={52} /></Cap></Row>
          )}
          {F.legend.mode !== "none" && (
            <Row label="Style">
              {textBox("legend_size", "text size (pt)", inPlotly ? "in the Plotly view; empty: as in matplotlib" : "in matplotlib; the Plotly view follows it unless it has its own")}
              <Check value={F.legend.frameon} onChange={(v) => setLeg("frameon", v)} label="frame" /></Row>
          )}
        </Section>
        <Section title="All panels" open={false}>
          <div className="btns">
            <Btn onClick={() => allTo("xs")}>All to cross section</Btn>
            <Btn onClick={() => allTo("S")}>All to S-factor</Btn>
          </div>
          <Row label="Copy from selected">
            <span className="col">
              {[["axes", "axes, frames, units, labels"], ["limits", "x/y limits (panels with the same axis)"], ["resonances", "resonance markers"], ["residual", "residual strip"], ["extrap", "extrapolated curves"],
                ["legend", "panel legend"], ["title", "panel title: shown or not (not its text)"], ["text", "panel label: shown or not, and style (not its text)"], ["series_style", "series styles"]].map(([g, l]) => (
                <Check key={g} value={copyGroups.includes(g)} label={l}
                  onChange={(v) => setCopyGroups(v ? [...copyGroups, g] : copyGroups.filter((x) => x !== g))} />
              ))}
            </span>
          </Row>
          <Btn disabled={!panel || !copyGroups.length} onClick={() => setLay((L) => copyToAll(L, sel, copyGroups), { coalesce: false })}>Apply to all panels</Btn>
        </Section>
        <Section title="Export">
          <p className="hint">{inPlotly ? "Saves the Plotly figure, as on screen." : "Saves the matplotlib figure."}</p>
          {inPlotly && <ExportView store={view3d} selected={panel ? [panel.row, panel.col] : null} />}
          <Row label="Formats">
            {["pdf", "png", "svg", "html"].map((f) => (
              <Check key={f} value={exp.formats.includes(f)} label={f.toUpperCase()}
                title={f === "html" ? "interactive Plotly page (opens offline in any browser)" : inPlotly ? "the Plotly figure" : "matplotlib (thesis style)"}
                onChange={(v) => setExp({ ...exp, formats: v ? [...exp.formats, f] : exp.formats.filter((x) => x !== f) })} />
            ))}
          </Row>
          <Row label="DPI"><Num value={exp.dpi} step={50} min={50} onChange={(v) => setExp({ ...exp, dpi: v })} /></Row>
          <Row label="Both σ and S" title="writes <name>_cross_section and <name>_s_factor"><Check value={exp.both} onChange={(v) => setExp({ ...exp, both: v })} /></Row>
          <Row label="Legend file" title="the legend alone, as <name>_legend, in every ticked format (PNG if only HTML is ticked)"><Check value={exp.legend} onChange={(v) => setExp({ ...exp, legend: v })} /></Row>
          <div className="btns">
            <Btn kind="primary" onClick={doExport} busy={busy === "export"} disabled={!exp.formats.length}
              title="one file as it is; from two on, one zip with <name>.layout.json">Download</Btn>
          </div>
          <Row label="Folder"><Text value={exp.folder} onChange={(v) => setExp({ ...exp, folder: v })} width="14em" mono placeholder="~/figures" /></Row>
          <Btn onClick={doSave} busy={busy === "save"} disabled={!exp.folder || !exp.formats.length}
            title="writes the figure(s) and <name>.layout.json into the folder">Save to folder</Btn>
        </Section>
        <ErrorBox error={err} onClose={() => setErr(null)} />
        {msg && <div className="msg"><pre>{msg}</pre><button className="link" onClick={() => setMsg(null)}>dismiss</button></div>}
      </ScrollPane>
      <ScrollPane as="section" className="center" contentClassName={fitView ? "" : "wide"}>
        {renderer === "plotly" ? (
          <PlotlyPreview layout={drawn} stamp={outputStamp(drawn, runs)} selected={panel ? [panel.row, panel.col] : null} fit={fitView} active={active}
            version={meta.plotly_version} switcher={switcher} onSelect={selectAxes} onKeepZoom={keepZoom} onKeepCamera={keepCamera} view3d={view3d} />
        ) : (
          <Preview layout={drawn} stamp={outputStamp(drawn, runs)} dpi={pdpi} selected={panel ? [panel.row, panel.col] : null} fit={fitView} active={active}
            onSelect={selectAxes} onZoom={zoom} onResetZoom={resetZoom} switcher={switcher} />
        )}
      </ScrollPane>
      <ScrollPane as="aside" className="right">
        {adding ? (
          <AddSeries runs={runs} segs={segs} loadSegs={loadSegs} layout={lay} cell={cell}
            onAdd={addToPanel} onFill={fillGrid} onClose={() => setAdding(false)} />
        ) : panel ? (
          <PanelEditor p={panel} index={sel} meta={meta} runs={runs} segs={segs} loadSegs={loadSegs} layoutRuns={lay.runs} renderer={renderer} view3d={view3d}
            dataShown={F.show_data !== false}
            extrapMode={extrapMode(lay)} extrapShown={extrapShown(lay, panel)}
            onExtrapShow={(v) => setLay((L) => setPanelExtrap(meta, L, sel, v), { coalesce: false })}
            onExtrapRange={lay.panels.length > 1 ? (range) => setLay((L) => setExtrapRange(meta, L, range), { coalesce: false }) : null}
            onExtrapSeries={setExtrapSeries} onFlatten={flatten}
            onChange={(np) => setLay((L) => updatePanel(L, sel, np))}
            onAddSeries={() => setAdding(true)}
            onClear={() => setLay((L) => updatePanel(L, sel, { series: [] }), { coalesce: false })}
            onDelete={() => { setLay((L) => ({ ...L, panels: L.panels.filter((_, i) => i !== sel) }), { coalesce: false }); setSel(0); }} />
        ) : <p className="hint">Click a cell of the grid map, or a panel in the preview, to edit it.</p>}
      </ScrollPane>
    </div>
  );
}
