# User guide

[Back to the README](../README.md)

This guide goes through the app tab by tab. The interactive figures and 3D views have [their own page](plotly-view.md).

## Dark and light

**Dark** and **Light** at the top right are two sets of colours for the same page. The browser remembers the choice. Figures, exports and
saved layouts are the same in both.

The page is drawn after Soviet posters of the peaceful atom: concrete slabs in front of a painted sky, with one large atom. The level scheme
is the front of a building: one concrete fin for each spin and parity, and each level a lit slit in it. The shaded part of a fin spans the
width of the level. One colour, amber in the dark and brick red in the light, means "on": the open tab, the chosen option, a level. The atom
is decoration: it is the same for every nuclide. In **Runs** it turns slowly, and the rays more slowly the other way, while you use the
window. Both stand still while you work in another program, to leave the processor to your fits, and if your system asks for less motion.

## Runs

A run is an AZURE2 output folder plus the deck (`.azr`) that produced it.

- Type the output folder and click **Find decks**. The app suggests the decks whose `<config>` writes to that folder.
- If the deck has changed since the run, use a copy of the deck as it was then. With a changed deck the app matches AZURE2's blocks to the
  data sets by angle and energy, leaves out what it cannot match for certain, and says so.
- **1 problem** beside a run means that its output has something missing or not a number. **Results** says what.
- **Edit pair labels** changes how a particle pair is named in this run. Labels can contain TeX.
- The level scheme of the selected run is drawn beside the list: one column per Jπ, shading as tall as Γ_tot, and dashed
  lines at the particle thresholds. Click a level to see its partial widths in **Results**. Levels without channels are left out.

## Figure

The controls on the left set the whole figure. The panel editor on the right sets the selected panel.

### Grid and size

- Choose any number of rows and columns. Click a cell of the grid map to edit that panel. Shift-click a cell to move the
  selected panel there.
- **Suggested** offers up to four grids with a figure size: for a page, for a slide, square, and one row or column when there
  are few panels. Each says how many cells stay empty and how large the numbers will be in print. One **Undo** reverts it.
