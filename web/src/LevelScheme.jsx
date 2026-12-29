// The level scheme of one run: a column per Jπ, a bar at each fitted E_x, a wash as tall as Γ_tot, and the
// particle thresholds as dashed lines. Plain SVG, drawn from /api/runs/<id>/levels and the pairs of /segments.
import { useEffect, useMemo, useState } from "react";
import { getJSON } from "./api.js";
import { TexSvg } from "./Tex.jsx";

const ELEMENTS = ["n", "H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne", "Na", "Mg", "Al", "Si", "P", "S", "Cl", "Ar",
  "K", "Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn"];

const jText = (l) => { const t = Math.round(2 * l.J); return t % 2 ? `${t}/2` : String(t / 2); };
const parity = (l) => (l.pi > 0 ? "+" : "−");

// Jπ as text on the page (superscript parity)
export const Jpi = ({ l }) => <span className="phys">{jText(l)}<sup>{parity(l)}</sup></span>;

export function widthText(mev) {
  if (mev == null) return "–";
  if (mev === 0) return "0";
  const [f, u] = mev >= 1 ? [1, "MeV"] : mev >= 1e-3 ? [1e3, "keV"] : [1e6, "eV"];
  const v = mev * f;
  return `${v >= 100 ? Math.round(v) : Number(v.toPrecision(3))} ${u}`;
}

// The compound nucleus of the run: mass and charge of its first particle pair added up
export function compound(pairs) {
  const p = (pairs || []).find((q) => !q.gamma && q.m1 != null);
  if (!p) return null;
  const Z = p.z1 + p.z2;
  return { A: Math.round(p.m1) + Math.round(p.m2), sym: ELEMENTS[Z] || `Z=${Z}` };
}

const W = 760, H = 560, M = { l: 58, r: 52, t: 44, b: 14 };

