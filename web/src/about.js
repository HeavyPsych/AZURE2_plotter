// What the About tab states and what must stay true (tests/test_page_logic.py): the links are those of the README and the documents, the
// citation and the steps to a first figure are those of the README, and every other tab has a window.
const REPO = "https://github.com/HeavyPsych/AZURE2_plotter";

export const LINKS = {
  azure2: "https://azure.nd.edu",
  azure2_docs: "https://azure2dev.github.io/AZURE2/",
  azure2_code: "https://github.com/AZURE2DEV/AZURE2",
  paper: "https://doi.org/10.1103/PhysRevC.81.045805",
  code: REPO,
  report: `${REPO}/issues`,
  propose: `${REPO}/blob/main/docs/development.md#propose-a-change`,
  guide: `${REPO}/blob/main/docs/user-guide.md#user-guide`,
};

// What each of the other tabs does, in their order
export const WINDOWS = [
  { tab: "runs", does: "Add your AZURE2 runs: an output folder and the deck that made it." },
  { tab: "figure", does: "Draw data, fits and extrapolations in any grid of panels, or turn them in 3D." },
  { tab: "results", does: "See χ², norms and widths, beside published levels if you like, and save the fit as a report of a few pages." },
  { tab: "spectrum", does: "Draw the level scheme of the compound nucleus with its outgoing channels." },
  { tab: "mcmc", does: "See whether a chain has converged and what it says about the widths." },
  { tab: "latex", does: "Get tables of widths and data sets, ready to paste into your paper." },
];

// The button under the headline: the way to the runs. The list is empty until it has been read
export const begin = (runs, loaded) => (!loaded ? "Open Runs" : !runs.length ? "Add your first run" : runs.length === 1 ? "Open your run" : `Open your ${runs.length} runs`);

// To a first figure. Between ** are the words on the page
export const STEPS = [
  "In **Runs**, type the **Output folder** of a run, click **Find decks**, choose the deck and click **Add run**.",
  "In **Figure**, click a cell of the grid on the left, then **+ Add** in the panel editor on the right.",
  "Tick the data sets you want and add them to the panel. **Fill grid** makes one panel per data set instead.",
  "Under **Export** on the left, choose the formats and click **Download**. Several files come in one zip.",
];

export const BIBTEX = String.raw`@article{Azuma2010,
  author = {Azuma, R. E. and Uberseder, E. and Simpson, E. C. and Brune, C. R. and Costantini, H. and {de Boer}, R. J. and G{\"o}rres, J. and Heil, M. and LeBlanc, P. J. and Ugalde, C. and Wiescher, M.},
  title = {{AZURE}: An {$R$}-matrix code for nuclear astrophysics},
  journal = {Phys. Rev. C},
  volume = {81},
  pages = {045805},
  year = {2010},
  doi = {10.1103/PhysRevC.81.045805}
}
`;

// Letters outside ASCII as LaTeX writes them, for a .bib file of any age: ç as {\c c}, é as {\'e}
const ACCENTS = { "\u0300": "`", "\u0301": "'", "\u0302": "^", "\u0303": "~", "\u0304": "=", "\u0306": "u ", "\u0307": ".", "\u0308": '"', "\u030a": "r ", "\u030b": "H ", "\u030c": "v ", "\u0327": "c ", "\u0328": "k " };
const LETTERS = { ß: "ss", ø: "o", Ø: "O", ł: "l", Ł: "L", æ: "ae", Æ: "AE", œ: "oe", Œ: "OE", å: "aa", Å: "AA", ı: "i" };
const latex = (s) => s.normalize("NFC").replace(/[^\x00-\x7f]/g, (c) => {
  const [letter, mark] = c.normalize("NFD");
  return LETTERS[c] ? `{\\${LETTERS[c]}}` : ACCENTS[mark] ? `{\\${ACCENTS[mark]}${letter === "i" && /\W/.test(ACCENTS[mark]) ? "\\i" : letter}}` : c;
});

