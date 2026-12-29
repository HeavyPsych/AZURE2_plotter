"""Level scheme (spectrum) of the compound nucleus of one run -> PDF / SVG / PNG / JPG / CSV.

The Spectrum tab's preview and its downloads both come from render(), so the file is the picture on screen.
A scheme is one JSON object ("type": "scheme"); azplot.export rebuilds the figure from it without the browser.
Levels, widths and thresholds are read from the run each time: the JSON holds only the choices.
"""
from __future__ import annotations

import csv
import io
import math

import numpy as np
from matplotlib import patheffects
from matplotlib.colors import to_rgba
from matplotlib.figure import Figure
from matplotlib.image import AxesImage
from matplotlib.ticker import AutoMinorLocator

from . import physics, style
from .render import _merge, _Style, _tex
from .run import find_levels, level_key, level_name

FORMATS = {"pdf": "application/pdf", "svg": "image/svg+xml", "png": "image/png", "jpg": "image/jpeg",
           "csv": "text/csv; charset=utf-8"}

DEFAULT = {
    "type": "scheme", "version": 2, "run": None, "runs": {},
    # ---- what is drawn
    "levels": None,                # None: every level with channels | list of level indices
    "channels": None,              # None: every particle pair | list of pair keys (gamma pairs allowed)
    "only_decaying": False,        # leave out levels without a width in any of the drawn channels
    "no_background": False,        # leave out the levels far above the data, and three or more at one energy (Run.background_levels)
    "level_opts": {},              # {"<index>": {"color", "label"}}
    "level_keys": {},              # {"<index>": {"J", "pi", "E"}}: what the chosen levels are, for when the deck changes
    "channel_opts": {},            # {"<pair key>": {"color", "label"}}
    # ---- arrangement
    "arrangement": "columns",      # columns: one per J^pi | ladder: one stack, J^pi written at each level
    "ylim": None,                  # None or [min, max] in E_x; a None inside is automatic
    "fit_to": "levels",            # automatic range: levels | all (reaches every drawn threshold too)
    # ---- level bars
    "bar_color": "#000000", "bar_lw": 2.5, "bar_width": 0.72,
    "energy": True, "decimals": 2, "widths": False,
    "shade": "total",              # total: Gamma_tot | channels: sum over the drawn channels | none
    "shade_color": "#0072B2", "shade_alpha": 0.15,
    "shade_wide": "fade",          # a width of more than half the range: fade (it fades out a quarter of the range from the level) | full
    # ---- outgoing channels
    "thresholds": True, "threshold_ls": "--", "threshold_lw": 1.2,
    "channel_names": "tex", "threshold_energy": True,    # names: tex | short | none
    "channel_pos": "outside",      # outside: the line runs on past the frame, name above it, energy at its end
                                   # row: name and energy on one row | stacked: name over energy | inside: name in the frame
    "channel_size": None, "channel_tint": False,         # None: font_size; tint: labels in the colour of their line
    "off_range": True,             # a channel outside the range: its name and energy at the corner of the frame, with a small arrow
    "arrows": False, "arrow_min": 1.0, "arrow_lw": 1.2,  # arrow_min: smallest branching drawn, in %
    # ---- figure
    "width_in": None, "height_in": 6.5,                  # width None: as wide as the drawn columns and their text need
    "title": "auto", "title_pos": "bottom", "title_align": "center", "title_size": None,   # size None: 1.2 label_size
    "jpi_pos": "top",              # J^pi heads of the columns: top | bottom
    "ylabel": "auto", "frame": ["left", "right", "bottom"], "grid": False,                 # frame: the sides drawn
    "font_size": 13, "tick_size": 12, "label_size": 18, "jpi_size": 17, "transparent": False,
}
BEFORE = {1: {"shade_wide": "full", "off_range": False}}      # version: how a file from then was drawn, where it does not say
LINESTYLES = ("-", "--", "-.", ":")
SIDES = ("left", "right", "top", "bottom")
_CHANNEL_COLORS = ["#D55E00", "#009E73", "#0072B2", "#CC79A7", "#E69F00", "#56B4E9", "#882255", "#777777", "#332288"]
_CHOICES = {"arrangement": ("columns", "ladder"), "fit_to": ("levels", "all"), "shade": ("total", "channels", "none"), "shade_wide": ("fade", "full"),
            "channel_names": ("tex", "short", "none"), "threshold_ls": LINESTYLES,
            "channel_pos": ("outside", "row", "stacked", "inside"), "title_pos": ("bottom", "top"),
            "title_align": ("left", "center", "right"), "jpi_pos": ("top", "bottom")}
