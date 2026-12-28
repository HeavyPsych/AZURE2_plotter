// Small form controls shared by every tab. They are controlled: value in, onChange(newValue) out.
import { Component, useEffect, useMemo, useRef, useState } from "react";
import { tabStorage } from "./hooks.js";
import { rowClick } from "./rowClick.js";

// `wide`: the label above the controls, for three boxes that do not fit beside it
export function Row({ label, children, title, wide }) {
  return (
    <label className={"row" + (wide ? " wide" : "")} title={title} onClick={rowClick}>
      <span className="row-label">{label}</span>
      <span className="row-ctl">{children}</span>
    </label>
  );
}

export function Section({ title, children, open = true, right }) {
  const [o, setO] = useState(open);
  return (
    <div className={"section" + (o ? " open" : "")}>
      <div className="section-head">
        <button className="section-toggle" aria-expanded={o} onClick={() => setO(!o)}>
          <svg className="caret" viewBox="0 0 10 10" aria-hidden="true"><path d="M3 1.5 L7 5 L3 8.5" /></svg>
          {title}
        </button>
        {right && <span className="section-right">{right}</span>}
      </div>
      {o && <div className="section-body">{children}</div>}
    </div>
  );
}

// Text input that commits on blur / Enter, so typing does not re-render the figure per keystroke.
// A small caption above a control, for rows with several boxes (font sizes, x and y, …).
export function Cap({ label, title, children }) {
  return (
    <span className="cap" title={title}>
      <span className="cap-t">{label}</span>
      {children}
    </span>
  );
}

// Text input. It commits on Enter or when it loses focus; with `live` (ms) it also commits that long
// after you stop typing, so the preview follows the text (used for labels and titles).
export function Text({ value, onChange, placeholder, width, mono, live }) {
  const [v, setV] = useState(value ?? "");
  const sent = useRef(null);                 // the last value we committed, until it comes back as `value`
  const latest = useRef({ value, onChange });
  latest.current = { value, onChange };
  useEffect(() => {
    // our own commit echoing back must not overwrite letters typed since it was sent
    if (sent.current !== null && (value ?? "") === sent.current) { sent.current = null; return; }
    sent.current = null;
    setV(value ?? "");
  }, [value]);
  const commit = (x = v) => {
    if ((latest.current.value ?? "") !== x && sent.current !== x) { sent.current = x; latest.current.onChange(x); }
  };
  useEffect(() => {
    // an empty box waits for Enter or blur: some fields turn "" into "auto", which would land mid-edit
    if (!live || v === "" || (latest.current.value ?? "") === v) return undefined;
    const t = setTimeout(() => commit(v), live);
    return () => clearTimeout(t);
  }, [v, live]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <input
      type="text" className={mono ? "mono" : ""} style={width ? { width } : undefined}
      value={v} placeholder={placeholder}
      onChange={(e) => setV(e.target.value)} onBlur={() => commit()}
      onKeyDown={(e) => { if (e.key === "Enter") { commit(); e.currentTarget.blur(); } }}
    />
  );
}

// Number input; empty string -> null when `nullable`. `clip`: a number outside min and max becomes the nearest of them.
export function Num({ value, onChange, step = "any", min, max, nullable, clip, width = 70, placeholder }) {
  const [v, setV] = useState(value ?? "");
  useEffect(() => setV(value ?? ""), [value]);
  const commit = () => {
    if (v === "" || v === null) {
      if (nullable && value !== null) onChange(null);
      else if (!nullable) setV(value ?? "");
      return;
    }
    let n = Number(v);
    if (!Number.isFinite(n)) { setV(value ?? ""); return; }
    if (clip) { n = Math.min(max ?? n, Math.max(min ?? n, n)); setV(n); }
    if (n !== value) onChange(n);
  };
  return (
    <input
      type="number" style={{ width }} value={v} step={step} min={min} max={max} placeholder={placeholder}
      onChange={(e) => setV(e.target.value)} onBlur={commit}
      onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }}
    />
  );
}

export function Sel({ value, onChange, options, width }) {
  // options: [value, label] pairs or plain values
  const enc = (x) => JSON.stringify(x);
  const opts = options.map((o) => (Array.isArray(o) ? o : [o, String(o)]));
  // a value from a hand-edited or older layout still shows as itself, not as the first option
  if (value !== undefined && !opts.some(([v]) => enc(v) === enc(value ?? null))) opts.push([value, String(value)]);
  return (
    <select style={width ? { width } : undefined} value={enc(value ?? null)}
      onChange={(e) => onChange(JSON.parse(e.target.value))}>
      {opts.map(([v, l]) => <option key={enc(v)} value={enc(v)}>{l}</option>)}
    </select>
  );
}

export function Check({ value, onChange, label, title, disabled }) {
  return (
    <label className="check" title={title}>
      <input type="checkbox" checked={!!value} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      {label && <span>{label}</span>}
    </label>
  );
}

