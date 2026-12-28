// Pure helpers for the layout JSON (same schema as azplot/render.py).

export const clone = (x) => (x === undefined ? undefined : JSON.parse(JSON.stringify(x)));

// A figure kept by the browser from an older version of the page has not every field: fill them in, as normalize() in
// azplot/render.py does. null when it is not a figure at all.
const isDict = (x) => x !== null && typeof x === "object" && !Array.isArray(x);
const merge = (defaults, given) => {
  const out = clone(defaults);
  Object.entries(given || {}).forEach(([k, v]) => { out[k] = isDict(v) && isDict(out[k]) ? merge(out[k], v) : v; });
  return out;
};
export function completeLayout(meta, L) {
  if (!isDict(L) || !isDict(L.figure) || !Array.isArray(L.panels) || !L.panels.every(isDict)) return null;
  return {
    ...L, runs: isDict(L.runs) ? L.runs : {}, figure: merge(meta.defaults.figure, L.figure),
    panels: L.panels.map(({ series, ...p }) => ({
      ...merge(meta.defaults.panel, p), series: (series || []).map((s) => merge(meta.defaults.series, s)),
    })),
  };
}

// Where a figure comes from: a new one, or one that was opened. Undo goes back past "New" and "Open", and the figure that comes back is
// not the one the name on screen was last saved for.
export const startOf = (layout, what) => ({ ...layout, start: `${what} ${Date.now()}` });
// A name that no saved figure has: figure, figure-2, ...
export const freeName = (taken, base = "figure") => {
  for (let n = 1; ; n++) { const name = n === 1 ? base : `${base}-${n}`; if (!taken.includes(name)) return name; }
};

export function newLayout(meta) {
  return {
    version: 1,
    start: "new",
    runs: {},
    figure: clone(meta.defaults.figure),
    panels: [newPanel(meta, 0, 0)],
  };
}

export function newPanel(meta, row, col) {
  return { ...clone(meta.defaults.panel), row, col, series: [] };
}

export function newSeries(meta, fields) {
  return { ...clone(meta.defaults.series), ...fields };
}

// The angle column of a table of data sets (AZURE2 isDiff: 1 lab angle; 4, 7, 8 c.m. angle; 2 phase shift; others integrated).
// An angular distribution (dist) shows the angles that were measured.
export const angleText = (s) => (s.dist && s.theta_range ? `${s.theta_range.map((v) => Math.round(v)).join(" to ")}° c.m.` : s.isdiff === 1 ? s.angle_text || `${s.angle}°` : [4, 7, 8].includes(s.isdiff) ? `${s.angle}° c.m.` : s.isdiff === 2 ? "phase" : "int.");

// The angle of a test segment (.extrap), or null. They number isDiff differently: 1, 5, 7, 8 have an angle.
export const testAngle = (t) => ([1, 5, 7, 8].includes(t?.isdiff) ? t.angle : null);

