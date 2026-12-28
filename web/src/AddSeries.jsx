// Pick segments of a run and add them to the selected panel, or spread them one per panel.
import { useEffect, useMemo, useState } from "react";
import GridSuggestions from "./GridSuggestions.jsx";
import { useLocalStorage } from "./hooks.js";
import { OtherRuns, useSameData } from "./RunFits.jsx";
import { angleText, aroundCell, diffAngle, energyColumn, segmentTies, suggestGrids } from "./layout.js";
import { Btn, Check, Row, Sel, fmt, useSort } from "./ui.jsx";

export default function AddSeries({ runs, segs, loadSegs, layout, cell, onAdd, onFill, onClose }) {
  const [runId, setRunId] = useState(runs[0]?.id || null);
  const [channel, setChannel] = useState("all");
  const [kindFilter, setKindFilter] = useState("all");
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState([]);
  const [pickedTests, setPickedTests] = useState([]);
  const [withData, setWithData] = useState(true);
  const [withFit, setWithFit] = useState(true);
  const [withBand, setWithBand] = useState(false);
  const [panelText, setPanelText] = useState(true);
  const [grow, setGrow] = useState(true);
  const [also, setAlso] = useState([]);         // other runs whose fits to the same data go in too

  useEffect(() => { if (runId) loadSegs(runId); }, [runId, loadSegs]);
  const info = segs[runId];
  const channels = useMemo(() => [...new Set((info?.segments || []).map((s) => s.channel))], [info]);
  const rows = useMemo(() => (info?.segments || []).map((s) => ({
    ...s, theta: diffAngle(s), energy: s.elab_range?.[0] ?? null, src: s.source || s.file, chi2n: s.chi2 != null ? s.chi2 / s.n : null })), [info]);
  // the order of the list is also the order in which the series and the panels are added
  const [sorted, th] = useSort(rows, "order", useLocalStorage("azplot.addSort", { key: "order", dir: 1 }), segmentTies);
  const list = useMemo(() => sorted.filter((s) =>
    (channel === "all" || s.channel === channel) &&
    (kindFilter === "all" || (kindFilter === "dist" ? s.dist : !s.dist && (kindFilter === "diff") === (s.theta != null))) &&
    (!q || `${s.label} ${s.source} ${s.file}`.toLowerCase().includes(q.toLowerCase()))), [sorted, channel, kindFilter, q]);

  const toggle = (o) => setPicked((p) => (p.includes(o) ? p.filter((x) => x !== o) : [...p, o]));
  const chosen = sorted.filter((s) => picked.includes(s.order));
  const total = chosen.length ? chosen.length + aroundCell(layout, cell).flat().length : 0;
  const tests = (info?.extrap || []).filter((t) => pickedTests.includes(t.index));
  const kinds = { data: withData, fit: withFit, band: withBand };

  const sets = (chosen.length ? chosen : rows).map((s) => ({ run: runId, segment: s.order, segment_key: s.segment_key }));
  const same = useSameData(layout.runs, sets, runs.map((r) => r.id), runs.map((r) => r.status?.updated).join());
  const more = { also: also.filter((id) => id !== runId), found: same.found };
  const waits = more.also.length > 0 && !same.ready;

  if (!runs.length) return <div className="dialog"><p>Add a run in the Runs tab first.</p><Btn onClick={onClose}>Close</Btn></div>;
  return (
    <div className="dialog">
      <div className="dialog-head">
        <b>Add series</b>
        <span className="grow" />
        <Btn onClick={onClose}>Close</Btn>
      </div>
      <Row label="Run"><Sel value={runId} options={runs.map((r) => [r.id, r.label])} onChange={(v) => { setRunId(v); setPicked([]); setPickedTests([]); }} /></Row>
      <div className="filters">
        <Sel value={channel} options={[["all", "all channels"], ...channels.map((c) => [c, c])]} onChange={setChannel} />
        <Sel value={kindFilter} options={[["all", "all types"], ["diff", "at one angle"], ["dist", "angular distributions"], ["int", "angle-integrated"]]} onChange={setKindFilter} />
        <input type="text" placeholder="filter by source, file…" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {!info ? <p className="dim">loading segments…</p> : (
        <>
          <div className="seglist">
            <table className="tbl small">
              <thead>
                <tr>
                  <th><input type="checkbox" checked={list.length > 0 && list.every((s) => picked.includes(s.order))}
                    onChange={(e) => setPicked(e.target.checked ? [...new Set([...picked, ...list.map((s) => s.order)])]
                      : picked.filter((o) => !list.some((s) => s.order === o)))} /></th>
                  {th("order", "#", "deck order")}{th("channel", "ch")}{th("energy", <>E<sub>lab</sub></>, "energy in the lab, in MeV: of an angular distribution, or the range of the others")}{th("theta", "θ", "emission angle in the lab, or in the centre of mass (c.m.); for an angular distribution the angles that were measured")}
                  {th("src", "source")}{th("n", "N")}{th("chi2n", "χ²/N")}
                </tr>
              </thead>
              <tbody>
                {list.map((s) => (
                  <tr key={s.order} className={picked.includes(s.order) ? "picked" : ""} onClick={() => toggle(s.order)}>
                    <td><input type="checkbox" readOnly checked={picked.includes(s.order)} /></td>
                    <td>{s.order}</td><td>{s.channel}</td><td className="energy">{energyColumn(s)}</td><td className="theta">{angleText(s)}</td>
                    <td className="src" title={`${s.source || ""}\n${s.file}`}>{s.source || s.file}</td><td>{s.n}</td>
                    <td>{s.chi2n != null ? fmt(s.chi2n, 3) : "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <OtherRuns runs={runs} runId={runId} sets={sets} same={same} value={also} onChange={setAlso} />
          {info.extrap?.length > 0 && (
            <div className="extraps">
              <b>Extrapolations (.extrap)</b>
              <div className="levellist">
                {info.extrap.map((t) => (
                  <Check key={t.index} value={pickedTests.includes(t.index)} label={t.label + (t.band ? " (band available)" : "")}
                    onChange={(v) => setPickedTests(v ? [...pickedTests, t.index] : pickedTests.filter((x) => x !== t.index))} />
                ))}
              </div>
            </div>
          )}
          <div className="addopts">
            <span>For each segment add:</span>
            <Check value={withData} onChange={setWithData} label="data" />
            <Check value={withFit} onChange={setWithFit} label="fit" />
            <Check value={withBand} onChange={setWithBand} label="band (.out.band)" />
          </div>
          <div className="addbtns">
            <Btn kind="primary" disabled={(!chosen.length && !tests.length) || waits}
              onClick={() => onAdd(runId, chosen, tests, kinds, more)}>
              Add {chosen.length + tests.length} to panel ({cell[0] + 1},{cell[1] + 1})
            </Btn>
            <Btn disabled={chosen.length < 1 || waits} onClick={() => onFill(runId, chosen, kinds, { angleText: panelText, grow, ...more })}
              title="one segment per panel, row by row, starting at the selected cell">
              Fill grid: one per panel from ({cell[0] + 1},{cell[1] + 1})
            </Btn>
            <Check value={panelText} onChange={setPanelText} label="angle (or energy) as panel text" />
            <Check value={grow} onChange={setGrow} label="add rows if needed" />
          </div>
          {total > 1 && (
            <div className="sugbox">
              <p className="hint">Or fill a grid that suits {total} panels. This also sets the figure size and the text sizes; panels already in the figure keep their order.</p>
              <GridSuggestions n={total} verb="Fill"
                list={suggestGrids(total, layout.figure, layout.panels.some((p) => ["surface", "stacked"].includes(p.view)))}
                onPick={(shape) => !waits && onFill(runId, chosen, kinds, { angleText: panelText, grow, shape, ...more })} />
            </div>
          )}
        </>
      )}
    </div>
  );
}
