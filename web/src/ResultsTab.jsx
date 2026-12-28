import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { getJSON } from "./api.js";
import { usePoll, useLocalStorage } from "./hooks.js";
import ProgressChart from "./ProgressChart.jsx";
import { ErrorBox, Problems, Sel, fmt, over, sortHead, times, useSort } from "./ui.jsx";
import { angleText } from "./layout.js";
import { changeOf, compareColumns, levelColumns, nextSort, pct, sortLevels, sumOf } from "./levels.js";
import ScrollPane from "./ScrollPane.jsx";
import LevelScheme, { Jpi } from "./LevelScheme.jsx";

const heat = (v) => (v == null ? "" : v > 50 ? "h4" : v > 20 ? "h3" : v > 5 ? "h2" : v > 2 ? "h1" : "");


function Chi2View({ runId, running }) {
  const [res, setRes] = useState(null);
  const [err, setErr] = useState(null);
  const load = useCallback(() => getJSON(`/api/runs/${runId}/results`)
    .then((r) => { setRes(r); setErr(null); }).catch(setErr), [runId]);
  usePoll(load, running ? 10000 : 600000, true, [runId]);
  const rows = useMemo(() => (res?.segments || []).map((s) => ({ ...s, chi2n: over(s.chi2, s.n) })), [res]);
  const [sorted, th] = useSort(rows, "order");
  if (err) return <ErrorBox error={err} />;
  if (!res) return <p className="dim slab">loading…</p>;
  const S = res.summary;
  const cf = res.chi_file;
  return (
    <div className="slabs">
      <Problems list={res.problems} />
      {res.status?.running && <p className="warn slab">Fit running: these numbers are the snapshot AZURE2 wrote at the last 100-call checkpoint.</p>}
      <section className="slab">
      <table className="tbl">
        <thead><tr><th>channel</th><th>N</th><th>χ²</th><th>χ²/N</th></tr></thead>
        <tbody>
          {S.channels.map((c) => (
            <tr key={c.channel}><td>{c.channel}</td><td>{c.n}</td><td>{fmt(c.chi2, 6)}</td><td className={heat(over(c.chi2, c.n))}>{fmt(over(c.chi2, c.n), 4)}</td></tr>
          ))}
          <tr className="total"><td>total</td><td>{S.n}</td><td>{fmt(S.total_chi2, 6)}</td><td>{fmt(over(S.total_chi2, S.n), 4)}</td></tr>
        </tbody>
      </table>
      </section>
      <section className="slab">
      <p className="dim">
        χ² is computed from the .out columns (data, fit, error) of each segment.{" "}
        {cf ? <>chiSquared.out ({cf.format} format, {cf.rows} rows) gives total {fmt(cf.total, 6)}
          {cf.stale ? <b className="bad"> but it is older than the .out files (stale)</b> : " (up to date)"}.</> : "No chiSquared.out in this folder."}
      </p>
      <table className="tbl small sticky">
        <thead>
          <tr>{th("order", "#")}{th("channel", "ch")}{th("angle", "θ")}{th("label", "segment")}{th("n", "N")}{th("chi2", "χ²")}{th("chi2n", "χ²/N")}
            <th>chiSquared.out</th></tr>
        </thead>
        <tbody>
          {sorted.map((s) => (
            <tr key={s.order}>
              <td>{s.order}</td><td>{s.channel}</td><td>{angleText(s)}</td>
              <td title={s.file}>{s.label}</td><td>{s.n}</td><td>{fmt(s.chi2, 5)}</td>
              <td className={heat(s.chi2n)}>{fmt(s.chi2n, 4)}</td>
              <td className={s.chi2_file != null && s.chi2 != null && Math.abs(s.chi2_file - s.chi2) > 1e-3 * Math.max(1, s.chi2) ? "bad" : "dim"}>
                {s.chi2_file != null ? fmt(s.chi2_file, 5) : "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </section>
    </div>
  );
}

// θ̃²: the tilde is drawn, since few fonts place a combining tilde over a theta well
const Tht = () => <span className="tilde" aria-label="theta tilde squared"><i className="phys">θ</i>²</span>;

// The levels of a table in the order of the column that was clicked, kept in the browser under `name`: [levels, th(key, label, title)]
function useLevelSort(name, levels, columns) {
  const [sort, setSort] = useLocalStorage(name, null);
  const sorted = useMemo(() => sortLevels(levels || [], sort, columns), [levels, sort, columns]);
  const th = (key, label, title) => sortHead(sort?.key === key ? sort.dir : 0, label, `${title ? `${title}. ` : ""}Click: up, down, then the order of the deck`,
    () => setSort(nextSort(sort, key)));
  return [sorted, th];
}
const FIRST = "The channels inside each level are sorted, and each level goes by its first one", TOTAL = "Levels go by the value in their last row";

function LevelsView({ runId, at, onSpectrum }) {
  const [res, setRes] = useState(null);
  const [err, setErr] = useState(null);
  const [unit, setUnit] = useLocalStorage("azplot.levelUnit", "keV");
  const [pairs, setPairs] = useState(null);     // null: not read yet (the scheme waits, or it would jump)
  const [picked, setPicked] = useState(at ?? null);
  useEffect(() => {
    setRes(null); setErr(null);
    getJSON(`/api/runs/${runId}/levels`).then(setRes).catch(setErr);
    getJSON(`/api/runs/${runId}/segments`).then((r) => setPairs(r.pairs)).catch(() => setPairs([]));   // thresholds: optional
  }, [runId]);
  const columns = useMemo(() => levelColumns(res?.pairs || {}), [res]);
  const [levels, th] = useLevelSort("azplot.levelSort", res?.levels, columns);
  const rows = useRef({});
  const shown = !!res?.levels;
  useEffect(() => {
    if (shown && picked != null) rows.current[picked]?.scrollIntoView({ block: "center" });
  }, [shown, picked]);
  if (err) return <ErrorBox error={err} />;
  if (!res) return <p className="dim slab">computing Wigner limits (Coulomb functions; first time per parameters.out takes a few seconds)…</p>;
  if (!res.levels) return <p className="dim slab">{res.note}</p>;
  const f = { eV: 1e6, keV: 1e3, MeV: 1 }[unit];
  const flag = (v) => (v != null && v > 1 ? "flag" : "");
  return (
    <div className="slabs">
      <Problems list={res.problems} />
      <p className="note slab"><i className="phys">θ</i>² = <i className="phys">γ</i>²/<i className="phys">γ</i><sub>W</sub>² with <i className="phys">γ</i><sub>W</sub>² = 3ħ²/(2μa²), μ in u.{" "}
        <Tht /> = <i className="phys">Γ</i>/<i className="phys">Γ</i><sub>W,obs</sub> with <i className="phys">Γ</i><sub>W,obs</sub> = 2P<sub><i className="phys">ℓ</i></sub> <i className="phys">γ</i><sub>W</sub>²/(1 + <i className="phys">γ</i><sub>W</sub>² dS/dE) at the channel energy.
        The last row of each level sums over its particle channels (Σ<Tht />: open channels only). Values and sums above 1 are marked. Widths in <Sel value={unit} options={["eV", "keV", "MeV"]} onChange={setUnit} /></p>
      <div className="levels-split">
      <section className="slab">
      <table className="tbl small levels">
        <thead><tr>{th("E", <>E<sub>x</sub> (MeV)</>)}{th("Jpi", <>J<sup>π</sup></>)}{th("R", "pair", FIRST)}{th("kind", "kind", FIRST)}{th("l", <i className="phys">ℓ</i>, FIRST)}{th("s", "s", FIRST)}
          {th("g_int", <><i className="phys">γ</i><sub>int</sub> (MeV<sup>½</sup>)</>, `${FIRST}. By size, whatever the sign`)}
          {th("width", <>Γ ({unit}) / C (fm<sup>−½</sup>)</>, TOTAL)}{th("theta2", "θ²", TOTAL)}{th("theta2_obs", <Tht />, TOTAL)}</tr></thead>
        <tbody>
          {levels.map((l) => (
            <Fragment key={l.index}>
              {l.channels.map((c, k) => (
                <tr key={k} ref={k === 0 ? (el) => { rows.current[l.index] = el; } : undefined} className={(k === 0 ? "lev-first" : "") + (l.index === picked ? " picked" : "")}>
                  {k === 0 && <td rowSpan={l.channels.length + 1}>{l.E.toFixed(4)}</td>}
                  {k === 0 && <td rowSpan={l.channels.length + 1}><Jpi l={l} /></td>}
                  <td>{res.pairs[c.R]?.short || c.R}</td>
                  <td>{c.kind}</td>
                  <td>{c.kind === "gamma" ? c.mult : c.l}</td><td>{c.s}</td>
                  <td>{fmt(c.g_int, 5)}</td>
                  <td>{c.kind === "bound" ? `C = ${fmt(c.anc, 4)}` : fmt(times(c.width, f), 4)}</td>
                  <td className={flag(c.theta2)}>{fmt(c.theta2, 3)}</td>
                  <td className={flag(c.theta2_obs)}>{fmt(c.theta2_obs, 3)}</td>
                </tr>
              ))}
              <tr className={"lev-total" + (l.index === picked ? " picked" : "")}><td colSpan={5}>Γ<sub>tot</sub>, Σθ², Σ<Tht /></td><td>{fmt(times(l.total_width, f), 5)}</td>
                {["theta2", "theta2_obs"].map((k) => { const v = sumOf(l.channels, k); return <td key={k} className={flag(v)}>{fmt(v, 3)}</td>; })}</tr>
            </Fragment>
          ))}
        </tbody>
      </table>
      </section>
      <aside className="levels-scheme slab">{pairs && <LevelScheme levels={res.levels} pairs={pairs} picked={picked} onPick={setPicked} />}
        <button className="link" onClick={() => onSpectrum(runId)}>Customise and download</button></aside>
      </div>
    </div>
  );
}

function ProgressView({ runId, running }) {
  const [pr, setPr] = useState(null);
  const [err, setErr] = useState(null);
  usePoll(() => getJSON(`/api/runs/${runId}/progress`).then((r) => { setPr(r); setErr(null); }).catch(setErr),
    running ? 5000 : 600000, true, [runId]);
  if (err && !pr) return <ErrorBox error={err} />;
  if (!pr) return <p className="dim slab">loading…</p>;
  const n = pr.calls.length;
  return (
    <section className="slab chart-slab">
      <p>
        {pr.status?.running ? <span className="tag run">running</span> : pr.finished ? <span className="tag ok">finished</span> : <span className="tag">not finished</span>}{" "}
        {n > 0 && <>last call {pr.calls[n - 1]}, χ² = {fmt(pr.chi2[n - 1], 7)}{pr.status?.mode ? `, mode ${pr.status.mode}` : ""}</>}
        {pr.status?.running && <span className="dim">refreshes every 5 s</span>}
      </p>
      <ProgressChart calls={pr.calls} chi2={pr.chi2} />
    </section>
  );
}

function CompareView({ runs, a }) {
  const [b, setB] = useState(runs.find((r) => r.id !== a)?.id || null);
  const [res, setRes] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    setRes(null); setErr(null);
    if (!a || !b) return undefined;
    let live = true;                            // a late answer of the run chosen before is not this run's
    getJSON(`/api/compare?a=${a}&b=${b}`).then((r) => { if (live) setRes(r); }).catch((e) => { if (live) setErr(e); });
    return () => { live = false; };
  }, [a, b]);
  const rows = useMemo(() => (res?.segments || []).map((s, i) => ({ ...s, i, d: s.chi2n_a != null && s.chi2n_b != null ? s.chi2n_b - s.chi2n_a : null })), [res]);
  const [sorted, th] = useSort(rows, "i");
  const A = runs.find((r) => r.id === a)?.label, B = runs.find((r) => r.id === b)?.label;
  const [levels, thLevel] = useLevelSort("azplot.compareLevelSort", res?.levels, compareColumns);
  const strength = (v, kind) => (v != null && kind === "bound" ? `C = ${fmt(v, 4)}` : fmt(v, 4));
  return (
    <div className="slabs">
      <section className="slab">
      <p className="ab"><span>A: <b>{A}</b></span> B: <Sel value={b} options={runs.filter((r) => r.id !== a).map((r) => [r.id, r.label])} onChange={setB} /></p>
      <ErrorBox error={err} />
      {res && (
          <table className="tbl small">
            <thead><tr><th>channel</th><th>χ²/N A</th><th>χ²/N B</th></tr></thead>
            <tbody>
              {res.channels.map((c) => (
                <tr key={c.name}><td>{c.name}</td>{[c.a, c.b].map((x, k) => <td key={k}>{fmt(over(x?.chi2, x?.n), 4)}</td>)}</tr>
              ))}
              <tr className="total"><td>total</td><td>{fmt(over(res.summary_a.total_chi2, res.summary_a.n), 4)}</td><td>{fmt(over(res.summary_b.total_chi2, res.summary_b.n), 4)}</td></tr>
            </tbody>
          </table>
      )}
      </section>
      {res && (
        <>
          <section className="slab">
          <h2>Segments</h2>
          <table className="tbl small sticky">
            <thead><tr>{th("i", "#")}{th("channel", "ch")}{th("angle", "θ")}{th("label", "segment")}{th("chi2n_a", "χ²/N A")}{th("chi2n_b", "χ²/N B")}{th("d", "Δ (B−A)")}</tr></thead>
            <tbody>
              {sorted.map((s) => (
                <tr key={s.i}><td>{s.i + 1}</td><td>{s.channel}</td><td>{angleText(s)}</td><td>{s.label}</td>
                  <td>{fmt(s.chi2n_a, 4)}</td><td>{fmt(s.chi2n_b, 4)}</td>
                  <td className={s.d == null ? "" : s.d < 0 ? "good" : "bad"}>{fmt(s.d, 3)}</td></tr>
              ))}
            </tbody>
          </table>
          </section>
          <section className="slab">
          <h2>Levels</h2>
          <p className="note">Matched by J<sup>π</sup> and the nearest energy, up to 0.5 MeV apart. A level that only one run has shows – for the other.
            Widths in MeV; C is the ANC of a bound channel, in fm<sup>−½</sup>.</p>
          <table className="tbl small">
            <thead><tr>{thLevel("Jpi", <>J<sup>π</sup></>)}{thLevel("E_a", "E A")}{thLevel("E_b", "E B")}{thLevel("pair", "pair", FIRST)}{thLevel("l", <i className="phys">ℓ</i>, FIRST)}{thLevel("s", "s", FIRST)}
              {thLevel("a", "Γ or C, A", TOTAL)}{thLevel("b", "B", TOTAL)}{thLevel("change", "change", TOTAL)}</tr></thead>
            <tbody>
              {levels.map((l, i) => (
                <Fragment key={i}>
                  {l.channels.map((c, k) => {
                    const p = changeOf(c);
                    return (
                      <tr key={k} className={k === 0 ? "lev-first" : ""}>
                        {k === 0 && <td rowSpan={l.channels.length + 1}><Jpi l={l} /></td>}
                        {k === 0 && <td rowSpan={l.channels.length + 1}>{l.E_a != null ? l.E_a.toFixed(3) : "–"}</td>}
                        {k === 0 && <td rowSpan={l.channels.length + 1}>{l.E_b != null ? l.E_b.toFixed(3) : "–"}</td>}
                        <td>{c.pair}</td><td>{c.kind === "gamma" ? c.mult : c.l}</td><td>{c.s}</td>
                        <td>{strength(c.a, c.kind)}</td><td>{strength(c.b, c.kind_b)}</td>
                        <td className={p != null && Math.abs(p) > 50 ? "flag" : ""}>{p == null ? "–" : `${p > 0 ? "+" : ""}${p.toFixed(1)}%`}</td>
                      </tr>
                    );
                  })}
                  <tr className="lev-total"><td colSpan={3}>Γ<sub>tot</sub> (MeV)</td><td>{fmt(l.total_a, 4)}</td><td>{fmt(l.total_b, 4)}</td>
                    <td>{(() => { const p = pct(l.total_a, l.total_b); return p == null ? "–" : `${p > 0 ? "+" : ""}${p.toFixed(1)}%`; })()}</td></tr>
                </Fragment>
              ))}
            </tbody>
          </table>
          </section>
        </>
      )}
    </div>
  );
}

export default function ResultsTab({ runs, levelAt, onSpectrum }) {
  const [runId, setRunId] = useLocalStorage("azplot.resultsRun", null);
  const [view, setView] = useLocalStorage("azplot.resultsView", "chi2");
  const id = runs.some((r) => r.id === runId) ? runId : runs[0]?.id;
  const run = runs.find((r) => r.id === id);
  if (!runs.length) return <div className="page"><p className="hint">Add a run in the Runs tab first.</p></div>;
  return (
    <ScrollPane className="page results">
      <div className="toolbar slab">
        <Sel value={id} options={runs.map((r) => [r.id, r.label])} onChange={setRunId} />
        <span className="seg">
          {[["chi2", "χ²"], ["levels", "Levels"], ["progress", "Fit progress"], ["compare", "Compare"]].map(([k, l]) => (
            <button key={k} className={view === k ? "on" : ""} onClick={() => setView(k)}>{l}</button>
          ))}
        </span>
      </div>
      {/* keyed by run: switching run starts each view fresh (no stale table or error from the last run) */}
      <div className={view === "levels" ? "" : "beside"}>
      {view === "chi2" && <Chi2View key={id} runId={id} running={run?.status?.running} />}
      {view === "levels" && <LevelsView key={id} runId={id} at={levelAt?.run === id ? levelAt.index : null} onSpectrum={onSpectrum} />}
      {view === "progress" && <ProgressView key={id} runId={id} running={run?.status?.running} />}
      {view === "compare" && (runs.length < 2 ? <p className="hint slab">Add a second run to compare.</p> : <CompareView key={id} runs={runs} a={id} />)}
      </div>
    </ScrollPane>
  );
}
