import { useEffect, useMemo, useState } from "react";
import { getJSON, postJSON, postBlob, downloadBlob, downloadText } from "./api.js";
import { useCopy, useLocalStorage } from "./hooks.js";
import { chosenChannels, tickChannel } from "./latexChoice.js";
import { Btn, Check, ErrorBox, Num, Row, Section, Problems, Sel, Text, fmt, times } from "./ui.jsx";
import ScrollPane from "./ScrollPane.jsx";

const DEFAULTS = {
  widths: { unit: "keV", signed: true, include_gamma: true, include_zero: false, e_split: null, per_table: null, rotate: true, notes: false, caption: "", label: "" },
  wigner: { include_gamma: false, include_zero: false, e_split: null, per_table: null, rotate: true, notes: false, flag_threshold: 1.0, caption: "", label: "" },
  published: { unit: "keV", table: null, caption: "", label: "" },
  datasets: { sort: "channel", channels: null, channels_run: null, caption: "", label: "" },
};

function jpi(l) {
  const twoJ = Math.round(2 * l.J);
  return `${twoJ % 2 === 0 ? twoJ / 2 : twoJ + "/2"}${l.pi > 0 ? "⁺" : "⁻"}`;
}

export default function LatexTab({ runs }) {
  const [runId, setRunId] = useLocalStorage("azplot.latexRun", null);
  const [table, setTable] = useLocalStorage("azplot.latexTable", "widths");
  const [opts, setOpts] = useLocalStorage("azplot.latexOpts", DEFAULTS);
  const [levels, setLevels] = useState(null);
  const [channels, setChannels] = useState([]);
  const [chosen, setChosen] = useState(null); // null = all levels
  const [tex, setTex] = useState("");
  const [file, setFile] = useState(table);              // the name of its file: that of the table it was made as, whatever is chosen since
  const [copied, copy] = useCopy(tex);
  const [problems, setProblems] = useState([]);
  const [pdf, setPdf] = useState(null);                 // { url, blob, warnings }: the compiled table, and what does not fit its page
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(null);
  const [tables, setTables] = useState([]);             // the published levels that were typed in Results
  const id = runs.some((r) => r.id === runId) ? runId : runs[0]?.id;
  const o = { ...DEFAULTS[table], ...(opts[table] || {}) };
  const lit = tables.find((t) => t.name === o.table) || tables[0];
  const setO = (k, v) => setOpts({ ...opts, [table]: { ...o, [k]: v } });
  const ticked = chosenChannels(o, id, channels);

  useEffect(() => {
    setLevels(null); setChosen(null); setChannels([]);
    setTex(""); setProblems([]); setPdf(null); setErr(null);       // the table on screen was made from the run chosen before
    if (!id) return undefined;
    let live = true;                            // a late answer of the run chosen before is not this run's
    getJSON(`/api/runs/${id}/levels?observed=0`).then((r) => { if (live) setLevels(r.levels || []); }).catch(() => { if (live) setLevels([]); });
    getJSON(`/api/runs/${id}/segments`).then((r) => { if (live) setChannels([...new Set(r.segments.map((s) => s.channel))]); }).catch(() => {});
    return () => { live = false; };
  }, [id]);
  useEffect(() => { if (table === "published") getJSON("/api/published").then((r) => setTables(r.tables)).catch(setErr); }, [table]);
  useEffect(() => () => pdf && URL.revokeObjectURL(pdf.url), [pdf]);

  const split = o.e_split;
  const groups = useMemo(() => {
    if (!levels) return [];
    return split == null ? [["levels", levels]] : [["physical", levels.filter((l) => l.E < split)], ["background", levels.filter((l) => l.E >= split)]];
  }, [levels, split]);

  const generate = async () => {
    setBusy("gen"); setErr(null);
    try {
      const options = table === "datasets" ? { ...o, channels: ticked, channels_run: undefined }
        : { ...o, levels: chosen, ...(table === "published" ? { text: lit?.text, source: lit?.source } : {}) };
      const r = await postJSON("/api/latex", { run: id, table, options });
      setTex(r.tex); setProblems(r.problems || []); setFile(o.label?.replace(/[^\w-]+/g, "_") || table);
      setPdf(null);
    } catch (e) { setErr(e); }
    setBusy(null);
  };
  const compile = async () => {
    setBusy("pdf"); setErr(null);
    try {
      const { blob, warnings } = await postBlob("/api/latex/pdf", { tex });
      setPdf({ url: URL.createObjectURL(blob), blob, warnings });
    } catch (e) { setErr(e); }
    setBusy(null);
  };

  if (!runs.length) return <div className="page"><p className="hint">Add a run in the Runs tab first.</p></div>;
  return (
    <div className="latex-tab">
      <ScrollPane as="aside" className="left">
        <Section title="Table">
          <Row label="Run"><Sel value={id} options={runs.map((r) => [r.id, r.label])} onChange={setRunId} /></Row>
          <Row label="Table">
            <Sel value={table} onChange={setTable} options={[["widths", "Partial widths + Γ_tot"], ["wigner", "Reduced widths + Wigner factors"], ["published", "Levels beside published ones"], ["datasets", "Data sets (N, χ²/N)"]]} />
          </Row>
          <Row label="Caption"><Text value={o.caption} onChange={(v) => setO("caption", v)} width="16em" placeholder="default" /></Row>
          <Row label="Label"><Text value={o.label} onChange={(v) => setO("label", v)} width="10em" mono placeholder={`tab:${table}`} /></Row>
          {table === "published" && (
            <>
              {tables.length ? <Row label="Published"><Sel value={lit?.name} options={tables.map((t) => [t.name, t.name])} onChange={(v) => setO("table", v)} width="16em" /></Row>
                : <p className="hint">There is no table of published levels yet. Type or paste one in Results, under Published levels.</p>}
              <Row label="Width unit"><Sel value={o.unit} options={["eV", "keV", "MeV"]} onChange={(v) => setO("unit", v)} /></Row>
            </>
          )}
          {table !== "datasets" && table !== "published" && (
            <>
              {table === "widths" && (
                <>
                  <Row label="Width unit"><Sel value={o.unit} options={["eV", "keV", "MeV"]} onChange={(v) => setO("unit", v)} /></Row>
                  <Row label={<>Sign from <i className="phys">γ</i><sub>int</sub></>}><Check value={o.signed} onChange={(v) => setO("signed", v)} /></Row>
                </>
              )}
              {table === "wigner" && (
                <Row label="Flag θ² above"><Num value={o.flag_threshold} nullable placeholder="no mark" step={0.1} min={0} onChange={(v) => setO("flag_threshold", v)} /></Row>
              )}
              <Row label="γ channels"><Check value={o.include_gamma} onChange={(v) => setO("include_gamma", v)} /></Row>
              <Row label="Zero-width channels"><Check value={o.include_zero} onChange={(v) => setO("include_zero", v)} /></Row>
              <Row label="Split at E_x" title={table === "wigner" ? "levels from this energy up go to a background table, without the observed factor" : "levels from this energy up go to a second table"}>
                <Num value={o.e_split} nullable placeholder="no split" onChange={(v) => setO("e_split", v)} /> MeV</Row>
              <Row label="Levels per table"><Num value={o.per_table} nullable placeholder="all" step={1} min={1} onChange={(v) => setO("per_table", v)} /></Row>
              <Row label="Landscape (rotate)"><Check value={o.rotate} onChange={(v) => setO("rotate", v)} /></Row>
              <Row label="Notes under the table" title={table === "wigner" ? "how the Wigner factors are defined" : "what the sign of a width means"}><Check value={o.notes} onChange={(v) => setO("notes", v)} /></Row>
            </>
          )}
          {table === "datasets" && (
            <>
              <Row label="Sort"><Sel value={o.sort} options={[["channel", "channel, source, angle"], ["chi2", "channel, worst χ²/N first"], ["deck", "deck order"]]} onChange={(v) => setO("sort", v)} /></Row>
              <Row label="Channels">
                <span className="col">
                  {channels.map((c) => (
                    <Check key={c} label={c} value={!ticked || ticked.includes(c)}
                      onChange={(v) => setOpts({ ...opts, datasets: { ...o, ...tickChannel(o, id, channels, c, v) } })} />
                  ))}
                </span>
              </Row>
            </>
          )}
        </Section>
        {table !== "datasets" && (
          <Section title={`Levels (${chosen ? chosen.length : "all"})`}>
            <span className="mini">
              <button className="link" onClick={() => setChosen(null)}>all</button>
              <button className="link" onClick={() => setChosen([])}>none</button>
            </span>
            {!levels && <p className="dim">loading…</p>}
            {groups.map(([name, ls]) => (
              <div key={name} className="levellist">
                {split != null && <b>{name} ({ls.length})</b>}
                {ls.map((l) => (
                  <Check key={l.index} value={!chosen || chosen.includes(l.index)}
                    label={`${jpi(l)}  ${l.E.toFixed(3)} MeV  Γ ${fmt(times(l.total_width, 1e3), 3)} keV`}
                    onChange={(v) => {
                      const cur = chosen || levels.map((x) => x.index);
                      setChosen(v ? [...cur, l.index] : cur.filter((x) => x !== l.index));
                    }} />
                ))}
              </div>
            ))}
          </Section>
        )}
        <div className="btns">
          <Btn kind="primary" onClick={generate} busy={busy === "gen"} disabled={table === "published" && !lit}>Generate</Btn>
        </div>
        {busy === "gen" && table === "wigner" && <p className="dim">Wigner factors need Coulomb functions; the first time per parameters.out takes a few seconds.</p>}
        <ErrorBox error={err} onClose={() => setErr(null)} />
      </ScrollPane>
      <ScrollPane as="section" className="center">
        <div className="toolbar slab">
          <Btn onClick={copy} disabled={!tex}>Copy</Btn>
          <span role="status">{copied ? "Copied" : copied === false ? "The browser did not allow it. Select the text and copy it with Ctrl+C." : ""}</span>
          <Btn onClick={() => downloadText(tex, `${file}.tex`, "application/x-tex")} disabled={!tex}>Download .tex</Btn>
          <Btn onClick={compile} disabled={!tex} busy={busy === "pdf"}>Compile PDF preview</Btn>
          {pdf && <Btn onClick={() => downloadBlob(pdf.blob, `${file}.pdf`)}>Download PDF</Btn>}
          <span className="dim">Preamble needs: amsmath, multirow, hhline, makecell, booktabs, longtable, arydshln, graphicx (arydshln after makecell and longtable)</span>
        </div>
        <Problems list={[...problems, ...(pdf?.warnings || [])]} />
        <div className="latex-split">
          <textarea className="tex" value={tex} onChange={(e) => setTex(e.target.value)} spellCheck={false}
            placeholder="Choose options on the left and press Generate. You can edit the text before compiling." />
          {pdf && <iframe title="pdf" className="pdf" src={pdf.url} />}
        </div>
      </ScrollPane>
    </div>
  );
}
