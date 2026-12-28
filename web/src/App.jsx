import { useCallback, useEffect, useLayoutEffect, useState } from "react";
import { getJSON, OLD_SERVER } from "./api.js";
import { usePoll, useLocalStorage } from "./hooks.js";
import Atom from "./Atom.jsx";
import RunsTab from "./RunsTab.jsx";
import FigureTab from "./FigureTab.jsx";
import ResultsTab from "./ResultsTab.jsx";
import SpectrumTab from "./SpectrumTab.jsx";
import McmcTab from "./McmcTab.jsx";
import LatexTab from "./LatexTab.jsx";
import AboutTab from "./AboutTab.jsx";
import Reaction from "./Reaction.jsx";
import { useScheme } from "./LevelScheme.jsx";
import { ErrorBoundary, ErrorBox, fmt } from "./ui.jsx";

const TABS = [["runs", "Runs"], ["figure", "Figure"], ["results", "Results"], ["spectrum", "Spectrum"], ["mcmc", "MCMC"], ["latex", "LaTeX"], ["about", "About"]];
const TONES = [["dark", "Dark"], ["light", "Light"]];      // the two sets of colours in brutalist.css
// what each tab restores from localStorage (cleared by its error boundary's Reset)
const SAVED = {
  runs: ["azplot.runsSel"],
  figure: ["azplot.layout", "azplot.sel", "azplot.layName", "azplot.previewDpi", "azplot.fit", "azplot.export", "azplot.addSort", "azplot.renderer"],
  results: ["azplot.resultsRun", "azplot.resultsView", "azplot.levelUnit", "azplot.levelSort", "azplot.compareLevelSort"],
  spectrum: ["azplot.spectrum"],
  mcmc: ["azplot.mcmc"],
  latex: ["azplot.latexRun", "azplot.latexTable", "azplot.latexOpts"],
};