// A curve of the .extrap file put in a panel by hand, in the line style of the panel's own extrapolated curves and
// the first colour that is free there (black is kept for fits).
export function extrapSeries(meta, series, run, t, X) {
  const pal = meta.palette.filter((c) => c.toLowerCase() !== "#000000");
  const used = new Set(series.map((s, k) => (s.color || meta.palette[k % meta.palette.length]).toLowerCase()));   // none: automatic
  const angle = t.dist ? energyText(t) : t.label.match(/ extrap ([^(]*?) ?\(/)?.[1];          // "150°", "135-140°", "67.5° c.m."; none: angle-integrated
  return newSeries(meta, {
    run, kind: "extrap", test: t.index, ls: X.ls, lw: X.lw,
    color: X.color || pal.find((c) => !used.has(c.toLowerCase())) || pal[series.length % pal.length],
    label: X.label && angle ? `${X.label} ${angle}` : X.label,
  });
}

export const MANY_SETS = 8;
// One colour for each angle: the palette while it lasts, then steps of Viridis, so that no two angles look the same.
const VIRIDIS = [[68, 1, 84], [59, 82, 139], [33, 145, 140], [94, 201, 98], [253, 231, 37]];
export function angleColors(n, palette) {
  const pal = palette.filter((c) => c.toLowerCase() !== "#000000");
  if (n <= pal.length) return pal.slice(0, n);
  return Array.from({ length: n }, (_, k) => {
    const t = (k / (n - 1)) * (VIRIDIS.length - 1), i = Math.min(Math.floor(t), VIRIDIS.length - 2);
    return "#" + VIRIDIS[i].map((v, j) => Math.round(v + (t - i) * (VIRIDIS[i + 1][j] - v)).toString(16).padStart(2, "0")).join("");
  });
}

// The renderer draws the last panel listed for a cell, so the editor addresses that one too.
export const panelIndexAt = (layout, r, c) => layout.panels.findLastIndex((p) => p.row === r && p.col === c);

export function inGrid(layout, p) {
  return p.row >= 0 && p.col >= 0 && p.row < layout.figure.rows && p.col < layout.figure.cols;
}

// The layout actually drawn: panels outside the grid are kept in the file but not sent.
export function drawable(layout) {
  return { ...layout, panels: layout.panels.filter((p) => inGrid(layout, p)) };
}

export function updatePanel(layout, i, patch) {
  const panels = layout.panels.slice();
  panels[i] = typeof patch === "function" ? patch(panels[i]) : { ...panels[i], ...patch };
  return { ...layout, panels };
}

export function setPath(obj, path, value) {
  if (!path.length) return value;
  const [k, ...rest] = path;
  const base = Array.isArray(obj) ? obj.slice() : { ...(obj || {}) };
  base[k] = setPath(base[k], rest, value);
  return base;
}

export const getPath = (obj, path) => path.reduce((o, k) => (o == null ? undefined : o[k]), obj);

// When the runs of this layout last wrote output. A new fit changes nothing in the layout, but the figure is another one.
// A layout that was opened from a file can know its runs under other ids, so the folder counts too.
export function outputStamp(layout, runs) {
  const own = layout.runs || {}, dirs = new Set(Object.values(own).map((r) => r.output_dir));
  return runs.filter((r) => (r.id in own || dirs.has(r.output_dir)) && r.status?.updated).map((r) => `${r.id}:${r.status.updated}`).join();
}

// ms to wait before asking for the picture: a change of the figure at once, new output of a running fit every 10 s at most
export const askDelay = (changed, sinceLast) => (changed ? 350 : Math.max(350, 10000 - sinceLast));

// Make sure every run referenced by a series is embedded in layout.runs.
export function embedRuns({ start, ...layout }, registry) {
  const runs = { ...layout.runs };
  const byId = Object.fromEntries(registry.map((r) => [r.id, r]));
  const want = new Set();
  layout.panels.forEach((p) => {
    p.series.forEach((s) => s.run && want.add(s.run));
    if (p.resonances?.show && p.resonances.run) want.add(p.resonances.run);
    if (p.view && p.view !== "2d" && p.channel?.run) want.add(p.channel.run);
  });
  want.forEach((id) => {
    const r = byId[id];
    if (r) runs[id] = { output_dir: r.output_dir, deck: r.deck, label: r.label, pair_labels: r.pair_labels || {} };
  });
  return { ...layout, runs };
}

// Groups for "copy this panel's settings to all panels".
export const COPY_GROUPS = {
  axes: ["quantity", "y_unit", "x_bottom", "x_top", "xlog", "ylog", "xlabel", "ylabel", "toplabel"],
  limits: ["xlim", "ylim"],
  resonances: ["resonances"],
  residual: ["residual"],
  legend: ["legend"],
  text: ["text"],
  title: ["title_show"],
  extrap: ["extrap"],
};

// The .extrap curves: figure.extrap is "panel" (each panel's own choice), "all" or "none"
export const extrapMode = (layout) => layout.figure.extrap || "panel";
export const extrapShown = (layout, p) => {
  const m = extrapMode(layout);
  return m === "all" || (m === "panel" && !!p.extrap?.show);
};
export const anyExtrap = (layout) => layout.panels.some((p) => inGrid(layout, p)
  && (extrapShown(layout, p) || (extrapMode(layout) !== "none" && p.series.some((s) => s.kind === "extrap" || s.kind === "calc"))));

// One panel's tick. Under "all" or "none" the figure decides, so write down what every panel shows, then change this one.
export function setPanelExtrap(meta, layout, i, show) {
  const panels = layout.panels.map((p, k) => ({
    ...p, extrap: { ...clone(meta.defaults.panel.extrap), ...(p.extrap || {}), show: k === i ? show : extrapShown(layout, p) },
  }));
  return { ...layout, figure: { ...layout.figure, extrap: "panel" }, panels };
}
// The same energy and angle range of the .extrap curves in every panel; the rest of each panel's choice stays.
export const setExtrapRange = (meta, layout, range) => ({
  ...layout, panels: layout.panels.map((p) => ({ ...p, extrap: { ...clone(meta.defaults.panel.extrap), ...(p.extrap || {}), ...range } })),
});
export const STYLE_FIELDS = ["marker", "ms", "mec", "mew", "mfc", "alpha", "errorbars", "capsize",
  "elinewidth", "ecolor", "ls", "lw", "color", "band_alpha", "band_line"];

export function copyToAll(layout, from, groups) {
  const src = layout.panels[from];
  const panels = layout.panels.map((p, i) => {
    if (i === from) return p;
    let q = { ...p };
    groups.forEach((g) => {
      if (g === "series_style") {
        // the k-th series of a kind takes the style of the k-th series of that kind in the source panel
        const byKind = {};
        src.series.forEach((t) => { (byKind[t.kind] = byKind[t.kind] || []).push(t); });
        const seen = {};
        q.series = q.series.map((s) => {
          const k = seen[s.kind] = (seen[s.kind] ?? -1) + 1;
          const pool = byKind[s.kind];
          if (!pool) return s;
          const t = pool[Math.min(k, pool.length - 1)];
          const out = { ...s };
          STYLE_FIELDS.forEach((f) => { out[f] = clone(t[f]); });
          return out;
        });
      } else if (g === "text") {
        // the label's look, not its words: each panel keeps its own text (its angle)
        q.text = { ...clone(src.text), s: p.text?.s ?? "" };
      } else if (g !== "limits") {
        COPY_GROUPS[g].forEach((f) => { q[f] = clone(src[f]); });
      }
    });
    // Limits belong to an axis: they go to panels with the same one (after "axes" that is every panel), and those of an axis
    // that was changed are dropped.
    const sameX = (a) => a.x_bottom === q.x_bottom, sameY = (a) => a.quantity === q.quantity && a.y_unit === q.y_unit;
    [["xlim", sameX], ["ylim", sameY]].forEach(([f, same]) => {
      if (groups.includes("limits") && same(src)) q[f] = clone(src[f]);
      else if (!same(p)) q[f] = null;
    });
    return q;
  });
  return { ...layout, panels };
}

export const FRAME_LABELS = { Ecm: "E c.m.", Ex: "E x (compound)", Elab: "E lab", angle: "Angle (c.m.)" };

// ---- emission angle
// The deck angle of a differential data segment (AZURE2 isDiff 1, 4), or null for an angle-integrated one and an angular distribution.
export const diffAngle = (s) => ([1, 4].includes(s?.isdiff) && !s.dist ? s.angle : null);
// ---- angular distributions: one energy, many angles. Their panel has the angle at the bottom.
const distEnergy = (s) => (s?.dist ? s.elab ?? s.elab_range?.[0] ?? null : null);
export const energyText = (s) => `$E_\\mathrm{lab} = ${distEnergy(s).toFixed(2)}$ MeV`;
// The same for the lists of the page, "2.20 MeV"; "" for a data set or a calculated curve that is not a distribution
export const energyTag = (s) => (distEnergy(s) != null ? `${distEnergy(s).toFixed(2)} MeV` : "");
// The column E lab of + Add: one energy, or the range of the others
export const energyColumn = (s) => (distEnergy(s) != null ? distEnergy(s).toFixed(2)
  : [...new Set((s.elab_range || []).map((e) => e.toFixed(2)))].join(" to "));
// The name of a series that has its energy beside it, without the energy at its end
export const nameBesideEnergy = (label, tag) => {
  if (!label || !tag || !label.endsWith(" MeV")) return label;
  const e = tag.replace(" MeV", ""), end = [`, $E_\\mathrm{lab} = ${e}$ MeV`, ` $E_\\mathrm{lab} = ${e}$ MeV`, ` ${e} MeV`].find((x) => label.endsWith(x));
  return end ? label.slice(0, -end.length) || label : label;
};
// ---- the distribution of a channel at one energy: calc is the curve, near the points measured close to it (azplot/angular.py)
export const isAngular = (s) => s.kind === "calc" || s.kind === "near";
export const isPoints = (s) => s.kind === "data" || s.kind === "near";
const E_SYMBOL = { Elab: "E_\\mathrm{lab}", Ecm: "E_\\mathrm{c.m.}", Ex: "E_x" };
export const angularName = (s) => `$${E_SYMBOL[s.eframe]} = ${s.energy}${s.kind === "near" ? ` \\pm ${s.window}` : ""}$ MeV`;
// A change of such a series; a legend label that the app gave follows it
export const setAngular = (s, change) => {
  const next = { ...s, ...change };
  return s.label === angularName(s) ? { ...next, label: angularName(next) } : next;
};
// The curve, and with a window the points too, in the first colour that is free in the panel (black is kept for fits)
export function angularSeries(meta, series, run, ch, { energy, eframe, window }) {
  const pal = meta.palette.filter((c) => c.toLowerCase() !== "#000000"), used = new Set(series.map((s) => (s.color || "").toLowerCase()));
  const own = { run, entrance: ch.entrance, exit: ch.exit, energy, eframe, color: pal.find((c) => !used.has(c.toLowerCase())) || pal[series.length % pal.length] };
  return (window > 0 ? ["near", "calc"] : ["calc"]).map((kind) => {
    const s = newSeries(meta, { ...own, kind, ...(window > 0 ? { window } : {}) });
    return { ...s, label: angularName(s) };
  });
}
// Whether the angle range of a panel's extrapolated curves has this calculated curve; one without an angle always is
export function insideAngles(t, X) {
  if (!t.theta) return true;
  const [lo, hi] = [X?.amin ?? -Infinity, X?.amax ?? Infinity].sort((a, b) => a - b);
  return t.theta[1] >= lo - 0.05 && t.theta[0] <= hi + 0.05;
}
// The data set or the test segment of the deck that a series shows; segs: what the server said about the runs
export const isTest = (s) => s.kind === "extrap" || (s.kind === "band" && s.test != null);
export const setOf = (s, segs) => (isTest(s) ? segs?.[s.run]?.extrap?.find((t) => t.index === s.test)
  : segs?.[s.run]?.segments?.find((g) => (s.segment_key ? sameKey(g.segment_key, s.segment_key) : g.order === s.segment)));
// For the cell of a panel in the grid: its energy, or how many it has
export const cellEnergy = (series, segs) => {
  const all = [...new Set(series.map((s) => energyTag(setOf(s, segs))).filter(Boolean))];
  return all.length > 1 ? `${all.length} energies` : all[0] || "";
};
// What the corner of a panel says about its data set: the energy of a distribution, or the angle; "" for an integrated one
// $150^\\circ$; of a set measured at one c.m. angle that one, $67.5^\\circ_\\mathrm{c.m.}$
const cornerAngle = (s) => (/c\.m\.$/.test(s.angle_text || "") ? `$${parseFloat(s.angle_text)}^\\circ_\\mathrm{c.m.}$` : `$${s.angle}^\\circ$`);
export const cornerText = (s) => (distEnergy(s) != null ? energyText(s) : diffAngle(s) != null ? cornerAngle(s) : "");
export const axisFor = (sets) => (sets.length && sets.every((s) => s.dist) ? "angle" : null);
// The panel with the bottom axis that suits these sets, which are all it shows. What belonged to the other axis goes; energy: the one to go back to
export const axisOfSets = (p, sets, energy) => {
  const x = axisFor(sets) || (sets.length && p.x_bottom === "angle" ? energy : p.x_bottom);
  return x === p.x_bottom ? p : { ...p, x_bottom: x, xlim: null, xlog: false, xlabel: "auto" };
};
export const sameKey = (a, b) => !!a && !!b && Math.abs((a.angle ?? 0) - (b.angle ?? 0)) < 1e-6
  && ["file", "exit", "entrance"].every((k) => (a[k] ?? 0) === (b[k] ?? 0))
  // one file cut into energy ranges (twins): told apart by the range, since their number changes when one is switched off
  && ((a.twins || b.twins) && a.emin != null && b.emin != null ? a.emin === b.emin && a.emax === b.emax : (a.occurrence ?? 0) === (b.occurrence ?? 0));
const cmp = (a, b) => (a == null ? (b == null ? 0 : 1) : b == null ? -1 : a > b ? 1 : a < b ? -1 : 0);
// equal in the sorted column: by channel, angle (integrated last), energy of a distribution, source, deck order
export const segmentTies = (a, b) => cmp(a.place ?? a.channel, b.place ?? b.channel) || cmp(diffAngle(a), diffAngle(b)) || cmp(distEnergy(a), distEnergy(b))
  || cmp(a.source || a.file, b.source || b.file) || a.order - b.order;

// The series of a panel by increasing angle, distributions by energy. What belongs to one segment (its data, fit and band) stays together, in
// its own order. Automatic colours depend on the place in the list, so they are written down first.
export function sortSeries(series, segs, palette) {
  const groups = new Map();
  series.forEach((s, i) => {
    const info = segs[s.run];
    const test = s.kind === "extrap" || s.test != null;
    const g = test ? info?.extrap?.find((t) => t.index === s.test)
      : info?.segments?.find((t) => (s.segment_key ? sameKey(t.segment_key, s.segment_key) : t.order === s.segment));
    const key = `${s.run}|${test ? "t" : "s"}|${test ? s.test : g?.order ?? `?${i}`}`;
    const angle = !g ? null : test ? testAngle(g) : diffAngle(g);
    if (!groups.has(key)) groups.set(key, { angle, energy: distEnergy(g), i, list: [] });
    groups.get(key).list.push(s.color ? s : { ...s, color: palette[i % palette.length] });
  });
  return [...groups.values()].sort((a, b) => cmp(a.angle, b.angle) || cmp(a.energy, b.energy) || a.i - b.i).flatMap((g) => g.list);
}

// ---- the fits of several runs on the same data
// Nothing about it is stored in the layout: all is read from the series. A run that fitted the same file at another angle or height
// brings its own points, hollow. `found`: found[run][setId(set)] is the segment of that run with the same data, or null
// (POST /api/same-data: { segment, segment_key, same, why }). `names`: the names of the runs.
export const FIT_LABEL = "R-matrix fit";
const RUN_COLORS = ["#000000", "#0072B2", "#009E73", "#CC79A7", "#D55E00", "#56B4E9", "#E69F00"];
const RUN_LINES = ["-", "--", "-.", ":"];
const ofSet = (s) => ["data", "fit"].includes(s.kind) || (s.kind === "band" && s.test == null);
export const setId = ({ run, segment, segment_key: k }) => JSON.stringify([run, ...(k
  ? [k.file, k.entrance ?? 0, k.exit ?? 0, k.angle ?? 0, k.occurrence ?? 0, ...(k.twins ? [k.emin, k.emax] : [])] : [segment])]);
const isHollow = (p, s) => s.kind === "data" && s.mfc === "none"
  && p.series.some((t) => t.kind === "data" && t.run !== s.run && t.mfc !== "none" && t.segment_key?.file === s.segment_key?.file);
const points = (p) => p.series.filter((s) => s.kind === "data" && !isHollow(p, s));
const manySets = (p) => points(p).length > 1;           // there the colours are those of the data sets
const inPanels = (layout, f) => ({ ...layout, panels: layout.panels.map(f) });

// Every data set drawn in the figure, once: [{ run, segment, segment_key }]
export const dataSets = (layout) => [...new Map(layout.panels.flatMap((p) => p.series.filter(ofSet))
  .map((s) => [setId(s), { run: s.run, segment: s.segment, segment_key: s.segment_key }])).values()];

// The runs whose fits are drawn, in order of appearance, with their look; color null: only in panels where colour tells the data sets
export function runFits(layout) {
  const out = new Map();
  layout.panels.forEach((p) => p.series.filter((s) => s.kind === "fit").forEach((s, _, all) => {
    const f = out.get(s.run) || { run: s.run, panels: 0, color: null, ls: s.ls, lw: s.lw, label: s.label };
    if (all.find((t) => t.run === s.run) === s) f.panels += 1;
    if (f.color === null && !manySets(p)) f.color = s.color;
    out.set(s.run, f);
  }));
  return [...out.values()];
}

// "R-matrix fit" says enough for one run; with a second one each has its name. A name that was typed is left alone.
function nameFits(layout, names) {
  const ids = runFits(layout).map((f) => f.run), one = ids.length < 2;
  const label = (s) => (one && s.label === names[s.run] ? FIT_LABEL : !one && s.label === FIT_LABEL ? names[s.run] || s.label : s.label);
  return inPanels(layout, (p) => (p.series.some((s) => s.kind === "fit" && label(s) !== s.label)
    ? { ...p, series: p.series.map((s) => (s.kind === "fit" ? { ...s, label: label(s) } : s)) } : p));
}

const hollowLabel = (name) => `data as in ${name}`;
// The points of a run's fits where those in the panel are others: after the fit, hollow and in its colour
function withPoints(meta, p, run, found) {
  const drawn = (f) => p.series.some((d) => {
    if (d.kind !== "data") return false;
    const m = found[run]?.[setId(d)];
    return setId(d) === setId(f) || (m?.same && setId({ run, ...m }) === setId(f));
  });
  const lost = p.series.filter((s) => s.kind === "fit" && s.run === run && points(p).some((d) => d.segment_key?.file === s.segment_key?.file) && !drawn(s));
  if (!lost.length) return p;
  return { ...p, series: p.series.flatMap((s) => (!lost.includes(s) ? [s] : [s, newSeries(meta, {
    run, kind: "data", segment: s.segment, segment_key: s.segment_key, color: s.color, mec: s.color, mfc: "none", in_legend: s.in_legend !== false || s === lost[0],
    marker: points(p).find((d) => d.segment_key?.file === s.segment_key?.file).marker, label: hollowLabel(s.label) })])) };
}

// The fits of a run in every panel that shows data it was fitted to (of the panels for which only(p) holds)
export function addRunFits(meta, layout, run, found, names, only = () => true) {
  const fits = runFits(layout), has = fits.find((f) => f.run === run);
  const used = new Set(layout.panels.filter((p) => !manySets(p)).flatMap((p) => p.series.map((s) => (s.color || "").toLowerCase())));
  const look = { ls: RUN_LINES.find((l) => !fits.some((f) => f.ls === l)) || RUN_LINES[fits.length % RUN_LINES.length], lw: 2, label: names[run] || run, ...has };
  look.color = has?.color || RUN_COLORS.find((c) => !used.has(c.toLowerCase())) || RUN_COLORS[fits.length % RUN_COLORS.length];
  return nameFits(inPanels(layout, (p) => {
    if (!only(p)) return p;
    const have = new Set(p.series.filter((s) => s.kind === "fit" && s.run === run).map(setId)), many = manySets(p), add = [];
    p.series.filter((s) => ofSet(s) && !isHollow(p, s)).forEach((s) => {
      const m = s.run === run ? s : found[run]?.[setId(s)];
      if (!m || have.has(setId({ ...m, run }))) return;
      have.add(setId({ ...m, run }));
      const alike = p.series.filter((t) => ofSet(t) && setId(t) === setId(s) && t.color);
      add.push(newSeries(meta, { run, kind: "fit", segment: m.segment, segment_key: m.segment_key, label: look.label, ls: look.ls, lw: look.lw,
        color: many ? alike[0]?.color || look.color : look.color, in_legend: !many || !add.length }));
    });
    return add.length ? withPoints(meta, { ...p, series: [...p.series, ...add] }, run, found) : p;
  }), names);
}

// Takes them away, with the hollow points that came with them. The points that a panel is built on stay.
export function removeRunFits(meta, layout, run, found, names) {
  return nameFits(inPanels(layout, (p) => {
    const series = p.series.filter((s) => s.run !== run || !(["fit", "band"].includes(s.kind) && ofSet(s)) && !isHollow(p, s));
    if (series.length === p.series.length) return p;
    // another run may have relied on those points
    return [...new Set(series.map((s) => s.run))].reduce((q, r) => withPoints(meta, q, r, found), { ...p, series });
  }), names);
}

// In how many of the panels with data sets (`of`) the run has fitted the same data, and in which of them its points are others
export function panelsFor(layout, run, found) {
  const all = layout.panels.filter((p) => p.series.some(ofSet)), other = [];
  const n = all.filter((p) => {
    const match = (s) => (s.run === run ? { same: true } : found[run]?.[setId(s)]);
    const bad = points(p).map(match).find((m) => m && !m.same);        // against the points that are drawn, not the fits of a third run
    if (bad) other.push({ row: p.row, col: p.col, why: bad.why });
    return p.series.some((s) => ofSet(s) && match(s));
  }).length;
  return { n, of: all.length, other };
}

// patch: color, ls, lw, label. For every fit of the run; where colour tells the data sets, it stays.
export function styleRunFits(layout, run, patch) {
  const { color, ...rest } = patch;
  return inPanels(layout, (p) => {
    if (!p.series.some((s) => s.run === run)) return p;
    const c = color !== undefined && !manySets(p) ? { color } : {};
    return { ...p, series: p.series.map((s) => {
      if (s.run !== run) return s;
      if (s.kind === "fit") return { ...s, ...rest, ...c };
      if (s.kind === "band" && s.test == null) return { ...s, ...c };
      return isHollow(p, s) ? { ...s, ...c, ...(c.color ? { mec: c.color } : {}), ...(rest.label ? { label: hollowLabel(rest.label) } : {}) } : s;
    }) };
  });
}

// One legend for a grid that shows several runs: the same entries would stand in every panel. The points in the new panels are named
// after their authors and year, who(series), or "data" if they are not known: once in the legend, other authors with another marker.
export function oneLegend(meta, layout, isNew, who = () => null) {
  const F = layout.figure;
  if (F.legend.mode !== "panel") return layout;
  const name = (s) => who(s) || "data", all = [...new Set(layout.panels.filter(isNew).flatMap((p) => points(p).map(name)))];
  const marker = (s) => (all.length > 1 ? { marker: meta.markers[all.indexOf(name(s)) % meta.markers.length] } : {});
  const own = (p, s) => points(p).find((d) => d.segment_key?.file === s.segment_key?.file) || s;       // of hollow points: those they stand beside
  const out = inPanels(layout, (p) => (isNew(p) ? { ...p, series: p.series.map((s) => (s.kind !== "data" ? s
    : isHollow(p, s) ? { ...s, ...marker(own(p, s)) } : { ...s, label: name(s), ...marker(s) })) } : p));
  const labels = [...new Set(out.panels.flatMap((p) => p.series.filter((s) => s.in_legend !== false && s.label).map((s) => s.label)))];
  const wide = (Math.max(0, ...labels.map(shownLength)) * 0.5 * F.legend.fontsize) / 72 + 0.7;       // as in legendsTooWide
  return { ...out, figure: { ...F, legend: { ...F.legend, mode: "figure", ncol: Math.max(1, Math.min(labels.length, Math.floor(F.width_in / wide))) } } };
}

// ---- grid shapes
const hasContent = (p) => p.series.length > 0 || (p.view && p.view !== "2d");
const readingOrder = (L, a, b) => (inGrid(L, b) - inGrid(L, a)) || a.row - b.row || a.col - b.col;
// Panels that hold something, in reading order; those outside the grid (not drawn now) come last.
export const filledPanels = (L) => L.panels.filter(hasContent).sort((a, b) => readingOrder(L, a, b));

// Where a figure goes: its width and largest height in inches, and the sizes the axis numbers may have there, in points, best first.
// A page has 16 cm of text width; half a page leaves room for text below; a slide of 13.3 x 7.5 in keeps its own title.
// The figure is made in its true size, so the text is as large on paper as the boxes say.
const PLACES = {
  "a full page": { w: 6.3, h: 9, pts: [10, 9, 8, 7] },
  "half a page": { w: 6.3, h: 4.4, pts: [10, 9, 8, 7] },
  "a slide": { w: 12.3, h: 6, pts: [16, 14, 12, 11] },
  "a large sheet": { w: 10.2, h: 15, pts: [10, 9, 8, 7] },        // A3, for more panels than a page can hold
};

// Shapes for n panels, one for each place. The text is as large as the panels allow; then large panels near their natural
// shape and few empty cells win.
export function suggestGrids(n, F, threeD = false) {
  if (!(n >= 2)) return [];
  const shape = threeD ? 1.15 : 1.3, half = (v) => Math.round(v * 2) / 2;
  const shared = (k) => F[k] && F[k] !== "none";
  const fit = (place, rows, cols, pt) => {
    const { w, h } = PLACES[place], label = half(pt * 1.2), line = (1.6 * (pt + label)) / 72;      // axis numbers and their title
    // the room of the labels: a 3D panel has them inside its rectangle; the others at the left, below, and above for the second energy axis
    const side = threeD ? 0.08 : 0.1 + (3.2 * pt + 1.6 * label) / 72, own = shared("sharey") && !threeD ? side + 0.1 * (cols - 1) : side * cols;
    const below = threeD ? 0.08 * rows : (shared("sharex") ? 1 : rows) * line + (F.top_labels === "top_row" ? 1 : rows) * line + 0.06 * rows;
    const pw = (w - own - 0.1) / cols, ph = Math.min((h - below - 0.1) / rows, pw / shape);
    if (pw <= 0 || ph <= 0) return null;
    // in 3D: the labels at both sides and the colour bar (_box_scale and _cb_width in azplot/plotly_fig.py), then the plot
    const labels = 2 * (3.75 * Math.min(pt, 12) + 1.44 * label) + 5 * pt + 12;
    return { place, rows, cols, pt, label, pw, ph, height: rows * ph + below + 0.1, empty: rows * cols - n,
      fits: pw * 72 >= (threeD ? labels + 8.8 * pt : 8.5 * pt) && ph * 72 >= (threeD ? 14 : 5) * pt };
  };
  const worth = (g) => Math.log(g.pw * g.ph) + 1.5 * Math.log(g.pt) - 0.7 * Math.abs(Math.log(g.pw / g.ph / shape)) - (1.5 * g.empty) / n;
  // the best grid for a place, of those with a given number of rows or columns; `any`: also if its panels are too small
  const best = (place, only = () => true, any = false) => {
    const all = [];
    for (let cols = 1; cols <= n; cols++) {
      const rows = Math.ceil(n / cols);
      if (Math.ceil(n / rows) !== cols || !only(rows, cols)) continue;                              // no column to spare
      const tries = PLACES[place].pts.map((pt) => fit(place, rows, cols, pt)).filter(Boolean);
      const g = tries.find((t) => t.fits) || (any ? tries[tries.length - 1] : null);
      if (g) all.push(g);
    }
    return all.sort((a, b) => worth(b) - worth(a))[0] || null;
  };
  const out = [];
  const add = (g, use) => {
    if (!g) return;
    const width_in = PLACES[g.place].w, height_in = Math.min(PLACES[g.place].h, Math.round(g.height * 10) / 10);
    if (out.some((o) => o.rows === g.rows && o.cols === g.cols && o.width_in === width_in && Math.abs(o.height_in - height_in) < 0.3)) return;
    out.push({ rows: g.rows, cols: g.cols, empty: g.empty, use, width_in, height_in, numbers: `numbers ${g.pt} pt`,
      text: { font_size: half(g.pt * 1.1), tick_size: g.pt, label_size: g.label, legend_size: g.pt } });
  };
  add(best("a full page"), "a full page");
  add(best("half a page"), "half a page");
  add(best("a slide"), "a slide");
  if (n <= 4) {
    add(best("half a page", (r) => r === 1), "one row");
    add(best("a full page", (r, c) => c === 1), "one column");
  }
  if (!out.length) add(best("a large sheet", undefined, true), "a large sheet");
  return out.slice(0, 4);
}

// A legend inside a panel that is wider than the panel makes matplotlib push the columns apart. The width of a text is
// estimated (half its size per character); the 0.7 in are the legend's line sample and borders, 1 in the axis labels.
const shownLength = (label) => label.replace(/\\[a-z]+|[$^_{}]/g, "").length;        // TeX takes no room
export function legendsTooWide(L) {
  const F = L.figure;
  if (F.legend.mode !== "panel" || F.cols < 2) return false;
  const chars = Math.max(0, ...L.panels.filter((p) => inGrid(L, p) && p.legend?.show !== false).flatMap((p) => p.series
    .filter((s) => s.in_legend !== false && s.label).map((s) => shownLength(s.label))));
  return chars * 0.5 * F.legend.fontsize / 72 + 0.7 > F.width_in / F.cols - 1;
}

// Give the figure a suggested shape and its text sizes, and put these panels in it, row by row. Returns the layout. Both previews
// get these sizes: those typed for the Plotly view alone are emptied, or the text would not be as large there as it says.
export function applyGrid(layout, g, panels = filledPanels(layout)) {
  const F = layout.figure, { legend_size, ...sizes } = g.text;
  const plotly = { ...(F.plotly || {}) };
  delete plotly.text;
  ["axes2d", "axes3d"].forEach((k) => { if (plotly[k]) plotly[k] = { ...plotly[k], tick_size: null, title_size: null }; });
  return {
    ...layout,
    figure: { ...F, rows: g.rows, cols: g.cols, width_in: g.width_in, height_in: g.height_in, ...sizes, legend: { ...F.legend, fontsize: legend_size }, plotly },
    panels: panels.map((p, k) => ({ ...p, row: Math.floor(k / g.cols), col: k % g.cols })),
  };
}

// The layout as the server needs it for the Plotly view: how a 3D panel turns by itself is not in the figure, so a change
// of its speed must not build the figure again
export const withoutSpin = (layout) => ({ ...layout, panels: (layout.panels || []).map((p) => {
  if (!p.channel?.spin) return p;
  const { spin, ...channel } = p.channel;
  return { ...p, channel };
}) });

// The panels that turn by themselves, for spinScenes: [[scene id, settings], ...]. drawn: the panels of the figure on screen.
export const turningPanels = (layout, drawn) => (drawn || []).filter((q) => q.scene)
  .map((q) => [q.scene, (layout.panels || []).findLast((p) => p.row === q.row && p.col === q.col)?.channel?.spin])
  .filter(([, spin]) => spin?.on === true);

// The panels that stay when a filled grid starts at `cell`: [before it, after it] in reading order.
export function aroundCell(L, [row, col]) {
  const rest = filledPanels(L).filter((p) => p.row !== row || p.col !== col);
  const before = (p) => inGrid(L, p) && (p.row < row || (p.row === row && p.col < col));
  return [rest.filter(before), rest.filter((p) => !before(p))];
}

// Convert a value on a panel's bottom axis to all three frames; null for an angle, which has no energy.
export function frames(x, ax) {
  if (!ax || ax.x_bottom === "angle") return null;
  let ecm;
  if (ax.x_bottom === "Ecm") ecm = x;
  else if (ax.x_bottom === "Ex") ecm = x - ax.threshold;
  else ecm = x / ax.lab_factor;
  return { Ecm: ecm, Ex: ecm + ax.threshold, Elab: ecm * ax.lab_factor };
}
