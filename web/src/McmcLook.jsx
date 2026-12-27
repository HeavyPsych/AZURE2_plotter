// The panel at the right of the MCMC tab: how its figures look. What can be changed is the list of the server (azplot/chain_look.py),
// which the figures are drawn with. The look is shared by all figures; title and size belong to one kind of figure, axes to one chain.
import { useEffect, useRef, useState } from "react";
import { getJSON, sendJSON } from "./api.js";
import { Btn, Cap, Check, Color, ErrorBox, Num, Row, Section, Sel, Text } from "./ui.jsx";
import { UNIT } from "./McmcViews.jsx";

export const obj = (v) => (v && typeof v === "object" && !Array.isArray(v) ? v : {});
const sorted = (v) => (Array.isArray(v) || !v || typeof v !== "object" ? v : Object.fromEntries(Object.keys(v).sort().map((k) => [k, sorted(v[k])])));
const same = (a, b) => JSON.stringify(sorted(a)) === JSON.stringify(sorted(b));
const without = (o, ...keys) => Object.fromEntries(Object.entries(o).filter(([k]) => !keys.includes(k)));
const NAME_SIZE = { matrix: "names", pair: "axis titles", corner: "axis titles" };        // the size of the names is that of the axis titles there
const LINES = [["-", "solid"], ["--", "dashed"], ["-.", "dash-dotted"], [":", "dotted"]];
const OWN = "\u0000own";                 // no style can have this name
const FRESH = { title: "", width_in: null, height_in: null, ncols: null };

// The settings that the figure of this kind is drawn with. A colour that is not in it does not make it draw again.
export function figureOpts(meta, kind, shared, one, axes) {
  const { parts } = meta.mcmc_look;
  return { ...shared, ...one, axes, parts: Object.fromEntries(Object.entries(obj(shared.parts)).filter(([k]) => parts[k]?.views.includes(kind))) };
}

// the part of the settings that a style keeps: only what differs from the default, as look_of in chain_look.py
function lookOf(meta, opts) {
  const out = {};
  for (const k of meta.mcmc_look.look) {
    const v = k === "parts" ? Object.fromEntries(Object.entries(obj(opts.parts)).filter(([, p]) => Object.keys(obj(p)).length)) : opts[k];
    if (!same(v, meta.defaults.mcmc[k])) out[k] = v;
  }
  return out;
}

