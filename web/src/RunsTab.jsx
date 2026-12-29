import { useEffect, useState } from "react";
import LevelScheme, { compound } from "./LevelScheme.jsx";
import { getJSON, postJSON, sendJSON } from "./api.js";
import { Btn, ErrorBox, Problems, Row, Section, Text, fmt, over } from "./ui.jsx";
import ScrollPane from "./ScrollPane.jsx";

function AddRun({ refresh, first, onAdded }) {
  const [dir, setDir] = useState("");
  const [decks, setDecks] = useState(null);
  const [deck, setDeck] = useState("");
  const [label, setLabel] = useState("");
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);

  const find = async (d = dir) => {
    setErr(null);
    setDecks(null);
    try {
      const r = await getJSON("/api/decks?output_dir=" + encodeURIComponent(d));
      setDecks(r);
      setDeck(r.matches[0] || r.others[0] || "");
    } catch (e) { setErr(e); }
  };
  const add = async () => {
    setBusy(true);
    setErr(null);
    try {
      const r = await postJSON("/api/runs", { output_dir: dir, deck, label: label || undefined });
      if (r.problems?.length) alert("Run added with problems:\n" + r.problems.join("\n"));
      setDir(""); setDecks(null); setDeck(""); setLabel("");
      await refresh();
      onAdded(r.id);
    } catch (e) { setErr(e); }
    setBusy(false);
  };
  const example = async () => {
    setErr(null);
    try {
      const r = await postJSON("/api/example", {});
      await refresh();
      onAdded(r.id);
    } catch (e) { setErr(e); }
  };
  return (
    <Section title={first ? "Output folder and deck" : "Add a run"} open={first}>
      <p className="hint">A run is an AZURE2 output folder plus the deck (.azr) that produced it. The deck gives
        the segment list, masses and thresholds. Use a frozen copy of the deck (for example
        <code> p11B.azr.at_fit</code>) if the live one has changed since the run.</p>
      <Row label="Output folder">
        <Text value={dir} onChange={(v) => { setDir(v); if (v) find(v); }} width="100%" mono
          placeholder="/home/you/project/output" />
        <Btn onClick={() => find()} disabled={!dir}>Find decks</Btn>
      </Row>
      {decks && (
        <Row label="Deck">
          <span className="col">
            {[...decks.matches.map((d) => [d, "writes to this folder"]), ...decks.others.map((d) => [d, ""])].map(([d, why]) => (
              <label key={d} className="radio">
                <input type="radio" checked={deck === d} onChange={() => setDeck(d)} />
                <code>{d}</code> {why && <span className="tag ok">{why}</span>}
              </label>
            ))}
            <Text value={deck} onChange={setDeck} width="100%" mono placeholder="or type a deck path" />
          </span>
        </Row>
      )}
      <Row label="Label"><Text value={label} onChange={setLabel} placeholder="e.g. gradient fit" /></Row>
      <Btn kind="primary" onClick={add} disabled={!dir || !deck} busy={busy}>Add run</Btn>
      <p className="hint">No run at hand? <button className="link" onClick={example}>Open the example</button>: <sup>12</sup>C + p, a test case of AZURE2.</p>
      <ErrorBox error={err} onClose={() => setErr(null)} />
    </Section>
  );
}