// How to cite this app, from the text of CITATION.cff: { title, version, year, url, authors, bibtex }. Of YAML it knows what stands in that file.
export function citation(cff) {
  const value = (text, key) => { const m = text.match(new RegExp(`^[ -]*${key}: *(?:"([^"]*)"|([^#\\n]*))`, "m")); return m ? (m[1] ?? m[2]).trim() : ""; };
  const top = cff.replace(/^[ -].*\n?/gm, ""), get = (key) => value(top, key);
  const people = (cff.split(/^authors: *\n/m)[1] || "").split(/^(?=\w)/m)[0].split(/^ *- /m).filter((t) => t.trim())
    .map((t) => ({ given: value(t, "given-names"), family: value(t, "family-names"), name: value(t, "name") }));
  const names = (one) => people.map((p) => (p.family ? one(p) : p.name)).join(" and ");
  const title = get("title"), version = get("version"), year = get("date-released").slice(0, 4), doi = get("doi");
  const url = doi ? `https://doi.org/${doi}` : get("repository-code");
  return { title, version, year, url, authors: names((p) => `${p.given} ${p.family}`.trim()), bibtex: `@misc{${title.replace(/\W/g, "")},
  author = {${latex(names((p) => [p.family, p.given].filter(Boolean).join(", ")))}},
  title = {{${title}}},
  year = {${year}},
  note = {Version ${version}},
${doi ? `  doi = {${doi}}` : `  howpublished = {\\url{${url}}}`}
}
` };
}

// The same work without the app and with it
export const CHANGES = [
  ["Edit the code to change a small thing, and run it again", "Change it on the page and see it in the figure"],
  ["Write code to compare the fits of several runs", "Tick the runs, and the whole grid shows their fits"],
  ["LaTeX tables made separately", "A finished table to paste into your document"],
  ["MCMC samples in one very large file", "Whether the chain has converged, what it says about the widths, and how it compares with the fit"],
];

// From the measurement to the paper: files, and the two programs that work on them
export const PATH = [
  { what: "file", name: "Your deck and data" },
  { what: "program", name: "AZURE2", does: "calculates and fits" },
  { what: "file", name: "Its output files" },
  { what: "program", name: "AZURE2 Plotter", does: "only reads them", here: true },
  { what: "file", name: "Figures, tables, level schemes" },
];

// An example with made-up numbers: lines of AZURE2's parameters.out and, on the same row, what the app adds to them. The row that AZURE2 leaves
// empty after a level holds its sums. tests/test_page_logic.py lets the app read these lines and compares.
export const EXAMPLE = [
  { line: "J = 1.5-  E_level =  11.7400 MeV  ITERATIONS =     0" },
  { line: "  R =  1  l =   1  s =  0.5  G  =   212.483915 keV        g_int =     0.234216 MeV^(1/2)   g_ext =  (0.000000,0.000000) MeV^(1/2)", factor: "0.0140" },
  { line: "  R =  2  l =   0  s =  1.5  G  =    96.402718 keV        g_int =     0.259256 MeV^(1/2)   g_ext =  (0.000000,0.000000) MeV^(1/2)", factor: "0.108" },
  { line: "  R =  2  l =   2  s =  1.5  G  =    31.176350 keV        g_int =     0.277512 MeV^(1/2)   g_ext =  (0.000000,0.000000) MeV^(1/2)", factor: "0.139" },
  { line: "", total: "340.1 keV", factor: "0.261" },
  { line: "J = 2.5+  E_level =  12.1300 MeV  ITERATIONS =     0" },
  { line: "  R =  1  l =   2  s =  0.5  G  =  1839.650214 keV        g_int =     1.393194 MeV^(1/2)   g_ext =  (0.000000,0.000000) MeV^(1/2)", factor: "0.192" },
  { line: "  R =  2  l =   1  s =  1.5  G  =   402.718836 keV        g_int =     0.878380 MeV^(1/2)   g_ext =  (0.000000,0.000000) MeV^(1/2)", factor: "0.409" },
  { line: "  R =  2  l =   3  s =  1.5  G  =   171.392107 keV        g_int =     1.519691 MeV^(1/2)   g_ext =  (0.000000,0.000000) MeV^(1/2)", factor: "1.33", above: true },
  { line: "", total: "2413.8 keV", factor: "1.93", above: true },
];

// A line of the file in three parts, so that a narrow window can leave out the last ones
export const parts = (line) => line.split(/(?<! )(?= {3,}g_(?:int|ext) )/);
