# Layout file format (version 1)

[Back to the README](../README.md)

A layout file is self-contained. `runs` embeds each run's `output_dir` and `deck`, so the file
rebuilds the figure on its own. Any field left out takes its default (`azplot/render.py`).

In `output_dir` and `deck`, `~` is the home folder. The app writes it that way in every file it makes, so a layout you share does not
contain your user name. A run outside your home folder keeps its full path, and the names of the folders below it stay, so look at them first.

```jsonc
{
  "version": 1,
  "runs": {"<id>": {"output_dir": "...", "deck": "...", "label": "...", "pair_labels": {}}},
  "figure": {
    "width_in": 7.5, "height_in": 5.0, "rows": 1, "cols": 1,
    "sharex": "none|all|col", "sharey": "none|all|row",
    "layout": "constrained|manual", "wspace": 0.05, "hspace": 0.08,
    "margins": {"left": 0.1, "right": 0.98, "top": 0.92, "bottom": 0.12},   // manual only
    "font_size": 15, "tick_size": 12, "label_size": 18,
    "grid": true, "grid_style": ":", "grid_alpha": 0.6,
    "supxlabel": null, "supylabel": null,          // null | "auto" | text
    "top_labels": "all|top_row", "hide_empty": true,
    "show_data": true,                             // false: fit curves only (no data series, no residual strips)
    "extrap": "panel",                             // .extrap curves: panel (as each panel says) | all | none
    "legend": {"mode": "panel|figure|none", "loc": "lower center", "ncol": 1, "fontsize": 14, "frameon": true},
    "plotly": {"hovermode": "closest|x unified", "spikes": true, "rangeslider": false,   // Plotly view only
               "background": "white|transparent",
               "text": {"font_size": null, "tick_size": null, "label_size": null, "legend_size": null},   // null: as in matplotlib
               // axes: pt; null: the font sizes above and the usual distances. tick_gap: plot to numbers, title_gap: numbers to title
               "axes2d": {"tick_size": null, "title_size": null, "tick_gap": null, "title_gap": null},
               "axes3d": {"tick_size": null, "title_size": null, "tick_gap": null, "title_gap": null,
                          "len_x": null, "len_y": null, "len_z": null}}   // length of the 3D axes, times the usual
  },
  "panels": [{
    "row": 0, "col": 0, "quantity": "xs|S", "y_unit": null,   // b|mb|ub or MeV b|keV b
    "x_bottom": "Ex|Ecm|Elab|angle", "x_top": "Ecm|Ex|Elab|null",   // angle: θ_c.m., for angular distributions; x_top is not used then
    "xlim": null, "ylim": null, "xlog": false, "ylog": false,  // xlim is in the unit of the bottom axis
    "xlabel": "auto", "ylabel": "auto", "toplabel": "auto",
    "title": "", "title_show": true,                          // false hides the title and keeps its text
    "text": {"s": "$150^\\circ$", "x": 0.95, "y": 0.95, "ha": "right", "va": "top",   // the panel label
             "fontsize": null, "color": "#000000",            // null: the axis-title size
             "shape": "square",   // none|square|round|round4|circle|ellipse|sawtooth|roundtooth|larrow|rarrow|darrow
             "pad": null,         // × font size; null: matplotlib's default (4 pt)
             "facecolor": "#ffffff", "alpha": 0.8, "edgecolor": "#000000", "lw": 0.0},  // alpha: fill only
    "legend": {"show": true, "loc": "best", "ncol": 1},
    "resonances": {"show": false, "run": null, "levels": "in_range",   // or a list of level indices; every view has them. run null: that of the first series, or of the channel
                   "level_keys": null,                                 // {"3": {"J", "pi", "E"}}: what each index was when it was chosen
                   "jpi": null, "max_width": null, "decays": false,    // with in_range: only these ("1-", "3/2+"), not wider than (keV), decaying into this channel
                   "color_by": "one|jpi|parity",                       // one: "color"
                   "colors": {}, "in_legend": true,                    // {"1-": "#0072B2"} or {"+": ...}: instead of the usual colour
                   "color": "#666666", "ls": "--", "lw": 1.0, "alpha": 0.8,
                   "label": "jpi", "label_decimals": 2,                // jpi, E and G (the width) joined by "+", or "none"
                   "label_color": null,                                // null: that of the line
                   "label_pos": "top|bottom", "rotation": 90, "fontsize": 12,
                   "level_opts": {},                                   // {"3": {"color", "ls", "lw", "label", "no_label", "dx", "dy"}}: one level; dx, dy in pt
                   "wall_line": true, "surface_line": true,            // 3D views: up the wall, over the surface
                   "width_shade": false, "shade_alpha": 0.15},         // 3D views: two lines at E_R +- Gamma/2 instead
    "residual": {"show": false, "kind": "pull|ratio", "height_ratio": 0.3, "ylim": null, "ylabel": "auto"},
    "extrap": {"show": false, "fit": true,                    // .extrap curves; fit false: they replace the fit curve
               "label": "extrapolation", "color": null, "ls": "--", "lw": 2.0,    // null: the colour of the fit
               "emin": null, "emax": null, "eframe": "Ex|Ecm|Elab",    // energies used (null: open), and what they are
               "amin": null, "amax": null},                            // the same for the angles, in degrees θ_c.m.
    "view": "2d|surface|stacked|heatmap|slider",              // all but 2d: Plotly view only
    "channel": {"run": null, "entrance": null, "exit": null,  // null: first series' run, the pair with most angles
                "angles": "all",                              // or [min, max] in degrees θ_c.m.
                "colorscale": "Viridis", "zlog": false, "show_data": true, "errorbars": true,
                "marker": "o", "ms": 5, "data_color": null, "fit_color": "#000000", "fit_lw": 2.0,
                "camera": "default|top|front|side",           // or a kept view: {"eye": {"x","y","z"}, "center": .., "up": +z}
                "heat": "fit|pull", "contour": false,
                "colorbar": true,                             // the colour scale at the right (surface and heat map)
                "between": "smooth|linear",                   // surface and heat map between the angles
                "curves": true, "grid": true,                 // on the surface: the curves of the angles, grid lines
                "grid_color": "#ffffff",
                "note": true,                                 // the line "between the angles: ..." on the figure
                "spin": {"on": false, "seconds": 30, "direction": "left|right",   // turns by itself (page and HTML export)
                         "mode": "turn|swing", "swing": 30},  // swing: degrees to each side
                "hidden": []},                                // data sets switched off, as segment_key entries
    "series": [{
      "run": "<id>", "kind": "data|fit|extrap|band|calc|near",   // calc, near: see below
      "segment": 12,                     // 1-based order among active data segments
      "segment_key": {"file": "b1pa0S2.dat", "exit": 2, "angle": 150.0, "entrance": 1, "occurrence": 0,
                      "emin": 0.1, "emax": 5.0},              // MeV, lab, as in the deck; "twins": true if the deck has it twice
      "test": null,                      // test-segment index for extrap (and .extrap.band)
      "entrance": null, "exit": null, "energy": null, "eframe": "Elab|Ecm|Ex",   // calc: the angular distribution of a channel at one
      "window": 0.02,                    // energy (MeV), from the extrapolated curves; near: the points measured within window (MeV) of it
      "label": "Mashkarov (1975)", "in_legend": true,
      "color": null, "marker": "o", "ms": 5, "mec": "black", "mew": 0.8, "mfc": null, "alpha": 1.0,
      "errorbars": true, "capsize": 3, "elinewidth": 1.0, "ecolor": null,
      "ls": "-", "lw": 2.0, "zorder": null, "band_alpha": 0.3, "band_line": true
    }]
  }]
}
```

Older layouts with `"box": true` or `false` in `text` are read as shape `square` or `none`.

`segment_key` is the stable reference. It survives segments being switched on or off in the deck, also when the deck has the same file,
channel and angle more than once (`twins`): the energy range then tells them apart. `emin`, `emax` and `twins` may be missing, as in older
layouts, and `occurrence` counts instead.
If it matches no active segment, the series is not drawn and the preview warns, naming the file and angle;
`segment` is used only when there is no `segment_key`.
In a legend, `data` series with the label that the app gave them are merged when authors, year and look are the same (`render.one_per_source`).
The file keeps their labels.
The fits of several runs are plain series, one `fit` per run. A `data` series with `"mfc": "none"` beside the points of another run holds the
points that its own run was fitted to.
`ylim` is in the panel's quantity and unit: exporting "both" draws the other quantity with automatic y limits.