- The three font sizes set the base text (panel titles and common axis labels), the tick numbers, and the axis titles.
  In the Plotly view, [the axes have their own sizes and distances](plotly-view.md#size-and-distance-of-the-axes) too.
- If legend entries are wider than the panels, the columns are pushed apart. A note says so and offers a fix.

### Series

- **+ Add** lists the data sets, fits, extrapolations and bands of a run. Click a column header to sort the list. θ sorts by
  increasing emission angle, with the angle-integrated data sets last.
- **Fill grid** makes one panel per ticked data set, in the order shown.
- **Sort by angle** orders the series already in a panel. Each fit stays with its data, and every colour stays.
- Click a series to change its colour, marker, line and **Legend label**.

### Axes

- Choose cross section or S-factor, and the unit.
- Choose the energy on the bottom and top axes: E_x, E_cm or E_lab.
- Set limits, a log scale and your own axis titles.
- Add resonance markers (dashed lines with Jπ, with optional Γ_tot shading) and a residual strip.

### Title

Each panel has its own title, in the matplotlib and the Plotly view.

- Untick **Show** to hide it. Its text is kept, and the room above the panel goes to the plot.
- To show or hide it in every panel, use **All panels**, then **Copy from selected**.

### LaTeX in titles and labels

Titles, axis titles, legend labels, panel labels and the texts of the Spectrum tab understand LaTeX.

- Dollar signs are optional: `^{11}B(p,\alpha_0)^{8}Be`, `E_x`, `10^6` and `150\degree` work as they are. Between dollar signs,
  letters are italic, as in LaTeX.
- `\( \)`, `$$ $$`, `\textbf{}`, `\textit{}`, `\bm{}`, `\frac{}{}` and `\ce{^11B}` work too.
- Names such as `p11B_run1.dat` stay as typed. `\_` gives a plain underscore: `E\_x`.
- Text that is not valid LaTeX is drawn as typed, with a warning. It never breaks the figure.

### Panel label

This is the text in a corner of a panel. **Fill grid** writes the angle there.

- Untick **Show** to hide it. Its text is kept.
- The text can contain LaTeX, for example `$150^\circ$`.
- Set its place, size and colour, and a shape around it (box, circle, arrow and others) with border and fill.
- To give every panel the same look, use **All panels**, then **Copy from selected**. Each panel keeps its own text.

### Fits without data, and extrapolated curves

- Untick **Show data points** to draw only the curves. Residual strips are hidden too, and the axes fit the curves.
- Tick **Extrapolation (.extrap)** above the figure to show AZURE2's extrapolated curves.
  [How they are matched to the data](plotly-view.md#extrapolated-curves) is explained with the Plotly view.
- **Extrapolated curves** in the panel editor also lists every curve of a run, by channel and angle. Tick one to add it to the
  panel, at an angle without data too. It becomes a series, with its own colour, line and legend label.
  [An energy range](plotly-view.md#use-only-a-part-of-the-curves) limits them to the part you want.

### A 3D view, heat map or slider in matplotlib

matplotlib does not draw these views. It draws the 2D series of the panel, and without any the panel is empty.
**Draw its data sets as 2D curves**, at the top of the panel editor, adds the ticked data sets of the channel with their fits, one
colour for each angle. The view stays as it was in Plotly. The angle limits of the view are not applied, and with more than 8 data
sets the panel's legend starts hidden.

### Export

- **Download** saves the ticked formats. **Save to folder** writes them to a folder, together with `<name>.layout.json`.
- **Both σ and S** writes `<name>_cross_section.*` and `<name>_s_factor.*`.

### Handy to know

- Undo and redo: the buttons above the figure, or Ctrl+Z and Ctrl+Shift+Z.
- Drag a box on the preview to zoom, and double-click to reset. The readout gives the cursor position in all three energy frames.
- A saved figure has its own address: `http://127.0.0.1:8765/?layout=<name>#figure`.
- The figure you are working on is kept in the browser, so it survives a reload. The undo history does not.

## Results

- **χ²** is computed from the `.out` columns. `chiSquared.out` is shown as a cross-check and flagged when it is out of date.
- **Levels** lists ℓ (for γ channels the multipole), s, γ_int, Γ or ANC, θ² and θ̃² beside the level scheme. The last row of each
  level has Γ_tot and the sums of θ² and θ̃² over its channels. Values and sums above 1 are highlighted.
- **Fit progress** reads `run.log` and refreshes while a fit runs.
- **Compare** shows two runs side by side, per segment and per level. A data set or a level that only one of them has is listed with "–" for
  the other. Levels of the same Jπ are paired closest first, up to 0.5 MeV apart. An ANC (`C = …`) and a width have no change in %.
- "–" stands for a number that is missing or is `nan` in AZURE2's output. The reason is at the top of the page.

The definitions of θ² and θ̃² are in [Physics conventions](physics-conventions.md).

## Spectrum

The level scheme of the compound nucleus, as a figure of its own.

- **Levels:** tick single levels or a whole Jπ. **Style** gives one level its own colour and an extra text.
- **Outgoing channels:** tick the pairs to draw, γ final states included. Each has a line at its threshold (for γ, at the
  energy of the final state), a colour, a name and an energy. **Labels** sets where the name and energy go.
  - **Only levels that decay to these channels** leaves out levels whose width is zero in every ticked channel.
  - **Decay arrows** draws one arrow per level and channel, above a branching (partial width over Γ_tot) that you set.
- **Look:** one column per Jπ or a single stack, the energy range, shading, colours, sizes, the sides of the frame, and the name of
  the nucleus. The figure is as wide as its columns need until you type a width. Clear the box to go back.
- **Download:** PDF, SVG, PNG, JPG, or CSV with the widths in MeV. An empty cell in the CSV means there is no such channel, or that it
  is bound and has an ANC instead.
- **Save settings** writes `<name>.spectrum.json`, which **Open settings** reads back. Levels are stored by their position in
  `parameters.out`, so check them if you fit the run again with other levels.

## MCMC

What AZURE2's MCMC mode (`samples.mcmc`) says about the parameters. The samples are only read.

**Which chains.** The chain of every run in **Runs** is listed by itself. **Add a file** takes any other `samples.mcmc`, a plain table of
samples (such as BRICK's), or an emcee `.h5` file (needs `pip install h5py`). A large file takes a while to read the first time: 580 MB took
about 20 s. A compact copy in `~/.cache/azure2_plotter/mcmc` makes the next time fast. **File** on the left shows its size and deletes it.

**Names.** AZURE2 numbers the columns and names none. The app finds the levels in `param.mcmc`, and the pair, ℓ and s in the deck. It
believes a deck only if its energies are those of the chain and its pairs and ℓ turn the amplitudes in `param.mcmc` into the sampled
widths. Otherwise it says so and shows only the level and the channel number. Choose the right deck under **File**, or type names.

**A deck that is edited later.** The app keeps a copy of every deck that you choose for a chain, taken when it is first shown, and goes on
using it. Only changes of the pairs, levels, data and priors count: AZURE2's window saves the deck at every start, with other settings.
To use an edited deck, save it under another name and choose that one. You can always go back to the first.

What the app cannot know is said in **Overview**:

- A deck saved after the chain was written, and not seen before: J, parity, s and gamma channels cannot be checked.
- A chain of amplitudes ("use reduced widths" on) with such a deck: nothing can be checked, not even the pairs. Look at the names yourself.

One case has no note. If you edit the deck while the sampler runs and open the chain only after that, the app takes the edited deck for the
right one. AZURE2 does not write down when a run started. The levels, their energies and the number of channels are still checked, and for a chain
of widths the pairs and ℓ. Open the chain here once before you change its deck.

| View | What it shows |
|---|---|
| **Overview** | The verdict on the chain, every check behind it, and what to do |
| **Traces** | The value of a parameter against the step, one line per walker |
| **Likelihood** | The log probability of the walkers, the spread of χ², and the best sample |
| **Posteriors** | The posterior of each parameter, with a table of medians, intervals and errors, and what follows from the widths: Γ_tot, branching ratios, θ̃² |
| **Correlations** | The matrix of correlations, rank correlations or covariances. Click a cell, or a pair in the list, to see that pair. Up to 8 parameters make a corner plot |
| **Compare** | Up to 6 chains, one chain beside a normal fit, and the scores of the models |

### Read the verdict first

It is the worst of these checks, on the samples that are left:

| Check | No problem | Do not use yet |
|---|---|---|
| R-hat (do the walkers agree?) | up to 1.01 | above 1.05 |
| Effective samples | 400 or more | below 100 |
| Length, in autocorrelation times | 50 or more | below 20 |
| Walkers for each parameter | 2 or more | 1 or fewer |
| Drift of the log probability, in its own spreads | below 0.5 | above 1 |
| Accepted moves | depends on the number of parameters | far from what this sampler reaches |
| Walkers that never move, or have no finite likelihood | none | more than 10 % |

In between, the verdict is "Use with care". "No problem found" does not prove that the chain has converged: no test can.

With as many walkers as parameters or fewer, the sampler cannot reach every direction. Such a chain never gives the posterior, however long
it runs. A walker whose likelihood is zero in any of the kept steps holds no samples there, so it is left out of everything but **Traces** and
**Likelihood**. "Do not use yet" stands on every table and in every download. Figures say "not converged", unless you switch that off under **Figure**.

### Choices

- **Leave out** is the number of steps at the start that do not count. The app suggests one.
- **Signs of widths:** the data do not fix the sign of all widths of a level together. **Sizes only** ignores the signs. **Aligned**
  turns whole levels so that every sample has the signs closest to the best sample, except a level in which external capture ends. **As stored** changes nothing. See
  [Physics conventions](physics-conventions.md).
- A width that is compatible with zero is given as an upper limit (95 %).
- **Draw the priors** appears only when the priors in the deck give the log prior that is in the file.

### Compare

- **The same parameters:** levels are paired by Jπ and energy (up to 0.5 MeV apart), channels by pair, ℓ and s. Pairs are the same when both
  nuclei and the excitation energy are. Chains without a known deck match by the numbers of their levels and channels, only if all of these
  agree, and a note says so. Norms and energy shifts are matched by the data file, its pairs and angles. The shift is the distance of the medians in units of the 68 % intervals. R-hat of both chains together is above 1.01 when they do not show the same posterior.
- **MCMC and the normal fit:** the fit is read from `param.sav`, because the sampler writes over `parameters.out`. An error is shown only if
  `covariance.dat` belongs to that fit, goes with the errors in `param.sav`, and the app's formula gives the widths that AZURE2 printed. Its levels are paired like those of two
  chains. The last column says how much of the
  posterior lies below the fit.
- **Scores:** AIC, BIC and DIC, all approximate. Their differences are shown only for runs with the same data.

If AZURE2 cannot read a data file, it only warns and goes on without those data. **Overview** says so when a file that the deck names is not
there, or when the output of some channels is older than the rest.

## LaTeX

- Three tables: partial widths with Γ_tot, reduced widths with Wigner limits, and data sets with N and χ²/N.
- Choose the levels, the energy that splits physical from background levels, the number of levels per table, landscape, the
  caption and the label.
- The two level tables have one block of columns per level and one row per pair and channel.
  - Channels of a pair with the same ℓ share one cell, and a dashed line separates the channels.
  - Widths have two decimals (five in MeV) and Wigner factors four. A width that would round to zero, and any number from a million
    up, is written with three significant figures. A Wigner factor that would round to zero is `<10⁻⁴`.
  - γ widths have four significant figures.
  - With **Split at E_x**, the Wigner table puts the levels from that energy up in a background table, without θ̃². It is upright
    for up to three levels.
  - **Flag θ² above** marks large Wigner factors, and large sums in the last row, in bold with a dagger. Clear the box for no marks.
  - **Notes under the table** adds the definitions of the Wigner factors, or what the sign of a width means.
- Copy the `.tex` or download it. **Compile PDF preview** runs pdflatex.
- If the run's output has a problem, such as a level that could not be read, it is shown above the table and written at the top of the
  `.tex` as a line that starts with `% Check:`.
- Your document needs `\usepackage{amsmath, multirow, hhline, makecell, booktabs, arydshln, graphicx}`. Load `arydshln` after `makecell`:
  the other way round LaTeX stops with "Undefined control sequence" or hangs.

## Rebuild figures from the command line

Use this to refresh your figures after a new fit. Run it in the folder of the app, with its Python environment active.

```bash
python3 -m azplot.export layouts/my_figure.json --formats pdf,png --dpi 300 --out figs/
python3 -m azplot.export layouts/                                # every layout in the folder
python3 -m azplot.export layouts/my_figure.json --formats html   # the interactive page
python3 -m azplot.export my_nucleus.spectrum.json --formats pdf,svg
```

| Option | Meaning |
|---|---|
| `--formats` | Comma list of `pdf`, `png`, `svg` and `html` (default `pdf`) |
| `--dpi` | Resolution of PNG files (default 300) |
| `--both` | Write a cross section and an S-factor version |
| `--legend` | Also write the legend as a PNG of its own |
| `--out` | Output folder (default: next to each layout) |

The command uses the same code as the app, so the matplotlib files are byte-identical. A layout that cannot be read or
drawn is reported, the others are still written, and the exit status is 1.

## Start from the application menu

Run this once:

```bash
./install_launcher.sh
```

It adds "AZURE2 Plotter" to the application menu. Right-click the entry to stop or restart the server.

- Run it again after you move or rename the folder: the entry stores its full path.
- `./install_launcher.sh --uninstall` removes the entry.
- The menu does not know about an environment you activated in a terminal. It uses a conda environment named `AZURE2` in
  `~/miniconda3` if there is one, and otherwise the system's `python3`. Install the Python packages in one of these.

## After an update

An open tab keeps the code it was loaded with. When the page has changed, the top bar shows **new version of the page: click to
reload**. If it says that the server is running older code, stop the app and start it again. On Linux, `./start.sh restart` does both.
