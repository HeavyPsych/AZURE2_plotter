// The compound-nucleus spectrum as a figure of its own: choose the levels and the outgoing channels, style it,
// download it. The picture is drawn by azplot/scheme.py (matplotlib), so the preview is the downloaded file.
import { useEffect, useRef, useState } from "react";
import { downloadBlob, downloadText, postBlob, postJSON } from "./api.js";
import { tabStorage, useHistory } from "./hooks.js";
import { Jpi, useScheme, widthText } from "./LevelScheme.jsx";
import { Btn, Cap, Check, Color, ErrorBox, Num, Range, Row, Section, Sel, Text } from "./ui.jsx";
import ScrollPane from "./ScrollPane.jsx";
import { jpiText, keepLevels } from "./levels.js";

const KEY = "azplot.spectrum";
// these belong to one run (its levels, its pairs, its energies); the rest of the style is shared by all runs
const PER_RUN = ["levels", "channels", "level_opts", "level_keys", "channel_opts", "ylim", "title"];
const FORMATS = [["pdf", "PDF"], ["svg", "SVG"], ["png", "PNG"], ["jpg", "JPG"], ["csv", "CSV", "the drawn levels as a table: energy, spin, parity, total and partial widths"]];
const SIDES = [["top", "Top"], ["right", "Right"], ["bottom", "Bottom"], ["left", "Left"]];
// the sides of the frame that are drawn; settings from before each side had its own switch hold true or false
const sides = (frame) => (Array.isArray(frame) ? frame : frame ? SIDES.map(([k]) => k) : ["left"]);
const EMPTY = { run: null, style: {}, byRun: {}, name: "spectrum", formats: ["pdf"], dpi: 300 };

function saved() {
  const s = tabStorage.get(KEY);
  return s && typeof s === "object" ? { ...EMPTY, ...s } : EMPTY;
}

// Changes the entry of one level or channel in level_opts / channel_opts; an entry with nothing left is dropped.
function withOpt(all, key, k, v) {
  const o = { ...(all[key] || {}), [k]: v };
  if (!o[k]) delete o[k];
  const next = { ...all, [key]: o };
  if (!Object.keys(o).length) delete next[key];
  return next;
}

