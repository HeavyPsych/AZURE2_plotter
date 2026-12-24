// χ² against call number from run.log, log y. Plain SVG.
import { useMemo, useState } from "react";
import { fmt } from "./ui.jsx";

const W = 900, H = 320, M = { l: 70, r: 20, t: 16, b: 42 };

function niceTicks(a, b, n = 6) {
  const span = b - a || 1;
  const step0 = span / n;
  const p = 10 ** Math.floor(Math.log10(step0));
  const step = [1, 2, 5, 10].map((k) => k * p).find((s) => s >= step0);
  const out = [];
  for (let v = Math.ceil(a / step) * step; v <= b + 1e-9; v += step) out.push(v);
  return out;
}

export default function ProgressChart({ calls, chi2 }) {
  const [hover, setHover] = useState(null);
  const pts = useMemo(() => calls.map((c, i) => [c, chi2[i]]).filter(([, y]) => y > 0 && Number.isFinite(y)), [calls, chi2]);
  if (pts.length < 2) return <p className="dim">No χ² progress lines in run.log yet.</p>;
  const x0 = pts[0][0], x1 = pts[pts.length - 1][0];
  let ly0 = Math.log10(Math.min(...pts.map((p) => p[1])));
  let ly1 = Math.log10(Math.max(...pts.map((p) => p[1])));
  if (ly1 - ly0 < 0.2) { ly0 -= 0.1; ly1 += 0.1; }
  const X = (x) => M.l + ((x - x0) / (x1 - x0 || 1)) * (W - M.l - M.r);
  const Y = (y) => M.t + (1 - (Math.log10(y) - ly0) / (ly1 - ly0)) * (H - M.t - M.b);
  const path = pts.map(([x, y], i) => `${i ? "L" : "M"}${X(x).toFixed(1)},${Y(y).toFixed(1)}`).join("");
  const yt = [];
  for (let e = Math.floor(ly0); e <= Math.ceil(ly1); e++) {
    [1, 2, 5].forEach((m) => { const v = m * 10 ** e; if (Math.log10(v) >= ly0 && Math.log10(v) <= ly1) yt.push(v); });
  }
  const onMove = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    const xv = x0 + ((px - M.l) / (W - M.l - M.r)) * (x1 - x0);
    let best = pts[0];
    for (const p of pts) if (Math.abs(p[0] - xv) < Math.abs(best[0] - xv)) best = p;
    setHover(best);
  };
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
      <rect x={M.l} y={M.t} width={W - M.l - M.r} height={H - M.t - M.b} className="plotbg" />
      {yt.map((v) => (
        <g key={v}>
          <line x1={M.l} x2={W - M.r} y1={Y(v)} y2={Y(v)} className="gridline" />
          <text x={M.l - 6} y={Y(v) + 4} textAnchor="end" className="ticklab">{fmt(v, 2)}</text>
        </g>
      ))}
      {niceTicks(x0, x1).map((v) => (
        <g key={v}>
          <line x1={X(v)} x2={X(v)} y1={M.t} y2={H - M.b} className="gridline" />
          <text x={X(v)} y={H - M.b + 16} textAnchor="middle" className="ticklab">{v}</text>
        </g>
      ))}
      <text x={(M.l + W - M.r) / 2} y={H - 6} textAnchor="middle" className="axlab">χ² call</text>
      <text x={14} y={(M.t + H - M.b) / 2} textAnchor="middle" className="axlab" transform={`rotate(-90 14 ${(M.t + H - M.b) / 2})`}>χ²</text>
      <path d={path} className="series-line" />
      {hover && (
        <g>
          <line x1={X(hover[0])} x2={X(hover[0])} y1={M.t} y2={H - M.b} className="hoverline" />
          <circle cx={X(hover[0])} cy={Y(hover[1])} r={4} className="hoverdot" />
          <text x={Math.min(X(hover[0]) + 8, W - 190)} y={M.t + 16} className="hovertext">call {hover[0]}: χ² = {fmt(hover[1], 7)}</text>
        </g>
      )}
    </svg>
  );
}
