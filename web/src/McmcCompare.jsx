// The Compare view of the MCMC tab: chains beside each other, a chain beside the normal fit, and the scores of their models.
import { downloadText } from "./api.js";
import { ErrorBox, fmt } from "./ui.jsx";
import { Interval, McmcPicture, NoneChosen, Said, UNIT, csv, fileName, useAnswer } from "./McmcViews.jsx";

const Swatch = ({ color }) => <span className="swatch" style={{ background: color }} aria-hidden="true" />;
const signed = (v, d = 1) => {
  if (v == null) return "–";
  const size = Math.abs(v).toFixed(d);
  return Number(size) === 0 ? size : (v < 0 ? "−" : "+") + size;           // no sign for a rounded zero
};
const unit = (u) => UNIT[u] || u;
const Download = ({ rows, name }) => <button className="btn" onClick={() => downloadText(csv(rows()), `${name}.csv`, "text/csv")}>Download CSV</button>;

function Shared({ data, name }) {
  const [first, ...others] = data.chains;
  const rows = () => [["parameter", "unit", ...data.chains.flatMap((c) => [`${c.label}: median`, "68 % from", "68 % to"]), ...others.flatMap((c) => [`shift of ${c.label}`, `R-hat with ${c.label}`]), ...data.chains.map((c) => `verdict of ${c.label}`)],
    ...data.shared.map((r) => [r.label, r.unit, ...r.values.flatMap((v) => (v ? [v.median, v.lo68, v.hi68] : ["", "", ""])), ...r.values.slice(1).flatMap((v) => (v ? [v.shift, v.rhat] : ["", ""])), ...data.chains.map((c) => c.verdict)])];
  if (!others.length) return null;
  if (!data.shared.length) return (
    <section className="slab"><h2>The same parameters</h2><p>These chains have no parameter in common. Parameters match by J<sup>π</sup>, energy (within 0.5 MeV), pair, ℓ and s,
      so both chains need a deck that fits them. The File section on the left shows the deck. Without decks they match by number, but only if all levels and channels agree.</p></section>);
  return (
    <section className="slab">
      <h2>The same parameters</h2>
      <p className="dim">Shift: how far the median lies from that of {first.label}, in units of the half width of the 68 % intervals. R-hat of both chains together: above 1.01 they do not show the same posterior.</p>
      <div className="tbl-bar">{data.chains.map((c) => <span key={c.id}><Swatch color={c.color} />{c.label} <Said verdict={c.verdict} /></span>)}<Download rows={rows} name={fileName(name, "compared")} /></div>
      <table className="tbl small sticky">
        <thead><tr><th>Parameter</th>{data.chains.map((c) => <th key={c.id}><Swatch color={c.color} />{c.label}</th>)}<th>Unit</th>
          {others.map((c) => [<th key={c.id + "s"}>Shift{others.length > 1 ? ` of ${c.label}` : ""}</th>, <th key={c.id + "r"}>R-hat of both</th>])}</tr></thead>
        <tbody>{data.shared.map((r) => (
          <tr key={r.index}><td>{r.label}</td>
            {r.values.map((v, k) => <td key={k}>{!v ? "–" : v.upper95 != null ? <>&lt; {fmt(v.upper95, 3)}</> : <Interval mid={v.median} lo={v.lo68} hi={v.hi68} />}</td>)}<td>{unit(r.unit)}</td>
            {r.values.slice(1).map((v, k) => [<td key={k + "s"} className={v?.shift != null && Math.abs(v.shift) > 1 ? "care" : ""}>{signed(v?.shift)}</td>,
              <td key={k + "r"} className={v?.rhat > 1.05 ? "flag" : v?.rhat > 1.01 ? "care" : ""}>{v?.rhat == null ? "–" : v.rhat.toFixed(3)}</td>])}</tr>))}</tbody>
      </table>
    </section>
  );
}