// attempt(f): does f and reads the list again; an error goes to the run, which shows it
function PairLabels({ run, attempt }) {
  const [pairs, setPairs] = useState(null);
  const [vals, setVals] = useState(run.pair_labels || {});
  const load = () => attempt(async () => setPairs((await getJSON(`/api/runs/${run.id}/segments`)).pairs));
  if (!pairs) return <Btn onClick={load}>Edit pair labels</Btn>;
  return (
    <div className="pairs">
      <table className="tbl small">
        <thead><tr><th>key</th><th>short</th><th>label in figures and tables (TeX)</th></tr></thead>
        <tbody>
          {pairs.map((p) => (
            <tr key={p.key}>
              <td>{p.key}</td><td>{p.short}</td>
              <td><Text value={vals[p.key] || ""} onChange={(v) => setVals({ ...vals, [p.key]: v })} mono width="100%" placeholder={p.tex} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="hint">Leave a box empty to use the label shown in grey.</p>
      <div className="btns">
      <Btn kind="primary" onClick={() => attempt(async () => {
        await sendJSON(`/api/runs/${run.id}`, { pair_labels: vals }, "PATCH");
        setPairs(null);
      })}>Save labels</Btn>
      <Btn onClick={() => setPairs(null)}>Close</Btn>
      </div>
    </div>
  );
}

const MODES = { fit: "fit", calc_data: "calculation with data", calc_nodata: "calculation without data" };

function RunState({ s }) {
  if (s?.running) return <span className="tag run">running</span>;
  if (s?.finished) return <span className="tag ok">finished</span>;
  return <span className="tag">{s?.finished == null ? "no run.log" : "not finished"}</span>;
}

// One run of the list. Only the selected one shows its paths, warnings and actions.
function RunItem({ r, on, select, refresh }) {
  const [err, setErr] = useState(null);
  const attempt = async (f) => { try { await f(); setErr(null); } catch (e) { setErr(e); } refresh(); };
  return (
    <article className={"run" + (on ? " on" : "")}>
      <button className="run-head" onClick={select} aria-pressed={on}>
        <span className="run-name">{r.label}</span>
        {r.ok ? <span className="run-chi phys" title="χ² per data point">{fmt(over(r.total_chi2, r.n), 4)}</span> : <span className="tag bad">cannot be read</span>}
        <span className="run-sub">
          {r.ok && <><RunState s={r.status} /> {r.n} points in {r.n_segments} segments{!on && r.problems?.length > 0 && <> <span className="tag bad">{r.problems.length === 1 ? "1 problem" : `${r.problems.length} problems`}</span></>}</>}
        </span>
        {r.ok && <span className="run-chi-label"><i className="phys">χ</i>²/<i className="phys">N</i></span>}
      </button>
      {on && (
        <div className="run-body">
          {!r.ok && <div className="error"><pre>{r.error}</pre></div>}
          <Row label="Name"><Text value={r.label} width="100%" onChange={(v) => attempt(() => sendJSON(`/api/runs/${r.id}`, { label: v }, "PATCH"))} /></Row>
          <dl>
            <dt>Output</dt><dd><code>{r.output_dir}</code></dd>
            <dt>Deck</dt><dd><code>{r.deck}</code></dd>
            {r.ok && <><dt>Total χ²</dt><dd className="num">{fmt(r.total_chi2, 6)}</dd></>}
            {r.status?.mode && <><dt>Mode</dt><dd>{MODES[r.status.mode] || r.status.mode}{r.status.analytic_gradient ? ", analytic gradient" : ""}</dd></>}
          </dl>
          {r.status?.lab_output && <p className="warn">The output is in the lab frame.</p>}
          {r.problems?.length > 0 && <ul className="warnlist">{r.problems.map((p, i) => <li key={i}>{p}</li>)}</ul>}
          {r.status?.warnings?.length > 0 && (
            <details><summary>{r.status.warnings.length} AZURE2 warning{r.status.warnings.length > 1 ? "s" : ""}</summary>
              <ul className="warnlist">{r.status.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul></details>
          )}
          <div className="btns">
            {r.ok && <PairLabels run={r} attempt={attempt} />}
            <Btn kind="danger" onClick={() => {
              if (confirm(`Remove "${r.label}" from the list? Files on disk are not touched.`)) attempt(() => sendJSON(`/api/runs/${r.id}`, undefined, "DELETE"));
            }}>Remove from list</Btn>
          </div>
          <ErrorBox error={err} onClose={() => setErr(null)} />
        </div>
      )}
    </article>
  );
}

// Marks the level scheme of a newly chosen run, once: the dark page then opens the slits of its levels
let shown = null;
function Fresh({ id, children }) {
  const [fresh] = useState(() => shown !== id);
  useEffect(() => { shown = id; }, [id]);
  return <div className={fresh ? "fresh" : undefined}>{children}</div>;
}

// run, scheme: the selected run and its levels, which App reads
export default function RunsTab({ runs, run, scheme, onSelect, loaded, refresh, onLevels, onSpectrum, onAbout }) {
  const nuc = compound(scheme.pairs);
  const [notes, setNotes] = useState([]);          // what the server has to say about its own files
  useEffect(() => { getJSON("/api/notes").then((r) => setNotes(r.notes)).catch(() => {}); }, [runs.length]);
  if (!loaded) return <div className="page"><p className="hint">Reading the run list…</p></div>;
  return (
    <ScrollPane className="page">
      <div className={"runs-page" + (runs.length ? "" : " empty")}>
        <div className="runs-col">
          <h1>{runs.length ? "Runs" : "Add your first run"}</h1>
          <Problems list={notes} />
          {!runs.length && <p className="hint">New here? <button className="link" onClick={onAbout}>What this app is for</button></p>}
          {runs.map((r) => <RunItem key={r.id} r={r} on={r.id === run?.id} select={() => onSelect(r.id)} refresh={refresh} />)}
          <AddRun refresh={refresh} first={!runs.length} onAdded={onSelect} />
        </div>
        {run && (
          <section className="scheme-col">
            <h2>{nuc ? <span className="phys nuclide"><sup>{nuc.A}</sup>{nuc.sym}</span> : null}<span className="of"> levels in {run.label}</span></h2>
            {!run.ok ? <p className="hint">This run cannot be read, so there is no level scheme.</p>
              : scheme.error ? <ErrorBox error={scheme.error} />
                : !scheme.id ? <p className="hint">Reading levels…</p>
                  : !scheme.levels ? <p className="hint">{scheme.note}</p>
                    : <Fresh key={run.id} id={run.id}><LevelScheme levels={scheme.levels} pairs={scheme.pairs} onPick={(i) => onLevels(run.id, i)} /></Fresh>}
            {scheme.levels && <p className="hint">Click a level to see its partial widths. <button className="link" onClick={() => onSpectrum(run.id)}>Customise and download</button></p>}
          </section>
        )}
      </div>
    </ScrollPane>
  );
}
