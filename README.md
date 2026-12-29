<div align="center">

<h1>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.png">
  <img src="docs/images/logo-light.png" width="460" alt="AZURE2 Plotter">
</picture>
</h1>

**Publication figures, fit tables and level schemes from [AZURE2](https://azure.nd.edu) R-matrix runs, in your browser**

[![Tests](https://github.com/HeavyPsych/AZURE2_plotter/actions/workflows/tests.yml/badge.svg)](https://github.com/HeavyPsych/AZURE2_plotter/actions/workflows/tests.yml)
[![Python 3.12 to 3.14](https://img.shields.io/badge/python-3.12_to_3.14-3776AB)](#what-you-need)
[![Linux, macOS, Windows](https://img.shields.io/badge/runs_on-Linux_%7C_macOS_%7C_Windows-555555)](#what-you-need)
[![Licence: GPL v3](https://img.shields.io/badge/licence-GPL_v3-2E7D32)](LICENSE)

[Install](#install) · [First figure](#make-your-first-figure) · [User guide](docs/user-guide.md) · [Get help](#get-help)

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/app-dark.png">
  <img src="docs/images/app-light.png" alt="The Figure tab: a grid of four panels with data and R-matrix curves in the middle, the grid settings on the left and the settings of one panel on the right">
</picture>
</p>

</div>

Point the app at an AZURE2 output folder and work in the browser. You choose the data and the curves, change labels, colours
and axes on the page, and export the figure you see. Everything stays on your computer.

It was made because every small change to a figure meant editing Python code and running it again, and because AZURE2 writes
the widths of the levels to a text file, without their sum and without Wigner factors.

## What you can make

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/plotly-view.md"><img src="docs/images/surface.png" alt="A 3D surface of the elastic cross section against energy and angle, with the measured points on it"></a>
      <br><b>3D surfaces and heat maps</b><br>A whole channel against energy and angle, with the data on it. Turn it with the mouse.
    </td>
    <td width="50%" valign="top">
      <a href="docs/user-guide.md#spectrum"><img src="docs/images/levels.png" alt="The level scheme of nitrogen-13 with the carbon-12 plus proton and gamma channels"></a>
      <br><b>Level schemes</b><br>The compound nucleus with its levels, widths and outgoing channels.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/user-guide.md#results"><img src="docs/images/results.png" alt="A table of levels with widths, sums and Wigner factors; values above 1 are marked in red"></a>
      <br><b>Level parameters</b><br>Widths, their sum and Wigner factors. Values above 1 are marked.
    </td>
    <td width="50%" valign="top">
      <a href="docs/user-guide.md#mcmc"><img src="docs/images/posteriors.png" alt="A corner plot of four parameters: histograms on the diagonal and contours below it"></a>
      <br><b>MCMC posteriors</b><br>Whether the chain has converged, traces, posteriors and correlations.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/user-guide.md#resonance-markers"><img src="docs/images/resonances.png" alt="An excitation function of carbon-12 plus proton with three resonances marked, each spin and parity in its own colour, with energy and width"></a>
      <br><b>Resonance markers</b><br>Your levels on the data, coloured by spin and parity, in 2D and in 3D.
    </td>
    <td width="50%" valign="top">
      <a href="docs/user-guide.md#results"><img src="docs/images/report.png" alt="The first page of a fit report: chi-squared, a list of things to check, the channels, and where the fit misses the data"></a>
      <br><b>A report of the fit</b><br>What to check, where the fit misses and which data sets pull it, as PDF.
    </td>
  </tr>
</table>

<sub>The pictures show <sup>12</sup>C + p, the [<sup>13</sup>N test case of AZURE2](https://github.com/AZURE2DEV/AZURE2/tree/main/tests/13N), calculated
with the parameters that come with it. They are not a new fit. The MCMC picture shows a made-up chain.</sub>

| Tab | What you get |
|---|---|
| **About** | The way in: what each tab does, the steps to a first figure, why the app was made, how to help, and how to cite the app and AZURE2 |
| **Runs** | A list of your AZURE2 runs, each with its level scheme |
| **Figure** | Cross sections, S-factors and [angular distributions](docs/user-guide.md#angular-distributions) with data, fits and extrapolations, also [at an energy between the measured ones](docs/user-guide.md#angular-distributions), in any grid of panels, as PDF, PNG or SVG. The [fits of several runs](docs/user-guide.md#fits-of-several-runs) to the same data go into the whole grid at once. [Resonance markers](docs/user-guide.md#resonance-markers) show your levels, coloured by J<sup>π</sup> if you like |
| **Figure**, [Plotly view](docs/plotly-view.md) | The same figure made interactive, plus 3D surfaces, heat maps and an angle slider, all with [resonance markers](docs/plotly-view.md#mark-the-resonances), as HTML, PDF, PNG or SVG |
| **Results** | χ² per channel and data set, norms, level parameters with their Wigner factors, [published levels](docs/user-guide.md#results) beside yours, fit progress, a comparison of two runs, and [a report of the fit](docs/user-guide.md#results) as PDF: what to check, where the fit misses, and the data sets that add most to χ² |
| **Spectrum** | The level scheme of the compound nucleus with its outgoing channels, as PDF, SVG, PNG, JPG or CSV |
| **MCMC** | The chain of an AZURE2 MCMC run: convergence, traces, likelihoods, posteriors, correlations, and comparisons with other chains or with the normal fit |
| **LaTeX** | Tables of partial widths, of reduced widths with Wigner factors, of levels beside published ones, and of data sets, as `.tex` with a PDF preview |

## Why use it

- **The preview is the figure.** The file you export is the figure you see, in matplotlib as in Plotly.
- **Figures can be rebuilt.** A figure is saved as one JSON file. After a new fit, [one command](docs/user-guide.md#rebuild-figures-from-the-command-line) redraws it.
- **Your runs are safe.** The app only reads AZURE2 files. It never runs AZURE2 and never edits a deck (`.azr`).
- **The numbers are AZURE2's own.** Cross sections and S-factors come straight from its output columns.

## Get started

### What you need

| You need | Details |
|---|---|
| **An AZURE2 run** | Its output folder and the deck that produced it. AZURE2 itself does not have to be installed. If you have no run, the app comes with [an example](example/13N/README.md) |
| **Python** | 3.12, 3.13 or 3.14. Tested with 3.13. Python 3.15 is too new for the matplotlib version the app uses |
| **Node.js** with npm | Only if you install with git, not for a [release](#install). 20.19 or later in the 20 series, or 22.12 or later. It builds the page on the first start and after an update |
| **pdflatex** (optional) | Only for the PDF preview of the LaTeX tables. On Ubuntu: `sudo apt install texlive-latex-extra` |

> [!NOTE]
> The app is used daily on Ubuntu 24.04 only. On macOS and Windows, the automatic tests start it after every change (the Tests
> badge at the top shows the last result), but nobody uses it there regularly yet.

### Install

**1. Get the app**, in one of two ways:

- **A release, without Node.js.** On the [releases page](https://github.com/HeavyPsych/AZURE2_plotter/releases), under **Assets**, download
  `AZURE2_plotter-<version>.zip` and unpack it. Do not take "Source code": the page is not built in it.
- **With git, for the newest version.** This needs Node.js.

  ```bash
  git clone https://github.com/HeavyPsych/AZURE2_plotter.git
  ```

**2. Install the Python packages.** Open a terminal in the folder of the app. On Linux and macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

<details>
<summary><b>On Windows</b></summary>

Use the Command Prompt:

```bat
py -3.13 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

</details>

### Start

```bash
python start.py
```

Your browser opens <http://127.0.0.1:8765>. If you installed with git, the first start builds the page before that. The address means
"this computer", so other computers cannot open it. The app runs until you press Ctrl+C in that terminal. In each new terminal, activate `.venv` again
before you start the app.

> [!TIP]
> If something does not work, run `python start.py --check`. It starts the app, asks it for the page and a figure, stops it, and
> says what went wrong.

<details>
<summary><b>On Linux: run it in the background, or from the application menu</b></summary>

<br>

| Command | What it does |
|---|---|
| `./start.sh` | Starts the app, or opens the page if it is already running |
| `./start.sh stop` | Stops the app |
| `./start.sh restart` | Stops and starts it, for example after an update |
| `./start.sh status` | Says whether it is running, and whether it needs a restart |

For the menu entry, see [Start from the application menu](docs/user-guide.md#start-from-the-application-menu).

</details>

<details>
<summary><b>Update to a newer version</b></summary>

<br>

Stop the app first.

- **A release:** unpack the new one beside the old one, and copy the folders `state` (your list of runs) and `layouts` (your saved figures)
  from the old folder into the new one. Then install the Python packages in the new folder, as above.
- **With git:** run `git pull`, then `pip install -r requirements.txt`. The next start builds the page again.

If a release says at the start that the page is not the newest, ignore it: some programs change the dates of files when they unpack them.

</details>

### Make your first figure

1. In **Runs**, type the **Output folder** of a run, click **Find decks**, choose the deck and click **Add run**.
2. In **Figure**, click a cell of the grid on the left, then **+ Add** in the panel editor on the right.
3. Tick the data sets you want and add them to the panel. **Fill grid** makes one panel per data set instead.
4. Under **Export** on the left, choose the formats and click **Download**. Several files come in one zip.

No run at hand? In **Runs**, click **Open the example** instead of step 1. It is <sup>12</sup>C + p, [a test case of AZURE2](example/13N/README.md).

## Documentation

| Document | What is in it |
|---|---|
| [User guide](docs/user-guide.md) | Every tab, and rebuilding figures from the command line |
| [Plotly view](docs/plotly-view.md) | Interactive figures, 3D surfaces, heat maps and extrapolated curves |
| [Physics conventions](docs/physics-conventions.md) | Frames, units, Wigner limits and widths |
| [Layout file format](docs/layout-format.md) | The JSON file a figure is saved in |
| [Development](docs/development.md) | How the app is built, its code and its tests |
| [Known failure modes](FAILURE_MODES.md) | Bugs found so far, each with symptom, cause and fix |

## Get help

**A problem with this app:** open an [issue](https://github.com/HeavyPsych/AZURE2_plotter/issues). Include what you did,
the message you saw, your system, and the output of `python start.py --check`. If you use `./start.sh`, add the last lines of
`state/server.log`. They can contain folder names from your computer, so read them before you post them.

**A question about AZURE2 itself:** see the [AZURE2 website](https://azure.nd.edu), its
[documentation](https://azure2dev.github.io/AZURE2/) or the [AZURE2 repository](https://github.com/AZURE2DEV/AZURE2).

## Cite

**AZURE2** is a separate program. If you publish results obtained with it, cite its paper:

R. E. Azuma *et al.*, Phys. Rev. C **81**, 045805 (2010), [doi:10.1103/PhysRevC.81.045805](https://doi.org/10.1103/PhysRevC.81.045805).

**This app:** if it helped you with a publication, please cite it too, with the version you used. **Cite this repository**, at the right of
its page on GitHub, gives the entry in APA style and as BibTeX. It is made from [CITATION.cff](CITATION.cff).
The DOI [10.5281/zenodo.25735962](https://doi.org/10.5281/zenodo.25735962) always leads to the newest version. On that page, every version has a DOI of its own too.

The **About** tab copies both BibTeX entries.

## Contribute

[HeavyPsych](https://github.com/HeavyPsych) maintains this project. To help improve it, see
[Propose a change](docs/development.md#propose-a-change). You may use, change and share the app under the
[GNU General Public License, version 3](LICENSE).
