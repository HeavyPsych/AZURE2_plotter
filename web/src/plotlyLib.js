// Plotly view helpers. plotly.js is served by our own server from the plotly Python package
// (/api/plotly.min.js): it works offline and is the same version that wrote the figure JSON.
import { postJSON } from "./api.js";

let loading = null;
export function loadPlotly(version) {
  if (window.Plotly) return Promise.resolve(window.Plotly);
  if (!loading) {
    loading = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = `/api/plotly.min.js?v=${encodeURIComponent(version || "")}`;
      s.async = true;
      s.onload = () => (window.Plotly ? resolve(window.Plotly) : reject(new Error("plotly.js loaded but defined no Plotly")));
      s.onerror = () => { loading = null; s.remove(); reject(new Error("could not load plotly.js from the server (/api/plotly.min.js)")); };
      document.head.appendChild(s);
    });
  }
  return loading;
}

// As the server's CONFIG (azplot/plotly_fig.py): double-click returns to the ranges the server set, which are
// matplotlib's limits. Plotly's autoscale is left out: on shared axes next to a fixed range plotly.js 3.1
// autoranges the whole group to its empty default [-1, 4].
export const CONFIG = {
  // scrollZoom "gl3d": the wheel zooms 3D scenes only; over 2D panels it still scrolls the page
  displaylogo: false, responsive: false, scrollZoom: "gl3d", doubleClick: "reset",
  modeBarButtonsToAdd: ["toggleSpikelines"],
  modeBarButtonsToRemove: ["toImage", "autoScale2d"],   // the Export box downloads at the true size instead
};

// The title of a vertical 3D axis reads downwards when the axis leans to the left, and Plotly has no setting for it.
// gl-axes3d has one inside: labelAlign -2 takes the direction of the axis as it is, which is upwards. It is set on the
// prototype, which plotly.js does not expose: a small hidden scene gives it. So every scene has it, also the copy that
// Plotly.toImage draws. As UPRIGHT_JS in azplot/plotly_fig.py. Without the setting the title only reads the other way.
// The titles also move out by 40%: at Plotly's fixed 30 px they touch numbers such as "10k".
// The distances chosen under "Axes" (px, in layout.meta.az3d) replace both gaps: plotly.js has no setting for them.
export const sceneIds = (layout) => Object.keys(layout || {}).filter((k) => /^scene\d*$/.test(k));
let upright = null;
export function uprightTitles(Plotly, layout) {
  if (!sceneIds(layout).length) return Promise.resolve();
  upright = upright || (async () => {
    const el = document.createElement("div");
    el.style.cssText = "position:fixed;left:-300px;top:0;width:100px;height:100px;visibility:hidden";
    document.body.appendChild(el);
    try {
      await Plotly.newPlot(el, [{ type: "scatter3d", x: [0, 1], y: [0, 1], z: [0, 1] }], { width: 100, height: 100, margin: { l: 0, r: 0, t: 0, b: 0 } });
      const ax = el._fullLayout.scene._scene.glplot.axes;
      const P = Object.getPrototypeOf(ax);
      const update = P.update;
      if (ax.labelAlign && update) {
        P.update = function (o) {
          update.call(this, o);
          this.labelAlign[2] = -2;
          if (o?.labelPad) this.labelPad = o.labelPad.map((v) => 1.4 * v);
        };
      }
      const O = Object.getPrototypeOf(el._fullLayout.scene._scene.axesOptions);
      const merge = O.merge;
      if (merge) {
        O.azGaps = function (fl) {
          const g = fl?.meta?.az3d || {};
          if (g.tick != null) this.tickPad = [g.tick, g.tick, g.tick];
          if (g.title != null) this.labelPad = [g.title, g.title, g.title].map((v) => v / 1.4);
        };
        O.merge = function (fl, sl) { merge.call(this, fl, sl); this.azGaps(fl); };
      }
    } catch { /* no WebGL here: the figure itself will say so */ } finally {
      Plotly.purge(el);
      el.remove();
    }
  })();
  return upright;
}

// layout key of an axis reference: "x" -> "xaxis", "y3" -> "yaxis3"
export const axisKey = (ref) => (ref[0] === "x" ? "xaxis" : "yaxis") + ref.slice(1);

// Energy frames are affine in E_cm: E_x = E_cm + threshold, E_lab = E_cm * lab_factor.
export function convert(v, from, to, threshold, labFactor) {
  const ecm = from === "Ex" ? v - threshold : from === "Elab" ? v / labFactor : v;
  return to === "Ex" ? ecm + threshold : to === "Elab" ? ecm * labFactor : ecm;
}

// Nice ticks between a and b, as matplotlib's MaxNLocator(nbins=6, steps=[1, 2, 2.5, 5, 10]).
function niceTicks(a, b, n = 6) {
  if (!(b > a)) return { vals: [], dec: 0 };
  const raw = (b - a) / n;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const m = [1, 2, 2.5, 5, 10].find((k) => k * mag >= raw * (1 - 1e-9)) || 10;
  const step = m * mag;
  const vals = [];
  for (let v = Math.ceil(a / step - 1e-9) * step; v <= b + step * 1e-9; v += step) vals.push(+v.toPrecision(12));
  const dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9)) + (m === 2.5 ? 1 : 0);
  return { vals, dec };
}

function logTicks(a, b) {
  const vals = [];
  if (!(b > 0)) return vals;
  a = Math.max(a, b * 1e-6);
  for (let k = Math.floor(Math.log10(a)); k <= Math.ceil(Math.log10(b)); k++) {
    [1, 2, 5].forEach((m) => { const v = +(m * 10 ** k).toPrecision(12); if (v >= a && v <= b) vals.push(v); });
  }
  return vals;
}

// Top-axis ticks for a panel (meta from the server) over the bottom-axis range lo..hi:
// labels in the top frame, positions on the bottom axis.
export function topTicks(p, lo, hi) {
  const c = (v, f, t) => convert(v, f, t, p.threshold, p.lab_factor);
  const [a, b] = [c(lo, p.x_bottom, p.x_top), c(hi, p.x_bottom, p.x_top)].sort((u, v) => u - v);
  let vals, text;
  if (p.xlog) {
    vals = logTicks(a, b);
    text = vals.map((v) => String(v));
  } else {
    const t = niceTicks(a, b);
    vals = t.vals.filter((v) => v >= a && v <= b);
    text = vals.map((v) => v.toFixed(t.dec));
  }
  return { pos: vals.map((v) => c(v, p.x_top, p.x_bottom)), text };
}

// Current range of an axis in data units (log axes keep log10 in _fullLayout).
export function axisRange(gd, ref) {
  const ax = gd?._fullLayout?.[axisKey(ref)];
  if (!ax || !ax.range) return null;
  return ax.type === "log" ? ax.range.map((v) => 10 ** v) : ax.range.slice();
}

// PNG or SVG of the Plotly figure at its true size (not the fitted preview), drawn by the browser.
export async function downloadPlotlyImage({ layout, quantityOverride, format, dpi, name, version }) {
  const Plotly = await loadPlotly(version);
  const r = await postJSON("/api/plotly", { layout, quantity_override: quantityOverride || null, scale: 1 });
  const f = r.figure;
  await uprightTitles(Plotly, f.layout);
  const url = await Plotly.toImage({ data: f.data, layout: f.layout, frames: f.frames || [] },
    { format, width: f.layout.width, height: f.layout.height, scale: format === "png" ? (dpi || 96) / 96 : 1 });
  const a = document.createElement("a");
  a.href = url;
  a.download = `${name || "figure"}.${format}`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  return r.meta?.warnings || [];
}
