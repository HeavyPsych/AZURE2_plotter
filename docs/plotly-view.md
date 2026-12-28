# Plotly view

[Back to the README](../README.md)

The switch **matplotlib | Plotly** above the figure changes the preview from the publication figure to an interactive one.
Both are drawn from the same settings, and both open on the same axis limits.

## Work with the figure

- **Hover** a data point for its energies, angle, value with error, pull, file and author. Hover a fit for its energy and value.
- **Drag** to zoom, and double-click to go back. **Keep this zoom** makes the zoomed ranges the limits of the panels.
- **Click** a legend entry to hide or show that series. Click a panel to edit it.
- The **Figure** controls add the hover mode, spike lines, a range slider (grids with one row) and a transparent background.

## Save the figure

**Export** saves the figure as you see it, with the choices described in the [user guide](user-guide.md#export).

- **HTML** is the interactive figure in one file. It opens in any browser without internet.
- **PDF and SVG** have sharp lines and letters. A 3D plot inside them is a picture, at the DPI you choose, up to 384.
- **The PDF** has its fonts inside, so it looks the same on every computer. The browser makes it, and a 3D figure can take some seconds.
- **The legend file** has as many columns as you set under **Legend**. A figure without named series, such as a heat map alone, has none.
- An angle slider is saved at its first angle, except in HTML.

## Text sizes

**Text sizes** and the text size of the **Legend** belong to the view on screen. In the Plotly view an empty box follows matplotlib and shows
its size in grey. Type a number to give Plotly its own; the matplotlib figure does not change. **all as in matplotlib** empties the boxes.

## Size and distance of the axes

**Axes (Plotly view)**, on the left, sets the numbers and titles of the axes. 2D and 3D panels have their own boxes, and only the
kinds that are in the figure are shown. An empty box means the usual value, shown in grey. matplotlib ignores these settings.

| Setting | Meaning |
|---|---|
| **Text size** | Of the numbers and of the axis titles, in points. Usual: the Plotly sizes under **Text sizes** (0.8 times for 3D titles) |
| **Distance** | From the plot to the numbers, and from the numbers to the title, in points |
| **3D axis length** | Of the energy, angle and height axes. 1 is the usual length |

- The space around the panels grows with the sizes and distances, so that nothing is cut.
- In 2D, a negative first distance puts the numbers inside the plot. Plotly keeps the title clear of the numbers, so very small second
  distances change nothing.
- The length of a 2D axis follows from the size of the figure. A longer 3D axis makes the box smaller if it does not fit its panel.
  To make the whole 3D box larger, turn the mouse wheel over it.
- **Back to usual** empties the boxes.

## Views of a whole channel

In the panel editor, **View** offers four views that show every measured angle of one reaction channel at once. Only Plotly
draws them. matplotlib draws the panel's normal series instead and says so.

| View | What it shows |
|---|---|
| **3D surface** | The fit over energy and angle, with the data as points |
| **3D stacked curves** | One fit curve per measured angle, coloured by angle, with its data |
| **Heat map** | The fit over energy and angle, or the pull (data − fit)/σ of every point |
| **Angle slider** | One angle at a time, with a slider and a play button. It also works in the exported HTML |

### Choose what is drawn

Under **Channel** in the panel editor:

- **Quantity:** cross section or S-factor, and the unit. The S-factor is AZURE2's own column.
- **Run, channel and angles:** by default, the channel with the most angles, and all of them.
- **Data sets:** untick one to remove its points. The curve of its angle goes with the last data set at that angle. The surface
  and the heat map keep every angle.
- **Colours:** the colour scale, a log scale, and the colour bar on or off.
- **On the surface:** the grid lines (with their colour) and the curves of the angles.

Limits:

- Limits on the energy axis also rescale the height to the values inside them.
- Limits on the Y axis also set the range of the colours. An empty side is automatic.
- The S-factor of an elastic channel such as (p,p₀) grows by orders of magnitude at low energy. Use the log scale or limit the energy.
- Large values have their power of ten in the axis title, for example "S-factor (10⁶ MeV b/sr)".

### Mark the resonances

**Resonance markers** in the panel editor, with **Show levels**, work in every view of a channel:

- **3D surface and 3D stacked curves:** a line goes up the wall behind the box, with J^π at its end, and on over the surface (or from curve to curve) at the same
  energy. So you see which ridge belongs to which level. The wall is the one behind the box as the camera is saved; it does not follow a turn by hand.
- **Heat map and slider:** upright lines, as in a 2D panel. On the heat map they lie over the colours: choose white or another colour that shows.
- **Colours by J^π, labels, single levels and the choice of levels** are those of a 2D panel ([all settings](user-guide.md#resonance-markers)). In 3D the lines are drawn wider. Over the surface they are
  always unbroken, and black instead of the usual grey, which does not show there.
- **Line goes** (in 3D): the part up the wall and the part over the surface each have a switch.
- **A click on a J^π in the legend** hides its lines and its labels, in every view and in the saved HTML. In 3D the legend then stands at the bottom
  left, unless you choose its place under **Panel legend**.
- **Width lines** (in 3D, instead of the shading) are two thin lines over the surface at E_R ± Γ_tot/2. One outside the energies of the panel is left out.
- **Hidden behind the data?** Switch the data points off, or make them smaller, under **Channel**.

### Between the angles

**Between the angles, the surface is an interpolation, not an R-matrix calculation.** The figure says so. Untick **note on the figure** to
leave that line out, and say it in the caption instead. **Between angles** chooses how:

- **smooth** (the default): at each energy, a cubic spline in θ_c.m. through the extrapolated curves, or a curve that does not
  overshoot (PCHIP) where a fit without extrapolation takes part. It stays inside the angles covered.
- **straight lines:** joins neighbouring angles.

To test this on a p + ¹¹B run, one angle at a time was left out and predicted from the others, from 1.0 to 4.6 MeV c.m.
95% of the points were within:

| Channel | Smooth | Straight lines |
|---|---|---|
| (p,α₀) | 0.1% | 3.4% |
| (p,p₀) | 0.03% | 1.0% |

AZURE2 writes the fit only at the energies of the data. A surface over all energies needs `.extrap` curves at the angles of the
channel, with **Extrapolation (.extrap)** ticked. Without them, energies where fewer than two angles were measured stay empty,
and a warning says so.

At the edge the surface can have steps: a data set begins or ends there, and nothing is known beyond it. An angle is also left out where it has
no point for more than a tenth of the energy range, and where the angles beside it show a peak that it has no point on.

Data at 90° in the lab and at 90° c.m. are two angles, each with its own curve and slider step. Angular distributions (one energy, many
angles) are left out of these views, with a note: [draw them against angle](user-guide.md#angular-distributions).

θ_c.m. of one deck angle can change with energy. The surface and the smooth heat map follow it point by point. With straight
lines, the rows of the heat map sit at the mean angle, and a warning appears when the spread is over 0.5°.

### Turn a 3D view and save it

- Drag to turn the view, and use the wheel over the panel to zoom. The vertical axis stays upright.
- **The exports save the view you see.** For exact angles, type them under **Export**, **3D view to save**:
  - **around:** 0° is from the front (along the energy axis), 90° is from the side (along the angle axis);
  - **height:** 0° is level, 90° is straight above;
  - **distance:** smaller is closer.
- **Keep this camera** stores the view in the figure, so that a reload, a saved layout and the command line use it.
- **Camera** in the panel editor offers four ready views.
- **Size, height** below it sets the size of the plot and how high you look from. At 100% and the usual height, the plot fills its panel
  and stays inside it all the way round. From much higher, corners can be cut while it turns: use a smaller size.

In a narrow panel the 3D box is drawn smaller, so that its axis titles are not cut. Seen from above in a low panel, the title of
the vertical axis is left out, with a note.

### Let it turn by itself

Tick **Turn by itself** in the panel editor:

- **How:** all around, or back and forth over an angle that you choose.
- **Seconds per turn** and **direction** set the speed and the side.
- It turns at the size and height of the view on screen. Change them with **Size, height**, the wheel or by dragging: it waits while you hold it and
  goes on from there.
- It skips a few degrees at each quarter turn, where Plotly would put an axis title at the far corner.
- **Pause** is above the figure. The figure also waits while another tab of the app is open.
- The exported **HTML** turns too and has a button to pause. The other formats show one still view.

## Extrapolated curves

Tick **Extrapolation (.extrap)** above the figure to show the curves AZURE2 calculated with its test segments. This works in
Plotly and in matplotlib, in normal panels and in the channel views.

- Each curve is matched to the data by its channel and its angle (θ_c.m. within 0.1°).
- It is dashed, in the colour of the fit it continues.
- The surface and the heat map use the extrapolated curve where an angle has one. The 3D views and the slider also show angles
  that were calculated without data.
- **Extrapolated curves** in the panel editor sets one panel: shown or not, beside the fit or instead of it, and its look.
  **Show and hide** on the left sets the whole figure: as each panel says, in every panel, or nowhere.

### Use only a part of the curves

**Energy range**, under **Extrapolated curves** in the panel editor, sets the energies of the extrapolated curves that are used. The rest
is treated as if AZURE2 had not calculated it.

- An empty side is open. **Range is in** says which energy the limits are: E_x, E_c.m. or E_lab. Changing the bottom axis of the panel later
  does not move the range.
- It applies to the curves, the surface, the heat map and the slider of this panel, in Plotly and in matplotlib, and to extrapolated
  curves added by hand. Data and fits stay whole.
- A surface or heat map made of extrapolated curves covers only this range.
- **Angle range**, below it, does the same for the c.m. angles: only the curves at these angles are used, and the rest of the channel keeps its fit.
- **Use these ranges in every panel** copies both to the whole figure.

### Warnings

The app warns about a run without an `.extrap` file, a data set without a curve, a curve that differs from the fit by more than 5% at
the measured energies (it may come from other parameters), and an energy step too wide for a narrow peak.

## Differences from the matplotlib figure

- **TeX:** Plotly cannot mix TeX with plain text, so labels are converted (Greek letters, super- and subscripts, `\mathrm`,
  `\circ`, `\pm`, `\times`, `\cdot`, `\frac` and spaces). An unknown command is shown as written, with a warning.
- **Panel label shapes:** every shape is drawn as a rectangle, with a warning.
- **Spacing and tick positions** are Plotly's own.
