// The fits of several runs on the same data: which runs have the data sets, and the lists in which to tick them
// (in Add series, for a grid that is filled; and in the left pane, for the whole figure).
import { useEffect, useMemo, useState } from "react";
import { postJSON } from "./api.js";
import { panelsFor, runFits, setId } from "./layout.js";
import { Color, Num, Row, Sel, Text } from "./ui.jsx";

const LS = [["-", "solid"], ["--", "dashed"], ["-.", "dash-dot"], [":", "dotted"]];
const DASH = { "-": null, "--": "7 4", "-.": "8 3 2 3", ":": "2 3" };

// found[run][setId(set)] for these data sets, and for the ones found, so that two runs that agree with each other are known too
async function ask(runs, sets, others, opts) {
  const found = Object.fromEntries(others.map((id) => [id, {}]));
  const post = async (list) => {
    if (!list.length) return;
    const r = (await postJSON("/api/same-data", { runs, sets: list, others }, opts)).found;
    others.forEach((id) => list.forEach((s, i) => { found[id][setId(s)] = r[id][i]; }));
  };
  await post(sets);
  const known = new Set(sets.map(setId)), more = new Map();
  others.forEach((run) => Object.values(found[run]).forEach((m) => {
    const s = m && { run, segment: m.segment, segment_key: m.segment_key };
    if (s && !known.has(setId(s))) more.set(setId(s), s);
  }));
  await post([...more.values()]);
  return found;
}

// { found, ready, error }: ready only for the sets and runs as they are now, so that nothing is added by an old answer
export function useSameData(layoutRuns, sets, others, stamp = "", active = true) {
  const key = JSON.stringify([sets, others, stamp]);
  const [got, setGot] = useState({ key: null, found: {} });
  useEffect(() => {
    if (!active || got.key === key) return undefined;
    const c = new AbortController();
    const t = setTimeout(async () => {
      try { setGot({ key, found: await ask(layoutRuns, sets, others, { signal: c.signal }) }); } catch (e) { if (e.name !== "AbortError") setGot({ key, found: {}, error: e }); }
    }, 150);
    return () => { clearTimeout(t); c.abort(); };
  }, [key, active]); // eslint-disable-line react-hooks/exhaustive-deps
  return { found: got.found, ready: got.key === key && !got.error, error: got.key === key ? got.error : null };
}

const several = (n, what) => `${n} ${what}${n === 1 ? "" : "s"}`;
const none = (n) => n > 0 && <p className="hint">{several(n, "other run")} {n === 1 ? "has" : "have"} none of these data.</p>;
const failed = (e) => e && <p className="bad">{String(e.message || e)}</p>;

// In Add series: tick the runs whose fits go into the panels too. sets: the data sets chosen (or all of the run)
export function OtherRuns({ runs, runId, sets, same, value, onChange }) {
  const { found, ready, error } = same;
  const list = runs.filter((r) => r.id !== runId).map((r) => ({ ...r, hits: sets.map((s) => found[r.id]?.[setId(s)]).filter(Boolean) }));
  const some = list.filter((r) => r.hits.length || value.includes(r.id));
  if (!list.length) return null;
  return (
    <div className="otherruns">
      <b>Fits of other runs to the same data</b>
      {some.map((r) => {
        const other = r.hits.filter((m) => !m.same);
        return (
          <label key={r.id} className="check runfit" title={other.length ? `Its own points are drawn too, hollow:\n${other.map((m) => m.why).join("\n")}` : undefined}>
            <input type="checkbox" checked={value.includes(r.id)} onChange={(e) => onChange(e.target.checked ? [...value, r.id] : value.filter((x) => x !== r.id))} />
            <span className="runfit-name">{r.label}</span>
            <span className="dim">{r.hits.length} of {several(sets.length, "set")}{other.length > 0 && <span className="warn">, {other.length} with other points</span>}</span>
          </label>
        );
      })}
      {!ready && !error ? <p className="hint">looking for the same data in the other runs…</p> : none(list.length - some.length)}
      {failed(error)}
    </div>
  );
}

function RunFit({ id, name, fit, info, ready, palette, onToggle, onStyle }) {
  const [open, setOpen] = useState(false);
  const other = info.other.length;
  return (
    <div className="runfit-box">
      <div className="runfit">
        <input type="checkbox" checked={!!fit} disabled={!ready} aria-label={`fits of ${name}`} onChange={(e) => onToggle(id, e.target.checked)} />
        {fit && <svg width="26" height="8" aria-hidden="true"><line x1="0" x2="26" y1="4" y2="4" stroke={fit.color || "currentColor"} strokeWidth="2.5" strokeDasharray={DASH[fit.ls] || undefined} /></svg>}
        <span className="runfit-name" title={name}>{name}</span>
        <span className="dim" title="panels with data that this run has fitted">{fit ? fit.panels : info.n} of {info.of}</span>
        {fit && <button className="icon" onClick={() => setOpen(!open)} aria-expanded={open} title="colour, line and name of this fit, in every panel" aria-label={`look of ${name}`}>✎</button>}
      </div>
      {fit && open && (
        <div className="runfit-look">
          <Row label="Name" title="in the legend"><Text live={400} value={fit.label || ""} onChange={(v) => onStyle(id, { label: v || null })} width="13em" placeholder="empty = not in legend" /></Row>
          {fit.color !== null && <Row wide label="Colour"><Color value={fit.color} allowAuto={false} palette={palette} onChange={(v) => onStyle(id, { color: v })} /></Row>}
          <Row label="Line"><Sel value={fit.ls} options={LS} onChange={(v) => onStyle(id, { ls: v })} /><Num value={fit.lw} step={0.25} min={0} onChange={(v) => onStyle(id, { lw: v })} width={62} /></Row>
        </div>
      )}
      {fit && other > 0 && (
        <p className="hint warn" title={info.other.map((o) => `panel (${o.row + 1}, ${o.col + 1}): ${o.why}`).join("\n")}>
          In {several(other, "panel")} this run was fitted to other points of the same file; they are drawn hollow. {other === 1 ? "Panel" : "The first is panel"} ({info.other[0].row + 1}, {info.other[0].col + 1}): {info.other[0].why}.</p>
      )}
    </div>
  );
}

// In the left pane: the runs of the figure. A tick puts the fits of a run in every panel with data it was fitted to
export function FigureRuns({ layout, runs, names, same, palette, onToggle, onStyle }) {
  const fits = useMemo(() => runFits(layout), [layout]);
  const { found, ready, error } = same;
  const ids = [...new Set([...fits.map((f) => f.run), ...runs.map((r) => r.id)])];
  const list = ids.map((id) => ({ id, fit: fits.find((f) => f.run === id), info: panelsFor(layout, id, found) }));
  const some = list.filter((r) => r.fit || r.info.n);
  return (
    <>
      {some.map((r) => <RunFit key={r.id} {...r} name={names[r.id] || r.id} ready={ready} palette={palette} onToggle={onToggle} onStyle={onStyle} />)}
      {ready && none(list.length - some.length)}
      {failed(error)}
      <p className="hint">Tick a run to draw its fits in every panel with data that it was fitted to.</p>
    </>
  );
}