function Picture({ scheme, stamp, onInfo, bar }) {
  const [shown, setShown] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const body = JSON.stringify({ scheme, dpi: 110 });
  useEffect(() => {
    const c = new AbortController();
    const t = setTimeout(async () => {
      setBusy(true);
      try {
        const r = await postJSON("/api/scheme", JSON.parse(body), { signal: c.signal });
        setShown(r); setError(null); onInfo(r); setBusy(false);
      } catch (e) {
        if (e.name !== "AbortError") { setError(e); setBusy(false); }
      }
    }, 250);
    return () => { clearTimeout(t); c.abort(); };
  }, [body, stamp, onInfo]);
  return (
    <div className="preview">
      <div className="preview-bar">
        {bar}
        <span className={busy ? "tag run" : "dim"}>{busy ? "drawing…" : shown ? `${shown.n_levels} levels drawn` : ""}</span>
      </div>
      <ErrorBox error={error} />
      {shown?.warnings.length > 0 && <ul className="warnlist">{shown.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
      {shown && <img className={"spectrum-img" + (scheme.transparent ? " clear" : "")} src={"data:image/png;base64," + shown.image}
        width={shown.width_px} alt={`Spectrum of the compound nucleus, ${shown.n_levels} levels`} />}
    </div>
  );
}

// One tickable line of the level or channel list, with its colour and label behind "Style".
function Pick({ on, onChange, children, tag, opts, onOpt, palette, labelHint, name }) {
  const [open, setOpen] = useState(false);
  const styled = opts?.color || opts?.label;
  return (
    <li>
      <div className="pick">
        <label className="check"><input type="checkbox" checked={on} onChange={(e) => onChange(e.target.checked)} />{children}</label>
        {tag && <span className="tag" title={tag[1]}>{tag[0]}</span>}
        <button className="link" aria-expanded={open} aria-label={`Style of ${name}`} onClick={() => setOpen(!open)}>{styled ? "Style*" : "Style"}</button>
      </div>
      {open && (
        <div className="pick-style">
          <Color value={opts?.color} palette={palette} onChange={(v) => onOpt("color", v)} />
          <Text value={opts?.label} live={400} width="100%" placeholder={labelHint} onChange={(v) => onOpt("label", v)} />
        </div>
      )}
    </li>
  );
}

const OUT = ["out of range", "Outside the energy range drawn. Widen the range to see it."];
const EDGE = ["out of range", "Outside the energy range drawn, so its name and energy stand at the corner of the frame."];
const BACKGROUND = "Far above the data, or at the same energy as two or more others: it stands for what lies outside the data.";

const AllNone = ({ all, none }) => (
  <span className="mini"><button className="link" onClick={all}>All</button><button className="link" onClick={none}>None</button></span>
);

export default function SpectrumTab({ runs, meta, openRun }) {
  const hist = useHistory(null);
  const first = useRef(null);
  if (!first.current) first.current = openRun ? { ...saved(), run: openRun } : saved();
  const st = hist.value || first.current;
  const set = (patch, opt) => hist.set((s) => { const c = s || first.current; return { ...c, ...(typeof patch === "function" ? patch(c) : patch) }; }, opt);
  // the first change needs something to undo to
  useEffect(() => { hist.reset(first.current); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { tabStorage.set(KEY, st); }, [st]);

  const [info, setInfo] = useState(null);
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(null);
  const good = runs.filter((r) => r.ok);
  const run = good.find((r) => r.id === st.run) || good[0];
  const data = useScheme(run);
  const S = { ...meta.defaults.scheme, ...st.style, ...(run ? st.byRun[run.id] : null), run: run?.id ?? null };
  const put = (k, v) => set((c) => (PER_RUN.includes(k)
    ? { byRun: { ...c.byRun, [run.id]: { ...c.byRun[run.id], [k]: v } } }
    : { style: { ...c.style, [k]: v } }));

  // the chosen levels stay the same levels when the deck gains or loses one (keepLevels)
  const [gone, setGone] = useState({});
  const own = run ? st.byRun[run.id] : null, there = data.id === run?.id ? data.levels : null;
  useEffect(() => {
    if (!there || !(own?.levels || Object.keys(own?.level_opts || {}).length)) return;
    const k = keepLevels({ levels: own.levels, opts: own.level_opts, keys: own.level_keys }, there);
    if (k.gone.length) setGone((g) => ({ ...g, [run.id]: k.gone }));
    if (k.levels !== own.levels || k.opts !== own.level_opts || k.keys !== (own.level_keys || k.keys) || !own.level_keys) {
      set((c) => ({ byRun: { ...c.byRun, [run.id]: { ...c.byRun[run.id], levels: k.levels ?? null, level_opts: k.opts || {}, level_keys: k.keys } } }));
    }
  }, [there, own]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!good.length) return <div className="page"><p className="hint">{runs.length ? "None of the runs can be read. See the Runs tab." : "Add a run in the Runs tab first."}</p></div>;

  const levels = (data.levels || []).filter((l) => l.channels.length);
  const pairs = data.pairs || [];
  const all = levels.map((l) => l.index);
  const particles = pairs.filter((p) => !p.gamma).map((p) => p.key);
  const onLevels = S.levels || all;
  const behind = info?.background || [], isOn = (l) => onLevels.includes(l.index) && !(S.no_background && behind.includes(l.index));
  const levelTag = (l) => (behind.includes(l.index) ? [S.no_background ? "left out" : "background", BACKGROUND] : info?.hidden_levels.includes(l.index) ? OUT : null);
  const onChannels = S.channels || particles;
  // every level ticked is stored as null, so levels added by a later fit are drawn too
  const setLevels = (list) => put("levels", all.every((i) => list.includes(i)) ? null : all.filter((i) => list.includes(i)));
  const setChannels = (list) => {
    const next = pairs.map((p) => p.key).filter((k) => list.includes(k));
    put("channels", next.join() === particles.join() ? null : next);
  };
  const toggle = (list, items, v) => (v ? [...list, ...items] : list.filter((i) => !items.includes(i)));
  const groups = [...new Map([...levels].sort((a, b) => a.J - b.J || a.pi - b.pi).map((l) => [`${l.J},${l.pi}`, l])).values()]
    .map((g) => ({ g, own: levels.filter((l) => l.J === g.J && l.pi === g.pi).sort((a, b) => a.E - b.E) }));

  const act = async (what, fn) => {
    setBusy(what); setErr(null);
    try { await fn(); } catch (e) { setErr(e); }
    setBusy(null);
  };
  const download = () => act("download", async () => {
    for (const [format] of FORMATS.filter(([f]) => st.formats.includes(f))) {
      const { blob, filename } = await postBlob("/api/scheme/export", { scheme: S, format, dpi: st.dpi, name: st.name });
      downloadBlob(blob, filename);
    }
  });
  const saveFile = () => act("save", async () => {            // share: with ~ for the home folder
    const runs1 = { [run.id]: { output_dir: run.output_dir, deck: run.deck, label: run.label, pair_labels: run.pair_labels || {} } };
    downloadText(JSON.stringify(await postJSON("/api/scheme/normalize?share=1", { ...S, runs: runs1 }), null, 1), `${st.name}.spectrum.json`, "application/json");
  });
  const openFile = (file) => act("open", async () => {
    const f = await postJSON("/api/scheme/normalize", JSON.parse(await file.text()));
    const from = f.runs[f.run];
    const r = good.find((x) => x.id === f.run) || good.find((x) => from && x.output_dir === from.output_dir && x.deck === from.deck);
    if (!r) throw new Error(`This file is for a run that is not in the list. Add it in the Runs tab first:\n${from?.output_dir || f.run}`);
    const own = Object.fromEntries(PER_RUN.map((k) => [k, f[k]]));
    const style = Object.fromEntries(Object.entries(f).filter(([k]) => !PER_RUN.includes(k) && !["type", "version", "run", "runs"].includes(k)));
    set((c) => ({ run: r.id, style, byRun: { ...c.byRun, [r.id]: own }, name: file.name.replace(/(\.spectrum)?\.json$/, "") }), { coalesce: false });
  });

  const num = (k, props) => <Num value={S[k]} onChange={(v) => put(k, v)} width={56} {...props} />;
  const check = (k, label, title) => <Check value={S[k]} onChange={(v) => put(k, v)} label={label} title={title} />;
  const bar = (
    <span className="pairbtns">
      <Btn onClick={hist.undo} disabled={!hist.canUndo}>Undo</Btn>
      <Btn onClick={hist.redo} disabled={!hist.canRedo}>Redo</Btn>
    </span>
  );
  return (
    <div className="latex-tab spectrum-tab">
      <ScrollPane as="aside" className="left">
        <Section title="Spectrum">
          <Row label="Run"><Sel value={run.id} width="100%" options={good.map((r) => [r.id, r.label])} onChange={(v) => set({ run: v }, { coalesce: false })} /></Row>
          <Row label="Arrange"><Sel value={S.arrangement} options={[["columns", "one column per Jπ"], ["ladder", "single stack"]]} onChange={(v) => put("arrangement", v)} /></Row>
          <Row label="Energy (MeV)"><Range value={S.ylim} onChange={(v) => put("ylim", v)} /></Row>
          <Row label="Automatic range"><Sel value={S.fit_to} options={[["levels", "around the levels"], ["all", "levels and all thresholds"]]} onChange={(v) => put("fit_to", v)} /></Row>
        </Section>
        <ErrorBox error={data.error} />
        {!data.id && !data.error && <p className="hint">Reading levels…</p>}
        {data.id && !data.levels && <p className="hint">{data.note}</p>}
        {gone[run.id] && <p className="warn">No longer in this run, so left out: {gone[run.id].map((k) => `${jpiText(k)} at ${k.E.toFixed(3)} MeV`).join(", ")}</p>}
        {data.levels && (
          <>
            <Section title={`Levels (${levels.filter(isOn).length} of ${levels.length})`}
              right={<AllNone all={() => put("levels", null)} none={() => put("levels", [])} />}>
              {(behind.length > 0 || S.no_background) && check("no_background", `Leave out the background levels (${behind.length})`, BACKGROUND)}
              {groups.map(({ g, own }) => {
                const ids = own.map((l) => l.index), n = ids.filter((i) => onLevels.includes(i)).length;
                return (
                  <div className="pick-group" key={`${g.J},${g.pi}`}>
                    <label className="check pick-head">
                      <input type="checkbox" checked={n === ids.length} ref={(e) => { if (e) e.indeterminate = n > 0 && n < ids.length; }}
                        onChange={(e) => setLevels(toggle(onLevels, ids, e.target.checked))} /><Jpi l={g} /></label>
                    <ul className="picks">
                      {own.map((l) => (
                        <Pick key={l.index} name={`the level at ${l.E} MeV`} on={onLevels.includes(l.index)} onChange={(v) => setLevels(toggle(onLevels, [l.index], v))}
                          tag={levelTag(l)} opts={S.level_opts[l.index]} palette={meta.palette} labelHint="text beside the energy"
                          onOpt={(k, v) => put("level_opts", withOpt(S.level_opts, l.index, k, v))}>
                          <span className="phys">{l.E.toFixed(3)} MeV</span><span className="dim phys"><i>Γ</i> {widthText(l.total_width)}</span>
                        </Pick>
                      ))}
                    </ul>
                  </div>
                );
              })}
            </Section>
            <Section title={`Outgoing channels (${onChannels.length} of ${pairs.length})`}
              right={<AllNone all={() => setChannels(pairs.map((p) => p.key))} none={() => put("channels", [])} />}>
              <ul className="picks">
                {pairs.map((p) => (
                  <Pick key={p.key} name={p.short} on={onChannels.includes(p.key)} onChange={(v) => setChannels(toggle(onChannels, [p.key], v))}
                    tag={info?.hidden_channels.includes(p.key) ? (S.thresholds && S.off_range ? EDGE : OUT) : null} opts={S.channel_opts[p.key]} palette={meta.palette} labelHint={p.tex}
                    onOpt={(k, v) => put("channel_opts", withOpt(S.channel_opts, p.key, k, v))}>
                    <span className="dot" style={{ background: info?.colors[p.key] }} />
                    <span className="phys">{p.short}</span><span className="dim phys">{p.gamma ? "final state" : "threshold"} {p.threshold.toFixed(3)} MeV</span>
                  </Pick>
                ))}
              </ul>
              <div className="stack">
                {check("only_decaying", "Only levels that decay to these channels", "leaves out levels whose width is zero in every ticked channel")}
                {check("thresholds", "Lines at the channel energies")}
                {S.thresholds && check("off_range", "Channels outside the range at the edge", "their names and energies at the corner of the frame, with a small arrow")}
                {check("threshold_energy", "Energy with each channel name")}
                {check("channel_tint", "Labels in the colour of the line")}
                {check("arrows", "Decay arrows", "an arrow from each level to every ticked channel it decays to")}
              </div>
              {S.arrows && <Row label="Arrows" title="branching: the partial width divided by the total width">
                <Cap label="smallest branching (%)">{num("arrow_min", { min: 0, max: 100, step: 1 })}</Cap><Cap label="line width">{num("arrow_lw", { min: 0, step: 0.2 })}</Cap></Row>}
              <Row label="Labels"><Sel value={S.channel_pos} width="100%" options={[["outside", "outside, name above the line"], ["row", "outside, name and energy on one row"],
                ["stacked", "outside, name over energy"], ["inside", "name inside the frame"]]} onChange={(v) => put("channel_pos", v)} /></Row>
              <Row label="Label size (pt)">{num("channel_size", { min: 1, step: 1, nullable: true, placeholder: String(S.font_size) })}</Row>
              <Row label="Names"><Sel value={S.channel_names} options={[["tex", "nuclei (¹¹B + p₀)"], ["short", "short (p0)"], ["none", "none"]]} onChange={(v) => put("channel_names", v)} /></Row>
              <Row label="Lines"><Sel value={S.threshold_ls} options={[["--", "dashed"], ["-", "solid"], ["-.", "dash-dot"], [":", "dotted"]]} onChange={(v) => put("threshold_ls", v)} />
                {num("threshold_lw", { min: 0, step: 0.2 })} pt</Row>
            </Section>
          </>
        )}
        <Section title="Levels: look and text">
          <div className="stack">
            {check("energy", "Energy at each level")}
            {check("widths", "Total width at each level")}
          </div>
          <Row label="Decimals">{num("decimals", { min: 0, max: 6, step: 1 })}</Row>
          <Row label="Bar colour"><Color value={S.bar_color} palette={meta.palette} allowAuto={false} onChange={(v) => put("bar_color", v)} /></Row>
          <Row label="Bar size"><Cap label="thickness (pt)">{num("bar_lw", { min: 0, step: 0.5 })}</Cap><Cap label="length (0 to 1)">{num("bar_width", { min: 0.05, max: 1, step: 0.05 })}</Cap></Row>
          <Row label="Shading"><Sel value={S.shade} options={[["total", "total width"], ["channels", "width in the ticked channels"], ["none", "none"]]} onChange={(v) => put("shade", v)} /></Row>
          {S.shade !== "none" && <>
            <Row label="Very wide levels" title="wider than half of the energy range drawn"><Sel value={S.shade_wide} options={[["fade", "shading fades out"], ["full", "shade all of the width"]]} onChange={(v) => put("shade_wide", v)} /></Row>
            <Row label="Shading colour"><Color value={S.shade_color} palette={meta.palette} allowAuto={false} onChange={(v) => put("shade_color", v)} /></Row>
            <Row label="Opacity (0 to 1)">{num("shade_alpha", { min: 0, max: 1, step: 0.05 })}</Row>
          </>}
        </Section>
        <Section title="Figure and text sizes">
          <Row label="Size (in)"><Cap label="width">{num("width_in", { min: 1, step: 0.5, nullable: true, placeholder: info?.width_in ? String(info.width_in) : "auto", width: 64 })}</Cap>
            <Cap label="height">{num("height_in", { min: 1, step: 0.5 })}</Cap></Row>
          <Row label="">{S.width_in == null ? <span className="dim">width follows the levels</span> : <button className="link" onClick={() => put("width_in", null)}>Fit width to the levels</button>}</Row>
          <Row label="Nucleus name"><Sel value={S.title === "auto" ? "auto" : S.title ? "text" : "none"} options={[["auto", "nucleus"], ["text", "your text"], ["none", "none"]]}
            onChange={(v) => put("title", v === "auto" ? "auto" : v === "text" ? "Title" : "")} />
            {S.title && S.title !== "auto" && <Text value={S.title} live={400} width="11em" onChange={(v) => put("title", v)} />}</Row>
          {S.title && <Row label=""><Cap label="place"><Sel value={S.title_pos} options={[["bottom", "below"], ["top", "above"]]} onChange={(v) => put("title_pos", v)} /></Cap>
            <Cap label="aligned"><Sel value={S.title_align} options={[["left", "left"], ["center", "centre"], ["right", "right"]]} onChange={(v) => put("title_align", v)} /></Cap>
            <Cap label="size (pt)">{num("title_size", { min: 1, step: 1, nullable: true, placeholder: (1.2 * S.label_size).toFixed(1).replace(".0", "") })}</Cap></Row>}
          {S.arrangement === "columns" && <Row label="Jπ of the columns"><Sel value={S.jpi_pos} options={[["top", "above"], ["bottom", "below"]]} onChange={(v) => put("jpi_pos", v)} /></Row>}
          <Row label="Text (pt)"><Cap label="labels">{num("font_size", { min: 1, step: 1, width: 50 })}</Cap><Cap label="Jπ">{num("jpi_size", { min: 1, step: 1, width: 50 })}</Cap>
            <Cap label="numbers">{num("tick_size", { min: 1, step: 1, width: 50 })}</Cap><Cap label="axis title">{num("label_size", { min: 1, step: 1, width: 50 })}</Cap></Row>
          <Row label="Frame lines">{SIDES.map(([k, label]) => (
            <Check key={k} value={sides(S.frame).includes(k)} label={label} onChange={(v) => put("frame", toggle(sides(S.frame).filter((x) => x !== k), [k], v))} />))}</Row>
          <div className="stack">
            {check("grid", "Grid lines")}
            {check("transparent", "Transparent background", "PDF, SVG and PNG; a JPG is always white")}
          </div>
        </Section>
        <Section title="Download">
          <Row label="File name"><Text value={st.name} width="100%" onChange={(v) => set({ name: v })} /></Row>
          <Row label="Formats">{FORMATS.map(([f, label, title]) => (
            <Check key={f} value={st.formats.includes(f)} label={label} title={title} onChange={(v) => set({ formats: toggle(st.formats, [f], v) })} />))}</Row>
          <Row label="DPI (PNG, JPG)"><Num value={st.dpi} min={20} max={1200} step={50} onChange={(v) => set({ dpi: v })} /></Row>
          <div className="btns"><Btn kind="primary" onClick={download} busy={busy === "download"} disabled={!st.formats.length || !data.levels}>Download</Btn></div>
          <div className="btns">
            <Btn onClick={saveFile} title="a file with every choice made here, to open again later">Save settings</Btn>
            <label className="btn">Open settings<input type="file" accept=".json" hidden onChange={(e) => { const f = e.target.files[0]; e.target.value = ""; if (f) openFile(f); }} /></label>
            <Btn onClick={() => set((c) => ({ style: {}, byRun: { ...c.byRun, [run.id]: {} } }), { coalesce: false })}>Reset to defaults</Btn>
          </div>
          <ErrorBox error={err} onClose={() => setErr(null)} />
        </Section>
      </ScrollPane>
      <ScrollPane as="section" className="center">
        {data.levels && <Picture scheme={S} stamp={run.status?.updated} onInfo={setInfo} bar={bar} />}
      </ScrollPane>
    </div>
  );
}
