"""Layout JSON -> matplotlib Figure -> PDF / PNG / SVG.

The browser preview and every export go through build_figure() with the same figure size;
only the dpi differs, so the preview is the exported figure.
"""
from __future__ import annotations

import copy
import io
import re
import threading

import matplotlib

matplotlib.use("Agg")
import matplotlib.style as mstyle  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import cbook, transforms  # noqa: E402
from matplotlib.colors import to_rgba  # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.mathtext import MathTextParser  # noqa: E402
from matplotlib.patches import BoxStyle  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.ticker import ScalarFormatter  # noqa: E402

from . import angular, markers, outputs, physics, style  # noqa: E402
from .run import ONE_ENERGY, is_distribution  # noqa: E402
from .tex import tex_source  # noqa: E402

RENDER_LOCK = threading.Lock()

XS_UNITS = {"b": 1.0, "mb": 1e3, "ub": 1e6}
S_UNITS = {"MeV b": 1.0, "keV b": 1e3}
UNIT_TEX = {"b": "b", "mb": "mb", "ub": r"$\mu$b", "MeV b": "MeV b", "keV b": "keV b"}

DEFAULT_FIGURE = {
    "width_in": 7.5, "height_in": 5.0, "rows": 1, "cols": 1,
    "sharex": "none", "sharey": "none",          # none | all | col (x) / row (y)
    "layout": "constrained",                      # constrained | manual
    "wspace": 0.05, "hspace": 0.08,
    "margins": {"left": 0.1, "right": 0.98, "top": 0.92, "bottom": 0.12},
    "font_size": 15, "tick_size": 12, "label_size": 18,
    "grid": True, "grid_style": ":", "grid_alpha": 0.6,
    "supxlabel": None, "supylabel": None,         # None | "auto" | text
    "top_labels": "all",                          # all | top_row
    "hide_empty": True,
    "show_data": True,                            # false: fit curves only (no data series, no residual strips)
    "extrap": "panel",                            # .extrap curves: panel (as each panel says) | all | none
    "legend": {"mode": "panel", "loc": "best", "ncol": 1, "fontsize": 14, "frameon": True},
    # used only by the Plotly view (azplot/plotly_fig.py); matplotlib ignores them
    "plotly": {"hovermode": "closest", "spikes": True, "rangeslider": False, "background": "white",
               # its own text sizes, pt (null: those above, legend_size: that of the legend)
               "text": {"font_size": None, "tick_size": None, "label_size": None, "legend_size": None},
               # numbers and titles of the axes, pt (null: the font sizes above, the usual gaps); lengths: x times the usual
               "axes2d": {"tick_size": None, "title_size": None, "tick_gap": None, "title_gap": None},
               "axes3d": {"tick_size": None, "title_size": None, "tick_gap": None, "title_gap": None,
                          "len_x": None, "len_y": None, "len_z": None}},
}
# Plotly-only panel views. "2d" is the normal panel; the others draw a whole reaction channel
# (all angles of one entrance -> exit pair of one run) and are drawn only by the Plotly view.
VIEWS = {"2d": "2D", "surface": "3D surface", "stacked": "3D stacked curves", "heatmap": "heat map",
         "slider": "angle slider"}
DEFAULT_PANEL = {
    "row": 0, "col": 0, "quantity": "xs", "y_unit": None,
    "x_bottom": "Ex", "x_top": "Ecm",
    "xlim": None, "ylim": None, "xlog": False, "ylog": False,
    "xlabel": "auto", "ylabel": "auto", "toplabel": "auto",
    "title": "", "title_show": True,         # title_show False hides it and keeps its text
    # the panel label (e.g. the angle); shape is a matplotlib BoxStyle name or "none". The defaults
    # are the original look: white box at 80% opacity, no border, 4 pt padding (pad None).
    # show False hides it and keeps its text.
    "text": {"show": True, "s": "", "x": 0.95, "y": 0.95, "ha": "right", "va": "top", "fontsize": None, "color": "#000000",
             "shape": "square", "pad": None, "facecolor": "#ffffff", "alpha": 0.8, "edgecolor": "#000000", "lw": 0.0},
    "legend": {"show": True, "loc": "best", "ncol": 1},
    "resonances": {"show": False, "run": None, "levels": "in_range", "color": "#666666", "ls": "--",
                   "lw": 1.0, "alpha": 0.8, "label": "jpi", "label_pos": "top", "rotation": 90,
                   "level_keys": {},      # {"<number>": {"J", "pi", "E"}} of the chosen levels, for when the deck changes
                   "fontsize": 12, "width_shade": False, "shade_alpha": 0.15,
                   # what a colour stands for: one | jpi | parity. colors: {"1-": "#..."} (or "+", "-") instead of the usual one; in_legend: an entry for each
                   "color_by": "one", "colors": {}, "in_legend": True,
                   "jpi": None, "max_width": None, "decays": False,       # with in_range: only these J^pi, not wider (keV), decaying into the panel's channel
                   "label_decimals": 2, "label_color": None,              # label: jpi, E, G joined by "+", or none; color None: that of the line
                   "level_opts": {},      # {"<number>": {"color", "ls", "lw", "label", "no_label", "dx", "dy"}}: one level alone; dx, dy in pt
                   "wall_line": True, "surface_line": True},              # 3D views
    "residual": {"show": False, "kind": "pull", "height_ratio": 0.3, "ylim": None, "ylabel": "auto"},
    # AZURE2's extrapolated curves (.extrap) at the angles of this panel's segments, or of its channel view.
    # fit False: they replace the fit curve. color None: the colour of the fit (or the angle) they continue
    # emin, emax: only this energy range of the curves is used (null: open); eframe: Ex | Ecm | Elab, null as x_bottom
    # amin, amax: only the curves at these c.m. angles, deg (null: open). Curves without an angle are not affected
    "extrap": {"show": False, "fit": True, "label": "extrapolation", "color": None, "ls": "--", "lw": 2.0,
               "emin": None, "emax": None, "eframe": None, "amin": None, "amax": None},
    "view": "2d",
    # the channel shown by a non-2D view (Plotly only). run/entrance/exit None: picked automatically.
    # angles: "all" or [min, max] in theta_cm degrees.
    "channel": {"run": None, "entrance": None, "exit": None, "angles": "all", "colorscale": "Viridis",
                "zlog": False, "show_data": True, "errorbars": True, "marker": "o", "ms": 5,
                "data_color": None, "fit_color": "#000000", "fit_lw": 2.0, "camera": "default",
                "heat": "fit", "contour": False,
                "colorbar": True,         # surface and heat map: the bar with the colour scale, at the right
                "between": "smooth",      # surface and fit map between two angles: smooth | linear
                "curves": True,           # surface view: the curves of the angles, drawn on the surface
                "grid": True,             # surface view: thin lines at round energies and angles, on the surface
                "grid_color": "#ffffff",  # light by default, to stay apart from the black curves
                "note": True,             # surface view: the line that says it is interpolated between the angles
                # 3D views, in the page and in the HTML file: turn by itself. seconds: one full turn, or once there and back
                # direction: left | right, mode: turn | swing (back and forth, by +- swing degrees)
                "spin": {"on": False, "seconds": 30, "direction": "left", "mode": "turn", "swing": 30},
                "hidden": []},            # segment_keys of the data sets that are not shown
    "series": [],
}
DEFAULT_SERIES = {
    "run": None, "kind": "data", "segment": None, "segment_key": None, "test": None,
    # kind calc: the angular distribution of a channel at one energy, from the extrapolated curves; near: the points measured within
    # window (MeV) of that energy. eframe: Elab | Ecm | Ex
    "entrance": None, "exit": None, "energy": None, "eframe": "Elab", "window": 0.02,
    "label": None, "color": None, "marker": "o", "ms": 5, "mec": "black", "mew": 0.8, "mfc": None,
    "alpha": 1.0, "errorbars": True, "capsize": 3, "elinewidth": 1.0, "ecolor": None,
    "ls": "-", "lw": 2.0, "zorder": None, "in_legend": True, "band_alpha": 0.3, "band_line": True,
}


