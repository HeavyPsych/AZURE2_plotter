// The resonance markers of a panel: which levels, what their colour stands for, lines, labels, and settings of single levels.
import { useEffect, useState } from "react";
import { getJSON } from "./api.js";
import { jpiText, keepLevels } from "./levels.js";
import { jpiColor, jpiKey, jpisOf, switchJpi, withLevelOpt, withPart } from "./marks.js";
import { widthText } from "./LevelScheme.jsx";
import { Cap, Check, Color, Num, Row, Sel, Text } from "./ui.jsx";

const STYLES = [["--", "dashed"], [":", "dotted"], ["-.", "dash-dot"], ["-", "solid"]];

// One level in the list, with its own settings behind "Style"
function Level({ l, chosen, onChoose, opts, onOpt, onReset, palette }) {
  const [open, setOpen] = useState(false);
  const o = opts || {}, name = `${jpiText(l)}  ${l.E.toFixed(3)} MeV  (Γ ${widthText(l.total_width)})`;
  return (
    <div>
      <div className="pick">
        {chosen ? <Check value={chosen.includes(l.index)} label={name} onChange={onChoose} /> : <span className="check">{name}</span>}
        <button className="link" aria-expanded={open} aria-label={`Style of ${name}`} onClick={() => setOpen(!open)}>{opts ? "Style*" : "Style"}</button>
      </div>
      {open && (
        <div className="pick-style">
          <Color value={o.color} palette={palette} onChange={(v) => onOpt("color", v)} />
          <span className="row-ctl">
            <Cap label="line"><Sel value={o.ls ?? null} options={[[null, "as the others"], ...STYLES]} onChange={(v) => onOpt("ls", v)} /></Cap>
            <Cap label="width (pt)"><Num value={o.lw ?? null} nullable step={0.25} min={0} placeholder="same" onChange={(v) => onOpt("lw", v)} width={68} /></Cap>
          </span>
          <Text value={o.label} live={400} width="100%" placeholder="own label (LaTeX works)" onChange={(v) => onOpt("label", v)} />
          <span className="row-ctl">
            <Cap label="label"><Check value={!o.no_label} onChange={(v) => onOpt("no_label", !v)} /></Cap>
            <Cap label="move right (pt)"><Num value={o.dx ?? 0} step={2} onChange={(v) => onOpt("dx", v)} width={58} /></Cap>
            <Cap label="move up (pt)"><Num value={o.dy ?? 0} step={2} onChange={(v) => onOpt("dy", v)} width={58} /></Cap>
            {opts && <button className="link" onClick={onReset}>reset</button>}
          </span>
        </div>
      )}
    </div>
  );
}