# (smallest, largest) accepted: outside it a hand-edited file would hang or crash the renderer
_NUMBERS = {"bar_lw": (0, 30), "bar_width": (0.05, 1), "decimals": (0, 6), "shade_alpha": (0, 1), "threshold_lw": (0, 20),
            "arrow_min": (0, 100), "arrow_lw": (0, 20), "width_in": (1, 40), "height_in": (1, 40), "font_size": (1, 80),
            "tick_size": (1, 80), "label_size": (1, 80), "jpi_size": (1, 80), "channel_size": (1, 80), "title_size": (1, 80)}
POINTER = 16                                             # points: room for the arrow of a channel outside the range
_AUTO = ("width_in", "channel_size", "title_size")       # None: worked out from the rest


def is_scheme(d):
    return isinstance(d, dict) and d.get("type") == "scheme"


def normalize(scheme):
    """Every default filled in. ValueError names the first setting that cannot be drawn."""
    if not is_scheme(scheme):
        raise ValueError('not a spectrum file ("type" must be "scheme")')
    version = scheme.get("version")
    s = _merge({**DEFAULT, **BEFORE.get(version if isinstance(version, int) else None, {})}, scheme)
    for k, allowed in _CHOICES.items():
        if s[k] not in allowed:
            raise ValueError(f"{k} must be one of {', '.join(allowed)}, not {s[k]!r}")
    for k, (lo, hi) in _NUMBERS.items():
        if k in _AUTO and s[k] is None:
            continue
        if isinstance(s[k], bool) or not isinstance(s[k], (int, float)) or not lo <= s[k] <= hi:
            raise ValueError(f"{k} must be a number from {lo} to {hi}, not {s[k]!r}")
    s["decimals"] = int(s["decimals"])
    if isinstance(s["frame"], bool):                     # files before each side had its own switch
        s["frame"] = list(SIDES) if s["frame"] else ["left"]
    if not isinstance(s["frame"], list) or any(side not in SIDES for side in s["frame"]):
        raise ValueError(f"frame must be a list of sides from {', '.join(SIDES)}, not {s['frame']!r}")
    for k in ("levels", "channels"):
        if s[k] is not None:
            s[k] = [int(i) for i in s[k]]
    for k in ("runs", "level_opts", "channel_opts", "level_keys"):
        if not isinstance(s[k], dict):
            raise ValueError(f"{k} must be an object")
    colors = [s["bar_color"], s["shade_color"]] + [o.get("color") for k in ("level_opts", "channel_opts")
                                                   for o in s[k].values()]
    for c in colors:
        if c:
            to_rgba(c)
    if s["ylim"] is not None:
        a, b = s["ylim"]
        if not all(v is None or (isinstance(v, (int, float)) and math.isfinite(v)) for v in (a, b)):
            raise ValueError("ylim must be two numbers")
        if a is not None and b is not None and a >= b:
            raise ValueError("the energy range is empty: its lower end must be below its upper end")
    return s


# ---------------------------------------------------------------- what to draw
width_text = physics.width_text


def width_in(level, keys):
    """Width of a level in these pairs (MeV). Bound channels have an ANC, not a width."""
    return sum(c["width"] for c in level["channels"]
               if c["R"] in keys and c["width"] is not None)            # nan when one of them is


def compound_tex(pairs):
    p = next((q for q in pairs if not q["gamma"]), None)
    return f"${physics.nuclide_tex(p['z1'] + p['z2'], round(p['m1']) + round(p['m2']))}$" if p else ""


def chosen_levels(s):
    """The numbers of the levels that a scheme names"""
    return sorted({*(s["levels"] or ()), *(int(k) for k in s["level_opts"])})