export default function LevelScheme({ levels, pairs, picked, onPick }) {
  const [hover, setHover] = useState(null);
  const g = useMemo(() => {
    const drawn = (levels || []).filter((l) => l.channels.length && Number.isFinite(l.E));
    if (!drawn.length) return null;
    const E = drawn.map((l) => l.E);
    let lo = Math.min(...E), hi = Math.max(...E);
    const all = (pairs || []).filter((p) => !p.gamma && Number.isFinite(p.threshold));
    // a threshold just below the lowest level belongs in the picture (the entrance channel usually is there)
    all.forEach((p) => { if (p.threshold < lo && p.threshold > lo - 1.5) lo = p.threshold; });
    const pad = Math.max(0.3, (hi - lo) * 0.05);
    lo -= pad; hi += pad;
    const cols = [...new Map([...drawn].sort((a, b) => a.J - b.J || a.pi - b.pi).map((l) => [`${l.J},${l.pi}`, l])).values()];
    const span = hi - lo;
    const step = [0.1, 0.2, 0.5, 1, 2, 5, 10].find((s) => span / s <= 13) || 20;
    const ticks = [];
    for (let k = Math.ceil(lo / step); k * step <= hi; k++) ticks.push(k * step);
    return { drawn, lo, hi, cols, ticks, step, thresholds: all.filter((p) => p.threshold >= lo && p.threshold <= hi) };
  }, [levels, pairs]);
  if (!g) return <p className="hint">This run has no levels with channels in parameters.out.</p>;

  const Y = (e) => M.t + ((g.hi - e) / (g.hi - g.lo)) * (H - M.t - M.b);
  const cw = (W - M.l - M.r) / g.cols.length;
  const bw = Math.min(cw * 0.72, 92);
  const X = (c) => M.l + cw * (c + 0.5);
  const top = Y(g.hi), bottom = Y(g.lo);
  // threshold names share the right margin: push close ones apart
  let last = -99;
  const names = [...g.thresholds].sort((a, b) => b.threshold - a.threshold).map((p) => {
    last = Math.max(Y(p.threshold) + 4, last + 14);
    return { p, y: last };
  });
  const now = g.drawn.find((l) => l.index === hover) || g.drawn.find((l) => l.index === picked);
  return (
    <figure className="scheme">
      <svg viewBox={`0 0 ${W} ${H}`} role="group" aria-label={`Level scheme: ${g.drawn.length} levels`}>
        {g.cols.map((_, c) => <rect key={c} className="fin" x={M.l + cw * c} width={cw} y={top} height={bottom - top} />)}     {/* the dark page */}
        {g.ticks.map((t) => (
          <g key={t}>
            <line x1={M.l} x2={W - M.r} y1={Y(t)} y2={Y(t)} className="grid" />
            <text x={M.l - 8} y={Y(t) + 4} textAnchor="end" className="tick">{t.toFixed(g.step < 1 ? 1 : 0)}</text>
          </g>
        ))}
        <text x={14} y={(top + bottom) / 2} textAnchor="middle" className="axis" transform={`rotate(-90 14 ${(top + bottom) / 2})`}>
          <tspan fontStyle="italic">E</tspan><tspan dy="4" fontSize="11">x</tspan><tspan dy="-4"> (MeV)</tspan></text>
        {names.map(({ p, y }) => (
          <g key={p.key} className="threshold">
            <line x1={M.l} x2={W - M.r} y1={Y(p.threshold)} y2={Y(p.threshold)} />
            <text x={W - M.r + 7} y={y}><TexSvg html={p.short_html} /><title>{`${p.short} threshold at ${p.threshold.toFixed(4)} MeV`}</title></text>
          </g>
        ))}
        {g.cols.map((col, c) => {
          let under = -99;                      // where the last label written under a bar sits
          const own = g.drawn.filter((l) => l.J === col.J && l.pi === col.pi).sort((a, b) => b.E - a.E);
          return (
            <g key={c}>
              <text x={X(c)} y={26} textAnchor="middle" className="jpi">{jText(col)}<tspan dy="-7" fontSize="15">{parity(col)}</tspan></text>
              {own.map((l) => {
                const y1 = Math.max(top, Y(l.E + l.total_width / 2)), y2 = Math.min(bottom, Y(l.E - l.total_width / 2));
                return y2 - y1 > 2 && <rect key={l.index} x={X(c) - bw / 2} width={bw} y={y1} height={y2 - y1} className={"wash " + (l.pi > 0 ? "pos" : "neg")} />;
              })}
              {own.map((l, k) => {
                const y = Y(l.E);
                // over the bar if it fits below the next level up, else under it, clear of the previous such label
                const above = k === 0 || (y - Y(own[k - 1].E) > 15 && y - 17 > under);
                if (!above) under = Math.max(y + 14, under + 13);
                const ly = above ? y - 5 : under;
                const act = () => onPick?.(l.index);
                return (
                  <g key={l.index} className={"level " + (l.pi > 0 ? "pos" : "neg") + (l.index === picked ? " on" : "") + (onPick ? " can" : "")}
                    style={{ "--at": (l.E - g.lo) / (g.hi - g.lo) }} tabIndex={onPick ? 0 : undefined} role={onPick ? "button" : undefined}
                    aria-label={`${jText(l)}${parity(l)} at ${l.E.toFixed(3)} MeV, total width ${widthText(l.total_width)}`}
                    onClick={act} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); act(); } }}
                    onMouseEnter={() => setHover(l.index)} onMouseLeave={() => setHover(null)}
                    onFocus={() => setHover(l.index)} onBlur={() => setHover(null)}>
                    <rect x={X(c) - bw / 2} width={bw} y={y - 9} height={18} className="hit" />
                    <line x1={X(c) - bw / 2} x2={X(c) + bw / 2} y1={y} y2={y} className="bar" />
                    <text x={X(c) + bw / 2} y={ly} textAnchor="end" className="energy">{l.E.toFixed(2)}</text>
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
      <figcaption>
        {now ? <><Jpi l={now} /> at {now.E.toFixed(4)} MeV, <i className="phys">Γ</i> = {widthText(now.total_width)}</>
          : "Shading spans the total width of each level. Dashed lines are particle thresholds."}
      </figcaption>
    </figure>
  );
}

// Loads what the scheme needs for a run. observed=0 skips the Coulomb functions, so it is quick.
export function useScheme(run, withPairs = true) {
  const [lev, setLev] = useState({});
  const [seg, setSeg] = useState({});
  const id = run?.ok ? run.id : null;
  const stamp = run?.status?.updated;       // a running fit rewrites parameters.out: follow it
  const read = (path, set) => {
    if (!id) return undefined;
    let live = true;
    getJSON(`/api/runs/${id}/${path}`).then((data) => { if (live) set({ id, data }); }).catch((error) => { if (live) set({ id, error }); });
    return () => { live = false; };
  };
  useEffect(() => read("levels?observed=0", setLev), [id, stamp]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => (withPairs ? read("segments", setSeg) : undefined), [id, stamp, withPairs]); // eslint-disable-line react-hooks/exhaustive-deps
  const l = lev.id === id ? lev : {}, g = withPairs && seg.id === id ? seg : {};
  if (!id) return { id: null };
  if (l.error || g.error) return { id, error: l.error || g.error };
  if (!l.data || (withPairs && !g.data)) return { id: null };
  return { id, levels: l.data.levels, note: l.data.note, pairs: g.data?.pairs };
}
