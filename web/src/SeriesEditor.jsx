// One series of a panel: collapsed summary row plus an editor for its style and source.
import { useState } from "react";
import { energyTag, isTest, nameBesideEnergy, setOf } from "./layout.js";
import { Check, Color, Num, Row, Sel, Text } from "./ui.jsx";

const KINDS = [["data", "data points"], ["fit", "fit curve (.out)"], ["extrap", "extrapolation (.extrap)"], ["band", "uncertainty band"]];
const LS = [["-", "solid"], ["--", "dashed"], [":", "dotted"], ["-.", "dash-dot"], ["None", "none"]];
const MARKERS = [["o", "● circle"], ["s", "■ square"], ["^", "▲ triangle up"], ["v", "▼ triangle down"],
  ["D", "◆ diamond"], ["p", "⬟ pentagon"], ["h", "⬢ hexagon"], ["*", "✱ star"], ["X", "✖ x"], ["P", "✚ plus"],
  ["<", "◀ left"], [">", "▶ right"], ["None", "none"]];

export function seriesSource(s, segs) {
  const g = setOf(s, segs);
  if (isTest(s)) return g ? g.label : `test segment ${s.test}`;
  return g ? `#${g.order} ${g.label}` : `segment ${s.segment}`;
}

export default function SeriesEditor({ s, i, n, meta, runs, segs, onChange, onMove, onRemove, onDuplicate }) {
  const [open, setOpen] = useState(false);
  const set = (k, v) => onChange({ ...s, [k]: v });
  const info = segs?.[s.run];
  const isLine = s.kind !== "data", energy = energyTag(setOf(s, segs));
  const runLabel = runs.find((r) => r.id === s.run)?.label || s.run;
  return (
    <div className={"series" + (open ? " open" : "")}>
      <div className="series-head">
        <span className="dot" style={{ background: s.color || "#999", borderRadius: s.kind === "data" ? "50%" : 2 }} />
        <span className={"tag k-" + s.kind}>{s.kind}</span>
        <button className="series-label" aria-expanded={open} onClick={() => setOpen(!open)} title={seriesSource(s, segs)}>
          {nameBesideEnergy(s.label, energy) || <i className="dim">(no legend entry) {seriesSource(s, segs)}</i>}
        </button>
        {energy && <span className="tag energy" title="energy of this angular distribution in the lab">{energy}</span>}
        <span className="series-actions">
          <button className="icon" disabled={i === 0} onClick={() => onMove(-1)} title="move up" aria-label="move up">↑</button>
          <button className="icon" disabled={i === n - 1} onClick={() => onMove(1)} title="move down" aria-label="move down">↓</button>
          <button className="icon" onClick={onDuplicate} title="duplicate" aria-label="duplicate">⧉</button>
          <button className="icon" onClick={() => setOpen(!open)} title="edit" aria-label="edit">✎</button>
          <button className="icon danger" onClick={onRemove} title="remove" aria-label="remove">✕</button>
        </span>
      </div>
      {open && (
        <div className="series-body">
          <Row label="Run"><span className="dim">{runLabel}</span></Row>
          <Row label="Kind"><Sel value={s.kind} options={KINDS} onChange={(v) => set("kind", v)} /></Row>
          {isTest(s) ? (
            <Row label="Test segment">
              <Sel value={s.test} width="18em" onChange={(v) => set("test", v)}
                options={(info?.extrap || []).map((t) => [t.index, t.label])} />
            </Row>
          ) : (
            <Row label="Segment">
              <Sel value={s.segment} width="18em"
                onChange={(v) => onChange({ ...s, segment: v, segment_key: info.segments.find((g) => g.order === v)?.segment_key })}
                options={(info?.segments || [{ order: s.segment, label: "" }]).map((g) => [g.order, `#${g.order} ${g.channel || ""} ${g.label}`])} />
            </Row>
          )}
          {s.kind === "band" && info?.extrap?.length > 0 && (
            <Row label="Band source">
              <Sel value={s.test == null ? "seg" : "test"} onChange={(v) => set("test", v === "seg" ? null : info.extrap[0].index)}
                options={[["seg", "data segment (.out.band)"], ["test", "test segment (.extrap.band)"]]} />
            </Row>
          )}
          <Row label="Legend label">
            <Text live={400} value={s.label || ""} onChange={(v) => set("label", v || null)} width="18em" placeholder="empty = not in legend" />
          </Row>
          <Row label="In legend"><Check value={s.in_legend} onChange={(v) => set("in_legend", v)} /></Row>
          <Row label="Colour"><Color value={s.color} palette={meta.palette} onChange={(v) => set("color", v)} /></Row>
          <Row label="Opacity"><Num value={s.alpha} step={0.05} min={0} max={1} onChange={(v) => set("alpha", v)} /></Row>
          {s.kind === "data" && (
            <>
              <Row label="Marker"><Sel value={s.marker} options={MARKERS} onChange={(v) => set("marker", v)} /></Row>
              <Row label="Marker size"><Num value={s.ms} step={0.5} min={0} onChange={(v) => set("ms", v)} /></Row>
              <Row label="Edge colour"><Color value={s.mec} palette={["black", "#ffffff"]} onChange={(v) => set("mec", v)} /></Row>
              <Row label="Edge width"><Num value={s.mew} step={0.1} min={0} onChange={(v) => set("mew", v)} /></Row>
              <Row label="Hollow"><Check value={s.mfc === "none"} onChange={(v) => set("mfc", v ? "none" : null)} /></Row>
              <Row label="Error bars"><Check value={s.errorbars} onChange={(v) => set("errorbars", v)} /></Row>
              {s.errorbars && (
                <>
                  <Row label="Cap size"><Num value={s.capsize} step={0.5} min={0} onChange={(v) => set("capsize", v)} /></Row>
                  <Row label="Bar width"><Num value={s.elinewidth} step={0.1} min={0} onChange={(v) => set("elinewidth", v)} /></Row>
                  <Row label="Bar colour"><Color value={s.ecolor} palette={["black", "#888888"]} onChange={(v) => set("ecolor", v)} /></Row>
                </>
              )}
            </>
          )}
          {isLine && (
            <>
              <Row label="Line style"><Sel value={s.ls} options={LS.slice(0, 4)} onChange={(v) => set("ls", v)} /></Row>
              <Row label="Line width"><Num value={s.lw} step={0.25} min={0} onChange={(v) => set("lw", v)} /></Row>
            </>
          )}
          {s.kind === "band" && (
            <>
              <Row label="Band opacity"><Num value={s.band_alpha} step={0.05} min={0} max={1} onChange={(v) => set("band_alpha", v)} /></Row>
              <Row label="Central line"><Check value={s.band_line} onChange={(v) => set("band_line", v)} /></Row>
            </>
          )}
          <Row label="Z-order"><Num value={s.zorder} nullable placeholder="auto" onChange={(v) => set("zorder", v)} /></Row>
        </div>
      )}
    </div>
  );
}
