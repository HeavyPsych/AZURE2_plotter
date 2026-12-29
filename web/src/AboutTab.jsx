// The About tab, the entrance of the app: what it does and where, how to make a first figure, why it was made, what AZURE2 is, and how to help. A
// building of floors before the sky, each reaching further right than the one above. Its first floor has a window for every other tab. The width of
// the letters means something: less and before are narrow, more and now are wide.
import { useEffect, useState } from "react";
import { version } from "../package.json";
import CFF from "../../CITATION.cff?raw";
import { BIBTEX, CHANGES, EXAMPLE, LINKS, PATH, STEPS, begin, citation, parts } from "./about.js";
import AboutWindows from "./AboutWindows.jsx";
import { useCopy } from "./hooks.js";
import { Btn } from "./ui.jsx";
import ScrollPane from "./ScrollPane.jsx";

const A = ({ to, children, ...more }) => <a className="link" {...more} href={LINKS[to]} target="_blank" rel="noopener noreferrer">{children}</a>;
const Rm = () => <span className="whole">R-matrix</span>;

let opened = false;      // the headline moves once, the first time the tab is opened

const STAR = <svg className="star" viewBox="0 0 100 91" aria-hidden="true"><polygon points="50.0,0.0 62.3,33.0 97.6,34.5 70.0,56.5 79.4,90.5 50.0,71.0 20.6,90.5 30.0,56.5 2.4,34.5 37.7,33.0" /></svg>;

const APP = citation(CFF);

function CopyBibtex({ of, text }) {
  const [copied, copy] = useCopy(text);
  return (
    <>
      <div className="btns"><Btn onClick={copy} title={`the entry of ${of} for a .bib file`}>Copy BibTeX</Btn>
        <span role="status">{copied ? "Copied" : copied === false ? "The browser did not allow it. Copy it from here:" : ""}</span></div>
      {copied === false && <pre className="mono">{text}</pre>}
    </>
  );
}