function Styles({ meta, opts, style, unsaved, onStyle, setShared }) {
  const [saved, setSaved] = useState([]);
  const [naming, setNaming] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const now = lookOf(meta, opts), ready = meta.mcmc_look.ready, all = [...ready, ...saved];
  const fits = all.filter((s) => same(s.look, now)), current = fits.find((s) => s.name === style) || fits[0];
  const last = saved.find((s) => s.name === style), isSaved = current && saved.includes(current);
  const name = (naming || "").trim();
  const use = (n) => {
    const look = n === OWN ? obj(unsaved) : all.find((s) => s.name === n)?.look;
    if (!look) return;
    setShared((o) => ({ ...without(o, ...meta.mcmc_look.look), ...look }));
    onStyle({ style: n === OWN ? style : n, ...(current ? {} : { unsaved: now }) });         // own settings can be chosen again
  };
  const load = () => getJSON("/api/mcmc/styles").then(setSaved);
  useEffect(() => { load().catch(setErr); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const change = async (f) => {
    setBusy(true); setErr(null);
    try { setSaved(await (await f()).json()); return true; } catch (e) { setErr(e); load().catch(() => {}); return false; } finally { setBusy(false); }       // another window may have changed the list
  };
  const save = async (n) => { if (n && await change(() => sendJSON("/api/mcmc/styles", { name: n, look: now }, "PUT"))) { onStyle({ style: n, unsaved: null }); setNaming(null); } };
  const drop = () => change(() => sendJSON(`/api/mcmc/styles?name=${encodeURIComponent(current.name)}`, {}, "DELETE"));
  const names = (list) => list.map((s) => [s.name, s.name]);
  return (
    <Section title="Style">
      <Row label="Use"><Sel value={current ? current.name : OWN} width="100%" onChange={use}
        options={[...names(ready), ...names(saved), ...(!current || unsaved ? [[OWN, "my settings, not saved"]] : [])]} /></Row>
      {naming == null ? (
        <div className="btns">
          {!current && last && <Btn busy={busy} onClick={() => save(last.name)}>Save in “{last.name}”</Btn>}
          {!isSaved && <Btn onClick={() => { setErr(null); setNaming(""); }}>Save as…</Btn>}
          {isSaved && <button className="link" disabled={busy} onClick={drop}>Delete “{current.name}”</button>}
        </div>
      ) : (
        <div className="pick-style">
          <input type="text" autoFocus value={naming} maxLength={60} placeholder="name of the style" aria-label="Name of the style" onChange={(e) => setNaming(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") save(name); if (e.key === "Escape") setNaming(null); }} />
          <span className="dim">It keeps colours, lines, text sizes and what is shown. Titles, sizes and limits are not in it.</span>
          <span className="btns"><Btn kind="primary" busy={busy} disabled={!name} onClick={() => save(name)}>{saved.some((s) => s.name === name) ? "Replace" : "Save"}</Btn>
            <Btn onClick={() => { setNaming(null); setErr(null); }}>Cancel</Btn></span>
        </div>
      )}
      <ErrorBox error={err} onClose={() => setErr(null)} />
    </Section>
  );
}

// A line of a list that opens to its settings.
function Item({ head, chip, changed, children, name }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="look-item">
      <div className="pick">
        {head}
        {changed && <span className="tag">changed</span>}
        {children && <button className="link" aria-expanded={open} aria-label={`${open ? "Hide" : "Change"} ${name}`} onClick={() => setOpen(!open)}>
          {chip !== undefined && <span className={"swatch" + (chip ? "" : " many")} style={chip ? { background: chip } : undefined} aria-hidden="true" />}{open ? "Hide" : "Change"}</button>}
      </div>
      {open && children && <div className="look-more">{children}</div>}
    </li>
  );
}

function Thing({ meta, id, name, opts, setShared, thick }) {
  const p = meta.mcmc_look.parts[id], own = obj(obj(opts.parts)[id]);
  const get = (k) => own[k] ?? p[k] ?? null;
  const put = (k, v) => setShared((o) => {
    const parts = obj(o.parts), mine = { ...without(obj(parts[id]), k), ...(v == null || v === p[k] ? {} : { [k]: v }) };
    return { ...o, parts: { ...without(parts, id), ...(Object.keys(mine).length ? { [id]: mine } : {}) } };
  });
  const shown = p.switch ? !!opts[p.switch] : get("show") !== false;
  const show = (v) => (p.switch ? setShared((o) => ({ ...o, [p.switch]: v })) : put("show", v));
  const style = Object.keys(own).some((k) => k !== "show"), has = (k) => k in p && (k !== "lw" || thick);
  const more = shown && ["color", "lw", "ls", "alpha"].some(has);
  return (
    <Item name={name} chip={"color" in p ? get("color") : undefined} changed={style}
      head={p.switch || "show" in p ? <Check value={shown} onChange={show} label={name} /> : <span className="grow look-name">{name}</span>}>
      {more && <>
        {has("color") && <Color value={get("color")} allowAuto={p.color == null} palette={meta.palette.map((c) => c.toLowerCase())} onChange={(v) => put("color", v?.toLowerCase())} />}
        {["lw", "ls", "alpha"].some(has) && <span className="look-caps">
          {has("lw") && <Cap label="thickness (pt)"><Num value={own.lw ?? p.lw} clip nullable={p.lw == null} min={0.1} max={20} step={0.2} width={62} placeholder="auto" onChange={(v) => put("lw", v)} /></Cap>}
          {has("ls") && <Cap label="line"><Sel value={get("ls")} options={LINES} onChange={(v) => put("ls", v)} /></Cap>}
          {has("alpha") && <Cap label="opacity (0 to 1)"><Num value={own.alpha ?? p.alpha} clip nullable={p.alpha == null} min={0} max={1} step={0.05} width={62} placeholder="auto" onChange={(v) => put("alpha", v)} /></Cap>}
        </span>}
        {style && <button className="link" onClick={() => setShared((o) => ({ ...o, parts: { ...without(obj(o.parts), id), ...(own.show === undefined ? {} : { [id]: { show: own.show } }) } }))}>Reset</button>}
      </>}
    </Item>
  );
}

function Axis({ a, own, onChange }) {
  const [lo, hi] = own.range || [null, null], f = a.factor || 1;
  const shown = (v) => (v == null ? null : Number((v * f).toPrecision(10)));
  const put = (what) => { const c = { ...own, ...what }; if (!c.label) delete c.label; if (!c.range || c.range.every((v) => v == null)) delete c.range; onChange(c); };
  const end = (i, v) => put({ range: [lo, hi].map((x, k) => (k !== i ? x : v == null ? null : Number((v / f).toPrecision(14)))) });
  const auto = (v) => String(Number(v.toPrecision(4)));
  const name = a.name.replace(/^the (.)/, (_, c) => c.toUpperCase());                       // the server says "the steps" in its sentences
  return (
    <Item name={name} changed={Object.keys(own).length > 0} head={<span className={"grow look-name" + (/^\d/.test(a.key) ? " phys" : "")}>{name}</span>}>
      <Row label="Title"><Text value={own.label} live={400} width="100%" placeholder={a.text} onChange={(v) => put({ label: v })} /></Row>
      {a.lo != null && <Row label="Limits"><Num value={shown(lo)} nullable width={74} placeholder={auto(a.lo)} onChange={(v) => end(0, v)} /> to
        <Num value={shown(hi)} nullable width={74} placeholder={auto(a.hi)} onChange={(v) => end(1, v)} />{a.unit && <span className="dim">{UNIT[a.unit] || a.unit}</span>}</Row>}
      {Object.keys(own).length > 0 && <button className="link" onClick={() => onChange({})}>Automatic again</button>}
    </Item>
  );
}

// kinds: [kind, name] of the figures in this view; drawn: the axes of the figure as it was drawn last; can: what this chain has; names: of the chains compared
export default function McmcLook({ meta, kinds, kind, onKind, opts, setShared, setOne, axes, setAxes, drawn, can, names, dpi, onDpi, style, unsaved, onStyle, reveal }) {
  const { parts, legend, grid } = meta.mcmc_look, d = meta.defaults.mcmc;
  const top = useRef(null);
  useEffect(() => { if (reveal) top.current?.closest(".right").scrollIntoView({ block: "start" }); }, [reveal]);       // in a narrow window it is under the figure
  const opt = (k, v) => setShared((o) => ({ ...o, [k]: v }));
  const num = (k, props) => <Num value={opts[k]} clip width={50} min={4} max={40} step={1} onChange={(v) => opt(k, v)} {...props} />;
  const one = (k, props) => <Num value={opts[k]} clip width={62} onChange={(v) => setOne({ [k]: v })} {...props} />;
  const is = (...k) => k.includes(kind);
  const on = (k) => (parts[k].switch ? !!opts[parts[k].switch] : obj(obj(opts.parts)[k]).show ?? parts[k].show ?? true);
  const curves = opts.shape === "curve", bars = is("posterior", "compare") ? !curves : is("likelihood") ? on("spread") : is("pair", "corner") && on("sides");
  const suits = (k) => (k === "prior" || k === "wigner" || k === "fit" ? can[k] : k === "error" ? can.fit && opts.fit : k === "ideal" ? on("moves") : k === "cells" ? can.cells : k.startsWith("chain") ? +k.slice(5) <= names.length : true);
  const here = Object.keys(parts).filter((k) => parts[k].views.includes(kind) && suits(k));
  const written = legend.includes(kind) && opts.legend ? here.filter((k) => "text" in parts[k] && on(k)) : [];
  const typed = obj(opts.texts);
  const text = (k, v) => setShared((o) => ({ ...o, texts: { ...without(obj(o.texts), k), ...(v.trim() ? { [k]: v } : {}) } }));
  const sized = ["title", "width_in", "height_in", "ncols"].some((k) => !same(opts[k], d[k]));
  return (
    <>
      {kinds.length > 1 && <div className="look-kind"><span className="seg">{kinds.map(([k, l]) => <button key={k} className={k === kind ? "on" : ""} aria-pressed={k === kind} onClick={() => onKind(k)}>{l}</button>)}</span></div>}
      <Styles meta={meta} opts={opts} style={style} unsaved={unsaved} onStyle={onStyle} setShared={setShared} />
      <Section title="Size and title">
        <Row label="Title"><Text value={opts.title} live={400} width="100%" placeholder="none" onChange={(v) => setOne({ title: v })} /></Row>
        <Row label="Size (in)"><Cap label="width">{one("width_in", { min: 2, max: 30, step: 0.5 })}</Cap>
          <Cap label="height">{one("height_in", { min: 1.5, max: 60, step: 0.5, nullable: true, placeholder: "auto" })}</Cap>
          {is("trace", "posterior", "compare") && <Cap label="columns">{one("ncols", { min: 1, max: 12, step: 1, nullable: true, placeholder: "auto" })}</Cap>}</Row>
        <Row label="DPI of a PNG"><Num value={dpi} clip min={20} max={1200} step={50} onChange={onDpi} /></Row>
        <div className="stack">
          <Check value={opts.transparent} onChange={(v) => opt("transparent", v)} label="Transparent background" />
          <Check value={opts.mark} onChange={(v) => opt("mark", v)} label="Mark a chain that cannot be used yet" title="a small “not converged” in the figure" />
        </div>
        {sized && <button className="link" onClick={() => setOne({ ...FRESH, width_in: d.width_in })}>Reset size and title</button>}
      </Section>
      <Section title="Text sizes (pt)">
        <div className="look-caps">
          <Cap label="numbers">{num("tick_size")}</Cap>
          {!is("pair", "corner") && <Cap label={is("matrix") ? "colour bar" : "axis titles"}>{num("label_size")}</Cap>}
          {!is("likelihood") && <Cap label={NAME_SIZE[kind] || "names"} title={NAME_SIZE[kind] ? undefined : "the names above the panels"}>{num("name_size", { nullable: true, placeholder: String(opts.tick_size) })}</Cap>}
          {legend.includes(kind) && <Cap label="legend">{num("legend_size")}</Cap>}
          <Cap label="title" title="the title of the figure">{num("title_size", { nullable: true, placeholder: String(opts.label_size) })}</Cap>
        </div>
      </Section>
      <Section title="What is drawn">
        {is("posterior", "compare") && <Row label="Draw as"><Sel value={opts.shape} options={[["hist", "histogram"], ["curve", "smooth curve"]]} onChange={(v) => opt("shape", v)} /></Row>}
        {bars && <Row label="Bars">{num("bins", { min: 5, max: 400, step: 5, width: 62 })} in a histogram</Row>}
        {is("posterior") && on("interval") && <Row label="Shaded"><Sel value={opts.interval} options={[[0.68, "68 % interval"], [0.95, "95 % interval"]]} onChange={(v) => opt("interval", v)} /></Row>}
        <ul className="look-list">{here.map((k) => (
          <Thing key={k} id={k} meta={meta} opts={opts} setShared={setShared} thick={curves || !["posterior", "compared"].includes(k)} name={k.startsWith("chain") ? names[+k.slice(5) - 1] : parts[k].name} />))}</ul>
        <div className="stack">
          {is("trace", "posterior", "compare") && <Check value={opts.names} onChange={(v) => opt("names", v)} label="Names above the panels" />}
          {is("trace", "likelihood", "pair") && <Check value={opts.notes} onChange={(v) => opt("notes", v)} label="Small explanations above the panels" />}
        </div>
      </Section>
      {grid.includes(kind) && <Section title={legend.includes(kind) ? "Grid and legend" : "Grid"}>
        <Check value={opts.grid} onChange={(v) => opt("grid", v)} label="Grid lines" />
        {opts.grid && <div className="look-more"><Color value={opts.grid_color} allowAuto={false} palette={["#b0b0b0", "#d9d9d9", "#808080", "#000000"]} onChange={(v) => opt("grid_color", v.toLowerCase())} />
          <span className="look-caps"><Cap label="thickness (pt)">{num("grid_lw", { min: 0.1, max: 10, step: 0.2, width: 62 })}</Cap>
            <Cap label="line"><Sel value={opts.grid_style} options={LINES} onChange={(v) => opt("grid_style", v)} /></Cap></span></div>}
        {legend.includes(kind) && <div className="stack"><Check value={opts.legend} onChange={(v) => opt("legend", v)} label="Legend" />
          {opts.legend && <div className="look-more"><span className="look-caps">
            <Cap label="place"><Sel value={opts.legend_place} options={[["auto", "automatic"], ["below", "below"], ["above", "above"], ["right", "at the right"], ["inside", "in a panel"]]} onChange={(v) => opt("legend_place", v)} /></Cap>
            <Cap label="columns">{num("legend_cols", { min: 1, max: 12, nullable: true, placeholder: "auto" })}</Cap>
            <Cap label="frame"><Sel value={opts.legend_frame} options={[["auto", "auto"], ["on", "yes"], ["off", "no"]]} onChange={(v) => opt("legend_frame", v)} /></Cap></span></div>}</div>}
      </Section>}
      <Section title={written.length ? "Texts and axes" : "Axes"}>
        {written.map((k) => <Row key={k} label={parts[k].name}><Text value={typed[k]} live={400} width="100%" placeholder={parts[k].text || `${Math.round(100 * opts.interval)} %`} onChange={(v) => text(k, v)} /></Row>)}
        {drawn.length ? <ul className="look-list">{drawn.map((a) => <Axis key={a.key} a={a} own={obj(axes[a.key])} onChange={(v) => setAxes((all) => ({ ...without(all, a.key), ...(Object.keys(v).length ? { [a.key]: v } : {}) }))} />)}</ul>
          : <p className="dim">Its axes are listed here once the figure is drawn.</p>}
        <p className="dim">Texts can have LaTeX, such as $\Gamma_p$ (keV).</p>
      </Section>
      <span ref={top} />
    </>
  );
}
