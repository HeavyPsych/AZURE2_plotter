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

export function newLayout(meta) {
  return {
    version: 1,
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

// The angle column of a table of data sets (AZURE2 isDiff: 1 lab angle; 4, 7, 8 c.m. angle; 2 phase shift; others integrated)
export const angleText = (s) => (s.isdiff === 1 ? `${s.angle}°` : [4, 7, 8].includes(s.isdiff) ? `${s.angle}° c.m.` : s.isdiff === 2 ? "phase" : "int.");

// The angle of a test segment (.extrap), or null. They number isDiff differently: 1, 5, 7, 8 have an angle.
export const testAngle = (t) => ([1, 5, 7, 8].includes(t?.isdiff) ? t.angle : null);

// A curve of the .extrap file put in a panel by hand, in the line style of the panel's own extrapolated curves and
// the first colour that is free there (black is kept for fits).
export function extrapSeries(meta, series, run, t, X) {
  const pal = meta.palette.filter((c) => c.toLowerCase() !== "#000000");
  const used = new Set(series.map((s, k) => (s.color || meta.palette[k % meta.palette.length]).toLowerCase()));   // none: automatic
  const angle = t.label.match(/ extrap ([^(]*?) ?\(/)?.[1];          // "150°", "135-140°", "67.5° c.m."; none: angle-integrated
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

// Make sure every run referenced by a series is embedded in layout.runs.
export function embedRuns(layout, registry) {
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
  && (extrapShown(layout, p) || (extrapMode(layout) !== "none" && p.series.some((s) => s.kind === "extrap"))));

// One panel's tick. Under "all" or "none" the figure decides, so write down what every panel shows, then change this one.
export function setPanelExtrap(meta, layout, i, show) {
  const panels = layout.panels.map((p, k) => ({
    ...p, extrap: { ...clone(meta.defaults.panel.extrap), ...(p.extrap || {}), show: k === i ? show : extrapShown(layout, p) },
  }));
  return { ...layout, figure: { ...layout.figure, extrap: "panel" }, panels };
}
// The same energy range of the .extrap curves in every panel; the rest of each panel's choice stays.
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
      } else {
        COPY_GROUPS[g].forEach((f) => { q[f] = clone(src[f]); });
      }
    });
    // limits are in the old frame / quantity units: drop them unless they were copied too
    if (groups.includes("axes") && !groups.includes("limits")) {
      if (q.x_bottom !== p.x_bottom) q.xlim = null;
      if (q.quantity !== p.quantity || q.y_unit !== p.y_unit) q.ylim = null;
    }
    return q;
  });
  return { ...layout, panels };
}

export const FRAME_LABELS = { Ecm: "E c.m.", Ex: "E x (compound)", Elab: "E lab" };

// ---- emission angle
// The deck angle of a differential data segment (AZURE2 isDiff 1, 4), or null for an angle-integrated one.
export const diffAngle = (s) => ([1, 4].includes(s?.isdiff) ? s.angle : null);
export const sameKey = (a, b) => !!a && !!b && Math.abs((a.angle ?? 0) - (b.angle ?? 0)) < 1e-6
  && ["file", "exit", "entrance"].every((k) => (a[k] ?? 0) === (b[k] ?? 0))
  // one file cut into energy ranges (twins): told apart by the range, since their number changes when one is switched off
  && ((a.twins || b.twins) && a.emin != null && b.emin != null ? a.emin === b.emin && a.emax === b.emax : (a.occurrence ?? 0) === (b.occurrence ?? 0));
const cmp = (a, b) => (a == null ? (b == null ? 0 : 1) : b == null ? -1 : a > b ? 1 : a < b ? -1 : 0);
// equal in the sorted column: by channel, angle (integrated last), source, deck order
export const segmentTies = (a, b) => cmp(a.channel, b.channel) || cmp(diffAngle(a), diffAngle(b))
  || cmp(a.source || a.file, b.source || b.file) || a.order - b.order;

// The series of a panel by increasing angle. What belongs to one segment (its data, fit and band) stays together, in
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
    if (!groups.has(key)) groups.set(key, { angle, i, list: [] });
    groups.get(key).list.push(s.color ? s : { ...s, color: palette[i % palette.length] });
  });
  return [...groups.values()].sort((a, b) => cmp(a.angle, b.angle) || a.i - b.i).flatMap((g) => g.list);
}

// ---- grid shapes
const hasContent = (p) => p.series.length > 0 || (p.view && p.view !== "2d");
const readingOrder = (L, a, b) => (inGrid(L, b) - inGrid(L, a)) || a.row - b.row || a.col - b.col;
// Panels that hold something, in reading order; those outside the grid (not drawn now) come last.
export const filledPanels = (L) => L.panels.filter(hasContent).sort((a, b) => readingOrder(L, a, b));