export function Color({ value, onChange, palette, allowAuto = true }) {
  return (
    <span className="color-ctl">
      {allowAuto && (
        <button className={"swatch auto" + (value ? "" : " on")} title="automatic"
          onClick={(e) => { e.preventDefault(); onChange(null); }}>A</button>
      )}
      {(palette || []).map((c) => (
        <button key={c} className={"swatch" + (value === c ? " on" : "")} style={{ background: c }} title={c}
          onClick={(e) => { e.preventDefault(); onChange(c); }} />
      ))}
      <input type="color" value={value || "#000000"} onChange={(e) => onChange(e.target.value)} />
    </span>
  );
}

// [min, max] pair; both empty -> null (auto).
export function Range({ value, onChange }) {
  const [a, b] = value || [null, null];
  const set = (i, x) => {
    const r = [a, b];
    r[i] = x;
    onChange(r[0] === null && r[1] === null ? null : r);
  };
  return (
    <span className="range">
      <Num value={a} nullable onChange={(x) => set(0, x)} placeholder="auto" />
      <span>to</span>
      <Num value={b} nullable onChange={(x) => set(1, x)} placeholder="auto" />
      {value && <button className="link" onClick={(e) => { e.preventDefault(); onChange(null); }}>auto</button>}
    </span>
  );
}

export function Btn({ children, onClick, kind, disabled, title, busy }) {
  return (
    <button className={"btn " + (kind || "")} disabled={disabled || busy} title={title}
      onClick={(e) => { e.preventDefault(); onClick && onClick(e); }}>
      {busy ? "…" : children}
    </button>
  );
}

export function ErrorBox({ error, onClose }) {
  if (!error) return null;
  return (
    <div className="error">
      <pre>{String(error.message || error)}</pre>
      {onClose && <button className="link" onClick={onClose}>dismiss</button>}
    </div>
  );
}

// a/b and a*k of values that can be missing (nan in the output comes as null, and null/5 is 0 in JavaScript)
export const over = (a, b) => (a == null || !b ? null : a / b);
export const times = (a, k) => (a == null ? null : a * k);

export const fmt = (v, d = 4) => {
  if (v === null || v === undefined || Number.isNaN(v)) return "–";
  if (v === 0) return "0";
  const a = Math.abs(v);
  if (a >= 1e5 || a < 1e-3) return v.toExponential(d - 1);
  return Number(v.toPrecision(d)).toString();
};


// What is wrong with the output of a run, in the server's words.
export const Problems = ({ list }) => (list?.length > 0 ? <ul className="warnlist">{list.map((p) => <li key={p}>{p}</li>)}</ul> : null);

// A render error in one tab shows a message there instead of blanking the whole page.
// `storageKeys` are the localStorage entries that tab restores on load (a bad saved
// layout is the usual culprit); "Reset" clears them and remounts the tab.
export class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error("tab crashed:", error, info?.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    const keys = this.props.storageKeys || [];
    return (
      <div className="page">
        <ErrorBox error={error} />
        <p>This tab hit an error while drawing. Retry keeps your saved state; Reset clears this tab’s saved state ({keys.join(", ") || "none"}).</p>
        <Btn onClick={() => this.setState({ error: null })}>Retry</Btn>{" "}
        <Btn kind="danger" onClick={() => { keys.forEach((k) => tabStorage.remove(k)); this.setState({ error: null }); this.props.onReset?.(); }}>Reset this tab</Btn>
      </div>
    );
  }
}

// The head of a column that sorts its table when clicked. dir: 1 up, -1 down, 0 not the sorted one
export const sortHead = (dir, label, title, onClick) => (
  <th className="sortable" aria-sort={dir ? (dir > 0 ? "ascending" : "descending") : undefined}>
    <button className="th-btn" title={title} onClick={onClick}>{label}{dir ? (dir > 0 ? " ▴" : " ▾") : ""}</button>
  </th>
);

// Rows sorted by a column that the user picks in the table head: [sorted rows, th(key, label)]. Empty values go last.
// `state` is a useState or useLocalStorage pair holding {key, dir}; `ties` orders rows that are equal in that column.
export function useSort(rows, initial, state, ties) {
  const own = useState({ key: initial, dir: 1 });
  const [now, set] = state || own;
  const { key, dir } = now?.key ? now : { key: initial, dir: 1 };      // the saved order may be damaged
  const sorted = useMemo(() => [...rows].sort((a, b) => {
    const [x, y] = [a, b].map((r) => (key === "channel" ? r.place ?? r.channel : r[key]));      // p0 before p(4.44)
    if (x == null || y == null) return x == null && y == null ? (ties ? ties(a, b) : 0) : x == null ? 1 : -1;
    return (x > y ? 1 : x < y ? -1 : 0) * dir || (ties ? ties(a, b) : 0);
  }), [rows, key, dir, ties]);
  const th = (k, label, title) => sortHead(k === key ? dir : 0, label, title, () => set(k === key ? { key, dir: -dir } : { key: k, dir: 1 }));
  return [sorted, th];
}