def with_level_keys(s, run):
    """The scheme with what each level is that it names by a number, where it does not say so yet"""
    now = {lev["index"]: lev for lev in run.levels() or []}
    keys = {str(i): s["level_keys"].get(str(i)) or level_key(now[i]) for i in chosen_levels(s) if str(i) in s["level_keys"] or i in now}
    return dict(s, level_keys=keys)


def same_levels(s, levels):
    """(the scheme with the numbers that its levels have now, the names of those that are gone). A level is known by J^pi and its energy;
    a file from before 2026-12-28 has numbers only, and keeps them."""
    keys = {i: k for i, k in s["level_keys"].items() if int(i) in chosen_levels(s)}
    to, now = find_levels(keys, levels), {lev["index"]: lev for lev in levels}
    new = lambda i: to[i] if i in to else i
    return dict(s, levels=None if s["levels"] is None else [new(i) for i in s["levels"] if new(i) is not None],
                level_opts={str(new(int(i))): o for i, o in s["level_opts"].items() if new(int(i)) is not None},
                level_keys={str(new(int(i))): level_key(now[new(int(i))]) for i in keys if new(int(i)) is not None}), \
        [level_name(k) for i, k in keys.items() if new(int(i)) is None]


def select(s, run):
    """(levels, pairs) to draw, both read from the run now."""
    levels = run.levels()
    if levels is None:
        raise ValueError("this run has no parameters.out, so it has no levels")
    s, _ = same_levels(s, levels)
    pairs = [run.pair_info(k) for k in sorted(run.deck.pairs)]
    drawn = [p for p in pairs if (not p["gamma"] if s["channels"] is None else p["key"] in s["channels"])]
    keys = {p["key"] for p in drawn}
    levels = [lev for lev in levels if math.isfinite(lev["E"])
              and (bool(lev["channels"]) if s["levels"] is None else lev["index"] in s["levels"])]
    if s["no_background"]:
        behind = run.background_levels()
        levels = [lev for lev in levels if lev["index"] not in behind]
    if s["only_decaying"]:
        levels = [lev for lev in levels if width_in(lev, keys) != 0]
    return levels, drawn, pairs


def energy_range(s, levels, drawn):
    E = [lev["E"] for lev in levels]
    T = [p["threshold"] for p in drawn] if s["thresholds"] or s["arrows"] else []
    if not E:
        E = T or [0.0]
    lo, hi = min(E), max(E)
    if s["fit_to"] == "all":
        lo, hi = min([lo] + T), max([hi] + T)
    else:      # a threshold just below the lowest level belongs in the picture (usually the entrance channel)
        lo = min([lo] + [t for t in T if lo - 2.5 < t < lo])
    pad = max(0.3, 0.05 * (hi - lo))
    lo, hi = lo - pad, hi + pad
    a, b = s["ylim"] or (None, None)
    lo, hi = lo if a is None else a, hi if b is None else b
    if lo >= hi:
        raise ValueError("the energy range is empty: its lower end must be below its upper end")
    return lo, hi


def spread(want, gap, lo, hi):
    """Positions as near as possible to `want`, at least `gap` apart and inside [lo, hi] when they fit."""
    order = sorted(range(len(want)), key=lambda i: want[i])
    blocks = []                                    # [sum of (wanted - offset), members]: neighbours that touch move as one
    for n, i in enumerate(order):
        blocks.append([want[i] - n * gap, 1])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            t, m = blocks.pop()
            blocks[-1][0] += t
            blocks[-1][1] += m
    base = [t / m for t, m in blocks for _ in range(m)]
    top = hi - (len(want) - 1) * gap
    out = [0.0] * len(want)
    for n, i in enumerate(order):
        out[i] = max(lo, min(base[n], top)) + n * gap
    return out


