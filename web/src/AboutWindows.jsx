// The windows on the first floor of the About tab, one for every other tab, each with a flat drawing of what that tab makes. A window lights up
// when it is pointed at. Three inks: --a for lines and letters, --b for what the tab shows you, --c for what lies behind (brutalist.css).
import { WINDOWS } from "./about.js";
import { TABS } from "./tabs.js";

const a = "var(--a)", b = "var(--b)", c = "var(--c)", range = (n) => Array.from({ length: n }, (_, i) => i);
const line = (points) => "M" + points.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join("L");

// a resonance on a smooth background: q is the shape that interference gives it, at is its energy and w its width, between 0 and 1
const resonance = (x, { q, at, w }) => { const e = (x - at) / (w / 2); return ((q + e) ** 2 / (1 + e * e)) / (1 + q * q); };
const PANELS = [{ q: 2.4, at: 0.36, w: 0.16 }, { q: -1.1, at: 0.55, w: 0.13 }, { q: 0.25, at: 0.62, w: 0.2 }, { q: 9, at: 0.45, w: 0.24 }];
const OFF = [0.03, -0.04, 0.02, 0.04, -0.03, 0.01, -0.02, 0.04, -0.03, 0.02];      // the points do not lie on the curve
const bell = (x, at = 0.5, w = 0.17) => Math.exp(-(((x - at) / w) ** 2) / 2);

function Runs() {
  return range(3).map((i) => (
    <g key={i}><rect x="18" y={14 + 33 * i} width="164" height="26" fill={i === 1 ? b : c} />
      <path d={`M28 ${23 + 33 * i}h${[58, 74, 46][i]}M28 ${31 + 33 * i}h${[84, 96, 70][i]}M150 ${27 + 33 * i}h22`} stroke={i === 1 ? "var(--on-b)" : a} strokeWidth="3" /></g>
  ));
}

function Figure() {
  return PANELS.map((p, i) => {
    const x0 = 18 + 86 * (i % 2), y0 = 10 + 53 * Math.floor(i / 2), at = (x, v) => [x0 + 78 * x, y0 + 41 - 34 * v];
    return (
      <g key={i}><rect x={x0} y={y0} width="78" height="46" fill="none" stroke={a} strokeWidth="1.5" />
        <path d={line(range(61).map((k) => at(k / 60, resonance(k / 60, p))))} fill="none" stroke={b} strokeWidth="2.5" strokeLinejoin="round" />
        {OFF.map((d, k) => { const x = 0.06 + 0.098 * k, [cx, cy] = at(x, resonance(x, p) + d); return <circle key={k} cx={cx} cy={cy} r="1.9" fill={a} />; })}</g>
    );
  });
}

// widths as parts of the Wigner limit, the broken line; the last is above it
function Results() {
  return <>
    {[26, 88, 52, 104, 152].map((w, i) => <rect key={i} x="18" y={14 + 19.5 * i} width={w} height="13" fill={i === 4 ? b : c} />)}
    <path d="M18 8V112" stroke={a} strokeWidth="1.5" /><path d="M136 8V112" stroke={a} strokeWidth="2" strokeDasharray="6 4" />
  </>;
}

function Spectrum() {
  return <>
    {[[78, 34], [96, 52, 22], [64], [84, 40]].map((levels, i) => (
      <g key={i}><rect x={18 + 43 * i} y="8" width="35" height="104" fill={c} />
        {levels.map((y, k) => <rect key={y} x={18 + 43 * i} y={y} width="35" height={k ? 7 : 3.5} fill={b} />)}</g>
    ))}
    <path d="M12 72H188" stroke={a} strokeWidth="2" strokeDasharray="6 4" />
  </>;
}

function Mcmc() {
  const bars = (x0, y0, at) => range(13).map((k) => <rect key={k} x={x0 + 6 * k} y={y0 + 46 - 42 * bell((k + 0.5) / 13, at)} width="5" height={42 * bell((k + 0.5) / 13, at)} fill={c} />);
  return <>
    {bars(18, 10, 0.5)}{bars(104, 63, 0.5)}
    <path d="M18 56H96M104 109H182M18 63V109H96" fill="none" stroke={a} strokeWidth="1.5" />
    <g transform="rotate(-24 57 85)" fill="none" stroke={b} strokeWidth="2.5"><ellipse cx="57" cy="85" rx="33" ry="13" strokeDasharray="6 4" /><ellipse cx="57" cy="85" rx="18" ry="7" /></g>
  </>;
}

// the two levels of the example further down
function Latex() {
  const rows = [["11.74", "3/2⁻", "340.1", "0.261"], ["12.13", "5/2⁺", "2413.8", "1.93"]];
  return <>
    <path d="M18 14H182M18 106H182" stroke={a} strokeWidth="3" /><path d="M18 44H182" stroke={a} strokeWidth="1.5" />
    <g className="phys" fill={a} fontSize="14.5" textAnchor="end">
      <g fontStyle="italic"><text x="50" y="34">E</text><text x="82" y="34">J</text><text x="134" y="34">Γ</text><text x="182" y="34">θ²</text></g>
      {rows.map((r, i) => r.map((v, k) => <text key={v} x={[52, 87, 136, 182][k]} y={66 + 27 * i} fill={i && k === 3 ? b : a}>{v}</text>))}
    </g>
  </>;
}

const DRAWINGS = { runs: Runs, figure: Figure, results: Results, spectrum: Spectrum, mcmc: Mcmc, latex: Latex };

export default function AboutWindows({ onTab }) {
  return (
    <ul className="windows">
      {WINDOWS.map(({ tab, does }) => {
        const Drawing = DRAWINGS[tab];
        return (
          <li key={tab}><button className="window" onClick={() => onTab(tab)}>
            <svg viewBox="0 0 200 120" aria-hidden="true"><Drawing /></svg><b>{TABS.find(([k]) => k === tab)[1]}</b><span>{does}</span>
          </button></li>
        );
      })}
    </ul>
  );
}