function Fit({ fit, chain, name }) {
  const some = [...new Set(fit.rows.map((r) => r.note).filter(Boolean))];
  const rows = () => [["parameter", "unit", "MCMC median", "68 % from", "68 % to", "normal fit", "error of the fit", "share of the posterior below the fit", "note", "verdict"],
    ...fit.rows.map((r) => [r.label, r.unit, r.median, r.lo68, r.hi68, r.value, r.error, r.place, r.note, chain.verdict])];
  return (
    <section className="slab">
      <h2>MCMC and the normal fit of {fit.label}</h2>
      {fit.notes.map((n) => <p key={n}>{n}</p>)}
      {fit.rows.length > 0 && <>
        <p className="dim">The values of the fit come from param.sav. A fit inside the posterior has a share between 16 and 84 % about two times in three.</p>
        {some.length > 0 && <ul className="warnlist">{some.map((n) => <li key={n}>{n} <span className="dim">({fit.rows.filter((r) => r.note === n).length} of {fit.rows.length})</span></li>)}</ul>}
        <div className="tbl-bar"><Said verdict={chain.verdict} /><Download rows={rows} name={fileName(name, "and_fit")} /></div>
        <table className="tbl small sticky">
          <thead><tr><th>Parameter</th><th>MCMC</th><th>Normal fit</th><th>Error of the fit</th><th>Unit</th><th>Posterior below the fit</th></tr></thead>
          <tbody>{fit.rows.map((r) => (
            <tr key={r.index}><td>{r.label}</td><td>{r.upper95 != null ? <>&lt; {fmt(r.upper95, 3)}</> : <Interval mid={r.median} lo={r.lo68} hi={r.hi68} />}</td>
              <td>{fmt(r.value, 4)}</td><td className={r.error > Math.abs(r.value) ? "flag" : ""}>{r.error == null ? "–" : fmt(r.error, 2)}</td><td>{unit(r.unit)}</td>
              <td className={r.place < 0.025 || r.place > 0.975 ? "flag" : r.place < 0.16 || r.place > 0.84 ? "care" : ""}>{(100 * r.place).toFixed(r.place > 0 && r.place < 0.01 ? 1 : 0)} %</td></tr>))}</tbody>
        </table>
      </>}
    </section>
  );
}

const SCORES = [["aic", "AIC"], ["bic", "BIC"], ["dic", "DIC"]];
function Scores({ data, name }) {
  const v = (x) => (x == null ? "–" : x.toFixed(1));
  const rows = () => [["chain", "free parameters", "data points", "best chi2", ...SCORES.map(([, l]) => `${l} (approximate)`), ...(data.same_data ? SCORES.map(([, l]) => `difference in ${l}`) : []), "verdict"],
    ...data.scores.map((s) => [s.label, s.k, s.n, s.chi2, ...SCORES.map(([k]) => s[k]), ...(data.same_data ? SCORES.map(([k]) => s.delta?.[k]) : []), s.verdict])];
  return (
    <section className="slab">
      <h2>Scores of the models, approximate</h2>
      <p className="dim">Lower is better. AIC and BIC add a price for every parameter to the best χ²; DIC uses the mean χ² of the samples. They suppose posteriors close to a Gaussian and a chain that has converged.</p>
      {data.notes.map((n) => <p key={n}>{n}</p>)}
      <div className="tbl-bar"><Download rows={rows} name={fileName(name, "scores")} /></div>
      <table className="tbl small">
        <thead><tr><th>Chain</th><th>Verdict</th><th>Free parameters</th><th>Data points</th><th>Best χ²</th>{SCORES.map(([k, l]) => <th key={k}>{l}</th>)}{data.same_data && SCORES.map(([k, l]) => <th key={k}>Δ{l}</th>)}</tr></thead>
        <tbody>{data.scores.map((s, i) => (
          <tr key={s.id}><td><Swatch color={data.chains[i].color} />{s.label}</td><td><Said verdict={s.verdict} /></td><td>{s.k ?? data.chains[i].n_params}</td><td>{s.n ?? "–"}</td><td>{v(s.chi2)}</td>
            {SCORES.map(([k]) => <td key={k}>{v(s[k])}</td>)}{data.same_data && SCORES.map(([k]) => <td key={k}>{s.delta?.[k] == null ? "–" : signed(s.delta[k])}</td>)}</tr>))}</tbody>
      </table>
    </section>
  );
}

export default function McmcCompare({ chain, specs, fit, chosen, opts, fig, onDrawn, dpi, stamp }) {
  const body = { chains: specs, fit, opts: { unit: opts.unit, tails: opts.tails } };
  const { data: got, error, busy } = useAnswer("/api/mcmc/compare", body, { stamp });
  // the colours are those of the figure; a new one needs no new comparison
  const data = got && { ...got, chains: got.chains.map((c, k) => ({ ...c, color: opts.parts?.[`chain${k + 1}`]?.color || c.color })) };
  const alone = specs.length === 1;
  return (
    <>
      {alone && !fit && <p className="slab">Tick another chain on the left, or choose the run of a normal fit.</p>}
      {chosen.length ? <McmcPicture view="compare" chains={specs} params={chosen} fig={fig} onDrawn={onDrawn} fit={fit} dpi={dpi} stamp={stamp} name={fileName(chain.label, "compared")} /> : <NoneChosen />}
      <div className="slabs under">
        <ErrorBox error={error} />
        {busy && !data && <p className="slab dim" role="status">Comparing…</p>}
        {data && <>
          <Shared data={data} name={chain.label} />
          {data.fit && <Fit fit={data.fit} chain={data.chains[0]} name={chain.label} />}
          <Scores data={data} name={chain.label} />
        </>}
      </div>
    </>
  );
}