# ---------------------------------------------------------------- drawing
def fade(ax, x0, x1, E, color, alpha):
    """Shading of a level that is wider than half the range: strongest at the level, gone a quarter of the range from it (as far as a
    width of half the range would reach). One image: many faint layers would each be rounded, and change the colour."""
    lo, hi = ax.get_ylim()
    rows = lo + (hi - lo) * (np.arange(400) + 0.5) / 400
    rgba = np.zeros((400, 1, 4))
    rgba[..., :3] = to_rgba(color)[:3]
    rgba[:, 0, 3] = alpha * np.clip(1 - np.abs(rows - E) / ((hi - lo) / 4), 0, None)
    q = AxesImage(ax, extent=(x0, x1, lo, hi), origin="lower", interpolation="nearest", zorder=1)
    q.set_data(rgba)
    ax.add_image(q)                                # not imshow: it would set the limits and the aspect of the axes
    q.set_clip_path(ax.patch)


def build(scheme, get_run):
    s = normalize(scheme)
    run = get_run(s["run"])
    if run is None:
        raise ValueError("choose a run first" if not s["run"] else f"run {s['run']!r} is not in the run list")
    warnings = []
    if run.levels() is not None:
        s, lost = same_levels(s, run.levels())
        if lost:
            warnings.append(f"no longer in this run, so left out: {', '.join(lost)}")
    levels, drawn, pairs = select(s, run)
    lo, hi = energy_range(s, levels, drawn)
    keys = {p["key"] for p in drawn}
    lopt = lambda lev: s["level_opts"].get(str(lev["index"])) or {}      # noqa: E731
    copt = {p["key"]: s["channel_opts"].get(str(p["key"])) or {} for p in pairs}
    color = {p["key"]: copt[p["key"]].get("color") or _CHANNEL_COLORS[n % len(_CHANNEL_COLORS)]
             for n, p in enumerate(pairs)}
    visible = [lev for lev in levels if lo <= lev["E"] <= hi]
    if not visible:
        warnings.append("no level to draw: none is selected inside the energy range")
    ladder = s["arrangement"] == "ladder"
    if ladder:
        columns = [visible]
    else:
        jpis = sorted({(lev["J"], lev["pi"]) for lev in visible})
        columns = [[lev for lev in visible if (lev["J"], lev["pi"]) == k] for k in jpis] or [[]]

    fig = Figure(figsize=(s["width_in"] or 7.5, s["height_in"]), layout="constrained")
    fig.get_layout_engine().set(w_pad=0.08, h_pad=0.08)          # inches: raised text (the 12 of 12C) needs air at the edge
    ax = fig.add_subplot(111)
    half = s["bar_width"] / 2
    ax.set_xlim(-0.5, len(columns) - 0.5)            # for the first layout pass; set again once the text is measured
    ax.set_ylim(lo, hi)
    ax.set_ylabel(_tex(r"$E_\mathrm{x}$ (MeV)" if s["ylabel"] == "auto" else s["ylabel"] or "", warnings, "axis label"))
    ax.set_xticks([])
    ax.yaxis.set_minor_locator(AutoMinorLocator())
    ax.tick_params(axis="y", which="both", direction="in")
    for side in SIDES:
        ax.spines[side].set_visible(side in s["frame"])
    if s["grid"]:
        ax.grid(True, axis="y", linestyle=":", alpha=0.6)
        ax.set_axisbelow(True)
    title = compound_tex(pairs) if s["title"] == "auto" else s["title"]
    title_size = s["title_size"] or 1.2 * s["label_size"]
    if title:
        title = _tex(title, warnings, "title")
        pad = 8 if ladder or s["jpi_pos"] != s["title_pos"] else s["jpi_size"] * 1.5 + 8     # leaves the J^pi heads their line
        if s["title_pos"] == "top":
            ax.set_title(title, loc=s["title_align"], fontsize=title_size, pad=pad)
        else:
            ax.set_xlabel(title, loc=s["title_align"], fontsize=title_size, labelpad=pad)

    halo = [patheffects.withStroke(linewidth=2.5, foreground="white")]
    n_arrows = 0                                     # most arrows in one column
    for c, col in enumerate(columns):
        if col and not ladder:
            up = s["jpi_pos"] == "top"
            ax.annotate(physics.jpi_tex(col[0]["J"], col[0]["pi"]), (c, int(up)), (0, 5 if up else -5),
                        xycoords=("data", "axes fraction"), textcoords="offset points", ha="center",
                        va="bottom" if up else "top", fontsize=s["jpi_size"])
        arrows = []
        for lev in col:
            shade = {"total": lev["total_width"], "channels": width_in(lev, keys), "none": 0}[s["shade"]]
            if shade > (hi - lo) / 2 and s["shade_wide"] == "fade":
                fade(ax, c - half, c + half, lev["E"], s["shade_color"], s["shade_alpha"])
            elif shade > 0:
                ax.fill_between([c - half, c + half], max(lo, lev["E"] - shade / 2), min(hi, lev["E"] + shade / 2),
                                color=s["shade_color"], alpha=s["shade_alpha"], lw=0, zorder=1)
            ax.plot([c - half, c + half], [lev["E"]] * 2, color=lopt(lev).get("color") or s["bar_color"], lw=s["bar_lw"],
                    solid_capstyle="butt", zorder=4)
            if s["arrows"]:
                for p in drawn:
                    w = width_in(lev, {p["key"]})
                    if w > 0 and p["threshold"] < lev["E"] and 100 * w / lev["total_width"] >= s["arrow_min"]:
                        arrows.append((lev, p))
        # every arrow of a column has its own place along the bars, so none hides another
        arrows.sort(key=lambda t: (t[0]["E"], t[1]["threshold"]))
        n_arrows = max(n_arrows, len(arrows))
        for n, (lev, p) in enumerate(arrows):
            x = c - half + 2 * half * (n + 0.5) / len(arrows)
            ax.annotate("", (x, max(lo, p["threshold"])), (x, lev["E"]), zorder=3, annotation_clip=False, arrowprops=dict(
                arrowstyle="-|>,head_width=0.18,head_length=0.36", color=color[p["key"]], lw=s["arrow_lw"], shrinkA=0, shrinkB=0))

    # ---- thresholds: (energy, name, energy as text, colour). Lines and labels are drawn once the layout is known.
    labels = []
    for p in drawn if s["thresholds"] else []:
        if lo <= p["threshold"] <= hi or s["off_range"]:
            t = copt[p["key"]].get("label") or {"tex": p["tex"], "short": p["short"], "none": ""}[s["channel_names"]]
            labels.append((p["threshold"], _tex(t, warnings, f"label of {p['short']}") if t else "",
                           f"{p['threshold']:.{s['decimals']}f}" if s["threshold_energy"] else "", color[p["key"]]))
    labels.sort(key=lambda t: t[0])
    # those outside the range: (rows from the frame, down or up; the text; its colour), the nearest one first
    texts = lambda some: [("  ".join(x for x in (n, e) if x), c) for _, n, e, c in some if n or e]      # noqa: E731
    beyond = {-1: texts([t for t in reversed(labels) if t[0] < lo]), 1: texts([t for t in labels if t[0] > hi])}
    labels = [t for t in labels if lo <= t[0] <= hi]

    # ---- text at the levels. Its heights depend on the final axes, so it is placed after the layout.
    def text_of(lev):
        parts = [f"{lev['E']:.{s['decimals']}f}"] if s["energy"] else []
        if s["widths"] and lev["total_width"] > 0:       # no "(0)" at bound or background levels without a width
            w = width_text(lev["total_width"])
            parts.append(f"({w})" if parts else w)
        if lopt(lev).get("label"):
            parts.append(_tex(lopt(lev)["label"], warnings, f"label of the {lev['E']:g} MeV level"))
        return " ".join(parts)

    left, right = [], []
    if ladder:
        for lev in visible:
            left.append((lev["E"], ax.annotate(physics.jpi_tex(lev["J"], lev["pi"]), (-half, lev["E"]), (-14, 0),
                         textcoords="offset points", ha="right", va="center", fontsize=s["jpi_size"] * 0.85)))
            if text_of(lev):
                right.append((lev["E"], ax.annotate(text_of(lev), (half, lev["E"]), (14, 0), textcoords="offset points",
                              ha="left", va="center")))
        for t in [a for _, a in left + right]:
            t.set_path_effects(halo)
            t.set_zorder(6)
            t.set_in_layout(False)                   # they get their room inside the frame, below

    # ---- widths, in inches. A first layout gives the margins and the height; neither depends on the figure's width.
    def wide(text, size):
        t = fig.text(0, 0, text, fontsize=size)
        w = t.get_window_extent().width / fig.dpi
        t.remove()
        return w

    fig.draw_without_rendering()
    box = ax.get_window_extent()
    csize, where = s["channel_size"] or s["font_size"], s["channel_pos"]
    line_h = csize * 1.35
    # the channels outside the range stand below and above the frame: more margin there, if the title and J^pi do not need it anyway
    have = {-1: box.y0 / fig.dpi * 72, 1: (fig.bbox.y1 - box.y1) / fig.dpi * 72}
    more = {k: max(0, len(v) * line_h + 4 - have[k]) / 72 / fig.get_figheight() if v else 0 for k, v in beyond.items()}
    if sum(more.values()) > 0.4:
        warnings.append("the figure is too low for the channels outside its range: make it higher, or leave some of them out")
        more = {k: v * 0.4 / sum(more.values()) for k, v in more.items()}
    upright = (more[-1], 1 - more[-1] - more[1])     # the lower edge and the height of what the layout may fill
    if any(more.values()):
        fig.get_layout_engine().set(rect=(0, upright[0], 1, upright[1]))
        fig.draw_without_rendering()
        box = ax.get_window_extent()
    margins = fig.get_figwidth() - box.width / fig.dpi
    pt = box.height / fig.dpi * 72 / (hi - lo)       # points per MeV

    # ---- channel labels: how much room they need inside the frame (inner) and right of it (outer)
    ink = lambda c: c if s["channel_tint"] else "#000000"                # noqa: E731
    on_line = where in ("outside", "inside")                             # the name stands on the line
    taken, spots = [], []
    for T, name, _, c in labels if on_line else []:
        if not name:
            continue
        y = (T - lo) * pt
        below = (hi - T) * pt < line_h               # no room above the line: hang the name under it
        y0 = y - line_h if below else y
        slot = 0                                     # a name that would touch another one moves a place along its line
        while any(k == slot and abs(y0 - other) < line_h for k, other in taken):
            slot += 1
        taken.append((slot, y0))
        spots.append((T, name, slot, below, c))
    slot_w = max([wide(t[1], csize) for t in spots], default=0) + 0.14
    name_w = slot_w * (1 + max(k for k, _ in taken)) if taken else 0
    inner, reach = (name_w, 0) if where == "inside" else (0, name_w)     # reach: length of the line outside the frame

    # the text at the end of each line
    if on_line:
        ends = [(T, e, c) for T, _, e, c in labels if e]
    else:
        ends = [(T, ("  " if where == "row" else "\n").join(x for x in (n, e) if x), c) for T, n, e, c in labels if n or e]
    rows = 2.15 if any("\n" in t for _, t, _ in ends) else 1 if on_line else 1.15       # raised mass numbers need more

    def heights(energies, size):
        """Text heights over the axes' lower edge (pt), moved apart where they would touch."""
        return spread([(e - lo) * pt for e in energies], size * 1.2, size * 0.5, (hi - lo) * pt - size * 0.5)

    end_y = heights([t[0] for t in ends], csize * rows)
    moved = any(abs(y - (T - lo) * pt) > 0.5 for y, (T, _, _) in zip(end_y, ends))
    # a line that already runs on past the frame needs no tie to its energy, unless some energy had to move
    end_gap = 16 if moved or not reach else 5
    outer = reach + ((end_gap / 72 + max(wide(t, csize) for _, t, _ in ends)) if ends else 0)
    outer = max([outer] + [POINTER / 72 + wide(t, csize) for v in beyond.values() for t, _ in v])

    text_w = max([wide(text_of(v), s["font_size"]) for v in visible if text_of(v)], default=0)
    jpi_w = max([wide(physics.jpi_tex(v["J"], v["pi"]), s["jpi_size"] * (0.85 if ladder else 1)) for v in visible], default=0)
    arrows_w = 0.085 * n_arrows / s["bar_width"]     # neighbouring arrow heads stay apart
    title_w = wide(title, title_size) if title else 0
    if ladder:
        before, after = jpi_w + 0.32, (text_w + 0.32 if right else 0.15)
        natural = max(1.8, arrows_w * s["bar_width"])                    # length of the bars
        axes_w = before + natural + after + inner
    else:
        pitch = max(0.62, text_w + 0.12, jpi_w + 0.12, arrows_w)         # from one column to the next
        axes_w = pitch * len(columns) + inner
    axes_w = max(axes_w, title_w)
    if s["width_in"] is None:
        fig.set_figwidth(min(40, round(axes_w + margins + outer, 2)))
    space = max(0.5, fig.get_figwidth() - margins)
    kept = outer if s["width_in"] is None and outer < space else min(outer, 0.6 * space)      # typed: the bars keep a part
    axes_w = space - kept
    tight = kept < outer - 0.01 or (s["width_in"] is not None and inner > 0.6 * axes_w)
    if ladder:
        rest = min(1, 0.8 * axes_w / (before + after + inner))          # a figure set too narrow still shows its bars
        unit = (axes_w - rest * (before + after + inner)) / (2 * half)  # inches per x unit
        ax.set_xlim(-half - rest * before / unit, half + rest * (after + inner) / unit)
    else:
        room = axes_w - (inner if s["width_in"] is None and inner < axes_w else min(inner, 0.6 * axes_w))
        unit = min(room / len(columns), 2 * pitch)                       # few columns in a wide figure: no endless bars
        tight = tight or unit < max(text_w, jpi_w) - 0.01                # the texts of neighbouring columns run together
        spare = (room / unit - len(columns)) / 2
        ax.set_xlim(-0.5 - spare, -0.5 - spare + axes_w / unit)
    if tight:
        warnings.append("the figure is too narrow for its labels: make it wider, or clear the width box")
    fig.get_layout_engine().set(rect=(0, upright[0], 1 - kept / fig.get_figwidth(), upright[1]))
    fig.draw_without_rendering()
    fig.set_layout_engine("none")
    box = ax.get_window_extent()
    pt = box.height / fig.dpi * 72 / (hi - lo)

    tip = 1 + reach * fig.dpi / box.width            # where the lines end, in axes widths
    side = ("axes fraction", "data")
    for T, _, _, c in labels:
        ax.plot([0, tip], [T, T], transform=ax.get_yaxis_transform(), clip_on=False, color=c, linestyle=s["threshold_ls"],
                lw=s["threshold_lw"], zorder=2)
    for T, t, slot, below, c in spots:
        gap = 1.5 + s["threshold_lw"] / 2
        along = 72 * slot_w * slot + 5
        ax.annotate(t, (1, T), (along if reach else -along, -gap if below else gap), xycoords=side, textcoords="offset points",
                    ha="left" if reach else "right", va="top" if below else "bottom", zorder=6, fontsize=csize, color=ink(c),
                    path_effects=halo, annotation_clip=False)

    for way, some in beyond.items():
        for n, (t, c) in enumerate(some):
            edge, y = ((1, int(way > 0)), way * (n + 0.5) * line_h)
            ax.annotate(t, edge, (POINTER, y), xycoords="axes fraction", textcoords="offset points", ha="left", va="center", fontsize=csize,
                        color=ink(c), annotation_clip=False)
            by = way * line_h * fig.dpi / 72 / box.height                    # one row, in axes heights
            x = 1 + 0.55 * POINTER * fig.dpi / 72 / box.width
            ax.annotate("", (x, edge[1] + by * (n + 0.88)), (x, edge[1] + by * (n + 0.12)), xycoords="axes fraction", annotation_clip=False,
                        arrowprops=dict(arrowstyle="-|>,head_width=0.18,head_length=0.36", color=c, lw=s["arrow_lw"], shrinkA=0, shrinkB=0))

    def place(items, size, x_text, x_mark, colors, tie=True):
        """Move apart the labels that would touch, and tie each one to its energy with a thin line."""
        for (e, a), y, col in zip(items, heights([e for e, _ in items], size), colors):
            dy = y - (e - lo) * pt
            a.set_position((x_text, dy))
            sign = 1 if x_text > 0 else -1
            if tie:
                ax.annotate("", (x_mark, e), (x_text - 2 * sign, dy), xycoords=a.xycoords, textcoords="offset points",
                            annotation_clip=False, zorder=5, arrowprops=dict(arrowstyle="-", color=col, lw=0.7, shrinkA=0, shrinkB=0))

    place([(T, ax.annotate(t, (tip, T), (end_gap, 0), xycoords=side, textcoords="offset points", ha="left", va="center",
                           fontsize=csize, color=ink(c), annotation_clip=False)) for T, t, c in ends],
          csize * rows, end_gap, tip, [c for _, _, c in ends], tie=moved or not reach)
    if ladder:
        place(left, s["jpi_size"] * 0.85, -14, -half, ["#777777"] * len(left))
        place(right, s["font_size"], 14, half, ["#777777"] * len(right))
    else:
        h = s["font_size"] * 1.05
        for c, col in enumerate(columns):
            under = -math.inf             # distance below the axes top of the last text put under a bar
            above_y = -math.inf
            for lev in sorted(col, key=lambda v: -v["E"]):
                y, t = (hi - lev["E"]) * pt, text_of(lev)
                if not t:
                    continue
                # over the bar if it fits below the next level up (and its text), else under it
                if y - above_y > h + 3 and y - h - 3 > under and y > h:
                    dy, va = 2 + s["bar_lw"] / 2, "bottom"
                else:
                    under = max(y + 2 + s["bar_lw"] / 2, under) + h
                    dy, va = y - under + h, "top"
                above_y = y
                ax.annotate(t, (c, lev["E"]), (0, dy), textcoords="offset points", ha="center", va=va, zorder=6,
                            path_effects=halo, annotation_clip=False)
    info = dict(warnings=sorted(set(warnings)), ylim=[lo, hi], n_levels=len(visible),
                background=sorted(run.background_levels()),
                hidden_levels=[lev["index"] for lev in levels if not lo <= lev["E"] <= hi],
                hidden_channels=[p["key"] for p in drawn if not lo <= p["threshold"] <= hi],
                colors={str(k): v for k, v in color.items()})
    return s, fig, info


