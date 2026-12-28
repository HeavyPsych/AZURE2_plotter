// Resonance markers on the page: names and colours of J^pi (as azplot/markers.py), the settings of one level, and the legend.

// "3/2-"
export const jpiKey = (l) => { const n = Math.round(2 * l.J); return `${n % 2 ? `${n}/2` : n / 2}${l.pi > 0 ? "+" : "-"}`; };
// c: { natural, unnatural, parity } of the server
export const jpiColor = (l, c) => { const n = Math.floor(l.J + 1e-6), row = (n % 2 === 0) === (l.pi > 0) ? c.natural : c.unnatural; return row[n % row.length]; };

// One level of each J^pi, by spin and then + before -
export function jpisOf(levels) {
  const first = new Map();
  (levels || []).forEach((l) => { if (!first.has(jpiKey(l))) first.set(jpiKey(l), l); });
  return [...first.values()].sort((a, b) => a.J - b.J || b.pi - a.pi);
}

// The J^pi that are shown after one is switched: null when all are, so that a J^pi that a later deck gains is shown too
export function switchJpi(shown, key, on, all) {
  const now = new Set(shown ?? all);
  if (on) now.add(key); else now.delete(key);
  return all.every((k) => now.has(k)) ? null : all.filter((k) => now.has(k));
}

// The settings of one level with one changed. What is empty goes, and a level with nothing left goes. A line width of 0 is a setting.
export function withLevelOpt(opts, index, k, v) {
  const o = { ...(opts?.[index] || {}), [k]: v }, all = { ...(opts || {}) };
  if (v == null || v === "" || v === false || (v === 0 && k !== "lw")) delete o[k];
  if (Object.keys(o).length) all[index] = o; else delete all[index];
  return all;
}

// The label is stored as "jpi+E+G", always in this order, or "none"
export const PARTS = ["jpi", "E", "G"];
export const withPart = (label, part, on) => PARTS.filter((k) => (k === part ? on : String(label).split("+").includes(k))).join("+") || "none";

// A click on an entry of the legend hides the lines of a level in 3D by itself. Its lines and bands in 2D and all names are no traces:
// they follow here (MARKS_JS in azplot/plotly_fig.py does the same in a saved HTML file).
export function followLegend(lib, g) {
  const hidden = {}, upd = {};
  (g._fullData || []).forEach((t) => { if (/^mark /.test(t.legendgroup)) hidden[t.legendgroup] = t.visible === "legendonly"; });
  const see = (list, path) => (list || []).forEach((o, k) => {
    if (Object.hasOwn(hidden, o.name ?? "") && (o.visible === false) !== hidden[o.name]) upd[`${path}[${k}].visible`] = !hidden[o.name];
  });
  see(g.layout.shapes, "shapes");
  see(g.layout.annotations, "annotations");
  Object.keys(g._fullLayout || {}).filter((k) => /^scene\d*$/.test(k)).forEach((k) => see(g.layout[k]?.annotations, `${k}.annotations`));
  return Object.keys(upd).length ? lib.relayout(g, upd) : null;
}
