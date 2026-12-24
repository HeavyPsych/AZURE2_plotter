# Development

[Back to the README](../README.md)

The app has a Python server (FastAPI) that reads the AZURE2 files and draws the figures, and a page (React, built with Vite) that
runs in the browser. Install it as described in the [README](../README.md#install) first.

## Run it from the sources

```bash
./start.sh --foreground      # run the server in this terminal; Ctrl+C stops it
cd web && npm run dev        # in a second terminal: the page on http://localhost:5173, updated as you edit
```

The development page sends its requests to the server on port 8765, or on `AZPLOT_PORT` if you set it. Edit the page in
`web/src`, never in `web/dist`, which is the build.

## Run the tests

```bash
pip install pytest httpx
python3 -m pytest -q
```

Many tests compare the app with real AZURE2 runs that are not part of this repository. Where they are stands in
`tests/local_projects.json`, which git ignores; [tests/conftest.py](../tests/conftest.py) shows its form. Without those runs these tests
are skipped. Some LaTeX tests also need pdflatex. One run is made up in [tests/test_any_system.py](../tests/test_any_system.py), so reading a run and drawing it is
tested everywhere. The tests of the **MCMC** tab make their own chains ([tests/made_chain.py](../tests/made_chain.py)), so they also run
everywhere.

GitHub runs the tests on Linux, macOS and Windows after every push, without the real runs and without pdflatex. It also builds the page
and starts the app with `python start.py --check`. The results are in the **Actions** tab of the repository.

If a bug passed a casual check, describe it in [FAILURE_MODES.md](../FAILURE_MODES.md): symptom, cause, fix, and how the fix was checked.

## The start scripts

`start.py` runs on every system, in the terminal, and uses only Python's standard library until the server starts. `start.sh` is for
Linux: it runs the server in the background and serves the application menu entry. Both build the page by the same rules, and each
finds a server that the other started. `start.sh` does more than start the server:

- **It rebuilds the page** when the sources are newer than the build, or when the build is missing or empty. It looks for a suitable
  Node.js on the PATH and then in nvm. Without one, it serves the existing build and says so.
- **It restarts an outdated server.** Python code is read only when the server starts, so the server reports a hash of its code
  ([codehash.py](../codehash.py)) and `start.sh` compares it with the files.
- **It starts only one server.** A second launch opens the page of the first.
- **It chooses Python** in this order: `AZPLOT_PYTHON`, a conda environment named `AZURE2` in `~/miniconda3`, then `python3`.

| Command | What it does |
|---|---|
| `./start.sh check-build` | Says whether the page needs rebuilding, and why |
| `./start.sh check-server` | Says whether the running server is older than its code |
| `./start.sh --no-browser` | Starts without opening the browser |
| `AZPLOT_PORT=9000 ./start.sh` | Uses exactly this port |

## Address and security

- The address is `http://127.0.0.1:8765` on every launch. The browser stores your figure per address, so a new address each time
  would open an empty figure. If another program has that port, `start.sh` takes the next free one, up to 8785, and says so.
- The server listens on 127.0.0.1 only, because it can read any local path typed into the page. Do not expose it to a network.
- It refuses requests whose Host is not `127.0.0.1` or `localhost`, so that a web page cannot reach it through DNS rebinding.
- pdflatex runs without shell escape and, with TeX Live, can only open files in its own temporary folder. MiKTeX (Windows) may not
  apply that second limit.

## Files the app writes

| Place | Contents |
|---|---|
| `state/` | The list of runs, what the **MCMC** tab remembers about chains (`mcmc.json`) and the decks they were made with (`mcmc_decks/`), the server's log and its process number |
| `layouts/` | Saved figures. Git ignores them: they name your folders and data files |
| `~/.cache/azure2_plotter/` | Computed Wigner limits, keyed by the contents of `parameters.out` |
| `~/.cache/azure2_plotter/mcmc/` | A compact copy of each chain that was opened, with its diagnosis and the `param.mcmc` that was there when it was read. About a third of the size of the file. It belongs to one path, size and time of the file, and is safe to delete |

## Where things are in the code

| Path | Contents |
|---|---|
| `server.py` | The routes: runs, results, previews, exports, LaTeX, layouts. It also serves `web/dist` |
| `azplot/azr.py` | Reads the deck: pairs, levels, data and test segments |
| `azplot/outputs.py` | Reads AZURE2's output files |
| `azplot/run.py` | One run: its segments with their output blocks, χ², levels, Wigner limits, and what is wrong with the output |
| `azplot/blocks.py` | Which block of an output file belongs to which segment of the deck, by angle and energy |
| `azplot/physics.py` | Energy frames, Wigner limits, Coulomb functions |
| `azplot/render.py`, `azplot/style.py` | Draw a layout with matplotlib |
| `azplot/tex.py` | LaTeX as people type it, made readable for both |
| `azplot/plotly_fig.py` | Draws a layout with Plotly, and the HTML export |
| `azplot/scheme.py` | The **Spectrum** figure and its CSV |
| `azplot/latex.py` | The tables and the pdflatex run |
| `mcmc_api.py` | The routes of the **MCMC** tab, `/api/mcmc/...` |
| `azplot/chain.py` | Reads `samples.mcmc`, plain tables and emcee files, and keeps the compact copy |
| `azplot/chain_names.py` | What each column of a chain is, from `param.mcmc` and the deck |
| `azplot/chain_stats.py` | Convergence, intervals, derived widths, priors, correlations, comparisons. R-hat, effective sizes and Monte Carlo errors are ArviZ's |
| `azplot/chain_fig.py`, `azplot/chain_tables.py` | The figures, CSV files and LaTeX tables of the **MCMC** tab |
| `azplot/export.py` | The command line |
| `web/src/` | The page: one file per tab (three for **MCMC**: `McmcTab`, `McmcViews`, `McmcCompare`) |
| `web/src/styles.css` | The layout of the page and the shape of its controls |
| `web/src/brutalist.css` | The colours, the background and the typeface. Dark and Light are the two lists of variables at its top; every other rule serves both, so a colour written in a rule needs a variable |
| `web/src/plate/rays.svg`, `web/src/plate/atom.svg` | The two drawings of the sky, made for this app. `rays.svg#light` and `atom.svg#light` give the same drawing in the light colours |
| `web/src/Atom.jsx` | The turning atom and rays of the **Runs** tab, in place of the still ones. They stop while the window is not in use |
| `web/src/fonts/` | Archivo, Commissioner (Greek letters only) and STIX Two Text, under the SIL Open Font License (texts included) |
| `start.py`, `start.sh` | Start the app: on every system, and in the background on Linux |
| `requirements.txt` | The Python packages, three of them with a fixed version and the reason. `start.py` checks them |
| `tests/` | The pytest suite |
| `.github/workflows/tests.yml` | The tests that GitHub runs on Linux, macOS and Windows |

A new setting of a figure needs a default in `azplot/render.py`, code in `render.py` and `plotly_fig.py` that uses it, a control in
`web/src`, a line in [Layout file format](layout-format.md), and a test.