def render(scheme, get_run, fmt="png", dpi=100):
    """(bytes, info) in one of FORMATS."""
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}")
    if not 20 <= dpi <= 1200:
        raise ValueError("dpi must be from 20 to 1200")
    s = normalize(scheme)
    if fmt == "csv":
        return table(s, get_run), dict(warnings=[])
    with _Style({"figure": {k: s[k] for k in ("font_size", "tick_size", "label_size")}}):
        s, fig, info = build(s, get_run)
        md = ({"Creator": "azure2_plotter", "CreationDate": None} if fmt == "pdf" else
              {"Creator": "azure2_plotter", "Date": None} if fmt == "svg" else None)
        buf = io.BytesIO()
        fig.savefig(buf, format=fmt, dpi=dpi, metadata=md, transparent=bool(s["transparent"]) and fmt != "jpg")
        info.update(width_px=int(round(fig.get_figwidth() * dpi)), width_in=round(fig.get_figwidth(), 2), height_px=int(round(s["height_in"] * dpi)))
        return buf.getvalue(), info


def table(s, get_run):
    """The drawn levels as CSV: E_x, J, parity, total width and the width in each drawn channel (MeV)."""
    run = get_run(s["run"])
    if run is None:
        raise ValueError("choose a run first")
    levels, drawn, _ = select(s, run)
    lo, hi = energy_range(s, levels, drawn)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["Ex_MeV", "J", "parity", "Gamma_total_MeV"] + [f"Gamma_{p['short']}_MeV" for p in drawn])
    for lev in sorted(levels, key=lambda v: v["E"]):
        if lo <= lev["E"] <= hi:
            row = [lev["total_width"]] + [
                width_in(lev, {p["key"]}) if any(c["R"] == p["key"] and c["width"] is not None for c in lev["channels"])
                else None for p in drawn]                         # empty: no such channel, or a bound one (ANC)
            w.writerow([f"{lev['E']:.10g}", f"{lev['J']:g}", "+" if lev["pi"] > 0 else "-"]
                       + ["" if v is None else f"{v:.10g}" for v in row])
    return buf.getvalue().encode()