def _merge(defaults, given):
    out = copy.deepcopy(defaults)
    for k, v in (given or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def normalize(layout):
    """Fill every default so the renderer and the UI agree on one complete layout."""
    lay = dict(layout or {})
    lay["version"] = 1
    lay["runs"] = dict(lay.get("runs") or {})
    lay["figure"] = _merge(DEFAULT_FIGURE, lay.get("figure"))
    panels = []
    for p in lay.get("panels") or []:
        t = p.get("text")
        if isinstance(t, dict) and "box" in t:      # layouts before label shapes: box true/false
            t = dict(t)
            box = t.pop("box")
            t.setdefault("shape", "square" if box else "none")
            p = dict(p, text=t)
        q = _merge(DEFAULT_PANEL, {k: v for k, v in p.items() if k != "series"})
        if q["quantity"] not in ("xs", "S"):
            raise ValueError(f'quantity must be "xs" (cross section) or "S" (S-factor), not {q["quantity"]!r}')
        q["series"] = [_merge(DEFAULT_SERIES, s) for s in p.get("series") or []]
        panels.append(q)
    lay["panels"] = panels
    return lay


# ------------------------------------------------------------------ the runs of a figure
def readable(get_run, runs=None):
    """get_run (run id -> Run or None) that gives None for a run whose deck or output cannot be read, so that it costs only its own
    panels. Its missing(run id) says what to tell the user. runs: the layout's, for their names."""
    if hasattr(get_run, "missing"):
        return get_run
    seen, why = {}, {}

    def get(run_id):
        if run_id not in seen:
            seen[run_id] = None
            try:
                run = get_run(run_id)
                if run is not None:
                    run.segments()
                seen[run_id] = run
            except (OSError, ValueError, LookupError, TypeError) as e:
                why[run_id] = str(e)
        return seen[run_id]

    name = lambda run_id: ((runs or {}).get(run_id) or {}).get("label") or f"'{run_id}'"
    get.missing = lambda run_id: f"run {name(run_id)} cannot be read: {why[run_id]}" if run_id in why else f"run {name(run_id)} is not loaded"
    return get


# ------------------------------------------------------------------ series resolution
def resolve_segment(run, series, segs=None):
    """Global active order of the series' segment; prefers the stable segment_key. segs: run.segments()[0], if known"""
    segs = run.segments()[0] if segs is None else segs
    key = series.get("segment_key")
    if key:
        hits = [s for s in segs if s["file"] == key.get("file") and s["exit"] == key.get("exit")
                and abs(s["angle"] - key.get("angle", s["angle"])) < 1e-6
                and s["entrance"] == key.get("entrance", s["entrance"])]
        occ = key.get("occurrence", 0)
        if key.get("twins"):              # one file cut into energy ranges: the one with this range
            hits = [s for s in hits if (s["emin_lab"], s["emax_lab"]) == (key.get("emin"), key.get("emax"))]
            occ = min(occ, max(0, len(hits) - 1))
        # None: the keyed segment is gone (switched off, renamed): never draw a different one
        return hits[occ]["order"] if occ < len(hits) else None
    order = series.get("segment")
    if order is not None and 1 <= int(order) <= len(segs):
        return int(order)
    return None


def segment_key(run, order, segs=None):
    segs = run.segments()[0] if segs is None else segs
    s = segs[order - 1]
    same = [t for t in segs if (t["file"], t["exit"], t["angle"], t["entrance"]) ==
            (s["file"], s["exit"], s["angle"], s["entrance"])]
    return dict(file=s["file"], exit=s["exit"], angle=s["angle"], entrance=s["entrance"],
                occurrence=[t["order"] for t in same].index(order), emin=s["emin_lab"], emax=s["emax_lab"],
                **(dict(twins=True) if len(same) > 1 else {}))


def _same_pair(a, b):
    """Two pairs (Run.pair_info) of different decks, which may number them differently: the same nuclei and excited state (0.05 MeV)"""
    nuclei = lambda p: (p.get("z1"), p.get("z2"), round(p.get("m1", 0)), round(p.get("m2", 0)), p.get("gamma"))
    return nuclei(a) == nuclei(b) and abs(a.get("e2", 0) - b.get("e2", 0)) < 0.05


def _points_apart(a, b):
    """How the points of one data set differ between two runs, or None: the runs may scale them differently (fitted norms), or read
    the file in another frame. a, b: blocks (column 0: E c.m., column 5: the data)."""
    a, b = (a, b) if len(a) <= len(b) else (b, a)
    near = np.abs(b[:, 0] - a[:, 0, None]) <= 1e-4 * np.maximum(1.0, np.abs(a[:, 0, None]))       # one or a few points more: compare the rest
    paired = near.any(axis=1)
    if paired.mean() < 0.9:
        return "its points are at other energies"
    size = np.maximum(np.abs(a[:, 5, None]), np.abs(b[:, 5]))
    off = np.where(near, np.abs(b[:, 5] - a[:, 5, None]) / np.where(size > 0, size, 1.0), np.inf).min(axis=1)[paired].max()
    return f"its points differ by up to {100 * off:.0f} %" if off > 0.01 else None


def same_set(run, order, other, mine=None, theirs=None):
    """The data set of run `other` that is the same one as segment `order` of `run`: dict(segment, segment_key, angle, same, why),
    or None. The same file, reaction and angle; of a file cut into energy ranges, the same range. If the other deck gives this file
    another angle, it counts only when both decks use the file once in this reaction. same: both runs have the same points, so one
    set of points serves the fits of both; otherwise `why` says what differs. mine, theirs: the segments()[0] of the runs, if known"""
    mine = run.segments()[0] if mine is None else mine
    every = theirs = other.segments()[0] if theirs is None else theirs
    s = mine[order - 1]
    pairs = [run.pair_info(s[k]) for k in ("entrance", "exit")]
    kind = segment_observable(s)
    alike = lambda r, segs: [t for t in segs if t["file"] == s["file"] and segment_observable(t) == kind
                             and all(_same_pair(p, r.pair_info(t[k])) for p, k in zip(pairs, ("entrance", "exit")))]
    mine, theirs = alike(run, mine), alike(other, theirs)
    at_angle = lambda t: kind == "xs_int" or (t["isdiff"] == s["isdiff"] and abs(t["angle"] - s["angle"]) < 1e-6)
    hits, twins = [t for t in theirs if at_angle(t)], [t for t in mine if at_angle(t)]
    turned = not hits
    if turned:
        hits, twins = theirs, mine
    if len(hits) != 1 or len(twins) != 1:
        window = lambda t: (t["emin_lab"], t["emax_lab"])
        hits = [] if turned else [t for t in hits if window(t) == window(s)]
        twins = [t for t in twins if window(t) == window(s)]
        if not hits:
            return None
        hits = [hits[min(twins.index(s), len(hits) - 1)]]
    t = hits[0]
    a, b = run.block(order)[0], other.block(t["order"])[0]
    if b is None or b.shape[1] < 9:
        return None                              # no fit to draw
    why = []
    if turned:
        frame = lambda r, x: (r.block(x["order"])[1].angles if x.get("dist") else f"{x['angle']:g}°") + (" c.m." if x["isdiff"] in (4, 7, 8) else "")
        why.append(f"{frame(other, t)} in its deck, not {frame(run, s)}")
    apart = _points_apart(a, b) if a is not None and a.shape[1] >= 9 else None
    if apart:
        why.append(apart)
    return dict(segment=t["order"], segment_key=segment_key(other, t["order"], every), angle=None if kind == "xs_int" else t["angle"],
                same=not why, why="; ".join(why) or None)


_MATHTEXT = MathTextParser("path")


def _tex(s, warnings, what):
    """User text as it will be drawn, LaTeX included (tex.py). Invalid TeX ($\\thetaa$, a missing brace) only fails when
    the figure is saved, taking the whole figure with it: show such text literally and say so instead."""
    text = tex_source(s)
    if not isinstance(text, str) or not cbook.is_math_text(text):
        return text
    try:
        _MATHTEXT.parse(text, 72, FontProperties())
        return text
    except ValueError as e:
        why = next((ln.strip() for ln in reversed(str(e).splitlines()) if ln.strip()), "parse error")
        why = why.split("Exception: ", 1)[-1].split("  (at char")[0]     # "Unknown symbol: \\thetaa, found '\\'"
        warnings.append(f"{what} {s!r} is not valid TeX ({why}); it is shown as plain text")
        return s.replace("$", r"\$")


def shown_title(p):
    """The title of a panel as typed, or "" when it has none or its switch is off."""
    return p["title"] if p.get("title_show", True) else ""


def label_bbox(T, fontsize, warnings, where):
    """matplotlib bbox dict for a panel label, or None for shape 'none'."""
    shape = T.get("shape") or "none"
    if shape == "none":
        return None
    if shape not in BoxStyle.get_styles():
        warnings.append(f"{where}: unknown label shape {shape!r}; drawn as a rectangle")
        shape = "square"
    pad = T.get("pad")
    pad = 4.0 / fontsize if pad is None else float(pad)    # None: matplotlib's own 4 pt
    lw = float(T.get("lw") or 0.0)
    return dict(boxstyle=f"{shape},pad={pad:.6g}", linewidth=lw,
                facecolor=to_rgba(T.get("facecolor") or "none", T.get("alpha", 1.0)),
                edgecolor=(T.get("edgecolor") or "#000000") if lw > 0 else "none")


def observable(isdiff, test=False):
    """What a segment's sigma/S columns hold, from AZURE2's isDiff (ESegment.cpp). Data and test
    (extrapolation) lines number the differential kinds differently."""
    if isdiff == 2:                               # phase shift in both kinds of line (SegLine.h, ExtrapLine.h)
        return "phase"
    if isdiff == 7:
        return "ay"
    if isdiff == 8:
        return "ay_xs"
    return "xs_diff" if isdiff in ((1, 5) if test else (1, 4)) else "xs_int"


def segment_observable(seg, test=False):
    """observable() of a segment, as the deck has it or as Run.segments() and Run.extrap_blocks() give it: a ratio is one of any kind."""
    ratio, isdiff = (seg.get("ratio"), seg["isdiff"]) if isinstance(seg, dict) else (seg.ratio, seg.isdiff)
    return "ratio" if ratio else observable(isdiff, test)


def deck_note(run, key, ext, warnings):
    """Say once when the deck is not the one that wrote this output file (run.py, blocks.py)."""
    said = run.problem(key, ext)
    text = f"run {run.label}: {said}"
    if said and text not in warnings:
        warnings.append(text)


def _series_arrays(run, series, warnings):
    """(entrance_key, observable, block, kind) for a series, or None."""
    kind = series["kind"]
    if kind in ("data", "fit") or (kind == "band" and series.get("test") is None):
        order = resolve_segment(run, series)
        if order is None:
            k = series.get("segment_key") or {}
            what = f"{k.get('file')} at {k.get('angle'):g}°" if k.get("file") else f"segment {series.get('segment')}"
            warnings.append(f"series '{series.get('label')}': {what} is not an active segment of run {run.label}")
            return None
        _, seg = run.block(order)
        deck_note(run, outputs.segment_output_key(seg), "out.band" if kind == "band" else "out", warnings)
        if kind == "band":
            b = run.band_block(order)
            if b is None:
                warnings.append(f"no .out.band file for segment {order} in run {run.label}")
                return None
            return seg.entrance, segment_observable(seg), b, "band"
        b, seg = run.block(order)
        if b is None or b.shape[1] < 9:
            warnings.append(f"no output block for segment {order} in run {run.label}")
            return None
        return seg.entrance, segment_observable(seg), b, kind
    if kind in ("extrap", "band"):
        b, t = run.extrap_block(series.get("test"), "band" if kind == "band" else "extrap")
        if t is not None:
            deck_note(run, outputs.test_output_key(t), "extrap.band" if kind == "band" else "extrap", warnings)
        if b is None:
            warnings.append(f"no {'.extrap.band' if kind == 'band' else '.extrap'} block for test segment "
                            f"{series.get('test')} in run {run.label}")
            return None
        if series.get("_part") is not None:       # one angle of a test segment that covers several (with_extraps)
            b = _angle_parts(b)[series["_part"]]
        if series.get("_range"):
            b = b[in_range(b, extrap_range(series["_range"], run.kinematics(t.entrance)))]
            inside = in_angles(b, angle_range(series["_range"]), segment_observable(t, test=True))
            b = inside if len(inside) else b      # at no chosen angle: with_extraps marks it _off, and it still takes its colour
            if not len(b):
                warnings.append(f"series '{series.get('label')}': no extrapolated point inside the chosen energy range")
                return None
        return t.entrance, segment_observable(t, test=True), b, kind
    if kind in ANGULAR:
        return _at_one_energy(run, series, warnings)
    warnings.append(f"unknown series kind {kind}")
    return None


ANGULAR = ("calc", "near")      # series over the angles of a channel at one energy


def _at_one_energy(run, s, warnings):
    """_series_arrays of the kinds in ANGULAR: the curve as an extrapolated curve, the points as data"""
    e, x, energy = s.get("entrance"), s.get("exit"), s.get("energy")
    if run.deck.pairs.get(e) is None or run.deck.pairs.get(x) is None or not isinstance(energy, (int, float)) or not np.isfinite(energy):
        warnings.append(f"series '{s.get('label')}': choose a channel and an energy")
        return None
    kin = run.kinematics(e)
    ecm = float(kin.to_ecm(s.get("eframe") or "Elab", energy))
    if s["kind"] == "near":
        w = abs(float(s.get("window") or 0))
        b = angular.measured(run, e, x, ecm, w / (kin.lab_factor if (s.get("eframe") or "Elab") == "Elab" else 1.0))
        if b is None:
            warnings.append(f"{run.channel_name(e, x)}: no point was measured within {w:g} MeV of {energy:g} MeV")
            return None
        return e, "xs_diff", b, "data"
    b, said = angular.calculated(run, e, x, ecm)
    warnings += [t for t in said if t not in warnings]
    if b is not None and s.get("_range"):
        b = in_angles(b, angle_range(s["_range"]), "xs_diff")
        if not len(b):
            b = warnings.append(f"series '{s.get('label')}': no calculated angle inside the chosen angle range")
    return None if b is None else (e, "xs_diff", b, "extrap")


NO_S_FACTOR = ("phase", "ay", "ratio")          # observables that are plotted as they are


def series_values(kind, b, quantity, obs=None):
    """(y, dy) columns of a series block, in AZURE2's units (b or MeV b), in file order. dy is the data
    error for data, the half-width for a band, None for a fit or extrapolation line.
    .out: E_cm E_x theta sigma_fit S_fit sigma_data err S_data S_err; .extrap: E_cm E_x theta sigma S;
    band: E_cm E_x theta sigma dsigma S dS. obs: what the columns hold (observable()). AZURE2 multiplies every value to fill its S
    columns, also a phase shift, which has no S-factor: of NO_S_FACTOR the other columns are the ones to plot, whatever the panel shows."""
    xs = quantity == "xs" or obs in NO_S_FACTOR
    if kind == "data":
        return (b[:, 5], np.abs(b[:, 6])) if xs else (b[:, 7], np.abs(b[:, 8]))       # an error can carry the sign of the value
    if kind in ("fit", "extrap"):
        return (b[:, 3] if xs else b[:, 4]), None
    if kind == "band":
        return (b[:, 3], b[:, 4]) if xs else (b[:, 5], b[:, 6])
    raise ValueError(f"unknown series kind {kind}")


def residuals(b, kind):
    """(which points have one, value, error or None) of a residual strip: "pull" is (data - fit) / error, "ratio" data / fit."""
    fit, data, err = b[:, 3], b[:, 5], np.abs(b[:, 6])
    if kind == "ratio":
        ok = (err > 0) & (fit != 0)
        return ok, data[ok] / fit[ok], err[ok] / np.abs(fit[ok])
    ok = err > 0
    return ok, (data[ok] - fit[ok]) / err[ok], None


def pulls(b):
    """(data - fit) / error of every point, nan without an error"""
    out = np.full(len(b), np.nan)
    ok, pull, _ = residuals(b, "pull")
    out[ok] = pull
    return out


def _unit(panel):
    u = panel.get("y_unit")
    if panel["quantity"] == "S":
        return u if u in S_UNITS else "MeV b"
    return u if u in XS_UNITS else "mb"


def _yfactor(panel):
    u = _unit(panel)
    return S_UNITS[u] if panel["quantity"] == "S" else XS_UNITS[u]


def _auto_ylabel(panel, obs):
    if obs == "phase":
        return "Phase shift"
    if obs == "ay":
        return r"$A_y$"
    if obs == "ratio":
        return "Ratio"
    per_sr = obs in ("xs_diff", "ay_xs") or (obs is None and against_angle(panel))
    u = UNIT_TEX[_unit(panel)]
    if panel["quantity"] == "S":
        return f"S-factor ({u}{'/sr' if per_sr else ''})"
    if obs == "ay_xs":
        return rf"$A_y\,d\sigma/d\Omega_\mathrm{{c.m.}}$ ({u}/sr)"
    if per_sr:
        return rf"$d\sigma/d\Omega_\mathrm{{c.m.}}$ ({u}/sr)"
    return rf"$\sigma$ ({u})"


def in_quantity(lay, quantity):
    """A normalised layout drawn in another quantity than its panels say (both \u03c3 and S), in place. The limits and the titles typed for
    the one are wrong for the other. Returns warnings."""
    out, F = [], lay["figure"]
    if quantity is None:
        return out
    name, other = {"S": "S-factor", "xs": "cross section"}[quantity], False
    for p in lay["panels"]:
        if p["quantity"] == quantity:
            continue
        other = True
        if p["ylabel"] not in ("auto", None, ""):
            out.append(f"panel ({p['row']},{p['col']}): the typed y label belongs to the other quantity, so the {name} figure has its own")
            p["ylabel"] = "auto"
        p.update(quantity=quantity, ylim=None)
    if other and F["supylabel"] not in ("auto", None, "", False):
        out.append(f"the typed common y label belongs to the other quantity, so the {name} figure has its own")
        F["supylabel"] = "auto"
    return out


def mixed_kinds(kinds, where):
    """Integrated and differential values stand on one axis: a warning, or None"""
    return f"{where} mixes angle-integrated and differential (per steradian) cross sections on one y axis" \
        if {"xs_int", "xs_diff"} <= set(kinds) else None


def mixed_entrances(p, where):
    """What is wrong when the series of a panel start from different pairs, or None: E_x is right for each, the others are not"""
    if against_angle(p) or (p["x_bottom"] == "Ex" and not p["x_top"]):
        return None
    which = "the top energy axis is" if p["x_bottom"] == "Ex" else "the energy axes are"
    return f"{where} mixes entrance channels; {which} right for the first series' pair only"


# ------------------------------------------------------------------ the bottom axis: an energy, or the angle
def against_angle(p):
    return p["x_bottom"] == physics.ANGLE


def energy_frame(p):
    """The energy a panel is drawn in. One against angle has none: E_x stands in, for what still needs an energy."""
    return "Ex" if against_angle(p) else p["x_bottom"]


def x_values(p, kin, b, where, warnings, own=None):
    """Where the points of a block stand on the bottom axis of a panel. nan: they have no place there. kin: that of the axis, own: that of
    the series. E_x belongs to the compound nucleus, so every series has its own threshold; E_cm and E_lab are those of the axis."""
    if not against_angle(p):
        return np.asarray((own or kin if p["x_bottom"] == "Ex" else kin).from_ecm(p["x_bottom"], b[:, 0]), float)
    x = np.array(b[:, 2], float)
    if p["xlog"] and (x <= 0).any():
        x[x <= 0] = np.nan
        if (said := f"{where}: a point at 0 degrees has no place on a log axis, and is not drawn") not in warnings:
            warnings.append(said)
    return x


def _names(v, most=3):
    return ", ".join(v[:most]) + (f" and {len(v) - most} more" if len(v) > most else "")


def fit_to_axis(lay, get_run, channel_views=False):
    """What does not fit the bottom axis of its panel, on a normalised layout, in place (not part of normalize(), whose result is saved),
    after with_extraps. Against angle there is no top axis and no level, and a series at one angle is left out (_out).
    channel_views True: a channel view is drawn against energy whatever the panel says. Returns warnings."""
    out, F = [], lay["figure"]
    for p in lay["panels"]:
        if channel_views and p.get("view", "2d") not in ("2d", None):
            p["x_bottom"] = energy_frame(p)
            continue
        angle, other, series, at_one = against_angle(p), [], [], []
        if angle:
            p.update(x_top=None, resonances=dict(p["resonances"], show=False))
        for s in p["series"]:
            run = get_run(s["run"])
            if s["kind"] in ANGULAR:
                if not angle:
                    s = dict(s, _out=True)
                    if not s.get("_off"):
                        at_one.append(s["label"] or "a distribution at one energy")
                series.append(s)
                continue
            got = _series_arrays(run, s, []) if run is not None and not s.get("_off") else None
            if got is not None and is_distribution(got[2]) != angle:
                if angle:
                    s = dict(s, _out=True)
                if angle or s["kind"] in ("data", "fit"):
                    name = next((t["label"] for t in run.extrap_blocks() if t["index"] == s["test"]), "") if s.get("test") is not None \
                        else run.segments()[0][resolve_segment(run, s) - 1]["label"]
                    if name not in other:
                        other.append(name)
            series.append(s)
        p["series"] = series
        where = f"panel ({p['row']},{p['col']})"
        if at_one:
            out.append(f"{where}: {_names(at_one)} is over the angles at one energy, so not drawn against energy: choose Angle (c.m.) under Bottom axis")
        if other and angle:
            out.append(f"{where}: {_names(other)} measured or calculated at one angle, so not drawn against angle: choose an energy under Bottom axis for it")
        elif other:
            out.append(f"{where}: {_names(other)} measured at one energy, so the points stand above each other: choose Angle (c.m.) under Bottom axis")
    drawn = [p for p in lay["panels"] if p["series"] and 0 <= p["row"] < F["rows"] and 0 <= p["col"] < F["cols"]
             or channel_views and p.get("view", "2d") not in ("2d", None)]
    if F["supxlabel"] not in (None, "", False) and len({against_angle(p) for p in drawn}) > 1:
        F["supxlabel"] = None
        out.append("the common x label is left out, because some panels are against energy and some against angle")
    return out


# ------------------------------------------------------------------ extrapolated curves (.extrap)
SAME_ANGLE = 0.1            # deg: two curves at the same theta_c.m. (the finest angle steps in use are far wider)
STALE = 0.05                # typical relative difference between a curve and the fit it should continue
COARSE = 0.25               # largest one at a single measured energy, when the rest agree


def _angle_parts(b):
    """A test segment over a range of angles writes them one after the other in one block, each from its lowest
    energy up (EData::MakePoints): cut where the energy falls back."""
    return np.split(b, np.flatnonzero(np.diff(b[:, 0]) < 0) + 1)


def extrap_curves(run, entrance, exit_, obs):
    """Every .extrap curve of entrance -> exit holding this observable: test-segment index, part (which angle of the
    segment), its isDiff and deck angle (lab for isDiff 1, c.m. for the others), and its block."""
    out = []
    for t in run.extrap_blocks():
        if (t["entrance"], t["exit"]) != (entrance, exit_) or segment_observable(t, test=True) != obs:
            continue
        b, _ = run.extrap_block(t["index"])
        for k, part in enumerate(_angle_parts(b)):
            out.append(dict(test=t["index"], part=k, isdiff=t["isdiff"], angle=t["angle"] + k * t["astep"], b=part))
    return out


def extrap_range(X, kin, frame=None):
    """The energies of the .extrap curves a panel uses (its "extrap" settings) as (lowest, highest) E_cm, or None for all.
    frame: the energy the limits are in when the settings do not say."""
    lim = [float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and np.isfinite(v) else None
           for v in (X.get("emin"), X.get("emax"))]
    if lim == [None, None]:
        return None
    lo, hi = (o if v is None else float(kin.to_ecm(X.get("eframe") or frame or "Ecm", v)) for v, o in zip(lim, (-np.inf, np.inf)))
    return min(lo, hi), max(lo, hi)


def in_range(b, rng):
    """Rows of a block inside a range of E_cm; an energy equal to a limit is inside, whatever the frame's rounding."""
    return np.ones(len(b), bool) if rng is None else (b[:, 0] >= rng[0] - 1e-9) & (b[:, 0] <= rng[1] + 1e-9)


def angle_range(X):
    """The c.m. angles of the .extrap curves a panel uses as (lowest, highest), or None for all"""
    lim = [float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and np.isfinite(v) else None for v in (X.get("amin"), X.get("amax"))]
    if lim == [None, None]:
        return None
    lo, hi = (o if v is None else v for v, o in zip(lim, (-np.inf, np.inf)))
    return min(lo, hi), max(lo, hi)


def in_angles(b, ang, obs):
    """The rows of one calculated curve inside a range of angles: those of a distribution, and all or none of a curve at one angle (one lab
    angle is a slightly other c.m. angle at every energy). What has no angle stays."""
    if ang is None or not len(b) or obs in ("xs_int", "phase"):
        return b
    lo, hi = ang[0] - SAME_ANGLE / 2, ang[1] + SAME_ANGLE / 2
    if is_distribution(b):
        return b[(b[:, 2] >= lo) & (b[:, 2] <= hi)]
    return b if lo <= np.median(b[:, 2]) <= hi else b[:0]


def cut_extrap(curves, rng, ang=None):
    """The curves (extrap_curves) with only their points inside rng, at the angles in ang; a curve without any is left out."""
    if rng is None and ang is None:
        return curves
    cut = [dict(c, b=in_angles(c["b"][in_range(c["b"], rng)], ang, "xs_int" if observable(c["isdiff"], test=True) == "xs_int" else "")) for c in curves]
    return [c for c in cut if len(c["b"])]


def match_extrap(curves, b, isdiff):
    """The curves that continue the fit of a data block `b`. Angles are compared as theta_c.m. at the measured
    energies: the deck angles cannot be, since a curve is calculated at a fixed lab or a fixed c.m. angle."""
    obs, out = observable(isdiff), []
    if obs == "phase":                             # J and l decide, not an angle
        return out
    if is_distribution(b):                         # its energy decides
        return [c for c in curves if is_distribution(c["b"]) and abs(c["b"][0, 0] - b[0, 0]) <= ONE_ENERGY]
    for c in curves:
        e = c["b"]
        if obs == "xs_int":
            # total capture only with total capture; the E1 or E2 part alone (5, 6) has no calculated curve in AZURE2
            ok = (isdiff == 3) == (c["isdiff"] == 4) and isdiff not in (5, 6)
        else:
            inside = (b[:, 0] >= e[0, 0]) & (b[:, 0] <= e[-1, 0])
            at = b[inside] if inside.any() else b
            ok = np.max(np.abs(np.interp(at[:, 0], e[:, 0], e[:, 2]) - at[:, 2])) < SAME_ANGLE
        if ok:
            out.append(c)
    return out


def extrap_misfit(curves, b):
    """How the curves compare with the fit at the measured energies: (typical, worst, E_cm of the worst, or its angle) of
    |curve/fit - 1|, or None without overlap. A .extrap file is written by its own AZURE2 run, so it can belong to
    other parameters than the .out file beside it, and nothing in either file says so. typical is the lower median:
    a few bad energies among good ones are a step too wide for a narrow peak, not other parameters."""
    r, x, k = [], [], 2 if is_distribution(b) else 0       # compared at the measured energies, or at the measured angles
    for c in curves:
        e = c["b"][np.argsort(c["b"][:, k], kind="stable")]
        at = b[(b[:, k] >= e[0, k]) & (b[:, k] <= e[-1, k]) & (b[:, 3] != 0)]
        r.extend(np.abs(np.interp(at[:, k], e[:, k], e[:, 3]) / at[:, 3] - 1))
        x.extend(at[:, k])
    ok = [(v, e) for v, e in zip(r, x) if np.isfinite(v)]
    if not ok:
        return None
    ok.sort()
    return float(ok[(len(ok) - 1) // 2][0]), float(ok[-1][0]), float(ok[-1][1])


class ExtrapNotes:
    """What to say about the .extrap curves of a figure, one line per kind of problem however many panels have it."""

    def __init__(self):
        self.no_file, self.missing, self.stale, self.coarse, self.outside = [], [], [], [], []

    def check(self, run, name, curves, b, rng=None):
        """Notes on one segment: its curves (found by match_extrap), inside rng, against its data block."""
        if not run.extrap_blocks():
            self._add(self.no_file, run.label)
        elif not curves:
            self._add(self.missing, name)
        else:
            curves = cut_extrap(curves, rng)
            if not curves:
                self._add(self.outside, name)
            off = extrap_misfit(curves, b)
            if off and off[0] > STALE:
                self._add(self.stale, f"{name} ({100 * off[0]:.0f}%)")
            elif off and off[1] > COARSE:
                self._add(self.coarse, f"{name} near " + (f"{off[2]:.1f} degrees" if is_distribution(b) else f"E_c.m. = {off[2]:.3f} MeV"))

    @staticmethod
    def _add(to, what):
        if what not in to:
            to.append(what)

    def lines(self):
        def names(v):
            return ", ".join(v[:6]) + (f" and {len(v) - 6} more" if len(v) > 6 else "")
        out = []
        if self.no_file:
            out.append(f"no .extrap file in {names(self.no_file)}: run AZURE2 without data (menu choice 3) to write one")
        if self.missing:
            out.append(f"no .extrap curve for {names(self.missing)}: the deck needs a test segment at the same angle, "
                       "or for an angular distribution at the same energy")
        if self.outside:
            out.append(f"no extrapolated point inside the chosen energy range for {names(self.outside)}")
        if self.stale:
            out.append(f"the .extrap curve differs from the fit at the measured energies for {names(self.stale)}. It may "
                       "come from other parameters: run AZURE2 without data again")
        if self.coarse:
            out.append(f"the step of the .extrap curve is too wide for a narrow structure in {names(self.coarse)}: "
                       "the curve misses it")
        return out


def auto_colors(series, get_run):
    """The colour each series of a panel is drawn with: its own, or the next one of the palette. Only series that have
    something to draw take one, as in build_figure and in the Plotly view."""
    out, n = [], 0
    for s in series:
        out.append(s["color"] or style.CB_PALETTE[n % len(style.CB_PALETTE)])
        run = get_run(s["run"])
        n += run is not None and _series_arrays(run, s, []) is not None
    return out


def split_angles(series, get_run):
    """The curves added by hand, with one series for each angle: a test segment over several angles has them all in one
    block, and as one line it would jump between them at every energy. They share the colour and one legend entry."""
    out, more, colors = [], [], None
    for k, s in enumerate(series):
        run = get_run(s["run"]) if s["kind"] in ("extrap", "band") and s.get("test") is not None else None
        b = run.extrap_block(s["test"], s["kind"])[0] if run else None
        n = len(_angle_parts(b)) if b is not None and len(b) else 1
        if n > 1:
            colors = colors or auto_colors(series, get_run)
            s = dict(s, _part=0, color=colors[k])
            more += [dict(s, _part=j, in_legend=False) for j in range(1, n)]
        out.append(s)
    return out + more


def _outside_angles(s, get_run):
    """Whether a curve added by hand is at an angle that the panel's angle range leaves out: it keeps its place in the list, undrawn"""
    ang = angle_range(s["_range"]) if s.get("_range") else None
    run = get_run(s["run"]) if ang and s["kind"] in ("extrap", "band") and s.get("test") is not None else None
    b, t = run.extrap_block(s["test"], s["kind"]) if run else (None, None)
    if b is None or not len(b):
        return False
    b = _angle_parts(b)[s["_part"]] if s.get("_part") is not None else b
    return not len(in_angles(b, ang, segment_observable(t, test=True)))


def with_extraps(lay, get_run, channel_views=False):
    """The .extrap switches, on a normalised layout, in place (not part of normalize(), whose result is saved).
    Decides p["extrap"]["show"] from the figure's switch, adds the curves that continue each 2D panel's segments as
    series, and marks with _off the series that are not drawn. channel_views True leaves the panels with a channel
    view alone: the Plotly view draws their curves itself. Returns warnings."""
    mode, out, notes = lay["figure"].get("extrap", "panel"), [], ExtrapNotes()
    for p in lay["panels"]:
        X = p["extrap"] = dict(p["extrap"], show=mode == "all" or (mode != "none" and bool(p["extrap"]["show"])))
        if mode == "none":
            p["series"] = [dict(s, _off=True) if s["kind"] in ("extrap", "calc") or (s["kind"] == "band" and s.get("test") is not None)
                           else s for s in p["series"]]
            if p.get("view", "2d") in ("2d", None) and p["series"] and all(s.get("_off") for s in p["series"]):
                out.append(f"panel ({p['row']},{p['col']}) has only extrapolated curves, and they are hidden, so it is empty")
        chosen = dict(X, eframe=X["eframe"] or energy_frame(p)) if any(X[k] is not None for k in ("emin", "emax", "amin", "amax")) else None
        if chosen:                                 # also for the curves added by hand
            p["series"] = [dict(s, _range=chosen) if s["kind"] in ("extrap", "calc") or (s["kind"] == "band" and s.get("test") is not None)
                           else s for s in p["series"]]
        if mode != "none":
            p["series"] = split_angles(p["series"], get_run)
            p["series"] = [dict(s, _off=True) if _outside_angles(s, get_run) else s for s in p["series"]]
        if not X["show"] or (channel_views and p.get("view", "2d") not in ("2d", None)):
            continue
        colors = auto_colors(p["series"], get_run)
        segs = {}                                  # (run, segment) -> its series; a fit's colour wins over its data's
        for k, s in enumerate(p["series"]):
            run = get_run(s["run"]) if s["kind"] in ("data", "fit") else None
            order = resolve_segment(run, s) if run else None
            if order is not None:
                g = segs.setdefault((s["run"], order), dict(run=run, fits=[], color=None))
                if s["kind"] == "fit" or g["color"] is None:
                    g["color"] = colors[k]
                if s["kind"] == "fit":
                    g["fits"].append(k)
        have = {(s["run"], s.get("test"), s.get("_part") or 0) for s in p["series"] if s["kind"] == "extrap"}     # added by hand
        series = list(p["series"])
        for (rid, order), g in segs.items():
            b, seg = g["run"].block(order)
            deck_note(g["run"], outputs.segment_output_key(seg), "extrap", out)
            found = [] if b is None or not len(b) else \
                match_extrap(extrap_curves(g["run"], *outputs.segment_output_key(seg), segment_observable(seg)), b, seg.isdiff)
            rng = extrap_range(chosen, g["run"].kinematics(seg.entrance)) if chosen else None
            notes.check(g["run"], g["run"].segments()[0][order - 1]["label"], found, b, rng)
            found = cut_extrap(found, rng, angle_range(X))
            if found and not X["fit"]:
                for k in g["fits"]:
                    series[k] = dict(series[k], _off=True)
            for c in found:
                if (rid, c["test"], c["part"]) in have:
                    continue
                have.add((rid, c["test"], c["part"]))
                series.append(dict(DEFAULT_SERIES, run=rid, kind="extrap", test=c["test"], _part=c["part"], _range=chosen, zorder=3.9,
                                   label=X["label"], color=X["color"] or g["color"], ls=X["ls"], lw=X["lw"]))
        p["series"] = series
        if angle_range(X) and segs and not any(s["kind"] in ("extrap", "calc") and not s.get("_off") for s in series) and not (notes.no_file or notes.missing):
            out.append(f"panel ({p['row']},{p['col']}): no extrapolated curve at an angle in the chosen angle range")
    return out + notes.lines()


def says_energy(p, sets):
    """Whether the corner text or the title of a panel gives the energy of its angular distributions. Without any: True"""
    energies = {round(g["elab"], 2) for g in sets if g.get("elab") is not None}
    if not energies:
        return True
    text = f"{p['text']['s'] or '' if p['text']['show'] else ''} {shown_title(p) or ''}"
    numbers = [float(v) for v in re.findall(r"\d+(?:\.\d+)?", text)]
    return len(energies) == 1 and any(abs(v - E) < 0.0051 for v in numbers for E in energies)


def one_per_source(lay, get_run):
    """Data of the same authors and year stand once in a legend, as "M. Munch et al. (2020)", and each run once: on a normalised layout,
    in place (not part of normalize(), whose result is saved), after with_extraps. Only names that the app gave are replaced.
    Sets of one source that look different in one panel keep their entries: there the look tells the angles. Angular distributions keep
    theirs unless the panel itself says their energy."""
    mode, segs = lay["figure"]["legend"]["mode"], {}
    if mode not in ("panel", "figure"):
        return

    def segment(s):
        run = get_run(s["run"])
        if run is None:
            return None
        if s["run"] not in segs:
            segs[s["run"]] = run.segments()[0]
        order = resolve_segment(run, s, segs[s["run"]])
        return segs[s["run"]][order - 1] if order else None

    panels = []
    for p in lay["panels"]:
        shown = [k for k, s in enumerate(p["series"]) if s["in_legend"] and s["label"] and not s.get("_off") and not s.get("_out")]
        sets, found = [], []                       # sets: (panel, series, source, its look, name, was the name given by the app)
        for k in (k for k in shown if p["series"][k]["kind"] == "data"):
            s = p["series"][k]
            g = segment(s)
            if g:
                name = g.get("who") or g.get("stem") or g["label"].removesuffix(f" {g['angle']:g}°")
                look = (s["color"] or f"automatic {k}", *(s[f] for f in ("marker", "ms", "mec", "mew", "mfc", "alpha")))
                sets.append((p, k, g.get("who") or g["file"], look, name, s["label"] in (g["label"], g.get("legend"), g.get("old_label"))))
                found.append(g)
        told = says_energy(p, found)
        panels.append([t for t, g in zip(sets, found) if t[5] and (told or g.get("elab") is None) and all(u[3] == t[3] for u in sets if u[2] == t[2])])
        fits = [k for k in shown if p["series"][k]["kind"] == "fit"]
        if mode == "panel" and len({p["series"][k]["run"] for k in fits}) > 1:
            seen = set()                           # coloured like their data sets, the fits of one run differ in colour only
            for k in fits:
                s = p["series"][k]
                same = (s["run"], s["label"], s["ls"], s["lw"])
                if same in seen:
                    p["series"][k] = dict(s, in_legend=False)
                seen.add(same)

    for sets in ([[t for q in panels for t in q]] if mode == "figure" else panels):
        first = {}                                 # source -> the look of its entry
        for t in sets:
            first.setdefault(t[2], t[3])
        sets = [t for t in sets if t[3] == first[t[2]]]
        count = {key: sum(t[2] == key for t in sets) for key in first}
        if max(count.values(), default=0) < 2:
            continue
        seen = set()
        for p, k, key, _, name, _ in sets:
            if mode == "figure":                   # one entry per name: the figure's legend sees to it
                p["series"][k] = dict(p["series"][k], label=name)
            elif count[key] > 1:
                p["series"][k] = dict(p["series"][k], label=name, in_legend=key not in seen)
            seen.add(key)


# ------------------------------------------------------------------ main builder
def fits_only(lay):
    """figure.show_data false ("fit curves only"), on a normalised layout, in place: no residual strips (they show
    data minus fit). The data series themselves are skipped while drawing, after taking their automatic colour.
    Not part of normalize(), whose result is saved as the layout. Returns warnings for panels left empty."""
    if lay["figure"].get("show_data", True):
        return []
    out = []
    for p in lay["panels"]:
        p["residual"] = dict(p["residual"], show=False)
        if p.get("view", "2d") in ("2d", None) and p["series"] and all(s["kind"] == "data" for s in p["series"]):
            out.append(f"panel ({p['row']},{p['col']}) has only data series, and data points are hidden "
                       "(Figure: Show data points), so it is empty")
    return out


def share_groups(F, kind, panels):
    """The cells whose x (or y) axes are shared, one list for each group. panels: {(row, col): panel}. Angle and energy share no axis."""
    mode = F["sharex" if kind == "x" else "sharey"]
    if mode in (None, "none", False):
        return []
    groups = {}
    for r, c in sorted(panels):
        key = "all" if mode in ("all", True) else (c if kind == "x" else r)
        groups.setdefault((key, kind == "x" and against_angle(panels[r, c])), []).append((r, c))
    return list(groups.values())


def share_log(F, panels):
    """Shared axes have one scale: "log" ticked on one panel is that of the whole group. panels: {(row, col): panel},
    changed in place, before anything is drawn, so that both renderers work with the same scale."""
    for kind in ("x", "y"):
        for cells in share_groups(F, kind, panels):
            log = any(panels[cell][kind + "log"] for cell in cells)
            for cell in cells:
                panels[cell][kind + "log"] = log


def build_figure(layout, get_run, quantity_override=None):
    """Returns (fig, meta). Must be called under RENDER_LOCK inside the style context."""
    lay = normalize(layout)
    get_run = readable(get_run, lay["runs"])
    F = lay["figure"]
    warnings, meta_axes, legend_items = in_quantity(lay, quantity_override) + with_extraps(lay, get_run) + fit_to_axis(lay, get_run) + fits_only(lay), [], []
    one_per_source(lay, get_run)
    rows, cols = max(1, int(F["rows"])), max(1, int(F["cols"]))

    if F["layout"] == "constrained":
        fig = Figure(figsize=(F["width_in"], F["height_in"]), layout="constrained")
        fig.get_layout_engine().set(wspace=F["wspace"], hspace=F["hspace"])
        gs = fig.add_gridspec(rows, cols)
    else:
        fig = Figure(figsize=(F["width_in"], F["height_in"]))
        m = F["margins"]
        gs = fig.add_gridspec(rows, cols, left=m["left"], right=m["right"], top=m["top"],
                              bottom=m["bottom"], wspace=F["wspace"], hspace=F["hspace"])

    by_cell = {}
    for i, p in enumerate(lay["panels"]):
        if not (0 <= p["row"] < rows and 0 <= p["col"] < cols):
            warnings.append(f"panel {i} at ({p['row']},{p['col']}) is outside the {rows}x{cols} grid")
            continue
        if (p["row"], p["col"]) in by_cell:
            warnings.append(f"two panels in cell ({p['row']},{p['col']}); the later one is drawn")
        by_cell[(p["row"], p["col"])] = (i, p)

    # sharing a y axis between panels that plot different quantities or units squashes one of them
    if F["sharey"] in ("all", "row"):
        groups = {}
        for (r, c), (i, p) in by_cell.items():
            groups.setdefault(r if F["sharey"] == "row" else 0, set()).add((p["quantity"], _unit(p)))
        for g, kinds in groups.items():
            if len(kinds) > 1:
                what = ", ".join(f"{'S' if q == 'S' else 'cross section'} in {u}" for q, u in sorted(kinds))
                where = f"row {g + 1}" if F["sharey"] == "row" else "the figure"
                warnings.append(f"shared y axis in {where} mixes {what}; set 'Share y' to no or use one quantity")

    share_log(F, {cell: p for cell, (_, p) in by_cell.items()})

    main_axes, res_axes = {}, {}
    for r in range(rows):
        for c in range(cols):
            entry = by_cell.get((r, c))
            if entry is None:
                ax = fig.add_subplot(gs[r, c])
                if F["hide_empty"]:
                    ax.set_axis_off()
                continue
            i, p = entry
            if p["residual"]["show"]:
                sub = gs[r, c].subgridspec(2, 1, height_ratios=[1.0, max(0.05, p["residual"]["height_ratio"])],
                                           hspace=0.0)
                ax = fig.add_subplot(sub[0])
                axr = fig.add_subplot(sub[1], sharex=ax)
                res_axes[(r, c)] = axr
            else:
                ax = fig.add_subplot(gs[r, c])
            main_axes[(r, c)] = ax

    # shared axes
    def _share(kind):
        for members in share_groups(F, kind, {cell: by_cell[cell][1] for cell in main_axes}):
            for cell in members[1:]:
                (main_axes[cell].sharex if kind == "x" else main_axes[cell].sharey)(main_axes[members[0]])
    _share("x"); _share("y")

    sup_x = F["supxlabel"] not in (None, "", False)
    sup_y = F["supylabel"] not in (None, "", False)
    first_auto_x = first_auto_y = None

    # 1. the series of every panel. Setting a limit ends matplotlib's automatic one for all axes that share it, so the
    # limits and the markers (which freeze the range) wait until every panel has its data.
    drawn = {}
    for (r, c), ax in main_axes.items():
        i, p = by_cell[(r, c)]
        axr = res_axes.get((r, c))
        if p.get("view", "2d") in VIEWS and p.get("view") != "2d":
            warnings.append(f"panel ({r},{c}): the view '{VIEWS[p['view']]}' is shown only in the "
                            f"Plotly view; matplotlib draws the panel's 2D series")
        elif p.get("view", "2d") not in VIEWS:
            warnings.append(f"panel ({r},{c}): unknown view {p.get('view')!r}; drawn as 2D")
        quantity, yf_panel, kinds = p["quantity"], _yfactor(p), []
        kin, isdiff0, ref_entr = None, None, None
        handles = []
        res_any = False
        auto_color = 0
        for si, s in enumerate(p["series"]):
            run = get_run(s["run"])
            if run is None:
                if (said := f"panel ({r},{c}): {get_run.missing(s['run'])}") not in warnings:
                    warnings.append(said)
                continue
            got = _series_arrays(run, s, warnings)
            if got is None:
                continue
            if s.get("_out"):       # its colour is taken, so that the others keep theirs
                auto_color += 1
                continue
            entr, obs, b, kind = got
            yf = 1.0 if obs in NO_S_FACTOR else yf_panel   # dimensionless columns are not rescaled
            if kin is None:
                kin = run.kinematics(entr)
                isdiff0, ref_entr = obs, (run.output_dir, entr)
            elif (run.output_dir, entr) != ref_entr and not against_angle(p):
                k2 = run.kinematics(entr)
                if abs(k2.lab_factor - kin.lab_factor) > 1e-9 or abs(k2.threshold - kin.threshold) > 1e-9:
                    said = mixed_entrances(p, f"panel ({r},{c})")
                    if said and said not in warnings:
                        warnings.append(said)
            color = s["color"] or style.CB_PALETTE[auto_color % len(style.CB_PALETTE)]
            auto_color += 1
            if (kind == "data" and not F["show_data"]) or s.get("_off"):
                continue        # hidden; skipped after taking its colour, so the others keep theirs
            kinds.append(obs)
            x = x_values(p, kin, b, f"panel ({r},{c})", warnings, run.kinematics(entr))
            label = _tex(s["label"], warnings, f"panel ({r},{c}) legend label") if s["label"] not in (None, "") else None
            if kind == "data":
                y, e = series_values("data", b, quantity, obs)
                z = 3 if s["zorder"] is None else s["zorder"]
                cont = ax.errorbar(x, y * yf, yerr=(e * yf) if s["errorbars"] else None, fmt=s["marker"],
                                   linestyle="none", color=color, mfc=s["mfc"] or color, mec=s["mec"] or color,
                                   mew=s["mew"], ms=s["ms"], alpha=s["alpha"],
                                   capsize=s["capsize"] if s["errorbars"] else 0,
                                   elinewidth=s["elinewidth"], ecolor=s["ecolor"] or color, zorder=z)
                h = cont[0]
                if axr is not None:
                    res_any = True
                    ok, ry, re_ = residuals(b, p["residual"]["kind"])
                    axr.errorbar(x[ok], ry, yerr=re_ if s["errorbars"] else None, fmt=s["marker"],
                                 linestyle="none", color=color, mfc=s["mfc"] or color, mec=s["mec"] or color,
                                 mew=s["mew"], ms=max(1.0, s["ms"] * 0.8), alpha=s["alpha"],
                                 capsize=0, elinewidth=s["elinewidth"], ecolor=s["ecolor"] or color, zorder=z)
            elif kind in ("fit", "extrap"):
                order = np.argsort(x)
                y = series_values(kind, b, quantity, obs)[0][order]
                z = 4 if s["zorder"] is None else s["zorder"]
                (h,) = ax.plot(x[order], y * yf, linestyle=s["ls"], linewidth=s["lw"], color=color,
                               alpha=s["alpha"], zorder=z)
            else:  # band
                order = np.argsort(x)
                y, dy = series_values("band", b, quantity, obs)
                y, dy = y[order] * yf, dy[order] * yf
                z = 2 if s["zorder"] is None else s["zorder"]
                h = ax.fill_between(x[order], y - dy, y + dy, color=color, alpha=s["band_alpha"], lw=0, zorder=z)
                if s["band_line"]:
                    ax.plot(x[order], y, linestyle=s["ls"], linewidth=s["lw"], color=color, zorder=z + 0.1)
            if label and s["in_legend"]:
                handles.append((h, label))
        if said := mixed_kinds(kinds, f"panel ({r},{c})"):
            warnings.append(said)
        for k in ("x", "y"):
            if p[k + "log"] and any(v is not None and v <= 0 for v in p[k + "lim"] or ()):
                warnings.append(f"panel ({r},{c}): {k} limits {p[k + 'lim']} cannot be used on a log axis")
        drawn[(r, c)] = (p, kin, isdiff0, handles, res_any)

    # 2. scales and limits
    for (r, c), ax in main_axes.items():
        p, axr = drawn[(r, c)][0], res_axes.get((r, c))
        if p["xlog"]:
            ax.set_xscale("log")
        if p["ylog"]:
            ax.set_yscale("log")
        if p["xlim"]:
            ax.set_xlim(*p["xlim"])
        if p["ylim"]:
            ax.set_ylim(*p["ylim"])
        if not p["xlog"]:
            ax.xaxis.set_major_formatter(ScalarFormatter(useOffset=False))

    # 3. what depends on the range, and the rest
    for (r, c), ax in main_axes.items():
        i, axr = by_cell[(r, c)][0], res_axes.get((r, c))
        p, kin, isdiff0, handles, res_any = drawn[(r, c)]

        # resonance markers (x range frozen first so the lines do not widen it)
        R = p["resonances"]
        if R["show"] and kin is not None:
            rrun = get_run(R["run"] or (p["series"][0]["run"] if p["series"] else None))
            levels = rrun.levels() if rrun else None
            if rrun and rrun.unreadable_levels():
                warnings.append(f"panel ({r},{c}): {rrun.level_notes()[0]}")
            if not levels:
                warnings.append(f"panel ({r},{c}): no parameters.out levels for resonance markers")
            else:
                ax.set_xlim(*ax.get_xlim())
                marks = markers.marks(R, levels, kin, p["x_bottom"], ax.get_xlim(), warnings, f"panel ({r},{c})", marker_exits(p, get_run, rrun))
                _draw_resonances(fig, ax, marks, R, warnings, f"panel ({r},{c})")
                handles += [(Line2D([], [], color=m["color"], linestyle=m["ls"], linewidth=m["lw"], alpha=R["alpha"]), m["group"]) for m in markers.legend_entries(marks)]

        # top axis
        top = p["x_top"]
        if top and kin is not None:
            bot = p["x_bottom"]
            k = kin
            sec = ax.secondary_xaxis("top", functions=(lambda v, k=k, b0=bot, t=top: k.convert(v, b0, t),
                                                        lambda v, k=k, b0=bot, t=top: k.convert(v, t, b0)))
            if not p["xlog"]:
                sec.xaxis.set_major_formatter(ScalarFormatter(useOffset=False))
            show_top = F["top_labels"] == "all" or r == 0
            if show_top:
                tl = physics.FRAME_LABELS[top] if p["toplabel"] == "auto" else _tex(p["toplabel"], warnings, f"panel ({r},{c}) top-axis label")
                if tl:
                    sec.set_xlabel(tl)
            else:
                sec.tick_params(labeltop=False)

        # labels
        auto_x = physics.FRAME_LABELS[p["x_bottom"]]
        auto_y = _auto_ylabel(p, isdiff0)
        first_auto_x = first_auto_x or auto_x
        first_auto_y = first_auto_y or auto_y
        xl = auto_x if p["xlabel"] == "auto" else _tex(p["xlabel"], warnings, f"panel ({r},{c}) x label")
        yl = auto_y if p["ylabel"] == "auto" else _tex(p["ylabel"], warnings, f"panel ({r},{c}) y label")
        bottom_ax = axr if axr is not None else ax
        inner_x = F["sharex"] not in (None, "none", False) and r < rows - 1 and (r + 1, c) in main_axes \
            and against_angle(by_cell[(r + 1, c)][1]) == against_angle(p)
        inner_y = F["sharey"] not in (None, "none", False) and c > 0 and (r, c - 1) in main_axes
        if axr is not None:
            ax.tick_params(labelbottom=False)
        if inner_x:
            bottom_ax.tick_params(labelbottom=False)
        elif not (sup_x and p["xlabel"] == "auto") and xl:
            bottom_ax.set_xlabel(xl)
        if inner_y:
            ax.tick_params(labelleft=False)
        elif not (sup_y and p["ylabel"] == "auto") and yl:
            ax.set_ylabel(yl)
        if shown_title(p):
            ax.set_title(_tex(p["title"], warnings, f"panel ({r},{c}) title"))
        if F["grid"]:
            ax.grid(True, which="both", linestyle=F["grid_style"], alpha=F["grid_alpha"])
        if axr is not None:
            if F["grid"]:
                axr.grid(True, which="both", linestyle=F["grid_style"], alpha=F["grid_alpha"])
            ref = 1.0 if p["residual"]["kind"] == "ratio" else 0.0
            axr.axhline(ref, color="#666666", lw=0.8, zorder=1)
            if p["residual"]["ylim"]:
                axr.set_ylim(*p["residual"]["ylim"])
            rl = p["residual"]["ylabel"]
            if rl:
                axr.set_ylabel(("Data/Fit" if p["residual"]["kind"] == "ratio" else "Pull") if rl == "auto"
                               else _tex(rl, warnings, f"panel ({r},{c}) residual label"))
            if not res_any:
                warnings.append(f"panel ({r},{c}): residual strip has no data series")

        T = p["text"]
        if T.get("s") and T.get("show", True):
            fs = T["fontsize"] or F["label_size"]
            ax.text(T["x"], T["y"], _tex(T["s"], warnings, f"panel ({r},{c}) label"), transform=ax.transAxes,
                    ha=T["ha"], va=T["va"], fontsize=fs, color=T.get("color") or "#000000", zorder=6,
                    bbox=label_bbox(T, fs, warnings, f"panel ({r},{c})"))

        L = lay["figure"]["legend"]
        if L["mode"] == "panel" and p["legend"]["show"] and handles:
            ax.legend([h for h, _ in handles], [l for _, l in handles], loc=p["legend"]["loc"],
                      ncol=p["legend"]["ncol"], fontsize=L["fontsize"], frameon=L["frameon"])
        legend_items.extend(handles)
        meta_axes.append(dict(panel=i, row=r, col=c, role="main", ax=ax, x_bottom=p["x_bottom"],
                              x_top=top, kin=kin))
        if axr is not None:
            meta_axes.append(dict(panel=i, row=r, col=c, role="residual", ax=axr, x_bottom=p["x_bottom"],
                                  x_top=None, kin=kin))

    if sup_x:
        fig.supxlabel(first_auto_x if F["supxlabel"] == "auto" else _tex(F["supxlabel"], warnings, "common x label"))
    if sup_y:
        fig.supylabel(first_auto_y if F["supylabel"] == "auto" else _tex(F["supylabel"], warnings, "common y label"))

    L = F["legend"]
    uniq = _unique(legend_items)
    if L["mode"] == "figure" and uniq:
        loc = L["loc"] if L["loc"] != "best" else "lower center"
        if F["layout"] == "constrained" and not loc.startswith("outside"):
            loc = "outside " + loc
        fig.legend([h for h, _ in uniq], [l for _, l in uniq], loc=loc, ncol=L["ncol"],
                   fontsize=L["fontsize"], frameon=L["frameon"])
    return fig, dict(axes=meta_axes, warnings=warnings, legend_items=uniq)


def _unique(items):
    seen, out = set(), []
    for h, l in items:
        if l in seen:
            continue
        seen.add(l); out.append((h, l))
    return out


def marker_exits(p, get_run, run, channel=None):
    """The pairs of run that are an exit channel of this panel, when its markers ask for them ("decays"), or None.
    channel: (run, exit pair) of a channel view"""
    if not p["resonances"]["decays"]:
        return None
    found = [channel] if channel else []
    for s in () if channel else p["series"]:
        r, ext = get_run(s["run"]), s.get("exit")
        if r is None:
            continue
        if s["kind"] in ("extrap", "band") and s.get("test") is not None:
            ext = next((t["exit"] for t in r.extrap_blocks() if t["index"] == s["test"]), None)
        elif s["kind"] not in ANGULAR:
            order = resolve_segment(r, s)
            ext = r.segments()[0][order - 1]["exit"] if order else None
        if ext is not None:
            found.append((r, ext))
    out = set()
    for r, ext in found:
        if ext == -1:                          # total capture: every gamma
            out |= {k for k in run.deck.pairs if run.pair_info(k).get("gamma")}
        elif r.output_dir == run.output_dir:
            out.add(ext)
        else:                                  # another deck may number its pairs in another way
            out |= {k for k in run.deck.pairs if _same_pair(r.pair_info(ext), run.pair_info(k))}
    return out


def _draw_resonances(fig, ax, marks, R, warnings, where):
    x0, x1 = sorted(ax.get_xlim())
    blend = transforms.blended_transform_factory(ax.transData, ax.transAxes)
    top = R["label_pos"] != "bottom"
    rot = R["rotation"]
    for m in marks:
        if R["width_shade"] and m["half"] > 0:
            ax.axvspan(m["x"] - m["half"], m["x"] + m["half"], color=m["color"], alpha=R["shade_alpha"], lw=0, zorder=0.5)
        ax.axvline(m["x"], color=m["color"], linestyle=m["ls"], linewidth=m["lw"], alpha=R["alpha"], zorder=1)
    # stagger labels whose lines are closer than ~1.4 label heights (in axes-width fraction)
    named = [m for m in marks if m["text"]]
    if ax.get_xscale() == "log" and x0 > 0:
        frac = [(np.log(m["x"]) - np.log(x0)) / (np.log(x1) - np.log(x0)) for m in named]
    else:
        frac = [(m["x"] - x0) / (x1 - x0) for m in named]
    width_in = max(1e-3, ax.get_position().width * fig.get_figwidth())
    for m, tier in zip(named, markers.tiers(frac, R["fontsize"] * 1.4 / 72.0 / width_in)):
        step = 0.12 * tier
        y = (0.98 - step) if top else (0.02 + step)
        tr = transforms.offset_copy(blend, fig=fig, x=(2 if rot else 0) + m["dx"], y=m["dy"], units="points")
        t = ax.text(m["x"], y, _tex(m["text"], warnings, f"{where} label of a level"), transform=tr, rotation=rot, fontsize=R["fontsize"], color=m["label_color"],
                    ha="left" if rot else "center", va="top" if top else "bottom", zorder=5, clip_on=False)
        t.set_in_layout(False)


# ------------------------------------------------------------------ output
class _Style:
    def __init__(self, layout):
        self.fig_opts = normalize(layout)["figure"]

    def __enter__(self):
        RENDER_LOCK.acquire()
        self._ctx = None
        try:
            self._ctx = matplotlib.rc_context()
            self._ctx.__enter__()
            mstyle.use(style.BASE_STYLE)
            matplotlib.rcParams.update(style.rc_for(self.fig_opts))
            matplotlib.rcParams["svg.hashsalt"] = "azure2_plotter"   # fixed SVG ids: same layout, same bytes
        except BaseException:
            # __exit__ does not run when __enter__ fails: without this the lock stays held and every later
            # preview, Plotly build and export waits for ever (a hand-edited "font_size": null did it)
            try:
                if self._ctx is not None:
                    self._ctx.__exit__(None, None, None)
            finally:
                RENDER_LOCK.release()
            raise
        return self

    def __exit__(self, *exc):
        try:
            self._ctx.__exit__(*exc)
        finally:
            RENDER_LOCK.release()


def render(layout, get_run, fmt="png", dpi=100, quantity_override=None, with_axes=False):
    """bytes of the figure; with_axes adds pixel geometry of every axes for the preview overlay."""
    with _Style(layout):
        fig, meta = build_figure(layout, get_run, quantity_override)
        fig.set_dpi(dpi)
        buf = io.BytesIO()
        md = ({"Creator": "azure2_plotter", "CreationDate": None} if fmt == "pdf" else
              {"Creator": "azure2_plotter", "Date": None} if fmt == "svg" else None)
        fig.savefig(buf, format=fmt, dpi=dpi, metadata=md)
        info = dict(warnings=meta["warnings"], width_px=int(round(fig.get_figwidth() * dpi)),
                    height_px=int(round(fig.get_figheight() * dpi)))
        if with_axes:
            H = fig.get_figheight() * dpi
            axes = []
            for a in meta["axes"]:
                bb = a["ax"].get_window_extent()
                k = a["kin"]
                axes.append(dict(panel=a["panel"], row=a["row"], col=a["col"], role=a["role"],
                                 bbox=[bb.x0, H - bb.y1, bb.x1, H - bb.y0],
                                 xlim=list(a["ax"].get_xlim()), ylim=list(a["ax"].get_ylim()),
                                 xscale=a["ax"].get_xscale(), yscale=a["ax"].get_yscale(),
                                 x_bottom=a["x_bottom"], x_top=a["x_top"],
                                 threshold=k.threshold if k else 0.0, lab_factor=k.lab_factor if k else 1.0))
            info["axes"] = axes
        return buf.getvalue(), info


def render_legend(layout, get_run, fmt="png", dpi=300, ncol=None, fontsize=None):
    """Standalone legend cropped to its box (ported from export_standalone_legend)."""
    with _Style(layout):
        fig, meta = build_figure(layout, get_run)
        items = meta["legend_items"]
        if not items:
            return None
        F = normalize(layout)["figure"]["legend"]
        lf = Figure()
        lax = lf.add_subplot(111)
        lax.axis("off")
        leg = lax.legend([h for h, _ in items], [l for _, l in items], loc="center",
                         fontsize=fontsize or F["fontsize"], frameon=True, framealpha=0.9,
                         facecolor="white", ncol=ncol or F["ncol"])
        lf.canvas.draw()
        bbox = leg.get_window_extent().transformed(lf.dpi_scale_trans.inverted())
        buf = io.BytesIO()
        md = ({"Creator": "azure2_plotter", "CreationDate": None} if fmt == "pdf" else
              {"Creator": "azure2_plotter", "Date": None} if fmt == "svg" else None)
        lf.savefig(buf, format=fmt, dpi=dpi, bbox_inches=bbox, metadata=md)
        return buf.getvalue()