// Shapes for n panels, one for each use: a portrait page, a 16:9 slide, a square, and one row or column for a few
// panels. Few empty cells and panels near their natural shape win. Sizes are in inches: a plot area that suits the
// number of columns, plus the room its labels take (less when the axes are shared).
export function suggestGrids(n, F, threeD = false) {
  if (!(n >= 2)) return [];
  const shape = threeD ? 1.15 : 1.3;
  const side = F.sharey && F.sharey !== "none" ? 0.3 : 0.95;
  const above = F.sharex && F.sharex !== "none" ? 0.35 : 1.15;
  const half = (v) => Math.round(v * 2) / 2;
  const figure = (rows, cols, want) => {
    const w = threeD ? (cols <= 2 ? 5 : 4) : cols <= 2 ? 4.4 : cols === 3 ? 3.7 : cols === 4 ? 3.1 : 2.6;
    const W = cols * (w + side) + 0.6;
    const h = (r) => rows * (w / r + above) + 0.3;
    let r = shape;                                  // bend the panels a little towards the wanted proportions
    if (want) for (let k = 0; k < 40 && Math.abs(Math.log(W / h(r) / want)) > 0.02; k++) {
      const next = Math.min(shape * 1.3, Math.max(shape * 0.8, W / h(r) < want ? r * 1.02 : r / 1.02));
      if (next === r) break;
      r = next;
    }
    return { width_in: half(W), height_in: half(h(r)) };
  };
  const all = [];
  for (let cols = 1; cols <= n; cols++) {
    const rows = Math.ceil(n / cols);
    if (Math.ceil(n / rows) === cols) all.push({ rows, cols, empty: rows * cols - n });       // no column to spare
  }
  const out = [];
  const add = (g, use, want) => {
    if (!g || out.some((o) => o.rows === g.rows && o.cols === g.cols)) return;
    const size = figure(g.rows, g.cols, want);
    // the axis numbers once the figure is scaled to where it goes: a 16 cm wide text block, or a 13.3 in wide slide
    const slide = use === "for a slide";
    const pt = Math.round((F.tick_size || 12) * (slide ? 13.33 : 16 / 2.54) / size.width_in * 10) / 10;
    out.push({ ...g, use, ...size, numbers: `numbers ${pt} pt on a ${slide ? "slide" : "16 cm wide page"}` });
  };
  const best = (want) => {
    const cost = (g) => { const f = figure(g.rows, g.cols, want); return Math.abs(Math.log(f.width_in / f.height_in / want)) + 1.5 * g.empty / n; };
    return all.reduce((a, b) => (cost(b) < cost(a) ? b : a));
  };
  add(best(0.75), "for a page", 0.75);
  add(best(16 / 9), "for a slide", 16 / 9);
  add(best(1), "square", 1);
  if (n <= 4) { add({ rows: 1, cols: n, empty: 0 }, "one row"); add({ rows: n, cols: 1, empty: 0 }, "one column"); }
  return out.slice(0, 4);
}

// A legend inside a panel that is wider than the panel makes matplotlib push the columns apart. The width of a text is
// estimated (half its size per character); the 0.7 in are the legend's line sample and borders, 1 in the axis labels.
export function legendsTooWide(L) {
  const F = L.figure;
  if (F.legend.mode !== "panel" || F.cols < 2) return false;
  const chars = Math.max(0, ...L.panels.filter((p) => inGrid(L, p) && p.legend?.show !== false).flatMap((p) => p.series
    .filter((s) => s.in_legend !== false && s.label).map((s) => s.label.replace(/\\[a-z]+|[$^_{}]/g, "").length)));
  return chars * 0.5 * F.legend.fontsize / 72 + 0.7 > F.width_in / F.cols - 1;
}

// Give the figure a suggested shape and put these panels in it, row by row. Returns the layout.
export function applyGrid(layout, g, panels = filledPanels(layout)) {
  return {
    ...layout,
    figure: { ...layout.figure, rows: g.rows, cols: g.cols, width_in: g.width_in, height_in: g.height_in },
    panels: panels.map((p, k) => ({ ...p, row: Math.floor(k / g.cols), col: k % g.cols })),
  };
}

// The panels that stay when a filled grid starts at `cell`: [before it, after it] in reading order.
export function aroundCell(L, [row, col]) {
  const rest = filledPanels(L).filter((p) => p.row !== row || p.col !== col);
  const before = (p) => inGrid(L, p) && (p.row < row || (p.row === row && p.col < col));
  return [rest.filter(before), rest.filter((p) => !before(p))];
}

// Convert a value on a panel's bottom axis to all three frames.
export function frames(x, ax) {
  if (!ax) return null;
  let ecm;
  if (ax.x_bottom === "Ecm") ecm = x;
  else if (ax.x_bottom === "Ex") ecm = x - ax.threshold;
  else ecm = x / ax.lab_factor;
  return { Ecm: ecm, Ex: ecm + ax.threshold, Elab: ecm * ax.lab_factor };
}
