// The views of the MCMC tab. Every number and picture comes from the server (mcmc_api.py); the samples stay there.
import { useEffect, useMemo, useRef, useState } from "react";
import { downloadBlob, downloadText, postBlob, postJSON } from "./api.js";
import { Btn, ErrorBox, fmt, useSort } from "./ui.jsx";

export const api = (id, what) => `/api/mcmc/chains/${encodeURIComponent(id)}/${what}`;

// The answer to POST url with this body. An answer to an earlier question is never shown as the answer to this one: `data` is
// null until the right one is there. `hold` (a text) lets the previous answer stay while waiting, as long as hold is the same.
export function useAnswer(url, body, { stamp = "", hold = null, wait = 250 } = {}) {
  const key = body == null ? null : JSON.stringify([url, body, stamp]);
  const [got, setGot] = useState({ key: null, hold: null, data: null, error: null });
  useEffect(() => {
    if (key == null) return undefined;
    const c = new AbortController();
    const t = setTimeout(async () => {
      try {
        const data = await postJSON(url, JSON.parse(key)[1], { signal: c.signal });
        if (!c.signal.aborted) setGot({ key, hold, data, error: null });
      } catch (error) {
        if (!c.signal.aborted) setGot({ key, hold, data: null, error });
      }
    }, wait);
    return () => { clearTimeout(t); c.abort(); };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const now = got.key === key && key != null;
  return { data: now || (hold != null && got.hold === hold) ? got.data : null, error: now ? got.error : null, busy: key != null && !now };
}

export const unitOf = (p, v, unit) => {
  if (p.kind !== "width" || v == null) return [v, p.unit];
  const a = Math.abs(v), u = unit !== "auto" ? unit : a >= 1e6 ? "MeV" : a >= 1e3 ? "keV" : "eV";
  return [v / { eV: 1, keV: 1e3, MeV: 1e6 }[u], u];
};
export const UNIT = { "fm^-1/2": "fm⁻¹ᐟ²", "MeV^1/2": "MeV¹ᐟ²" };
export const csv = (rows) => rows.map((r) => r.map((v) => (/[",\n]/.test(String(v ?? "")) ? `"${String(v).replaceAll('"', '""')}"` : v ?? "")).join(",")).join("\n") + "\n";
export const fileName = (...t) => t.join("_").replace(/[\\/:*?"<>|\s]+/g, "_");

const FORMATS = [["pdf", "PDF"], ["svg", "SVG"], ["png", "PNG"]];

// One figure with its downloads: what is shown is the PNG of the file that is downloaded. fig(view): its settings; onDrawn(view, axes): what its axes are.
export function McmcPicture({ view, chains, params, fig, onDrawn, fit, stamp, name, dpi, onCell, children }) {
  const opts = fig(view);
  const body = { view, chains, params, opts, ...(fit ? { fit } : {}) };
  const { data, error, busy } = useAnswer("/api/mcmc/figure", { ...body }, { stamp, hold: view + chains.map((c) => c.id).join() });
  useEffect(() => { if (data?.axes) onDrawn(view, data.axes); }, [data]); // eslint-disable-line react-hooks/exhaustive-deps
  const [saving, setSaving] = useState(null);
  const [failed, setFailed] = useState(null);
  const save = async (format) => {
    setSaving(format); setFailed(null);
    try {
      const { blob, filename } = await postBlob("/api/mcmc/export", { ...body, format, dpi, name });
      downloadBlob(blob, filename);
    } catch (e) { setFailed(e); }
    setSaving(null);
  };
  const click = (e) => {
    if (!onCell || !data?.cells) return;
    const r = e.currentTarget.getBoundingClientRect(), k = data.width_px / r.width;
    const x = (e.clientX - r.left) * k, y = (e.clientY - r.top) * k;
    const c = data.cells.find((q) => x >= q.x && x < q.x + q.w && y >= q.y && y < q.y + q.h);
    if (c) onCell(c);
  };
  return (
    <div className="preview">
      <div className="preview-bar">
        {children}
        <span className="mini">Download {FORMATS.map(([f, label]) => (
          <Btn key={f} busy={saving === f} disabled={!data || !!error} onClick={() => save(f)}>{label}</Btn>))}</span>
        <span className={busy ? "tag run" : "dim"}>{busy ? "drawing…" : ""}</span>
      </div>
      <ErrorBox error={error || failed} onClose={failed ? () => setFailed(null) : undefined} />
      {data?.warnings?.length > 0 && <ul className="warnlist">{data.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
      {data && !error && <img className={"spectrum-img" + (opts.transparent ? " clear" : "") + (onCell ? " clickable" : "")} src={"data:image/png;base64," + data.image}
        width={data.width_px} alt={`${view} of ${chains.length} chain${chains.length > 1 ? "s" : ""}`} onClick={onCell ? click : undefined} />}
    </div>
  );
}

// ------------------------------------------------------------------ which parameters
const GROUP = { norm: "Normalisations", shift: "Energy shifts", unknown: "Parameters" };

// Parameters in groups: one for each level, then norms and energy shifts.
export function groupsOf(params) {
  const m = new Map();
  for (const p of params) {
    const k = p.level != null ? `L${p.level}` : p.kind;
    if (!m.has(k)) m.set(k, { key: k, params: [] });
    m.get(k).params.push(p);
  }
  return [...m.values()].map((g) => {
    const p = g.params[0];
    if (p.level == null) return { ...g, title: GROUP[p.kind] || "Parameters", rest: (q) => q.label };
    // the part before the first comma is the level, the same for all of them (not for a name that was typed)
    const heads = g.params.map((q) => (q.label.includes(", ") ? q.label.split(", ")[0] : null)).filter(Boolean);
    const title = heads.sort((a, b) => heads.filter((h) => h === b).length - heads.filter((h) => h === a).length)[0] || `Level ${p.level}`;
    return { ...g, title, rest: (q) => (q.label.startsWith(title + ", ") ? q.label.slice(title.length + 2) : q.label) };
  });
}

export function ParamPicker({ params, chosen, onChange }) {
  const groups = useMemo(() => groupsOf(params), [params]);
  const [shut, setShut] = useState({});
  const set = (list) => onChange(params.map((p) => p.index).filter((i) => list.includes(i)));
  return (
    <div className="ppick">
      {groups.map((g) => {
        const ids = g.params.map((p) => p.index), n = ids.filter((i) => chosen.includes(i)).length;
        const open = !shut[g.key];
        return (
          <div className="ppick-group" key={g.key}>
            <div className="pick">
              <label className="check ppick-head"><input type="checkbox" checked={n === ids.length} ref={(e) => { if (e) e.indeterminate = n > 0 && n < ids.length; }}
                onChange={(e) => set(e.target.checked ? [...chosen, ...ids] : chosen.filter((i) => !ids.includes(i)))} />{g.title}</label>
              <button className="link" aria-expanded={open} onClick={() => setShut({ ...shut, [g.key]: open })}>{open ? "Hide" : `Show ${ids.length}`}</button>
            </div>
            {open && <ul className="picks">{g.params.map((p) => (
              <li key={p.index}><label className="check"><input type="checkbox" checked={chosen.includes(p.index)}
                onChange={(e) => set(e.target.checked ? [...chosen, p.index] : chosen.filter((i) => i !== p.index))} /><span className="phys">{g.rest(p)}</span></label></li>))}</ul>}
          </div>
        );
      })}
    </div>
  );
}

// ------------------------------------------------------------------ Overview
const LEVEL = { bad: "problem", care: "care", ok: "fine" };
const grade = (v, care, bad, up) => (v == null ? "flag" : (up ? v > bad : v < bad) ? "flag" : (up ? v > care : v < care) ? "care" : "");

// A name that can be typed over. Empty gives back the name that was found.
export function Name({ p, onRename }) {
  const [edit, setEdit] = useState(false);
  const left = useRef(false);
  if (!edit) return <button className="link phys pname" title="Click to type another name" onClick={() => { left.current = false; setEdit(true); }}>{p.label}</button>;
  const done = (v) => { if (left.current) return; left.current = true; setEdit(false); if (v != null && v.trim() !== p.label) onRename(p.index, v.trim()); };
  return <input type="text" autoFocus defaultValue={p.label} aria-label={`Name of ${p.label}`} style={{ width: `${Math.max(18, p.label.length)}ch` }}
    onBlur={(e) => done(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") done(e.target.value); if (e.key === "Escape") done(null); }} />;
}

export function Verdict({ d }) {
  if (!d.verdict) return null;
  const worst = d.checks[0].level;
  return <h2 className={`verdict ${worst}`}>{d.verdict}</h2>;
}

export function Overview({ chain, info, spec, onRename }) {
  const { data: d, error, busy } = useAnswer(api(chain.id, "diagnose"), { burn: spec.burn, signs: spec.signs }, { stamp: chain.stamp + info.params.map((p) => p.label).join() });
  const kept = info.n_steps - spec.burn;
  const rows = useMemo(() => info.params.map((p, i) => ({ p, order: i, label: p.label, rhat: d?.rhat?.[i], bulk: d?.bulk?.[i], tail: d?.tail?.[i], tau: d?.tau?.[i] })), [info, d]);
  const [sorted, th] = useSort(rows, "order");
  const save = () => downloadText(csv([["parameter", "R-hat", "effective sample size (bulk)", "effective sample size (tail)", "autocorrelation time (steps)", "verdict"],
    ...rows.map((r) => [r.label, r.rhat, r.bulk, r.tail, r.tau, d.verdict])]), fileName(chain.label, "convergence") + ".csv", "text/csv");
  return (
    <div className="slabs">
      {(info.notes.length > 0 || info.problems.length > 0) && <ul className="warnlist">{[...info.problems, ...info.notes].map((n) => <li key={n}>{n}</li>)}</ul>}
      <section className="slab note">
        {error && <ErrorBox error={error} />}
        {busy && <p className="dim" role="status">Checking the chain. The first time takes about 10 seconds for a long one…</p>}
        {d && <>
          <Verdict d={d} />
          <ul className="checks">{d.checks.map((c) => <li key={c.key}><span className={`tag ${c.level === "care" ? "warn" : c.level}`}>{LEVEL[c.level]}</span><span>{c.text}</span></li>)}</ul>
          {d.advice.length > 0 && <><h3>What to do</h3><ul className="advice">{d.advice.map((a) => <li key={a}>{a}</li>)}</ul></>}
          {d.verdict === "No problem found" && <p className="dim">No check can prove that a chain has converged; these found nothing against it.</p>}
        </>}
        <p className="dim">{info.n_steps.toLocaleString("en")} steps, {info.n_walkers} walker{info.n_walkers === 1 ? "" : "s"}, {info.n_params} parameters.
          {" "}The first {spec.burn.toLocaleString("en")} steps are left out, {kept.toLocaleString("en")} are kept.</p>
      </section>
      {d?.rhat && (
        <section className="slab">
          <p className="dim">Walkers of this sampler depend on each other, so R-hat and the effective sample size can look better than they are.
            {" "}Click a name to change it. <button className="link" onClick={save}>Download CSV</button></p>
          <table className="tbl small sticky">
            <thead><tr>{th("order", "Parameter")}{th("rhat", "R-hat", "1 when the walkers agree; up to 1.01 advised")}
              {th("bulk", "Effective samples", "independent samples that would be as good for the median; 400 or more advised")}
              {th("tail", "in the tails", "the same for the ends of the 90 % interval; 400 or more advised")}
              {th("tau", "Autocorrelation time", "steps after which a walker has forgotten where it was")}</tr></thead>
            <tbody>{sorted.map((r) => (
              <tr key={r.order}><td><Name p={r.p} onRename={onRename} /></td>
                <td className={grade(r.rhat, 1.01, 1.05, true)}>{r.rhat == null ? "–" : r.rhat.toFixed(3)}</td>
                <td className={grade(r.bulk, 400, 100)}>{r.bulk == null ? "–" : Math.round(r.bulk)}</td>
                <td className={grade(r.tail, 400, 100)}>{r.tail == null ? "–" : Math.round(r.tail)}</td>
                <td className={grade(r.tau == null ? null : kept / r.tau, 50, 20)}>{r.tau == null ? "–" : fmt(r.tau, 3)}</td></tr>))}</tbody>
          </table>
        </section>
      )}
      {d && !d.rhat && (
        <section className="slab"><p className="dim">Click a name to change it.</p>
          <ul className="picks">{info.params.map((p) => <li key={p.index}><Name p={p} onRename={onRename} /></li>)}</ul></section>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ Traces, Likelihood
export const NoneChosen = () => <p className="hint slab">Choose at least one parameter at the left.</p>;

export function Traces({ chain, spec, chosen, fig, onDrawn, dpi, stamp }) {
  if (!chosen.length) return <NoneChosen />;
  return <McmcPicture view="trace" chains={[spec]} params={chosen} fig={fig} onDrawn={onDrawn} dpi={dpi} stamp={stamp} name={fileName(chain.label, "traces")} />;
}

export function Likelihood({ chain, info, spec, opts, fig, onDrawn, dpi, stamp }) {
  const b = info.best;
  if (!b) return <div className="slabs"><p className="hint slab">This file has no likelihood: it holds only the samples.</p></div>;
  const rows = info.params.map((p, i) => [p, ...unitOf(p, b.values[i], opts.unit)]);
  return (
    <>
      <McmcPicture view="likelihood" chains={[spec]} params={[]} fig={fig} onDrawn={onDrawn} dpi={dpi} stamp={stamp} name={fileName(chain.label, "likelihood")} />
      <div className="slabs under">
        <section className="slab">
          <h2>Best sample</h2>
          <p>{b.chi2 != null && <>χ² = {fmt(b.chi2, 7)}, </>}log probability {fmt(b.lp, 7)}, at step {b.step}, walker {b.walker}.
            {" "}<span className="dim">Over the whole chain, with the signs as stored.</span></p>
          <div className="tbl-bar"><TableFiles body={{ kind: "best", chains: [spec], opts: { unit: opts.unit } }} name={fileName(chain.label, "best_sample")} latex={false} /></div>
          <table className="tbl small sticky">
            <thead><tr><th>Parameter</th><th>Value</th><th>Unit</th></tr></thead>
            <tbody>{rows.map(([p, v, u]) => <tr key={p.index}><td>{p.label}</td><td>{fmt(v, 5)}</td><td>{UNIT[u] || u}</td></tr>)}</tbody>
          </table>
        </section>
      </div>
    </>
  );
}

// ------------------------------------------------------------------ tables
const TONE = { "Do not use yet": "bad", "Use with care": "warn", "No problem found": "ok" };
export const Said = ({ verdict }) => <span className={`tag ${TONE[verdict] || "warn"}`}>{verdict || "Convergence not checked"}</span>;

// median with its distances to the ends of the interval; the smaller distance has two figures, as in the LaTeX tables
export function Interval({ mid, lo, hi }) {
  if (mid == null || lo == null || hi == null) return "–";
  const up = Math.max(0, hi - mid), down = Math.max(0, mid - lo), least = Math.min(...[up, down].filter((v) => v > 0));
  if (!Number.isFinite(least)) return fmt(mid, 4);
  const e = mid && (Math.abs(mid) < 1e-3 || Math.abs(mid) >= 1e5) ? Math.floor(Math.log10(Math.abs(mid))) : 0, k = 10 ** e;
  const places = 1 - Math.floor(Math.log10(least / k)), r = 10 ** places;
  const show = (v) => (Math.round((v / k) * r) / r).toFixed(Math.min(20, Math.max(0, places)));
  return <span className="ival">{e ? "(" : ""}{show(mid)}<span className="pm"><sup>+{show(up)}</sup><sub>−{show(down)}</sub></span>{e ? <>) × 10<sup>{e}</sup></> : ""}</span>;
}

// The downloads of a table: the server writes the file, so it has the numbers of the page and the verdict.
function TableFiles({ body, name, latex = true }) {
  const [busy, setBusy] = useState(null);
  const [err, setErr] = useState(null);
  const save = async (format) => {
    setBusy(format); setErr(null);
    try { const { blob, filename } = await postBlob("/api/mcmc/table", { ...body, format, name }); downloadBlob(blob, filename); } catch (e) { setErr(e); }
    setBusy(null);
  };
  return <><span className="mini">Download <Btn busy={busy === "csv"} onClick={() => save("csv")}>CSV</Btn>{latex && <Btn busy={busy === "tex"} onClick={() => save("tex")}>LaTeX</Btn>}</span>
    <ErrorBox error={err} onClose={() => setErr(null)} /></>;
}

const useTable = (kind, spec, opts, stamp) => {
  const body = { kind, chains: [spec], opts: { unit: opts.unit, tails: opts.tails } };
  return [body, useAnswer("/api/mcmc/table", body, { stamp })];
};
const limit = (v) => <>&lt; {fmt(v, 3)}</>;

export function SummaryTable({ chain, spec, opts, stamp, chosen }) {
  const [body, { data, error, busy }] = useTable("summary", spec, opts, stamp);
  const [all, setAll] = useState(true);
  const rows = useMemo(() => (data?.rows || []).filter((r) => all || chosen.includes(r.index)), [data, all, chosen]);
  const [sorted, th] = useSort(rows, "index");
  const prior = data?.rows.some((r) => r.prior != null);
  return (
    <section className="slab">
      <h2>Parameters</h2>
      <ErrorBox error={error} />
      {busy && <p className="dim" role="status">Working out the table…</p>}
      {data && <>
        <div className="tbl-bar"><Said verdict={data.verdict} /><TableFiles body={body} name={fileName(chain.label, "posteriors")} />
          <span className="seg">{[[true, "All"], [false, "Chosen"]].map(([v, l]) => <button key={l} className={all === v ? "on" : ""} aria-pressed={all === v} onClick={() => setAll(v)}>{l}</button>)}</span></div>
        <table className="tbl small sticky">
          <thead><tr>{th("index", "Parameter")}{th("median", "Median, 68 %")}{th("lo95", "95 %", "the interval, or an upper limit for a width that is compatible with zero")}{th("unit", "Unit")}
            {th("mean", "Mean")}{th("sd", "Std. dev.")}{th("mcse", "MC error", "Monte Carlo error of the median: how far another chain as long as this one could move it")}
            {th("rhat", "R-hat")}{th("bulk", "Eff. samples")}{prior && th("prior", "Follows prior", "above 0.05 the result follows the prior visibly")}</tr></thead>
          <tbody>{sorted.map((r) => (
            <tr key={r.index}><td>{r.label}</td><td>{r.upper95 != null ? <span className="dim">see limit</span> : <Interval mid={r.median} lo={r.lo68} hi={r.hi68} />}</td>
              <td>{r.upper95 != null ? limit(r.upper95) : <>{fmt(r.lo95, 3)} to {fmt(r.hi95, 3)}</>}</td><td>{UNIT[r.unit] || r.unit}</td>
              <td>{fmt(r.mean, 4)}</td><td>{fmt(r.sd, 3)}</td><td>{fmt(r.mcse, 2)}</td>
              <td className={r.rhat == null ? "" : grade(r.rhat, 1.01, 1.05, true)}>{r.rhat == null ? "–" : r.rhat.toFixed(3)}</td>
              <td className={r.bulk == null ? "" : grade(r.bulk, 400, 100)}>{r.bulk == null ? "–" : Math.round(r.bulk)}</td>
              {prior && <td className={r.prior > 0.05 ? "care" : ""}>{fmt(r.prior, 2)}</td>}</tr>))}</tbody>
        </table>
      </>}
    </section>
  );
}

const KINDS = [["total", "Total widths"], ["branching", "Branching ratios"], ["theta2", "Wigner factors"]];

export function DerivedTable({ chain, spec, opts, stamp }) {
  const [body, { data, error, busy }] = useTable("derived", spec, opts, stamp);
  const [want, setKind] = useState("total");
  const there = KINDS.filter(([k]) => data?.rows.some((r) => r.kind === k));
  const kind = there.some(([k]) => k === want) ? want : there[0]?.[0];
  const rows = (data?.rows || []).filter((r) => r.kind === kind || (kind === "theta2" && r.kind === "theta2_sum"));
  if (data && !there.length && !data.notes.length) return null;
  return (
    <section className="slab">
      <h2>What follows from the widths</h2>
      <p className="dim">Worked out for every sample, so the correlations between the widths are included.</p>
      <ErrorBox error={error} />
      {busy && <p className="dim" role="status">Working out the table…</p>}
      {data?.notes.length > 0 && <ul className="warnlist">{data.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
      {data && kind && <>
        <div className="tbl-bar"><Said verdict={data.verdict} /><TableFiles body={body} name={fileName(chain.label, "widths_and_ratios")} />
          <span className="seg">{there.map(([k, l]) => <button key={k} className={kind === k ? "on" : ""} aria-pressed={kind === k} onClick={() => setKind(k)}>{l}</button>)}</span></div>
        <table className="tbl small sticky">
          <thead><tr><th>{kind === "total" ? "Level" : "Channel"}</th><th>Median, 68 %</th><th>95 %</th>{kind === "total" && <th>Unit</th>}
            {kind === "theta2" && <th title="share of the samples above the Wigner limit">Above 1</th>}</tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.kind + r.label} className={r.kind === "theta2_sum" ? "lev-total" : ""}><td>{r.label.replace(", total width", "")}</td><td><Interval mid={r.median} lo={r.lo68} hi={r.hi68} /></td>
              <td>{fmt(r.lo95, 3)} to {fmt(r.hi95, 3)}</td>{kind === "total" && <td>{UNIT[r.unit] || r.unit}</td>}
              {kind === "theta2" && <td className={r.above_1 > 0.5 ? "flag" : r.above_1 > 0.025 ? "care" : ""}>{(100 * r.above_1).toFixed(r.above_1 > 0 && r.above_1 < 0.1 ? 1 : 0)} %</td>}</tr>))}</tbody>
        </table>
      </>}
    </section>
  );
}

// ------------------------------------------------------------------ Posteriors
export function Posteriors(props) {
  const { chain, info, spec, chosen, fig, onDrawn, dpi, stamp } = props;
  return (
    <>
      {chosen.length ? <McmcPicture view="posterior" chains={[spec]} params={chosen} fig={fig} onDrawn={onDrawn} dpi={dpi} stamp={stamp} name={fileName(chain.label, "posteriors")} /> : <NoneChosen />}
      <div className="slabs under">
        <p className="slab">{info.priors.text}</p>
        <SummaryTable {...props} />
        <DerivedTable {...props} />
      </div>
    </>
  );
}

// ------------------------------------------------------------------ Correlations
const signed = (v) => (v == null ? "–" : `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(Math.abs(v) > 0.995 ? 4 : 2)}`);

export function Correlations({ chain, info, spec, chosen, opts, fig, onDrawn, dpi, stamp, only, pair, onPair }) {
  const body = { kind: "matrix", chains: [spec], opts: { unit: opts.unit, how: opts.how } };
  const { data, error, busy } = useAnswer("/api/mcmc/table", body, { stamp });
  const list = data?.rows || [];
  const ok = Array.isArray(pair) && pair.length === 2 && pair[0] !== pair[1] && pair.every((i) => info.params[i]);
  const now = ok ? pair : list.length ? [list[0].a, list[0].b] : null;
  const shown = only ? chosen : [];
  const same = (r) => now && Math.min(...now) === r.a && Math.max(...now) === r.b;
  const pic = { chains: [spec], fig, onDrawn, dpi, stamp };
  // the pair plot is below the matrix and above the list: a click in either brings it into view, if it is not there already
  const plot = useRef(null);
  const [asked, setAsked] = useState(0);
  const pick = (p) => { onPair(p); setAsked((n) => n + 1); };
  useEffect(() => {
    if (asked) plot.current?.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, [asked]);
  return (
    <>
      {info.n_walkers <= info.n_params && <p className="slab care-note">With {info.n_walkers} walkers this chain can move in only {info.n_walkers - 1} of {info.n_params} directions.
        That alone ties the parameters together, so correlations close to ±1 can come from the sampler and not from the data.</p>}
      <div className="corr">
        <div>
          {only && chosen.length < 2 ? <p className="hint slab">Choose at least two parameters on the left, or show all of them.</p>
            : <McmcPicture {...pic} view="matrix" params={shown} name={fileName(chain.label, opts.how)} onCell={(c) => c.a !== c.b && pick([c.b, c.a])}>
              <span className="dim">Click a cell to see its pair.</span></McmcPicture>}
        </div>
        <div>
          {now && <div className="pair-plot" ref={plot}><McmcPicture {...pic} view="pair" params={now} name={fileName(chain.label, "pair", ...now.map((i) => info.params[i].label))} /></div>}
          <section className="slab">
            <h2>Strongest pairs</h2>
            <ErrorBox error={error} />
            {busy && !data && <p className="dim" role="status">Working out the correlations…</p>}
            {data && <>
              <div className="tbl-bar"><Said verdict={data.verdict} /><TableFiles body={body} name={fileName(chain.label, opts.how, "matrix")} latex={false} /></div>
              {!list.length && <p>No pair has a correlation: at most one parameter changes in these samples.</p>}
              <table className="tbl small pairs"><thead><tr><th>Pair</th><th>r</th><th title="correlation of the ranks: it suits lopsided posteriors">Rank r</th></tr></thead>
                <tbody>{list.map((r) => (
                  <tr key={`${r.a}-${r.b}`} className={same(r) ? "on" : ""}>
                    <td><button className="link" aria-pressed={!!same(r)} onClick={() => pick([r.a, r.b])}><span>{r.label_a}</span><span>{r.label_b}</span></button></td>
                    <td>{signed(r.r)}</td><td>{signed(r.rank)}</td></tr>))}</tbody></table>
            </>}
          </section>
        </div>
      </div>
      <div className="slabs under"><section className="slab"><h2>Corner plot</h2>
        <p className="dim">{chosen.length < 2 ? "Choose 2 to 8 parameters on the left to see all their pairs at once." : chosen.length > 8 ? `A corner plot takes up to 8 parameters; ${chosen.length} are chosen.`
          : "All pairs of the chosen parameters. Lines: 68 % (solid) and 95 % (dashed) of the samples."}</p></section></div>
      {chosen.length >= 2 && chosen.length <= 8 && <McmcPicture {...pic} view="corner" params={chosen} name={fileName(chain.label, "corner")} />}
    </>
  );
}
