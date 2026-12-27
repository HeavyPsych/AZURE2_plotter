# AZURE2 Plotter

[![Tests](https://github.com/DrivenByBluesDemons/AZURE2_plotter/actions/workflows/tests.yml/badge.svg)](https://github.com/DrivenByBluesDemons/AZURE2_plotter/actions/workflows/tests.yml)

AZURE2 Plotter is a local web app that turns [AZURE2](https://azure.nd.edu) R-matrix runs into publication figures, fit
tables and level schemes. You point it at an AZURE2 output folder and work in the browser. Everything stays on your computer.

It was made because every small change to a figure meant editing Python code and running it again, and because AZURE2 writes the widths of the levels to a text file, without their sum and without Wigner factors. The aim is less time on plots and more on the physics.

## What it does

| Tab | What you get |
|---|---|
| **Runs** | A list of your AZURE2 runs, each with its level scheme |
| **Figure** | Cross sections and S-factors with data, fits and extrapolations, in any grid of panels, as PDF, PNG or SVG. The fits of several runs to the same data go into the whole grid at once |
| **Figure**, Plotly view | The same figure made interactive, plus 3D surfaces, heat maps and an angle slider, as HTML, PDF, PNG or SVG |
| **Results** | χ² per channel and data set, level parameters with their Wigner factors (values above 1 are marked), fit progress, and a comparison of two runs |
| **Spectrum** | The level scheme of the compound nucleus with its outgoing channels, as PDF, SVG, PNG, JPG or CSV |
| **MCMC** | The chain of an AZURE2 MCMC run: whether it has converged, traces, likelihoods, posteriors, correlations, and comparisons with other chains or with the normal fit |
| **LaTeX** | Tables of partial widths, of reduced widths with Wigner factors, and of data sets, as `.tex` with a PDF preview |
| **About** | Why the app was made, what AZURE2 is for, how to help, and the BibTeX entry of the AZURE2 paper |

The page has a dark and a light look. The switch is at the top right.

## Why use it

- **The preview is the figure.** The file you export is the figure you see, in matplotlib as in Plotly.
- **Figures can be rebuilt.** A figure is saved as one JSON file. After a new fit, one command redraws it.
- **Your runs are safe.** The app only reads AZURE2 files. It never runs AZURE2 and never edits a deck (`.azr`).
- **The numbers are AZURE2's own.** Cross sections and S-factors come straight from its output columns.

## Get started

### What you need

- **Linux, macOS or Windows.** The app is used daily on Ubuntu 24.04 only. On the other two, the automatic tests start it after
  every change (the badge above shows the last result), but nobody uses it there regularly yet.
- **Python 3.12, 3.13 or 3.14.** Tested with 3.13. Python 3.15 is too new for the matplotlib version the app uses.
- **Node.js 20.19 or later in the 20 series, or 22.12 or later,** with npm. It builds the page on the first start and after an update.
- **An AZURE2 run:** its output folder and the deck that produced it. AZURE2 itself does not have to be installed.
- **pdflatex,** only for the PDF preview of the LaTeX tables. On Ubuntu, `sudo apt install texlive-latex-extra` installs it with the
  packages the tables use.

### Install

```bash
git clone https://github.com/DrivenByBluesDemons/AZURE2_plotter.git
cd AZURE2_plotter
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows, use the Command Prompt, and replace the third and fourth lines with `py -3.13 -m venv .venv` and `.venv\Scripts\activate`.

### Start

```bash
python start.py
```

The first start builds the page, then your browser opens <http://127.0.0.1:8765>. That address means "this
computer", so other computers cannot open it. The app runs until you press Ctrl+C in that terminal. In each new terminal,
activate `.venv` again before you start the app.

If something does not work, `python start.py --check` starts the app, asks it for the page and a figure, stops it, and says
what went wrong.

**On Linux** there is also `./start.sh`, which runs the app in the background:

| Command | What it does |
|---|---|
| `./start.sh` | Starts the app, or opens the page if it is already running |
| `./start.sh stop` | Stops the app |
| `./start.sh restart` | Stops and starts it, for example after an update |
| `./start.sh status` | Says whether it is running, and whether it needs a restart |

To start it from the application menu instead, see [Start from the application menu](docs/user-guide.md#start-from-the-application-menu).

### Make your first figure

1. In **Runs**, type the **Output folder** of a run, click **Find decks**, choose the deck and click **Add run**.
2. In **Figure**, click a cell of the grid on the left, then **+ Add** in the panel editor on the right.
3. Tick the data sets you want and add them to the panel. **Fill grid** makes one panel per data set instead.
4. Under **Export** on the left, choose the formats and click **Download**. Several files come in one zip.

## Documentation

- [User guide](docs/user-guide.md): every tab, and rebuilding figures from the command line
- [Plotly view](docs/plotly-view.md): interactive figures, 3D surfaces, heat maps and extrapolated curves
- [Physics conventions](docs/physics-conventions.md): frames, units, Wigner limits and widths
- [Layout file format](docs/layout-format.md): the JSON file a figure is saved in
- [Development](docs/development.md): how the app is built, its code and its tests
- [Known failure modes](FAILURE_MODES.md): bugs found so far, each with symptom, cause and fix

## Get help

- **A problem with this app:** open an [issue](https://github.com/DrivenByBluesDemons/AZURE2_plotter/issues). Include what you did, the
  message you saw, your system, and the output of `python start.py --check`. If you use `./start.sh`, add the last lines of
  `state/server.log`. They can contain folder names from your computer, so read them before you post them.
- **A question about AZURE2 itself:** see the [AZURE2 website](https://azure.nd.edu) its [documentation](https://azure2dev.github.io/AZURE2/),
  or the [AZURE2 repository](https://github.com/AZURE2DEV/AZURE2).

## Maintainer and contributions

[DrivenByBluesDemons](https://github.com/DrivenByBluesDemons) maintains this project. You may use, change and share the app under the
[GNU General Public License, version 3](LICENSE). To help improve it, see [Propose a change](docs/development.md#propose-a-change).

AZURE2 is a separate program. If you publish results obtained with it, cite its paper:
R. E. Azuma *et al.*, Phys. Rev. C **81**, 045805 (2010), [doi:10.1103/PhysRevC.81.045805](https://doi.org/10.1103/PhysRevC.81.045805).