export default function ResonanceMarkers({ p, set, meta, runs, layoutRuns }) {
  const R = { ...meta.defaults.panel.resonances, ...p.resonances };
  const view = p.view || "2d", solid = view === "surface" || view === "stacked";
  const runId = R.run || (view !== "2d" && p.channel?.run) || p.series[0]?.run || null;
  const [levels, setLevels] = useState(null);
  const [err, setErr] = useState(null);
  const [single, setSingle] = useState(false);
  const known = runs.some((r) => r.id === runId);
  useEffect(() => {
    setLevels(null);
    setErr(null);
    if (!runId || !known) return undefined;
    let live = true;
    getJSON(`/api/runs/${runId}/levels?observed=0`).then((r) => { if (live) setLevels(r.levels || []); }).catch((e) => { if (live) setErr(e); });
    return () => { live = false; };           // a late answer of the run chosen before is not this run's
  }, [runId, known]);
  const setR = (k, v) => set("resonances", { ...R, [k]: v });
  const chosen = Array.isArray(R.levels) ? R.levels : null;
  const styled = Object.keys(R.level_opts || {}).length;
  // the chosen levels, and those with settings of their own, stay the same levels when the deck gains or loses one
  useEffect(() => {
    if (!levels || !(chosen || styled)) return;
    const k = keepLevels({ levels: chosen, opts: R.level_opts, keys: R.level_keys }, levels);
    if (k.levels !== chosen || k.opts !== R.level_opts || k.keys !== (R.level_keys || null)) {
      set("resonances", { ...R, levels: k.levels ?? "in_range", level_opts: k.opts || {}, level_keys: k.keys });
    }
  }, [levels, R.levels, R.level_opts]); // eslint-disable-line react-hooks/exhaustive-deps
  const runOpts = [[null, view === "2d" ? "same as first series" : "same as the channel"], ...Object.keys({ ...layoutRuns, ...Object.fromEntries(runs.map((r) => [r.id, 1])) })
    .map((id) => [id, runs.find((r) => r.id === id)?.label || layoutRuns[id]?.label || id])];
  const jpis = jpisOf(levels), all = jpis.map(jpiKey), by = R.color_by, has = (k) => String(R.label).split("+").includes(k);
  const swatch = (key, usual) => (
    <>
      <input type="color" aria-label={`Colour of ${key}`} value={R.colors[key] || usual} onChange={(e) => setR("colors", { ...R.colors, [key]: e.target.value })} />
      {R.colors[key] && <button className="link" onClick={() => setR("colors", Object.fromEntries(Object.entries(R.colors).filter(([k]) => k !== key)))}>reset</button>}
    </>
  );
  const list = (
    <div className="levellist">
      {!levels && !err && <span className="dim">loading levels…</span>}
      {err && <span className="bad">{String(err.message)}</span>}
      {levels && chosen && (
        <span className="mini">
          <button className="link" onClick={() => setR("levels", levels.map((l) => l.index))}>all</button>
          <button className="link" onClick={() => setR("levels", [])}>none</button>
        </span>
      )}
      {(levels || []).map((l) => (
        <Level key={l.index} l={l} chosen={chosen} palette={meta.palette} opts={R.level_opts[l.index]}
          onChoose={(v) => setR("levels", v ? [...chosen, l.index] : chosen.filter((x) => x !== l.index))}
          onOpt={(k, v) => setR("level_opts", withLevelOpt(R.level_opts, l.index, k, v))}
          onReset={() => setR("level_opts", Object.fromEntries(Object.entries(R.level_opts).filter(([i]) => Number(i) !== l.index)))} />
      ))}
    </div>
  );
  return (
    <>
      <Row label="Show levels"><Check value={R.show} onChange={(v) => setR("show", v)} /></Row>
      {R.show && (
        <>
          <Row label="From run"><Sel value={R.run} options={runOpts} onChange={(v) => setR("run", v)} /></Row>
          <Row label="Which">
            <Sel value={chosen ? "list" : "in_range"} options={[["in_range", "all inside the x range"], ["list", "chosen below"]]}
              onChange={(v) => setR("levels", v === "list" ? (levels || []).map((l) => l.index) : "in_range")} />
          </Row>
          {chosen ? list : (
            <>
              <Row label="Hide if wider" title="levels with a larger Γ_tot get no marker, for example background levels">
                <Num value={R.max_width} nullable min={0} placeholder="any" onChange={(v) => setR("max_width", v)} width={80} /> keV
              </Row>
              <Row label="Only if" title="the level has a partial width in the exit channel of this panel">
                <Check value={R.decays} label="it decays into this channel" onChange={(v) => setR("decays", v)} />
              </Row>
            </>
          )}
          <Row label="Colour by">
            <Sel value={by} options={[["one", "one colour"], ["jpi", "Jπ"], ["parity", "parity"]]} onChange={(v) => setR("color_by", v)} />
            {by !== "one" && <Check value={R.in_legend} label="in the legend" onChange={(v) => setR("in_legend", v)} />}
          </Row>
          {by === "one" && <Row label="Line colour"><Color value={R.color} allowAuto={false} palette={["#666666", "black", ...meta.palette.slice(0, 4)]} onChange={(v) => setR("color", v)} /></Row>}
          {by === "parity" && <Row label="Colours">{["+", "-"].map((k) => <span key={k} className="jpi">{k === "+" ? "+" : "−"} {swatch(k, meta.marks.parity[k])}</span>)}</Row>}
          {(!chosen || by === "jpi") && jpis.length > 0 && (
            <div className="jpis" role="group" aria-label={chosen ? "Colour of each Jπ" : "Which Jπ are shown"}>
              {jpis.map((l) => {
                const k = jpiKey(l);
                return (
                  <span key={k} className="jpi">
                    {chosen ? jpiText(l) : <Check value={!R.jpi || R.jpi.includes(k)} label={jpiText(l)} onChange={(v) => setR("jpi", switchJpi(R.jpi, k, v, all))} />}
                    {by === "jpi" && swatch(k, jpiColor(l, meta.marks))}
                  </span>
                );
              })}
            </div>
          )}
          <Row label="Line">
            <Cap label="style"><Sel value={R.ls} options={STYLES} onChange={(v) => setR("ls", v)} /></Cap>
            <Cap label="width (pt)"><Num value={R.lw} step={0.25} min={0} onChange={(v) => setR("lw", v)} width={55} /></Cap>
            <Cap label="opacity (0 to 1)"><Num value={R.alpha} step={0.05} min={0} max={1} onChange={(v) => setR("alpha", v)} width={55} /></Cap></Row>
          {solid && (
            <Row label="Line goes">
              <Check value={R.wall_line} label="up the wall" onChange={(v) => setR("wall_line", v)} />
              <Check value={R.surface_line} label={view === "surface" ? "over the surface" : "over the curves"} onChange={(v) => setR("surface_line", v)} />
            </Row>
          )}
          <Row label="Label">
            <Check value={has("jpi")} label="Jπ" onChange={(v) => setR("label", withPart(R.label, "jpi", v))} />
            <Check value={has("E")} label="E_x" onChange={(v) => setR("label", withPart(R.label, "E", v))} />
            <Check value={has("G")} label="Γ" onChange={(v) => setR("label", withPart(R.label, "G", v))} />
            {has("E") && <Cap label="decimals"><Num value={R.label_decimals} step={1} min={0} max={6} clip onChange={(v) => setR("label_decimals", v)} width={48} /></Cap>}
          </Row>
          <Row label="Label colour" title="A: that of its line"><Color value={R.label_color} palette={["#666666", "black"]} onChange={(v) => setR("label_color", v)} /></Row>
          <Row label="Label place">
            <Cap label="position"><Sel value={R.label_pos} options={[["top", "top"], ["bottom", "bottom"]]} onChange={(v) => setR("label_pos", v)} /></Cap>
            <Cap label="direction"><Sel value={R.rotation} options={[[90, "vertical"], [0, "horizontal"]]} onChange={(v) => setR("rotation", v)} /></Cap>
            <Cap label="font size (pt)"><Num value={R.fontsize} step={1} min={4} onChange={(v) => setR("fontsize", v)} width={50} /></Cap>
          </Row>
          <Row label={solid ? "Width lines" : "Width shading"} title={solid ? "thin lines over the surface at E_R ± Γ_tot/2" : "band E_R ± Γ_tot/2"}>
            <Cap label="show"><Check value={R.width_shade} onChange={(v) => setR("width_shade", v)} /></Cap>
            {R.width_shade && !solid && <Cap label="opacity (0 to 1)"><Num value={R.shade_alpha} step={0.05} min={0} max={1} onChange={(v) => setR("shade_alpha", v)} width={55} /></Cap>}</Row>
          {!chosen && (
            <>
              <Row label="Single levels" title="colour, line, label and place of the label for one level alone">
                <button className="link" aria-expanded={single} onClick={() => setSingle(!single)}>{single ? "hide the list" : `change one level${styled ? ` (${styled} changed)` : ""}`}</button>
              </Row>
              {single && list}
            </>
          )}
        </>
      )}
    </>
  );
}
