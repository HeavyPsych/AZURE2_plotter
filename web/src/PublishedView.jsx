// Results, Published levels: a table the user types or pastes, beside the levels of the run. The server reads it (azplot/published.py).
import { useCallback, useEffect, useRef, useState } from "react";
import { getJSON, postJSON, sendJSON } from "./api.js";
import { tabStorage, useLocalStorage } from "./hooks.js";
import { Jpi } from "./LevelScheme.jsx";
import { Btn, ErrorBox, Problems, Row, Sel, Text, fmt, times } from "./ui.jsx";

const EXAMPLE = "2.3649(6)   1/2+   31.7(8) keV\n3.502(2)    3/2-   62(4) keV\n3.547       5/2+   47 keV";
const NEW = { name: "", text: "", source: "", old: null };
const DRAFT = "azplot.published";                       // what is typed and not saved yet stays when the tab is left
const sign = (v, digits) => `${v > 0 ? "+" : ""}${v.toFixed(digits)}`;
const far = (pull) => (pull != null && Math.abs(pull) > 2 ? "flag" : "");
const errors = (pull) => (pull == null ? undefined : `${sign(pull, 1)} times the published error`);

export default function PublishedView({ runId, updated }) {
  const [tables, setTables] = useState(null);
  const [t, setT] = useState(() => tabStorage.get(DRAFT) || NEW);
  const [unit, setUnit] = useLocalStorage("azplot.levelUnit", "keV");
  const [got, setGot] = useState(null);
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  const saved = tables?.find((x) => x.name === t.old);
  const changed = saved ? ["name", "text", "source"].some((k) => saved[k] !== t[k]) : !!(t.text || t.name || t.source);
  useEffect(() => { tabStorage.set(DRAFT, t); }, [t]);

  const load = useCallback(() => getJSON("/api/published").then((r) => { setTables(r.tables); return r.tables; }).catch(setErr), []);
  const first = useRef(true);
  useEffect(() => {
    load().then((all) => {
      if (first.current && all?.length) setT((c) => (c.old || c.text || c.name ? c : { ...all[0], old: all[0].name }));
      first.current = false;
    });
  }, [load]);

  useEffect(() => {                                    // the comparison follows the text while it is typed
    if (!t.text.trim()) { setGot(null); return undefined; }
    let live = true;
    const wait = setTimeout(() => postJSON(`/api/runs/${runId}/published`, { text: t.text, unit })
      .then((r) => { if (live) { setGot(r); setErr(null); } }).catch((e) => { if (live) setErr(e); }), 300);
    return () => { live = false; clearTimeout(wait); };
  }, [runId, updated, t.text, unit]);

  const drop = () => !changed || window.confirm("Leave the changes of this table unsaved?");
  const open = (name) => { if (drop()) { const x = tables?.find((q) => q.name === name); setT(x ? { ...x, old: x.name } : NEW); } };
  const save = async () => {
    setBusy(true);
    try {
      const r = await (await sendJSON("/api/published", t, "PUT")).json();
      await load();
      setT((c) => ({ ...c, name: r.name, old: r.name }));
      setErr(null);
    } catch (e) { setErr(e); }
    setBusy(false);
  };
  const remove = async () => {
    if (!window.confirm(`Delete the table ${t.old}?`)) return;
    try { await sendJSON(`/api/published?name=${encodeURIComponent(t.old)}`, undefined, "DELETE"); setT(NEW); await load(); } catch (e) { setErr(e); }
  };

  const f = { eV: 1e6, keV: 1e3, MeV: 1 }[unit], rows = got?.rows || [];
  return (
    <div className="published">
      <section className="slab published-edit">
        <Row label="Table"><Sel value={t.old ?? ""} options={[["", "new table"], ...(tables || []).map((x) => [x.name, x.name])]} onChange={open} width="15em" /></Row>
        <Row label="Name"><Text value={t.name} onChange={(v) => setT({ ...t, name: v })} live={150} width="15em" placeholder="12C, compilation" /></Row>
        <Row label="Source"><Text value={t.source} onChange={(v) => setT({ ...t, source: v })} live={150} width="15em" placeholder="for the LaTeX caption" /></Row>
        <textarea className="tex" value={t.text} onChange={(e) => setT({ ...t, text: e.target.value })} spellCheck={false} placeholder={EXAMPLE} aria-label="published levels, one per line" />
        <p className="hint">One level per line: E<sub>x</sub> in MeV, J<sup>π</sup>, and the total width in keV or with its unit. Errors as 31.7(8) or 31.7 ± 0.8. Write ? for a J<sup>π</sup> that is not known.
          The app looks nothing up: take the numbers from your source.</p>
        <Problems list={got?.bad} />
        <ErrorBox error={err} onClose={() => setErr(null)} />
        <div className="btns">
          <Btn kind="primary" onClick={save} busy={busy} disabled={!t.name.trim() || !changed}>Save table</Btn>
          {t.old && <Btn kind="danger" onClick={remove}>Delete</Btn>}
        </div>
      </section>
      {rows.length > 0 && (
        <section className="slab">
          <p className="note">Matched by J<sup>π</sup> and the nearest energy, up to 0.5 MeV apart. Differences above twice the published error are marked.
            {got.fixed && " Every level energy is fixed in this deck, so an energy shows what was typed there, not a result of the fit."} Widths in <Sel value={unit} options={["eV", "keV", "MeV"]} onChange={setUnit} /></p>
          <table className="tbl small sticky">
            <thead>
              <tr><th rowSpan={2}>J<sup>π</sup></th><th colSpan={3}>E<sub>x</sub> (MeV)</th><th colSpan={3}>Γ ({unit})</th><th rowSpan={2}>note</th></tr>
              <tr><th>run</th><th>published</th><th>difference (keV)</th><th>run</th><th>published</th><th>run / published</th></tr>
            </thead>
            <tbody>
              {rows.map(({ run: a, pub: p, ...q }, i) => {
                const known = a || (p.J != null ? p : null);
                return (
                  <tr key={i} className={a && p ? "" : "alone"}>
                    <td>{known ? <Jpi l={known} /> : "?"}{p && !p.sure && known ? <span className="dim" title="the published Jπ is not certain, or not known"> (?)</span> : null}</td>
                    <td>{a ? a.E.toFixed(4) : "–"}{a?.fixed && !got.fixed ? <span className="dim" title="fixed in the deck"> fixed</span> : null}</td><td>{p ? p.E_text : "–"}</td>
                    <td className={a?.fixed ? "dim" : far(q.pull_E)} title={errors(q.pull_E)}>{q.dE == null ? "–" : sign(q.dE * 1e3, 1)}</td>
                    <td>{a?.G ? fmt(times(a.G, f), 4) : "–"}</td><td>{p?.G_text ? `${p.limit || ""}${p.G_text}` : "–"}</td>
                    <td className={far(q.pull_G)} title={errors(q.pull_G)}>{q.ratio == null ? "–" : fmt(q.ratio, 3)}</td><td className="dim">{p?.note}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
      )}
      {!rows.length && got && !got.bad?.length && <p className="hint slab">No levels to compare.</p>}
    </div>
  );
}