export default function App() {
  const [savedTab, setTabState] = useLocalStorage("azplot.tab", "runs");
  const tab = TABS.some(([k]) => k === savedTab) ? savedTab : "runs";
  const setTab = useCallback((t) => { setTabState(t); window.history.replaceState(null, "", "#" + t); }, [setTabState]);
  useEffect(() => {
    const fromHash = () => {
      const h = window.location.hash.slice(1);
      if (TABS.some(([k]) => k === h)) setTabState(h);
    };
    fromHash();
    window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, [setTabState]);
  const [savedTone, setTone] = useLocalStorage("azplot.look", "dark");
  const tone = ["light", "paper"].includes(savedTone) ? "light" : "dark";      // paper: the light look before this one
  useLayoutEffect(() => { document.documentElement.dataset.tone = tone; }, [tone]);
  const [meta, setMeta] = useState(null);
  const [runs, setRuns] = useState([]);
  const [loaded, setLoaded] = useState(false);   // the run list has been read once
  const [error, setError] = useState(null);
  const [online, setOnline] = useState(true);
  const [runsErr, setRunsErr] = useState(null);
  const [resets, setResets] = useState(0);   // bump to remount a tab after its saved state was cleared

  const [pid, setPid] = useState(null);
  // The build this page was loaded with. When start.sh rebuilds the page, an open tab keeps running
  // the old code until reloaded: say so instead of letting fixed bugs look unfixed.
  // The same for the server's Python code ("code", hashed when it started; "code_files", the files now):
  // the page is read from disk, so a server not restarted after an update is older than the page and lacks
  // its newest routes. A server that does not report "code" predates this check, so it is older too.
  const [build, setBuild] = useState({ loaded: null, now: null, code0: undefined, code: null, files: null });
  useEffect(() => { getJSON("/api/meta").then(setMeta).catch(setError); }, []);
  const checkHealth = useCallback(async () => {
    try {
      const h = await getJSON("/api/health");
      setPid(h.pid);
      setBuild((b) => ({
        loaded: b.loaded ?? h.build, now: h.build,
        code0: b.code0 === undefined ? (h.code ?? null) : b.code0, code: h.code ?? null, files: h.code_files ?? null,
      }));
    } catch { /* offline: the runs poll reports it */ }
  }, []);
  usePoll(checkHealth, 15000, true, [online]);
  const oldServer = build.code0 !== undefined && (!build.code || (build.files && build.files !== build.code));
  const stale = (build.loaded && build.now && build.loaded !== build.now)
    || (build.code0 !== undefined && build.code !== build.code0);

  const refreshRuns = useCallback(async () => {
    // fetch() rejects with a TypeError only when the server cannot be reached; an HTTP error
    // means it answered, so say what it said and keep the last run list
    try {
      setRuns(await getJSON("/api/runs"));
      setLoaded(true);
      setOnline(true);
      setRunsErr(null);
    } catch (e) {
      if (e instanceof TypeError) setOnline(false);
      else { setOnline(true); setRunsErr(e); }
    }
  }, []);
  // the run selected in the Runs tab, whose level scheme is drawn there
  const [runSel, setRunSel] = useLocalStorage("azplot.runsSel", null);
  const run = runs.find((r) => r.id === runSel) || runs[0];
  const scheme = useScheme(tab === "runs" ? run : null);
  // a level clicked in the Runs tab: open that run's levels table at that level
  const [levelAt, setLevelAt] = useState(null);
  const onLevels = useCallback((run, index) => {
    localStorage.setItem("azplot.resultsRun", JSON.stringify(run));
    localStorage.setItem("azplot.resultsView", JSON.stringify("levels"));
    setLevelAt({ run, index });
    setTab("results");
  }, [setTab]);
  // "Customise and download" under a level scheme: the Spectrum tab on that run
  const [spectrumRun, setSpectrumRun] = useState(null);
  const onSpectrum = useCallback((run) => { setSpectrumRun(run); setTab("spectrum"); }, [setTab]);
  const anyRunning = runs.some((r) => r.status?.running);
  usePoll(refreshRuns, anyRunning ? 5000 : 20000, true, [anyRunning]);

  if (!meta) {
    return <div className="boot">{error ? <ErrorBox error={error} /> : "Connecting to the AZURE2 Plotter server…"}</div>;
  }
  return (
    <div className="app">
      <header className="topbar">
        <span className="brand"><img src="/icon.svg" alt="" /> AZURE2 Plotter</span>
        <nav>
          {TABS.map(([k, l]) => (
            <button key={k} className={"tab" + (tab === k ? " on" : "")} aria-current={tab === k ? "page" : undefined}
              onClick={() => { setLevelAt(null); setSpectrumRun(null); setTab(k); }}>{l}</button>
          ))}
        </nav>
        <span className="seg look" role="group" aria-label="Colours of the page">
          {TONES.map(([k, l]) => <button key={k} className={tone === k ? "on" : ""} aria-pressed={tone === k} onClick={() => setTone(k)}>{l}</button>)}
        </span>
        <span className="status">
          {online && oldServer && <span className="chip bad" title={OLD_SERVER}>
            server running older code: stop it, start it again, then reload</span>}
          {stale && !oldServer && <button className="chip bad" onClick={() => window.location.reload()}
            title="The app was updated since this tab was opened. Your figure is kept (it is saved in the browser); only the undo history is lost.">
            new version of the page: click to reload</button>}
          {!online && <span className="chip bad">server not reachable: start the app again</span>}
          {online && runsErr && <span className="chip bad" title={String(runsErr.message)}>server error reading runs: {String(runsErr.message).slice(0, 80)}</span>}
          {runs.filter((r) => r.status?.running).map((r) => (
            <span key={r.id} className="chip run" title={r.output_dir}>
              {r.label}: running, call {r.status.last_call ?? "?"}, χ² {fmt(r.status.last_chi2, 5)}
            </span>
          ))}
          {online && pid && <span className="local" title={`This page is served by your own computer (${window.location.host}, process ${pid}). Stop it the way you started it: Ctrl+C in the window of start.py, ./start.sh stop, or Stop server in the application menu`}>{window.location.host}</span>}
        </span>
      </header>
      <main>
        {tab === "runs" && <Atom />}
        {tab === "runs" && <ErrorBoundary storageKeys={SAVED.runs} onReset={() => setRunSel(null)}><RunsTab runs={runs} run={run} scheme={scheme} onSelect={setRunSel} loaded={loaded} refresh={refreshRuns} onLevels={onLevels} onSpectrum={onSpectrum} onAbout={() => setTab("about")} /></ErrorBoundary>}
        {/* the figure tab stays mounted while hidden, so its undo history survives tab switches */}
        <div className="tab-host" hidden={tab !== "figure"}>
          <ErrorBoundary storageKeys={SAVED.figure} onReset={() => setResets((n) => n + 1)}>
            <FigureTab key={resets} meta={meta} runs={runs} active={tab === "figure"} />
          </ErrorBoundary>
        </div>
        {tab === "results" && <ErrorBoundary storageKeys={SAVED.results}><ResultsTab runs={runs} levelAt={levelAt} onSpectrum={onSpectrum} /></ErrorBoundary>}
        {tab === "spectrum" && <ErrorBoundary storageKeys={SAVED.spectrum}><SpectrumTab runs={runs} meta={meta} openRun={spectrumRun} /></ErrorBoundary>}
        {tab === "mcmc" && <ErrorBoundary storageKeys={SAVED.mcmc}><McmcTab meta={meta} runs={runs} /></ErrorBoundary>}
        {tab === "latex" && <ErrorBoundary storageKeys={SAVED.latex}><LatexTab runs={runs} meta={meta} /></ErrorBoundary>}
        {tab === "about" && <Reaction />}
        {tab === "about" && <ErrorBoundary storageKeys={[]}><AboutTab build={build.loaded} /></ErrorBoundary>}
      </main>
    </div>
  );
}