export default function AboutTab({ build, runs, loaded, onTab }) {
  const [first] = useState(() => !opened);
  useEffect(() => { opened = true; }, []);
  return (
    <ScrollPane className="page">
      <div className="about">
        <h1 className={first ? "first" : undefined}><span className="less">Less time on plots.</span> <span className="more">More time on physics!</span></h1>

        <section className="floor">
          <p className="lead">AZURE2 Plotter turns the output of AZURE2 into figures, tables and level schemes that are ready for a paper. It runs in the
            browser, on your own computer.</p>
          <div className="btns"><Btn kind="primary" onClick={() => onTab("runs")}>{begin(runs, loaded)}</Btn></div>
          <AboutWindows onTab={onTab} />
        </section>

        <section className="floor cols">
          <h2>Your first figure</h2>
          <ol className="steps">{STEPS.map((s) => <li key={s}>{s.split("**").map((t, i) => (i % 2 ? <b key={i}>{t}</b> : t))}</li>)}</ol>
          <p className="after">No run at hand? In <b>Runs</b>, click <b>Open the example</b>. The <A to="guide">user guide</A> explains every tab.</p>
        </section>

        <section className="floor cols">
          <h2>Why it was made</h2>
          <div>
            <p>It began with one <Rm /> analysis: a lot of data, a lot of runs, and Python code for every figure. To move a label or change a colour,
              the code had to be edited and run again. With every new fit it started over.</p>
            <p>The other results were hard to read. AZURE2 writes the widths of the levels to a text file, one line per channel, without their sum and
              without Wigner factors. LaTeX tables and the results of MCMC runs took more time again.</p>
            <p>So this app has three aims: results that are easy to reach, figures that look good, and as little time as possible spent on making
              them.</p>
          </div>
          <table className="changes">
            <thead><tr><th scope="col" className="less">Before</th><th scope="col" className="more">Now</th></tr></thead>
            <tbody>{CHANGES.map(([before, now]) => <tr key={now}><td className="less">{before}</td><td>{now}</td></tr>)}</tbody>
          </table>
          <div className="wide">
            <table className="added">
              <thead><tr><th scope="col" className="less">AZURE2 writes</th><th scope="colgroup" colSpan={2} className="more">The app adds</th></tr>
                <tr><td /><th scope="col">Total width</th><th scope="col">Wigner factor</th></tr></thead>
              <tbody>
                {EXAMPLE.map((r, i) => (
                  <tr key={i} className={r.total ? "sum" : undefined}>
                    <td>{parts(r.line).map((t, k) => <span key={k} className={"part" + k}>{t}</span>)}</td>
                    <td>{r.total}</td>
                    <td>{r.factor && <b className={r.above ? "above" : undefined}>{r.factor}</b>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="small">Two levels with made-up numbers. In the second, the smallest width is the one above the Wigner limit.</p>
          </div>
        </section>

        <section className="floor cols">
          <h2>How it works</h2>
          <ol className="path">
            {PATH.map((s) => <li key={s.name} className={s.what + (s.here ? " here" : "")}><b>{s.name}</b>{s.does && <span>{s.does}</span>}</li>)}
          </ol>
          <h2>What the app never does</h2>
          <ul>
            <li>It never runs AZURE2, and never changes a deck or an output file of AZURE2.</li>
            <li>It never sends your data anywhere. Once installed, it works without internet.</li>
            <li>It does not decide whether a fit is good. It shows the numbers, and the judgement is yours.</li>
          </ul>
        </section>

        <section className="floor cols">
          <h2>What AZURE2 is for</h2>
          <p>When two nuclei meet at low energy, they can form a compound nucleus for a very short time. Its levels appear as peaks in the cross
            section, and they interfere with each other. <Rm /> theory describes all reaction channels at once with the same set of levels, each
            with an energy and widths.</p>
          <div>
            <p>AZURE2 is a program for this, made for nuclear astrophysics. It fits the levels to the data, and it calculates the cross section where
              nobody can measure it, such as at the low energies inside stars.</p>
            <p>AZURE2 has its own authors. This app is a separate project and is not made by them.</p>
            <p className="links"><A to="azure2">AZURE2 website</A> <A to="azure2_docs">Documentation</A> <A to="azure2_code">Source code</A></p>
          </div>
        </section>

        <section className="floor open">
          <h2><span className="whole">{STAR} Change</span> it. Improve it. Share <span className="whole">it. {STAR}</span></h2>
          <div className="halves">
            <div>
              <p>The code is open under the GNU General Public License, version 3. You may use it, read it, change it and pass it on. If you pass on a
                changed version, it must stay open&nbsp;too.</p>
              <p>You do not have to write code to help.</p>
            </div>
            <div className="ways">
              <A to="report" className="way"><b>Report a problem</b><span>A run that the app reads wrongly, or a step that is hard to understand, is worth a message.
                Before you attach files of a run, look for folder names from your computer in them.</span></A>
              <A to="propose" className="way"><b>Propose a change</b><span>Where things are in the code, and how to send what you changed.</span></A>
              <A to="code" className="way"><b>See the code</b><span>All of it, with its history.</span></A>
            </div>
          </div>
        </section>

        <div className="floor thirds">
          <section>
            <h2>Cite the app</h2>
            <p>If the app helped you with a publication, please cite it with the version you used: {APP.authors}, <i>{APP.title}</i>, version {APP.version} ({APP.year}),{" "}
              <a className="link" href={APP.url} target="_blank" rel="noopener noreferrer">{APP.url.replace("https://", "")}</a>.</p>
            <CopyBibtex of="the app" text={APP.bibtex} />
          </section>
          <section>
            <h2>Cite AZURE2</h2>
            <p>If you publish results obtained with AZURE2, cite its paper: R. E. Azuma <i>et al.</i>, <A to="paper" className="link whole">Phys. Rev. C <b>81</b>, 045805 (2010)</A>.</p>
            <CopyBibtex of="the AZURE2 paper" text={BIBTEX} />
          </section>
          <section>
            <h2>Your version</h2>
            <p>Version {version}{build ? <>, build <span className="mono">{build.slice(0, 8)}</span></> : null}. Name it when you report a problem.</p>
            <p>Built with matplotlib, Plotly, ArviZ, SciPy, FastAPI and React. Maintained by HeavyPsych.</p>
          </section>
        </div>
      </div>
    </ScrollPane>
  );
}
