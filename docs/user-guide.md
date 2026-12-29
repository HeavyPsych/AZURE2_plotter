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

## About

The first tab, and the one that opens in a browser that has not used the app before. After that, the app opens the tab you used last.

- **The six windows** stand for the other tabs, each with a drawing of what that tab makes. Click one to open the tab. The button above them leads to
  your runs.
- **Your first figure** has the four steps from a run to a file. They are the same as in the README. Without a run of your own, start with the
  [example](#runs).
- Below are why the app was made, how it works with AZURE2, what it never does, what AZURE2 is for, how to help, and what to cite. The table
  **AZURE2 writes** shows lines as AZURE2 writes them, with what the app adds on the same row. Its numbers are made up.

Behind the page, in the place of the atom, two nuclei meet and form a compound nucleus, and it breaks up, each time in another of five ways: one disc
of either colour, a group of four, a gamma ray (the wave), or one disc and then three groups of four. The rays shoot out when the two nuclei have become
one, and go out when it breaks up. It is no particular reaction. It stops while you work in another program, and it is a still picture if your system
asks for less motion.

- **User guide**, **Report a problem**, **Propose a change** and **See the code** open GitHub in a new browser tab. These links and the ones to AZURE2 are the
  only things in the app that need internet.
- **Cite the app** and **Cite AZURE2** are at the bottom, each with its own **Copy BibTeX**. The entry of the app is made from `CITATION.cff`, for the version that
  you have.
- **Your version** gives the version and the build of the page. Name them when you report a problem.

## Runs

A run is an AZURE2 output folder plus the deck (`.azr`) that produced it.

- Type the output folder and click **Find decks**. The app suggests the decks whose `<config>` writes to that folder.
- If the deck has changed since the run, use a copy of the deck as it was then. With a changed deck the app matches AZURE2's blocks to the
  data sets by angle and energy, leaves out what it cannot match for certain, and says so.
- **Open the example** adds a run that comes with the app, for a first look without a run of your own: <sup>12</sup>C + p, a test case of AZURE2, with 16 data
  sets and curves without data. [Its description](../example/13N/README.md) says why some of its χ² are so large.
- **1 problem** beside a run means that its output has something missing or not a number. **Results** says what.
- **Edit pair labels** changes how a particle pair is named in this run. Labels can contain TeX.
- The level scheme of the selected run is drawn beside the list: one column per Jπ, shading as tall as Γ_tot, and dashed
  lines at the particle thresholds. Click a level to see its partial widths in **Results**. Levels without channels are left out.

## Figure

The controls on the left set the whole figure. The panel editor on the right sets the selected panel.

### Grid and size

- Choose any number of rows and columns. Click a cell of the grid map to edit that panel. Shift-click a cell to move the
  selected panel there.
- **Suggested** offers grids with a figure size and text sizes that go together: for a full page, half a page or a slide, and for a large sheet (A3) if there are many panels.
  Put in your document at that size, the text can be read without zooming. Each says how many cells stay empty and how large the
  numbers are. One **Undo** reverts it.
- **Text sizes** set the base text (panel titles and common axis labels), the tick numbers, and the axis titles. They belong to the view on
  screen: the Plotly view follows matplotlib until you type its own.
  There, [the axes have their own sizes and distances](plotly-view.md#size-and-distance-of-the-axes) too.
- If legend entries are wider than the panels, the columns are pushed apart. A note says so and offers a fix.

### Series

- **+ Add** lists the data sets, fits, extrapolations and bands of a run. Click a column header to sort the list. θ sorts by
  increasing emission angle, with angular distributions (by energy) and angle-integrated data sets last. The second menu shows only one kind.
- **Fill grid** makes one panel per ticked data set, in the order shown. It can bring the
  [fits of other runs](#fits-of-several-runs) too.
- **Sort by angle** orders the series already in a panel. Each fit stays with its data, and every colour stays.
- Click a series to change its colour, marker, line and **Legend label**.
- Data of the same authors and year stand once in a legend if they look the same. Data sets that differ in colour or marker inside one panel
  keep their own entries, because there the look tells the angles. A label you typed is never merged. Authors and year come from
  the `source` of the data file in `segments.json` beside the deck, if you have one, or from a file name such as `Forsyth1965_a0_8deg.dat`.

### Fits of several runs

Compare runs that were fitted to the same data, in all panels at once.

**In a new figure.** Click **+ Add**, choose a run and tick its data sets. Under the list, tick the other runs in **Fits of other runs to the same
data**. Then use **Fill grid**, **Add to panel** or a suggested grid. Each panel gets the points once and one curve per run. A grid of
several panels gets one legend for the whole figure.

**In a finished figure.** Open **Runs in this figure**, on the left. Tick a run to draw its fits in every panel with data that it was fitted to.
Untick it to take them away. The pen beside a run changes its name, colour and line in every panel. To change one panel only, use its **Series**.

What counts as the same data:

- The same file, the same channel and the same angle. If a deck uses a file more than once, the energy range has to agree too.
- **Hollow points** mean that the run used the same file with another angle, or with points more than 1% higher or lower. Its fit
  was made to those points, so they are drawn too, in its colour. The list says which panels, both angles and the largest difference.
- If the app cannot tell which data set it is, it draws nothing.

Good to know:

- The first run is black and solid. The next ones get another colour and another line style, so that they differ in black and white too.
- In a panel with several data sets, colour tells the data sets, and runs differ by line style only.
- "R-matrix fit" becomes the name of the run when there are two. Names you typed stay.
- The legend names the authors and year of the data, for example "M. Munch et al. (2020)". Data of other authors get another marker. If the
  authors are not known it says "data".
- 3D views, heat maps and the angle slider show one run. A residual strip shows the runs whose points are drawn.

### Axes

- Choose cross section or S-factor, and the unit.
- Choose the energy on the bottom and top axes: E_x, E_cm or E_lab.
- Set limits, a log scale and your own axis titles.
- Add a residual strip, or mark the resonances (see below).

### Resonance markers

**Resonance markers → Show levels** in the panel editor marks the levels of the run: dashed lines with J^π, and Γ_tot as a shaded band if you like. They also
work in the [3D views, the heat map and the slider](plotly-view.md#mark-the-resonances). You can set:

- **Which levels:** all in the range, or the ones you tick. Of all in the range you can leave out those wider than a value in keV (background levels),
  those that do not decay into the channel of the panel, and single J^π.
- **Colour by:** one colour, J^π or parity, with an entry in the legend for each. A J^π has the same colour in every figure and every run, and you can change
  it. 0⁺, 1⁻, 2⁺, 3⁻ and 4⁺ have the five colours that are easiest to tell apart; with more than about five, keep the labels on.
- **Label:** any of J^π, E_x (with its decimals) and Γ, in the colour of the line or in one of its own.
- **Single levels:** **Style** beside a level gives it its own colour, line and label (LaTeX works), hides its label, or moves it by some points, for
  example where labels crowd. **Style\*** marks a level that has settings of its own. They stay with the level when the deck gains or loses one.

### Angular distributions

An angular distribution is a data set measured at one energy over many angles. The app knows it by its points: one energy, within 1 keV,
and more than one angle. Lists and tables give the angles that were measured, such as `16 to 167° c.m.`, and its name ends with E_lab.

- **Where the energy stands.** **+ Add** has the column E_lab. In the list of series, data, fit, band and calculated curve have it beside their name,
  and so does the cell of the panel in the grid. In the legend a new data set is called `p0 Author (2001), E_lab = 2.20 MeV`. Two measurements of
  one year at one energy keep the names of their files there.
- **One legend for the figure** gives the authors once only where the corner or the title of each panel says the energy. Otherwise each
  distribution keeps its own entry.
- **Bottom axis: Angle (c.m.)** draws data and fit against θ_c.m. An empty panel, and the panels of **Fill grid**, choose it themselves when all they
  get are distributions. **Fill grid** writes the energy in the corner.
- **Angular distribution at an energy**, in the panel editor, draws one at an energy where nobody measured or calculated a distribution. Choose
  the run, the channel and the energy, and press **Add the distribution**. The panel must be empty or have Angle (c.m.) as bottom axis.
  - The curve is made of AZURE2's `.extrap` curves at single angles, all read at that energy. So the deck needs test segments at three or more
    angles, and a run of AZURE2 without data (menu choice 3).
  - Between the calculated angles it is interpolated, not an R-matrix calculation. The app says how many angles there are, and warns when two are
    more than 12° apart. For elastic scattering of charged particles the Rutherford part is taken out first, because the rest is smooth.
  - **Data points within** adds the points of the channel measured close to the energy, from every data set: of each set and angle the nearest one.
  - Under **Series** the energy, its frame and the window can be changed. The name in the legend follows.
- Several energies fit in one panel. **Extrapolation (.extrap)** adds AZURE2's curve at the same energy, if the deck has a test segment over the angles.
- There is no top axis and there are no resonance markers against angle. Data at one angle are left out, with a note.
- Against an energy, the points of a distribution stand above each other. A note says so.
- Panels against angle and against energy never share an x axis, and a figure with both has no common x label.
- 3D views, heat maps and the angle slider need data at one angle over many energies. They leave distributions out and say how many.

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

This is the text in a corner of a panel. **Fill grid** writes the angle there, or the energy of an angular distribution.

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
- **Angle range**, in the same place, uses only the curves at these c.m. angles, in 2D panels and in the Plotly channel views. An empty box is open.
  An angular distribution is cut at the limits, and curves without an angle stay. The list of curves shows only those inside the range.
  **Use these ranges in every panel** copies both ranges.

### A 3D view, heat map or slider in matplotlib

matplotlib does not draw these views. It draws the 2D series of the panel, and without any the panel is empty.
**Draw its data sets as 2D curves**, at the top of the panel editor, adds the ticked data sets of the channel with their fits, one
colour for each angle. The view stays as it was in Plotly. The angle limits of the view are not applied, and with more than 8 data
sets the panel's legend starts hidden.

### Export

**Export** saves the figure of the view on screen, matplotlib or Plotly, with the same choices in both.

- **Formats:** tick one or more of PDF, PNG, SVG and HTML. HTML is always the interactive Plotly page, which opens without internet.
- **Both σ and S** makes `<name>_cross_section` and `<name>_s_factor`, each in every ticked format.
- **Legend file** adds the legend alone, `<name>_legend`, in every ticked format, or as PNG if only HTML is ticked. It has every entry once,
  also when the figure hides its legend.
- **Download** gives one file as it is. From two files on, it gives one zip with everything in it, and with `<name>.layout.json`, from which
  the command line rebuilds the figure.
- **Save to folder** writes the same files into a folder. A file of the same name there is replaced.

[Plotly view](plotly-view.md#save-the-figure) says what is different in the files of Plotly.

### Handy to know

- Undo and redo: the buttons above the figure, or Ctrl+Z and Ctrl+Shift+Z.
- Drag a box on the preview to zoom, and double-click to reset. The readout gives the cursor position in all three energy
  frames, or the angle.
- A saved figure has its own address: `http://127.0.0.1:8765/?layout=<name>#figure`.
- The figure you are working on is kept in the browser, so it survives a reload. The undo history does not.

## Results

- **χ²** is computed from the `.out` columns. `chiSquared.out` is shown as a cross-check and flagged when it is out of date.
  - **norm** is the factor on the data of a segment. A fixed one is grey. A free one has its error from the deck, and is marked when the fit moved it
    by more than twice that error; hold the mouse on it to see how far, and what it adds to χ². Fitted norms come from `chiSquared.out`, so they
    are missing when that file is older than the output.
  - Points that AZURE2 fits without, because a limit in the deck was rounded and they lie just outside it, are said at the top.
- **Report (PDF)** writes the fit on a few A4 pages, usually three. It names the output folder and the deck, not where they are.
  - *Page 1 stands alone:* χ², what to check, the channels with χ²/N of every data set as a dot, χ² per point against energy with the levels, how far
    the points are from the fit, and the data sets that add most to χ².
  - *Page 2* shows the first six of those with their fit and (data − fit)/error.
  - *Page 3* has all levels, with what they decay to and the channel nearest to its Wigner limit, and the norms.
  - **To check** says what AZURE2 does not: data left out, levels wider than the Wigner limit in one channel (those far from the data are counted apart, as
    background levels often are), data sets where a single point has more than half of χ², and data sets that another norm would help most.
  - **best norm** is the factor on the data of one set that gives its lowest χ² with the fit as it is. In bold, it takes more than half of χ² away, and no single point is to blame: then
    the scale of the data is off rather than the shape of the fit. It is not a fit: the levels would move too if the norm were free.
- **Published levels** puts energies and widths from the literature beside those of the run. The app looks nothing up: type or paste them, one level
  per line, as `16.1060(8)  2+  5.3(2) keV`.
  - E_x is in MeV and the width in keV, unless a unit follows. Errors can be `5.3(2)`, `5.3 ± 0.2` or a column of their own. `?` is a J^π that is
    not known, `(2+)` one that is not certain, `<` a limit, and `-` no width. What follows the width is a note, and `#` starts a comment.
  - A level goes with the one of the same Jπ that is nearest in energy, up to 0.5 MeV away; an unknown Jπ with the nearest level left, up to 0.2 MeV.
  - A difference of more than twice the published error is marked. A level whose energy the deck holds fixed says so: there the energy is what was
    typed in the deck, not a result.
  - **Save table** keeps it for all runs, in the folder `state/` of the app. **LaTeX** makes a table of it.
- **Levels** lists ℓ (for γ channels the multipole), s, γ_int, Γ or ANC, θ² and θ̃² beside the level scheme. The last row of each
  level has Γ_tot and the sums of θ² and θ̃² over its channels. Values and sums above 1 are highlighted.
  - **Click a column heading to sort the levels:** once for up, again for down, a third time for the order of the deck. A level keeps its channels
    together. Γ, θ² and θ̃² go by the value in the last row of the level; pair, kind, ℓ, s and γ_int (by size, whatever the sign) go by its first
    channel. The channels inside each level are sorted the same way. Missing values go last. The levels in **Compare** sort the same way.
- **Fit progress** reads `run.log` and refreshes while a fit runs.
- **Names of channels:** the tables and the report have the names of the figures, ¹²C + p₀ and ¹²C*(4.44) + p. A name typed under **Runs, Edit pair labels**
  wins there. Beside other text the name is short: p₀ is the ground state, p(4.44) the state at 4.44 MeV, in every deck the same. With data from
  two entrance channels the entrance stands in front: p → p₀, α → p₀. Legends, file names and CSV have plain letters: p0, p(4.44), p>p0. Figures saved before 2026-12-27 keep their texts, such as p1.
- **Compare** shows two runs side by side, per channel, per segment and per level. Channels are joined by their nuclei and the nearest energy of the
  state, up to 0.1 MeV apart: "p(1.64) / p(1.68)" is one state with two energies in the two decks. A data set or a level that only one of them has is listed with "–" for
  the other. Levels of the same Jπ are paired closest first, up to 0.5 MeV apart. An ANC (`C = …`) and a width have no change in %.
- "–" stands for a number that is missing or is `nan` in AZURE2's output. The reason is at the top of the page.

The definitions of θ² and θ̃² are in [Physics conventions](physics-conventions.md).

## Spectrum

The level scheme of the compound nucleus, as a figure of its own.

- **Levels:** tick single levels or a whole Jπ. **Style** gives one level its own colour and an extra text.
  - **Leave out the background levels** drops those that stand for what lies outside the data, so that they do not squash the others: levels more than
    0.5 MeV above the last data point, and three or more at exactly the same energy, wherever that is. The list marks them. It is a guess from the
    energies, so look at the marks. Bound levels below the data always stay.
- **Outgoing channels:** tick the pairs to draw, γ final states included. Each has a line at its threshold (for γ, at the
  energy of the final state), a colour, a name and an energy. **Labels** sets where the name and energy go.
  - **Channels outside the range at the edge** writes the name and energy of a channel below or above the picture at the right corner of the frame, with a
    small arrow. The nearest one stands next to the frame. To see its line, widen the range, or set **Automatic range** to all thresholds.
  - **Only levels that decay to these channels** leaves out levels whose width is zero in every ticked channel.
  - **Decay arrows** draws one arrow per level and channel, above a branching (partial width over Γ_tot) that you set.
- **Very wide levels:** the shading is as tall as the width of the level. One that is wider than half of the picture would fill its column and hide the rest,
  so it fades out a quarter of the picture away from the level. **Shade all of the width** draws it in full.
- **Look:** one column per Jπ or a single stack, the energy range, shading, colours, sizes, the sides of the frame, and the name of
  the nucleus. The figure is as wide as its columns need until you type a width. Clear the box to go back.
- **Download:** PDF, SVG, PNG, JPG, or CSV with the widths in MeV. An empty cell in the CSV means there is no such channel, or that it
  is bound and has an ANC instead.
- **Save settings** writes `<name>.spectrum.json`, which **Open settings** reads back. The chosen levels are found again by Jπ and
  energy, and one that is gone is said. A file saved before 2026-12-29 keeps its picture: wide levels in full, and no channels at the edge.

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
| **Correlations** | The matrix of correlations, rank correlations or covariances. Click a cell, or a pair in the list, and the page moves to the plot of that pair. Up to 8 parameters make a corner plot |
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
**Likelihood**. "Do not use yet" stands on every table and in every download. Figures say "not converged", unless you switch
that off under **Customize**, **Size and title**.

### Choices

- **Leave out** is the number of steps at the start that do not count. The app suggests one.
- **Signs of widths:** the data do not fix the sign of all widths of a level together. **Sizes only** ignores the signs. **Aligned**
  turns whole levels so that every sample has the signs closest to the best sample, except a level in which external capture ends. **As stored** changes nothing. See
  [Physics conventions](physics-conventions.md).
- A width that is compatible with zero is given as an upper limit (95 %).
- **Prior**, under **Customize**, appears only when the priors in the deck give the log prior that is in the file.

### Change how the figures look

**Customize**, beside the names of the views, opens a panel at the right. It is open at first in windows of 1760 px or more. In smaller ones it
makes the figure on the page smaller; the downloaded file keeps its size.

| Section | What it changes |
|---|---|
| **Style** | Use a ready style (Standard, Greyscale for print, Large text for slides), or save your own under a name |
| **Size and title** | Title, width, height, columns, resolution of a PNG, transparent background, the mark "not converged" |
| **Text sizes** | Numbers, axis titles, names, legend and title |
| **What is drawn** | Each thing in the figure: show or hide it. **Change** opens its colour, thickness, line and opacity |
| **Grid and legend** | Grid lines and their look. Place, columns and frame of the legend |
| **Texts and axes** | Your own entries in the legend, axis titles and limits. An empty box gives back the automatic one |

- **What belongs to what.** The look is the same in all figures of the tab. Title and size belong to one kind of figure. Axis titles and limits
  belong to one chain: a limit of a parameter holds in Traces, Posteriors, Compare and the plots of pairs.
- In **Correlations**, choose at the top of the panel which of the three figures you change.
- **Limits** are typed in the unit shown, and stay right when the unit changes. Limits that make no sense are not used, and a note says so.
- **Texts** can have LaTeX, such as `$\Gamma_p$ (keV)`.
- **A saved style** keeps colours, lines, text sizes and what is shown. Titles, sizes, texts, limits and the mark are not in it. Styles are
  kept on your computer, in `state/mcmc_styles.json`.
- The downloaded file is the figure that you see. The colours beside the tables of **Compare** are those of the figure.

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

- Four tables: partial widths with Γ_tot, reduced widths with Wigner limits, levels beside published ones, and data sets with N and χ²/N.
  The published levels are those typed in [Results](#results), and keep the digits and errors they were typed with.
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
- A table of more than 40 data sets goes on over the pages (`longtable`), with the heads of its columns on each.
- Copy the `.tex` or download it. **Compile PDF preview** runs pdflatex, and says when a table stands out of the page by more than 1 cm, and what
  makes it smaller. The page is A4 with margins of 1.5 cm: yours may hold less.
- If the run's output has a problem, such as a level that could not be read, it is shown above the table and written at the top of the
  `.tex` as a line that starts with `% Check:`.
- Your document needs `\usepackage{amsmath, multirow, hhline, makecell, booktabs, longtable, arydshln, graphicx}`. Load `arydshln` after
  `makecell` and `longtable`: the other way round LaTeX stops with "Undefined control sequence" or hangs.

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
| `--legend` | Also write the legend alone, in each format (PNG for `html`) |
| `--out` | Output folder (default: next to each layout) |

The command uses the same code as the app, so the files are byte-identical to those of the matplotlib view. The PDF, PNG and SVG of the
Plotly view are drawn by the browser, so only the page can make them. A layout that cannot be read or
drawn is reported, the others are still written, and the exit status is 1.

## Start from the application menu

Run this once:

```bash
./install_launcher.sh
```

It adds "AZURE2 Plotter" to the application menu. Right-click the entry to stop or restart the server.

- Run it again after you move or rename the folder: the entry stores its full path.
- `./install_launcher.sh --uninstall` removes the entry.
- The menu does not know about an environment you activated in a terminal. It uses the `.venv` in the folder of the app, which the README
  installs. Without one it takes a conda environment named `AZURE2` in `~/miniconda3`, and otherwise the system's `python3`.

## After an update

An open tab keeps the code it was loaded with. When the page has changed, the top bar shows **new version of the page: click to
reload**. If it says that the server is running older code, stop the app and start it again. On Linux, `./start.sh restart` does both.
