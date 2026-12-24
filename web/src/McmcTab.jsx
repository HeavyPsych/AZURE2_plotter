// The MCMC tab: chains made by AZURE2 (samples.mcmc) or BRICK, what they say, and whether they can be trusted.
import { useCallback, useEffect, useState } from "react";
import { getJSON, postJSON, sendJSON } from "./api.js";
import { useLocalStorage, usePoll } from "./hooks.js";
import { Btn, Cap, Check, ErrorBox, Num, Row, Section, Sel, Text } from "./ui.jsx";
import ScrollPane from "./ScrollPane.jsx";
import McmcCompare from "./McmcCompare.jsx";
import { Correlations, Likelihood, Overview, ParamPicker, Posteriors, Traces, api } from "./McmcViews.jsx";

const VIEWS = [["overview", "Overview"], ["traces", "Traces"], ["likelihood", "Likelihood"], ["posteriors", "Posteriors"], ["correlations", "Correlations"], ["compare", "Compare"]];
const PICKS = ["traces", "posteriors", "correlations", "compare"];          // the views that draw chosen parameters
const SIGNS = [["size", "sizes only"], ["aligned", "aligned"], ["stored", "as stored"]];
const EMPTY = { chain: null, view: "overview", by: {}, opts: {}, dpi: 300 };
const obj = (v) => (v && typeof v === "object" && !Array.isArray(v) ? v : {});
const MOST = 6;                          // chains in one comparison, as in mcmc_api.py
const FEWEST = 10;                     // steps that must stay, as in azplot/chain_stats.py

const megabytes = (n) => (n == null ? "" : n >= 1e6 ? `${Math.round(n / 1e6).toLocaleString("en")} MB` : `${Math.max(1, Math.round(n / 1e3))} kB`);

// Names, notes and best sample of the open chain; null while they belong to another chain, or to the file as it was before.
function useInfo(chain, turn) {
  const key = chain?.state === "ready" ? `${chain.id} ${chain.stamp} ${chain.deck} ${turn}` : null;
  const [got, setGot] = useState({ key: null, id: null, data: null, error: null });
  useEffect(() => {
    if (!key) return undefined;
    const c = new AbortController();
    getJSON(api(chain.id, "info"), { signal: c.signal }).then((data) => setGot({ key, id: chain.id, stamp: chain.stamp, data, error: null }))
      .catch((error) => { if (!c.signal.aborted) setGot({ key, id: chain.id, stamp: chain.stamp, data: null, error }); });
    return () => c.abort();
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const mine = key && got.id === chain.id && got.stamp === chain.stamp;           // a new name does not empty the page
  return { info: mine ? got.data : null, error: got.key === key ? got.error : null };
}

function Chains({ chains, chain, onPick, onAdd }) {
  const [path, setPath] = useState("");
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const add = async () => {
    setBusy(true); setErr(null);
    try { onAdd(await postJSON("/api/mcmc/chains", { path })); setPath(""); setAdding(false); } catch (e) { setErr(e); }
    setBusy(false);
  };
  return (
    <>
      <ul className="picks">{chains.map((c) => (
        <li className="pick" key={c.id}>
          <label className="check" title={c.path}><input type="radio" name="mcmc-chain" checked={c.id === chain?.id} onChange={() => onPick(c.id)} /><span className="run-name">{c.label}</span></label>
          {c.changed ? <span className="tag warn">file changed</span> : <span className="dim phys">{megabytes(c.size)}</span>}
        </li>))}</ul>
      {!adding && <button className="link" onClick={() => setAdding(true)}>Add a file</button>}
      {adding && (
        <div className="pick-style">
          <input type="text" autoFocus value={path} placeholder="/path/to/samples.mcmc" aria-label="Path of a file of samples" onChange={(e) => setPath(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && path.trim()) add(); if (e.key === "Escape") setAdding(false); }} />
          <span className="dim">samples.mcmc or its folder, a posterior_samples file of BRICK, or an emcee .h5 file. It is only read.</span>
          <span className="btns"><Btn kind="primary" busy={busy} disabled={!path.trim()} onClick={add}>Add</Btn><Btn onClick={() => { setAdding(false); setErr(null); }}>Cancel</Btn></span>
          <ErrorBox error={err} onClose={() => setErr(null)} />
        </div>
      )}
    </>
  );
}

export default function McmcTab({ meta, runs }) {
  const [saved, setSaved] = useLocalStorage("azplot.mcmc", EMPTY);
  const st = { ...EMPTY, ...obj(saved) };
  const set = useCallback((patch) => setSaved((s) => { const c = { ...EMPTY, ...obj(s) }; return { ...c, ...(typeof patch === "function" ? patch(c) : patch) }; }), [setSaved]);
  const [chains, setChains] = useState(null);
  const [err, setErr] = useState(null);
  const [turn, setTurn] = useState(0);                // the names were changed
  const [dropped, setDropped] = useState(null);       // its copy was deleted: do not make another until asked
  const load = useCallback(() => getJSON("/api/mcmc/chains").then((c) => { setChains(c); return c; }).catch((e) => { setErr(e); }), []);
  const reading = !!chains?.some((c) => c.state === "reading");
  usePoll(load, reading ? 700 : 15000, true, [reading]);

  const chain = chains?.find((c) => c.id === st.chain) || chains?.[0];
  const open = useCallback((id) => { setDropped(null); return postJSON(api(id, "open"), {}).then(load).catch(setErr); }, [load]);
  const closed = chain?.state === "closed";
  useEffect(() => { if (closed && chain.id !== dropped) open(chain.id); }, [chain?.id, closed, dropped, open]); // eslint-disable-line react-hooks/exhaustive-deps
  const act = async (f) => { setErr(null); try { await f(); } catch (e) { setErr(e); } };
  const { info, error: infoErr } = useInfo(chain, turn);
  // the chains to compare with this one; one that is not open yet is opened
  const comparing = st.view === "compare";
  const others = chains && chain ? chains.filter((c) => c.id !== chain.id && Array.isArray(st.with) && st.with.includes(c.id)).slice(0, MOST - 1) : [];
  const toOpen = comparing ? others.filter((c) => c.state === "closed").map((c) => c.id).join(" ") : "";
  useEffect(() => { if (toOpen) toOpen.split(" ").forEach((id) => postJSON(api(id, "open"), {}).then(load).catch(setErr)); }, [toOpen, load]);
  const patch = (what) => act(async () => { await sendJSON(`/api/mcmc/chains/${chain.id}`, what, "PATCH"); await load(); setTurn((t) => t + 1); });

  if (!chains) return <div className="page">{err ? <ErrorBox error={err} /> : <p className="hint">Looking for chains…</p>}</div>;

  // chains are read one at a time: this one may have to wait for another
  const before = chain?.state === "reading" && !chain.done ? chains.find((c) => c.id !== chain.id && c.state === "reading" && c.done > 0) : null;
  const view = VIEWS.some(([k]) => k === st.view) ? st.view : "overview";
  const own = obj(obj(st.by)[chain?.id]);
  const put = (what) => set((c) => ({ by: { ...obj(c.by), [chain.id]: { ...obj(obj(c.by)[chain.id]), ...what } } }));
  const opts = { ...meta.defaults.mcmc, ...obj(st.opts) };
  const opt = (k, v) => set((c) => ({ opts: { ...obj(c.opts), [k]: v } }));
  const most = info ? Math.max(0, info.n_steps - FEWEST) : 0;
  const burn = info ? Math.min(most, Math.max(0, Math.round(Number.isFinite(own.burn) ? own.burn : info.suggested_burn))) : 0;
  const tied = view === "correlations", ofSigns = tied ? "tiedSigns" : "signs";       // relative signs matter for a correlation: it has its own choice
  const signs = view === "compare" ? "size" : SIGNS.some(([k]) => k === own[ofSigns]) ? own[ofSigns] : tied ? "aligned" : "size";
  const waiting = others.filter((c) => c.state !== "ready");
  const fit = own.fit === undefined ? chain?.run || null : (runs || []).some((r) => r.id === own.fit) ? own.fit : null;
  const specs = [{ id: chain?.id, burn, signs: "size" }, ...others.filter((c) => c.state === "ready").map((c) => ({ id: c.id, burn: obj(obj(st.by)[c.id]).burn ?? "suggested", clip: true, signs: "size" }))];
  const chosen = info ? (Array.isArray(own.params) ? own.params.filter((i) => i < info.n_params) : info.params.slice(0, 3).map((p) => p.index)) : [];
  const stamp = info ? chain.stamp + info.params.map((p) => p.label).join() : "";
  const spec = chain && { id: chain.id, burn, signs };
  const common = { chain, info, spec, chosen, opts, dpi: st.dpi, stamp };
  const num = (k, props) => <Num value={opts[k]} clip width={56} onChange={(v) => opt(k, v)} {...props} />;

  return (
    <div className="latex-tab spectrum-tab mcmc-tab">
      <ScrollPane as="aside" className="left">
        <Section title="Chains">
          {!chains.length && <p className="hint">No chain was found. A run of the Runs tab whose folder has a samples.mcmc appears here by itself.</p>}
          <Chains chains={chains} chain={chain} onPick={(id) => set({ chain: id })} onAdd={(c) => load().then(() => set({ chain: c.id }))} />
          <ErrorBox error={err || infoErr} onClose={err ? () => setErr(null) : undefined} />
        </Section>
        {chain && info && (
          <>
            <Section title="Samples">
              <Row label="Leave out" title="the steps at the start, before the walkers settled">
                <Num value={burn} clip min={0} max={most} step={100} width={76} onChange={(v) => put({ burn: Math.round(v) })} /> of {info.n_steps.toLocaleString("en")} steps</Row>
              {burn !== info.suggested_burn && <Row label=""><button className="link" onClick={() => put({ burn: null })}>Use the suggested {info.suggested_burn.toLocaleString("en")}</button></Row>}
              {view !== "compare" && <Row label="Signs of widths" title="Turning round every width of a level changes no cross section, so half of the signs carry no information. Aligned turns whole levels to match the best sample. The level in which external capture ends is not turned: the sign of its ANC counts.">
                <Sel value={signs} options={SIGNS} onChange={(v) => put({ [ofSigns]: v })} /></Row>}
              <Row label="Unit of widths"><Sel value={opts.unit} options={[["auto", "automatic"], "eV", "keV", "MeV"]} onChange={(v) => opt("unit", v)} /></Row>
            </Section>
            {view === "compare" && <Section title="Compare with">
              {chains.length > 1 && <ul className="picks">{chains.filter((c) => c.id !== chain.id).map((c) => {
                const on = others.some((q) => q.id === c.id);
                return <li key={c.id}><Check value={on} disabled={!on && others.length >= MOST - 1} label={c.label} title={c.path}
                  onChange={(v) => set((s) => ({ with: v ? [...(Array.isArray(s.with) ? s.with : []), c.id] : s.with.filter((i) => i !== c.id) }))} /></li>; })}</ul>}
              <Row label="Normal fit of" title="the run whose param.sav is shown beside the posterior"><Sel value={fit || ""} options={[["", "none"], ...(runs || []).map((r) => [r.id, r.label || r.id])]} onChange={(v) => put({ fit: v || null })} /></Row>
              <p className="dim">Widths are compared by their size.</p>
            </Section>}
            {["posteriors", "compare"].includes(view) && <Section title={view === "compare" ? "Figure of the posteriors" : "Posteriors"}>
              <Row label="Draw as"><Sel value={opts.shape} options={[["hist", "histogram"], ["curve", "smooth curve"]]} onChange={(v) => opt("shape", v)} />
                {opts.shape === "hist" && <Cap label="bins">{num("bins", { min: 5, max: 400, step: 5 })}</Cap>}</Row>
              {view === "posteriors" && <Row label="Shaded"><Sel value={opts.interval} options={[[0.68, "68 % interval"], [0.95, "95 % interval"]]} onChange={(v) => opt("interval", v)} /></Row>}
              <Row label="Intervals" title="Equal tails leave the same share of the samples on both sides. The shortest interval follows the peak of a lopsided posterior.">
                <Sel value={opts.tails} options={[["equal", "equal tails"], ["shortest", "shortest"]]} onChange={(v) => opt("tails", v)} /></Row>
              <div className="stack">
                {(view === "compare" ? fit : chain.run) && <Check value={opts.fit} onChange={(v) => opt("fit", v)} label="Draw the value of the normal fit" />}
                {view === "posteriors" && info.priors.state === "known" && <Check value={opts.prior} onChange={(v) => opt("prior", v)} label="Draw the priors" />}
                {view === "posteriors" && info.params.some((p) => p.l != null) && <Check value={opts.wigner} onChange={(v) => opt("wigner", v)} label="Draw the Wigner limits" />}
              </div>
            </Section>}
            {tied && <Section title="Matrix">
              <Row label="Show"><Sel value={opts.how} options={[["correlation", "correlation"], ["rank", "rank correlation"], ["covariance", "covariance"]]} onChange={(v) => opt("how", v)} /></Row>
              <Row label="Order"><Sel value={opts.order} options={[["strongest", "strongest first"], ["file", "as in the file"]]} onChange={(v) => opt("order", v)} /></Row>
              <Row label="Of"><Sel value={!!own.only} options={[[false, "all parameters"], [true, "the chosen ones"]]} onChange={(v) => put({ only: v })} /></Row>
            </Section>}
            {PICKS.includes(view) && <Section title={`Parameters (${chosen.length} of ${info.n_params})`}
              right={<span className="mini"><button className="link" onClick={() => put({ params: [] })}>None</button></span>}>
              <ParamPicker params={info.params} chosen={chosen} onChange={(list) => put({ params: list })} /></Section>}
            {view !== "overview" && <Section title="Figure" open={false}>
              <Row label="Title"><Text value={opts.title} live={400} width="100%" placeholder="none" onChange={(v) => opt("title", v)} /></Row>
              <Row label="Size (in)"><Cap label="width">{num("width_in", { min: 2, max: 30, step: 0.5 })}</Cap>
                <Cap label="height">{num("height_in", { min: 1.5, max: 60, step: 0.5, nullable: true, placeholder: "auto" })}</Cap>
                {["traces", "posteriors", "compare"].includes(view) && <Cap label="columns">{num("ncols", { min: 1, max: 12, step: 1, nullable: true, placeholder: "auto" })}</Cap>}</Row>
              <Row label="Text (pt)"><Cap label="numbers">{num("tick_size", { min: 4, max: 40, step: 1, width: 50 })}</Cap><Cap label="axis titles">{num("label_size", { min: 4, max: 40, step: 1, width: 50 })}</Cap>
                <Cap label="legend">{num("legend_size", { min: 4, max: 40, step: 1, width: 50 })}</Cap></Row>
              <Row label="DPI of a PNG"><Num value={st.dpi} clip min={20} max={1200} step={50} onChange={(v) => set({ dpi: v })} /></Row>
              <div className="stack">
                <Check value={opts.mark} onChange={(v) => opt("mark", v)} label="Mark figures of a chain that cannot be used yet" title="a small “not converged” in the corner" />
                <Check value={opts.transparent} onChange={(v) => opt("transparent", v)} label="Transparent background" />
              </div>
              <button className="link" onClick={() => set((c) => ({ opts: { unit: obj(c.opts).unit || "auto" }, dpi: 300 }))}>Reset to defaults</button>
            </Section>}
          </>
        )}
        {chain && (
          <Section title="File" open={false}>
            <Row label="Name"><Text value={chain.label} width="100%" onChange={(v) => patch({ label: v })} /></Row>
            <Row label="Deck" title="The .azr file that the chain was made with. It gives the pair, l and s of the channels."><Text value={chain.deck} width="100%" placeholder="/path/to/deck.azr" onChange={(v) => patch({ deck: v })} /></Row>
            <p className="dim path">{chain.path}</p>
            {chain.copy_size > 0 && <p className="dim">The compact copy, which makes it open fast, takes {megabytes(chain.copy_size)}.{" "}
              <button className="link" onClick={() => act(async () => { await sendJSON(api(chain.id, "copy"), {}, "DELETE"); setDropped(chain.id); await load(); })}>Delete the copy</button></p>}
            {!chain.run && <button className="link" onClick={() => act(async () => { await sendJSON(`/api/mcmc/chains/${chain.id}`, {}, "DELETE"); await load(); })}>Take it off this list</button>}
          </Section>
        )}
      </ScrollPane>
      <ScrollPane as="section" className="center">
        <div className="toolbar slab"><span className="seg">{VIEWS.map(([k, l]) => (
          <button key={k} className={view === k ? "on" : ""} aria-pressed={view === k} onClick={() => set({ view: k })}>{l}</button>))}</span></div>
        {!chain && <p className="hint slab">Add a chain to begin.</p>}
        {chain?.state === "error" && <div className="slab"><ErrorBox error={chain.error} /><Btn onClick={() => open(chain.id)}>Try again</Btn></div>}
        {closed && dropped === chain.id && <div className="slab"><p>The compact copy is deleted. The chain itself was not touched.</p><Btn onClick={() => open(chain.id)}>Open it again</Btn></div>}
        {chain && (chain.state === "reading" || (closed && dropped !== chain.id)) && (
          <div className="slab reading"><p role="status">{before ? `Waiting until ${before.label} is read (${Math.round(100 * before.done)} %). Chains are read one at a time.`
            : `Reading ${chain.label}, ${megabytes(chain.size)}. This is slow only the first time.`}</p>
            <progress max="1" value={chain.done || 0} aria-label="how much is read" /></div>)}
        {chain?.changed && <p className="slab">The file changed since it was read. <button className="link" onClick={() => open(chain.id)}>Read it again</button></p>}
        {chain?.state === "ready" && !info && !infoErr && <p className="dim slab">Finding the names of the parameters…</p>}
        {info && view === "overview" && <Overview {...common} onRename={(i, v) => patch({ names: { [i]: v } })} />}
        {info && view === "traces" && <Traces {...common} />}
        {info && view === "likelihood" && <Likelihood {...common} />}
        {info && view === "posteriors" && <Posteriors {...common} />}
        {info && view === "compare" && waiting.map((c) => <p key={c.id} className="slab" role="status">{c.state === "error" ? `${c.label} cannot be read: ${c.error}` : `Opening ${c.label}${c.done ? ` (${Math.round(100 * c.done)} %)` : ""}…`}</p>)}
        {info && view === "compare" && <McmcCompare {...common} specs={specs} fit={fit} stamp={stamp + others.map((c) => c.stamp).join()} />}
        {info && tied && <Correlations {...common} only={!!own.only} pair={own.pair} onPair={(p) => put({ pair: p })} />}
      </ScrollPane>
    </div>
  );
}
