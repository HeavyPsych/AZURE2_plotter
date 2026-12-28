"""Layout JSON -> Plotly figure (a dict for plotly.js) and self-contained interactive HTML.

The Plotly view draws the same layout as azplot/render.py through the same code for segments, energy
frames, units and labels (render.series_values, render._yfactor, render._auto_ylabel, Kinematics), so the
two views cannot disagree on a number. Plotly adds hover, zoom and hide/show, and four channel views that
matplotlib does not draw: 3D surface, 3D stacked curves, heat map and angle slider.

What Plotly cannot reproduce is reported as a warning, never silently changed:
TeX is converted to Plotly's small HTML subset, and label boxes are rectangles only.
"""
from __future__ import annotations

import copy
import html
import json
import math
import os
import re

import numpy as np
import plotly.graph_objects as go
import plotly.io as pio
from matplotlib.colors import to_rgba
from matplotlib.ticker import LogLocator, MaxNLocator
from plotly.colors import sample_colorscale
from scipy.interpolate import CubicSpline, PchipInterpolator

from . import markers, physics, render, style
from .tex import is_valid, tex_source

FONT = "STIXGeneral, 'STIX Two Text', STIX, 'Times New Roman', serif"
MARKERS = {"o": "circle", "s": "square", "^": "triangle-up", "*": "star", "v": "triangle-down",
           "d": "diamond", "D": "diamond", "x": "x", "X": "x", "p": "pentagon", "<": "triangle-left",
           ">": "triangle-right", "+": "cross", "h": "hexagon", "H": "hexagon2", ".": "circle", "8": "octagon"}
DASH = {"-": "solid", "--": "dash", ":": "dot", "-.": "dashdot", "solid": "solid", "dashed": "dash",
        "dotted": "dot", "dashdot": "dashdot"}
# Every scene turns as a turntable (_scene), and plotly.js then keeps the up vector at +z, whatever the camera
# asks: no preset may set another. "top" is a hair off the z axis so the screen's up is +y (E_x across, θ up).
# "default" looks a little below the middle and from far enough to keep the near corner, its ticks and titles inside.
CAMERAS = {"default": dict(eye=dict(x=1.8, y=-1.8, z=0.82), center=dict(x=0.0, y=0.0, z=-0.24)),
           "top": dict(eye=dict(x=0.0, y=-0.01, z=3.0)),
           "front": dict(eye=dict(x=0.0, y=-2.4, z=0.15)),
           "side": dict(eye=dict(x=2.4, y=0.0, z=0.15))}
BOX3D = (1.6, 1.0, 0.85)                   # the 3D box: energy, angle, height
GAP3D = (13.5, 31.5)                       # 3D: axis to numbers, numbers to title, pt (18 px, and 30 px moved out by 40%)
WALL3D = 1.6                               # how much wider a resonance marker is drawn in 3D than in 2D: between surface, grid and points a thin one is lost
LIFT3D = 0.004                             # how far above the surface its resonance markers lie, as a part of the vertical axis
GRID3D = 0.8                               # width of the grid lines on a surface, pt
VIEWS3D = ("surface", "stacked")
EDGE3D = 8                                 # px between a 3D panel and the edge of the figure, or the next one: its labels are inside
LEGEND_LOC = {"best": (0.98, 0.98, "right", "top"), "upper right": (0.98, 0.98, "right", "top"),
              "upper left": (0.02, 0.98, "left", "top"), "lower left": (0.02, 0.02, "left", "bottom"),
              "lower right": (0.98, 0.02, "right", "bottom"), "right": (0.98, 0.5, "right", "middle"),
              "center right": (0.98, 0.5, "right", "middle"), "center left": (0.02, 0.5, "left", "middle"),
              "lower center": (0.5, 0.02, "center", "bottom"), "upper center": (0.5, 0.98, "center", "top"),
              "center": (0.5, 0.5, "center", "middle")}
# Double-click and "Reset axes" go back to the ranges the server set. Plotly's autoscale is left out: with
# shared (matched) axes next to a fixed range, plotly.js 3.1 autoranges the group to its empty default [-1, 4].
# scrollZoom "gl3d": the wheel zooms 3D scenes only; over 2D panels it still scrolls the page
CONFIG = dict(displaylogo=False, responsive=False, scrollZoom="gl3d", doubleClick="reset",
              modeBarButtonsToAdd=["toggleSpikelines"], modeBarButtonsToRemove=["autoScale2d"],
              toImageButtonOptions=dict(format="svg", filename="figure"))
SURFACE_POINTS = 300       # energy grid of the surface and heat-map views
GAP = 0.1                  # a surface is empty where an angle has no point for more than this part of the energy range of its channel,
                           # unless its points are that far apart everywhere
SURFACE_ANGLES = 61        # their angle grid, when they are smooth between the angles
THETA = "θ<sub>c.m.</sub> (deg)"

# ------------------------------------------------------------------ TeX -> Plotly text
GREEK = {n: c for n, c in zip(
    "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau upsilon "
    "phi chi psi omega".split(), "αβγδεζηθικλμνξοπρστυφχψω")}
GREEK.update({"Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ",
              "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω", "varepsilon": "ε", "vartheta": "ϑ",
              "varphi": "φ", "varrho": "ϱ", "varsigma": "ς"})
SYMBOLS = {"circ": "°", "degree": "°", "pm": "±", "mp": "∓", "times": "×", "cdot": "·", "to": "→",
           "rightarrow": "→", "leftarrow": "←", "leftrightarrow": "↔", "approx": "≈", "sim": "∼",
           "simeq": "≃", "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "neq": "≠", "ne": "≠", "infty": "∞",
           "hbar": "ħ", "prime": "′", "ell": "ℓ", "AA": "Å", "partial": "∂", "propto": "∝", "langle": "⟨",
           "rangle": "⟩", "cdots": "⋯", "ldots": "…", "dots": "…", "sum": "∑", "int": "∫", "sqrt": "√",
           "nabla": "∇", "star": "⋆", "ast": "∗", "dagger": "†", "gg": "≫", "ll": "≪", "perp": "⊥",
           "parallel": "∥", "odot": "⊙", "oplus": "⊕", "otimes": "⊗"}
SPACES = {",": " ", ";": " ", ":": " ", "!": "", " ": " ", "quad": " ", "qquad": "  "}
FONT_CMDS = {"mathrm": "rm", "rm": "rm", "text": "rm", "textrm": "rm", "mathtt": "rm", "mathsf": "rm", "mathcal": "rm",
             "operatorname": "rm", "mathit": "it", "it": "it", "textit": "it", "mathbf": "bf", "bf": "bf",
             "textbf": "bf", "boldsymbol": "bf"}
RELATIONS = {"approx", "sim", "simeq", "le", "leq", "ge", "geq", "neq", "ne", "propto", "to", "rightarrow",
             "leftarrow", "leftrightarrow", "gg", "ll"}      # mathtext puts space around these, and = < >
SKIP = {"left", "right", "big", "Big", "bigl", "bigr", "Bigl", "Bigr", "displaystyle", "textstyle"}


class _Math:
    """Small recursive-descent reader for the mathtext a layout uses ($E_\\mathrm{x}$, $150^\\circ$, ...)."""

    def __init__(self, src, unknown):
        self.s, self.i, self.unknown = src, 0, unknown

    def group(self, roman, closing=False):
        out = []
        while self.i < len(self.s):
            if self.s[self.i] == "}":
                self.i += 1
                if closing:
                    return "".join(out)
                continue                       # a stray brace is dropped, as mathtext would complain
            out.append(self.item(roman))
        return "".join(out)

    def item(self, roman):
        c = self.s[self.i]
        if c == "{":
            self.i += 1
            return self.group(roman, closing=True)
        if c in "^_":
            self.i += 1
            if self.i >= len(self.s):
                return ""
            tag = "sup" if c == "^" else "sub"
            return f"<{tag}>{self.item(roman)}</{tag}>"
        if c == "\\":
            return self.command(roman)
        self.i += 1
        if c == " ":
            return ""                          # spaces are ignored in math mode
        if c == "'":
            return "′"
        if c.isalpha() and not roman:
            return f"<i>{c}</i>"
        if c in "=<>":
            return f" {html.escape(c, quote=False)} "
        return html.escape(c, quote=False)

    def command(self, roman):
        m = re.match(r"\\([A-Za-z]+|.)", self.s[self.i:])
        if not m:                              # a lone backslash at the end
            self.i += 1
            return ""
        name = m.group(1)
        self.i += len(m.group(0))
        if name in GREEK:
            return GREEK[name]
        if name in SYMBOLS:
            if name in RELATIONS:
                return f" {SYMBOLS[name]} "
            return SYMBOLS[name] + (self._arg(roman) if name == "sqrt" else "")
        if name in SPACES:
            return SPACES[name]
        if name in "{}$%&#_":
            return html.escape(name, quote=False)
        if name in SKIP:
            return ""
        if name in ("rm", "it", "bf"):         # a switch: it holds to the end of its group, {\rm c.m.}
            out = []
            while self.i < len(self.s) and self.s[self.i] != "}":
                out.append(self.item(roman=name != "it"))
            return f"<b>{''.join(out)}</b>" if name == "bf" else "".join(out)
        if name in FONT_CMDS:
            kind = FONT_CMDS[name]
            arg = self._arg(roman=kind != "it")
            return f"<i>{arg}</i>" if kind == "it" else f"<b>{arg}</b>" if kind == "bf" else arg
        if name in ("frac", "dfrac", "tfrac"):
            a, b = self._arg(roman), self._arg(roman)
            return f"{a}/{b}"
        self.unknown.append("\\" + name)
        return html.escape("\\" + name, quote=False)

    def _arg(self, roman):
        while self.i < len(self.s) and self.s[self.i] == " ":
            self.i += 1
        return self.item(roman) if self.i < len(self.s) else ""


def tex_to_plotly(s, warnings=None, what="text"):
    """The text of a layout, LaTeX included (tex.py), as Plotly text (its HTML subset: <i> <b> <sub> <sup>).
    Unknown commands are shown literally and reported, like an invalid TeX label in matplotlib."""
    if s is None:
        return None
    typed, s = str(s), tex_source(str(s))
    if s != typed and not is_valid(s):
        if warnings is not None:
            warnings.append(f"{what} {typed!r} is not valid TeX; it is shown as plain text")
        return html.escape(typed, quote=False)
    if "$" not in s:
        return html.escape(s, quote=False)
    parts = re.split(r"(?<!\\)\$", s)
    if len(parts) % 2 == 0:                    # an odd number of $: not valid mathtext
        if warnings is not None:
            warnings.append(f"{what} {s!r} has an unmatched $; it is shown as plain text")
        return html.escape(s, quote=False)
    out, unknown = [], []
    for k, part in enumerate(parts):
        if k % 2 == 0:
            out.append(html.escape(part.replace(r"\$", "$"), quote=False))
        else:
            out.append(_Math(part, unknown).group(roman=False))
    if unknown and warnings is not None:
        warnings.append(f"{what} {s!r}: {', '.join(sorted(set(unknown)))} has no Plotly equivalent; "
                        f"shown as typed")
    return "".join(out)


# ------------------------------------------------------------------ small helpers
def _rgba(color, alpha=1.0):
    r, g, b, a = to_rgba(color)
    return f"rgba({round(r * 255)},{round(g * 255)},{round(b * 255)},{a * alpha:.4g})"


def _vals(a):
    """numbers for JSON: NaN/inf become null (a gap in Plotly)."""
    a = np.asarray(a, dtype=float)
    if a.ndim == 2:
        return [_vals(row) for row in a]
    return [float(v) if math.isfinite(v) else None for v in a]


def _grid_lines(lo, hi, n=12):
    """Plotly contours along one direction of a surface: about n thin lines at round values between lo and hi."""
    if not (math.isfinite(lo) and math.isfinite(hi) and hi > lo):
        return dict(highlight=False)
    raw = (hi - lo) / n
    p = 10.0 ** math.floor(math.log10(raw))
    step = next(m for m in (1, 2, 2.5, 5, 10) if m * p >= raw * 0.999) * p
    first = math.floor(lo / step + 1e-6) + 1                  # not on the edge itself, where the line would flicker
    last = math.ceil(hi / step - 1e-6) - 1
    if last < first:
        return dict(highlight=False)
    return dict(highlight=False, show=True, start=first * step, end=(last + 1e-3) * step, size=step)


def _range(lim, log):
    """Plotly axis range (log axes take log10 of the limits); None when the limits cannot be used."""
    if not lim or len(lim) != 2 or lim[0] is None or lim[1] is None:
        return None
    a, b = float(lim[0]), float(lim[1])
    if log:
        if a <= 0 or b <= 0:
            return None
        return [math.log10(a), math.log10(b)]
    return [a, b]


def _from_above(camera):
    """Does this 3D camera look down on the box (its vertical axis seen almost end-on)?"""
    d = [camera["eye"][a] - camera.get("center", {}).get(a, 0.0) for a in "xyz"]
    return math.degrees(math.atan2(d[2], math.hypot(d[0], d[1]))) > 70


def _colour_range(lim, z, zlog):
    """(min, max) of the colours for the limits set by the user; an empty side is that of the values z drawn."""
    z = np.asarray(z, float)
    z = z[np.isfinite(z)]
    if zlog:
        lim = [None if v is None or v <= 0 else math.log10(v) for v in lim]
    out = _fill(lim, (z.min(), z.max()) if len(z) else None)
    return (None, None) if out is None or out[0] == out[1] or None in lim and out[0] > out[1] else tuple(sorted(out))


def _fill(lim, auto):
    """Limits with an empty (None) side taken from auto, as matplotlib's set_xlim(a, None); None when neither
    gives both sides."""
    if not lim:
        return list(auto) if auto else None
    a = lim[0] if lim[0] is not None else (auto[0] if auto else None)
    b = lim[1] if lim[1] is not None else (auto[1] if auto else None)
    return None if a is None or b is None else [float(a), float(b)]


def _span(xs, log, margin=0.05):
    """matplotlib's automatic limits: data range plus 5% on each side (in log space for a log axis)."""
    v = np.concatenate([np.asarray(x, float) for x in xs]) if xs else np.array([])
    v = v[np.isfinite(v)]
    if log:
        v = v[v > 0]
    if not len(v):
        return None
    lo, hi = float(v.min()), float(v.max())
    if log:
        a, b = math.log10(lo), math.log10(hi)
        d = (b - a) * margin or 0.05
        return [10 ** (a - d), 10 ** (b + d)]
    d = (hi - lo) * margin or (abs(lo) * 0.05 or 0.05)
    return [lo - d, hi + d]


def top_ticks(kin, bottom, top, lo, hi, log=False):
    """Tick positions on the bottom axis and their labels in the top frame: nice numbers in the top
    frame, placed exactly where the bottom frame has that energy (the frames are affine in E_cm)."""
    a, b = sorted((kin.convert(lo, bottom, top), kin.convert(hi, bottom, top)))
    if log:
        if b <= 0:
            return [], []
        a = max(a, b * 1e-6)
        vals = [v for v in LogLocator(base=10, subs=(1.0, 2.0, 5.0)).tick_values(a, b) if a <= v <= b]
        text = [f"{v:g}" for v in vals]
    else:
        vals = [float(v) for v in MaxNLocator(nbins=6, steps=[1, 2, 2.5, 5, 10]).tick_values(a, b) if a <= v <= b]
        step = (vals[1] - vals[0]) if len(vals) > 1 else 1.0
        dec = max(0, -int(math.floor(math.log10(step) + 1e-9))) if step > 0 else 0
        if step > 0 and abs(step / 10 ** math.floor(math.log10(step)) - 2.5) < 1e-6:
            dec += 1
        text = [f"{v:.{dec}f}" for v in vals]
    pos = [float(kin.convert(v, top, bottom)) for v in vals]
    return pos, text


# ------------------------------------------------------------------ channel data (the four channel views)
def channel_choices(run):
    """(entrance, exit) pairs with differential data at two or more angles, most angles first. An angular distribution has no angle
    of its own, and a lab angle is not the c.m. angle with the same number."""
    segs, _ = run.segments()
    found = {}
    for s in segs:
        if render.segment_observable(s) == "xs_diff" and not s["dist"]:
            found.setdefault((s["entrance"], s["exit"]), set()).add((s["isdiff"] == 1, round(s["angle"], 1)))
    return sorted(((k, len(v)) for k, v in found.items() if len(v) >= 2), key=lambda t: (-t[1], t[0]))


def channel_groups(run, entrance, exit_, quantity, frame, angles="all", extrap=False, notes=None,
                   hidden=(), rng=None, theta=None):
    """Every active differential segment of entrance -> exit, without the angular distributions, grouped by its deck angle: theta_lab, or
    None for one at a c.m. angle.
    Returns (kinematics, groups sorted by theta_cm). The fit of a group is the union of its segments'
    fit columns (theory at the data energies; the norm scales only the data, so they lie on one curve).
    extrap: also the .extrap curve of every angle (ex_x, ex_y, ex_th; empty without one), and a group without data for
    every curve at an angle that was not measured. notes: a render.ExtrapNotes to fill.
    rng: (lowest, highest) E_cm of the .extrap curves to use, or None for all of them. theta: the same for their c.m. angles.
    hidden: orders of the segments not to show. Their points are left out; the group keeps its curves, for the surface,
    and "shown" says whether anything of that angle is drawn (a data set is left, or it never had one)."""
    segs, _ = run.segments()
    kin = run.kinematics(entrance)
    by_angle, used = {}, set()
    curves = render.extrap_curves(run, entrance, exit_, "xs_diff") if extrap else []

    def curve(found):
        """the .extrap curves found for one angle, as one curve in the panel's frame and quantity"""
        found = render.cut_extrap(found, rng, theta)
        if not found:
            return dict(ex_x=np.zeros(0), ex_y=np.zeros(0), ex_th=np.zeros(0))
        E = np.vstack([c["b"] for c in found])
        x, at = np.unique(np.asarray(kin.from_ecm(frame, E[:, 0]), float), return_index=True)
        return dict(ex_x=x, ex_y=render.series_values("extrap", E, quantity)[0][at], ex_th=E[at, 2])

    for s in segs:
        if s["entrance"] != entrance or s["exit"] != exit_ or render.segment_observable(s) != "xs_diff" or s["dist"]:
            continue
        b, _ = run.block(s["order"])
        if b is None or b.ndim != 2 or b.shape[1] < 9 or not len(b):
            continue
        by_angle.setdefault((s["isdiff"] == 1, round(s["angle"], 1)), []).append((s, b))
    groups = []
    for (lab, ang), items in by_angle.items():
        B = np.vstack([b for _, b in items])
        x = np.asarray(kin.from_ecm(frame, B[:, 0]), float)
        fit = render.series_values("fit", B, quantity)[0]
        order = np.argsort(x, kind="stable")
        fx, first = np.unique(x[order], return_index=True)
        data, found = [], []
        for s, b in items:
            if extrap:
                hit = render.match_extrap(curves, b, s["isdiff"])
                found += [c for c in hit if not any(c is f for f in found)]
                if notes is not None:
                    notes.check(run, s["label"], hit, b, rng)
            if s["order"] in hidden:
                continue
            y, e = render.series_values("data", b, quantity)
            data.append(dict(seg=s, x=np.asarray(kin.from_ecm(frame, b[:, 0]), float), ecm=b[:, 0], th=b[:, 2],
                             y=y, e=e, pull=render.pulls(b)))
        th = B[order, 2][first]
        groups.append(dict(theta_lab=float(ang) if lab else None, theta_cm=float(np.mean(th)), theta_spread=float(np.ptp(th)),
                           fit_x=fx, fit_y=fit[order][first], fit_th=th, data=data, shown=bool(data),
                           **curve(found)))
        used |= {(c["test"], c["part"]) for c in found}
    alone = {}                                     # calculated at an angle without data
    for c in curves:
        if (c["test"], c["part"]) not in used:
            alone.setdefault((c["isdiff"] == 1, round(c["angle"], 1)), []).append(c)
    for (lab, ang), found in alone.items():
        g = curve(found)
        if not len(g["ex_x"]):
            continue                               # nothing of it inside rng
        groups.append(dict(theta_lab=float(ang) if lab else None, theta_cm=float(np.mean(g["ex_th"])),
                           theta_spread=float(np.ptp(g["ex_th"])), fit_x=np.zeros(0), fit_y=np.zeros(0),
                           fit_th=np.zeros(0), data=[], shown=True, **g))
    if isinstance(angles, (list, tuple)) and len(angles) == 2 and any(a is not None for a in angles):
        lo = -math.inf if angles[0] is None else float(angles[0])       # an empty side is open
        hi = math.inf if angles[1] is None else float(angles[1])
        lo, hi = min(lo, hi), max(lo, hi)
        groups = [g for g in groups if lo <= g["theta_cm"] <= hi]
    groups.sort(key=lambda g: g["theta_cm"])
    return kin, groups


def _theory(g):
    """The curve of one angle that surfaces and maps are made of: the extrapolated one if the group has it (fine steps
    over its whole range), else the fit at the measured energies."""
    k = "ex" if len(g.get("ex_x", ())) else "fit"
    return g[k + "_x"], g[k + "_y"], g[k + "_th"]


def _angle_name(g):
    """The angle of a group: theta_lab of the deck, or theta_c.m. for a curve calculated at a fixed c.m. angle."""
    return f"θ<sub>c.m.</sub> {g['theta_cm']:.4g}°" if g["theta_lab"] is None else f"θ<sub>lab</sub> {g['theta_lab']:g}°"


def _step_name(g, groups):
    """Slider steps: the lab angle alone, unless some curve is at a fixed c.m. angle (then each step names its frame)."""
    if all(h["theta_lab"] is not None for h in groups):
        return f"{g['theta_lab']:g}°"
    return f"{g['theta_cm']:.4g}° c.m." if g["theta_lab"] is None else f"{g['theta_lab']:g}° lab"


def _cat(g, key):
    """One column of all the data of a group (which may have none)."""
    return np.concatenate([np.zeros(0)] + [d[key] for d in g["data"]])


def _energy_grid(groups, lo, hi, n=None):
    """What surface_grid returns, and for every value the two measured energies it lies between: their distance, and the numbers of the grid points
    next to them (STEP, LEFT, RIGHT, all [angle, E])."""
    every = np.concatenate([_theory(g)[0] for g in groups] + [np.zeros(0)])
    span = max(float(np.ptp(every)), 1e-12) if len(every) else 1e-12       # of the channel, not of the part that is shown
    if n is None:                          # keep about the steps of the extrapolated curves, and of the angles measured over half of the range
        n = max(len(g.get("ex_x", ())) for g in groups)
        step = [float(np.median(np.diff(_theory(g)[0]))) for g in groups if len(_theory(g)[0]) > 1
                and (len(g.get("ex_x", ())) or np.ptp(_theory(g)[0]) >= span / 2)]
        if step:                           # also when only a part of the curves is used (panel.extrap emin, emax)
            n = max(n, round((hi - lo) / min(step)) + 1)
        n = max(SURFACE_POINTS, min(1000, n))
    E = np.linspace(lo, hi, n)
    shape = (len(groups), n)
    Z, TH, STEP = np.full(shape, np.nan), np.full(shape, np.nan), np.full(shape, np.inf)
    LEFT, RIGHT = np.zeros(shape, int), np.zeros(shape, int)
    for k, g in enumerate(groups):
        x, y, th = _theory(g)
        TH[k] = g["theta_cm"]
        if len(x) < 2:
            continue
        j = np.clip(np.searchsorted(x, E), 1, len(x) - 1)
        STEP[k] = x[j] - x[j - 1]
        LEFT[k], RIGHT[k] = (np.clip(np.rint((e - lo) / max(hi - lo, 1e-12) * (n - 1)), 0, n - 1) for e in (x[j - 1], x[j]))
        ok = (E >= x[0]) & (E <= x[-1]) & (STEP[k] <= max(4.0 * float(np.median(np.diff(x))), GAP * span))
        ok |= np.isin(E, x)                    # a grid point on a measured energy is never a gap
        Z[k, ok] = np.interp(E[ok], x, y)
        TH[k, ok] = np.interp(E[ok], x, th)
    return E, Z, TH, STEP, LEFT, RIGHT


def surface_grid(groups, lo, hi, n=None):
    """Theory of every angle (_theory) on one energy grid: linear interpolation between the energies of that angle, empty (NaN) outside its
    range and inside gaps wider than GAP of the range of the channel and 4 x its median step. Returns (E grid, Z[angle, E], THETA_cm[angle, E])."""
    return _energy_grid(groups, lo, hi, n)[:3]


def _trusted(t, step, z, line):
    """Which of the angles t (sorted) make the surface at one energy: all, but not those that miss a peak. step: the distance of the two points of
    an angle around this energy; z, line: functions of angle numbers, the value there, and the straight line between those two points on the curve
    of another angle. An angle is left out if there are finer ones (a third of its step) on either side, at most 30 degrees from one to the other,
    and one of them shows that a straight line is wrong by 5%."""
    keep, at = np.ones(len(t), bool), np.arange(len(t))
    finer = step[None, :] <= step[:, None] / 3                             # [angle, other angle]
    below = np.where(finer & (at[None, :] < at[:, None]), at, -1).max(axis=1)
    above = np.where(finer & (at[None, :] > at[:, None]), at, len(t)).min(axis=1)
    k = np.flatnonzero((below >= 0) & (above < len(t)))
    k = k[t[above[k]] - t[below[k]] <= 30]
    for other in (below[k], above[k]):
        v, s = z(other), line(k, other)
        with np.errstate(invalid="ignore"):
            keep[k[np.abs(v - s) > 0.05 * np.maximum(np.abs(v), np.abs(s))]] = False
    return keep


def smooth_grid(groups, lo, hi, n=None, m=SURFACE_ANGLES, clip=True):
    """The theory of surface_grid on a regular grid of angles too: at each energy a smooth curve in theta_c.m. through
    every angle that has a value there. Cubic spline through extrapolated curves (left out one at a time, the angles of
    p11B a0 come back within 0.1%); PCHIP, which cannot overshoot, when a fit known only at its measured energies takes
    part. Angles closer than 0.3 degree count as one, and the one with the closer points counts most. Which angles take part: _trusted.
    Returns (E grid, Z[angle, E], THETA_cm[angle, E]).
    clip: rows outside the angles covered at an energy end on the nearest one (a clean edge); else they are empty."""
    E, Z, TH, STEP, LEFT, RIGHT = _energy_grid(groups, lo, hi, n)
    fine = np.array([len(g.get("ex_x", ())) > 0 for g in groups])
    ok = np.isfinite(Z)
    if not ok.any():
        return E, np.full((m, len(E)), np.nan), np.full((m, len(E)), np.nan)
    T = np.linspace(TH[ok].min(), TH[ok].max(), m)
    out, th = np.full((m, len(E)), np.nan), np.tile(T[:, None], (1, len(E)))
    for j in range(len(E)):
        at = np.flatnonzero(ok[:, j])
        if len(at) < 2:
            continue
        at = at[np.argsort(TH[at, j], kind="stable")]

        def line(k, other):                        # between the two points of the angles k, on the curves of others
            a, b, o = LEFT[at[k], j], RIGHT[at[k], j], at[other]
            w = (j - a) / np.maximum(b - a, 1)
            return (1 - w) * Z[o, a] + w * Z[o, b]
        at = at[_trusted(TH[at, j], STEP[at, j], lambda k: Z[at[k], j], line)]
        t, y, weight = TH[at, j], Z[at, j], STEP[at, j] ** -2.0
        first = [0]                                # start of each cluster of (nearly) equal angles
        for k in range(1, len(t)):
            if t[k] - t[first[-1]] > 0.3:
                first.append(k)
        if len(first) < 2:
            continue
        size = np.add.reduceat(weight, first)
        t, y = np.add.reduceat(t * weight, first) / size, np.add.reduceat(y * weight, first) / size
        x = np.clip(T, t[0], t[-1])
        v = CubicSpline(t, y)(x) if fine[at].all() else PchipInterpolator(t, y)(x)
        if (y > 0).all() and (v <= 0).any():       # a cross section: never below zero between two positive ones
            v = PchipInterpolator(t, y)(x)
        out[:, j] = v
        th[:, j] = x
        if not clip:
            out[(T < t[0]) | (T > t[-1]), j] = np.nan
    return E, out, th if clip else np.tile(T[:, None], (1, len(E)))


# ------------------------------------------------------------------ the builder
class _Builder:
    def __init__(self, lay, get_run, quantity_override, scale, mpl_limits=None, legend_px=None):
        self.lay, self.get_run = lay, get_run
        self.legend_px = legend_px      # (w, h) of the figure legend, estimated by a first build
        self.mpl = mpl_limits or {}     # (row, col, role) -> (xlim, ylim) of matplotlib's axes
        self.F = lay["figure"]
        self.s = float(scale or 1.0)
        self.warnings, self.traces, self.frames = [], [], []
        self.warnings += render.in_quantity(lay, quantity_override) + render.with_extraps(lay, get_run, channel_views=True) + render.fit_to_axis(lay, get_run, channel_views=True) + render.fits_only(lay)
        render.one_per_source(lay, get_run)
        self.show_data = bool(self.F.get("show_data", True))
        self.shapes, self.annotations, self.sliders, self.menus = [], [], [], []
        self.layout = {}
        self.nx = self.ny = self.nscene = self.nleg = 0
        self.meta_panels = []

        self.A2, self.A3 = self._axes("axes2d"), self._axes("axes3d")

    # sizes ---------------------------------------------------------
    def pt(self, v):
        return float(v) * 96.0 / 72.0 * self.s

    def _axes(self, kind, own=None):
        """The numbers and titles of the axes, in px: sizes, and the gaps axis to numbers and numbers to title. What the
        figure's Plotly settings leave empty is the font sizes of the figure and the usual gaps."""
        own = (self.F["plotly"].get(kind) or {}) if own is None else own
        num = lambda k, lo, hi: min(hi, max(lo, float(own[k]))) if isinstance(own.get(k), (int, float)) \
            and not isinstance(own.get(k), bool) and math.isfinite(own[k]) else None
        three = kind == "axes3d"
        tick, title = num("tick_size", 1, 200), num("title_size", 1, 200)
        gaps = {k: num(k, 0 if three else -50, 300) for k in ("tick_gap", "title_gap")}
        small = min(1.0, (self.F["tick_size"] if tick is None else tick) / 12)          # the usual 3D gaps are for numbers of 12 pt
        usual = dict(tick_gap=GAP3D[0] * small, title_gap=GAP3D[1] * small) if three else dict(tick_gap=0.0, title_gap=4.0)
        out = dict(tick=self.pt(self.F["tick_size"] if tick is None else tick),
                   title=self.pt(self.F["label_size"]) * (0.8 if three else 1.0) if title is None else self.pt(title),
                   own_tick=tick is not None, own=any(v is not None for v in (tick, title, *gaps.values())),
                   length=[num(k, 0.2, 5) or 1.0 for k in ("len_x", "len_y", "len_z")])
        for k, v in gaps.items():
            out[k] = self.pt(usual[k] if v is None else v)
            out["own_" + k] = v is not None
        out["more"] = out["tick_gap"] + out["title_gap"] - self.pt(sum(usual.values()))      # room beyond the usual gaps
        return out

    @staticmethod
    def ref(kind, n):
        return kind if n == 1 else f"{kind}{n}"

    def new_axis(self, kind, props):
        if kind == "x":
            self.nx += 1
            n = self.nx
        else:
            self.ny += 1
            n = self.ny
        self.layout[("xaxis" if kind == "x" else "yaxis") + ("" if n == 1 else str(n))] = props
        return self.ref(kind, n)

    def axis(self, rid):
        return self.layout[("xaxis" if rid[0] == "x" else "yaxis") + rid[1:]]

    def base_axis(self, log=False):
        F = self.F
        ax = dict(type="log" if log else "linear", showline=True, linecolor="#000000", linewidth=self.pt(0.8),
                  mirror=True, ticks="outside", ticklen=self.pt(3.5), tickwidth=self.pt(0.8), tickcolor="#000000",
                  tickfont=dict(size=self.A2["tick"]), zeroline=False, automargin=True,
                  showgrid=bool(F["grid"]), exponentformat="power", separatethousands=False)
        if F["grid"]:
            ax.update(gridcolor=_rgba("#b0b0b0", F["grid_alpha"]), gridwidth=self.pt(0.8),
                      griddash=DASH.get(F["grid_style"], "dot"))
            if log:
                ax["minor"] = dict(showgrid=True, gridcolor=_rgba("#b0b0b0", F["grid_alpha"] * 0.6),
                                   griddash=DASH.get(F["grid_style"], "dot"), gridwidth=self.pt(0.5))
        if self.A2["own_tick_gap"]:
            ax["ticklabelstandoff"] = round(self.A2["tick_gap"])
        P = F["plotly"]
        if P.get("spikes"):
            ax.update(showspikes=True, spikemode="across", spikesnap="cursor", spikethickness=1,
                      spikecolor="#888888", spikedash="dot")
        return ax

    def title(self, text):
        return dict(text=text, font=dict(size=self.A2["title"]), standoff=max(0.0, self.A2["title_gap"]))

    # geometry ------------------------------------------------------
    def geometry(self, cells):
        F = self.F
        rows, cols = self.rows, self.cols
        W, H = F["width_in"] * 96.0 * self.s, F["height_in"] * 96.0 * self.s
        # The cells with axis labels outside their rectangle. A 3D panel has its own inside: where only 3D panels meet an
        # edge of the figure, no room is kept for labels
        flat = {cell for cell, (_, p) in cells.items() if p.get("view") not in VIEWS3D}
        if not F["hide_empty"]:
            flat |= {(r, c) for r in range(rows) for c in range(cols)} - set(cells)
        if cells and not any(p.get("view") not in VIEWS3D for _, p in cells.values()):
            self.A2 = self._axes("axes2d", {})      # no 2D axis here: its settings must not move the 3D panels
        only3d = bool(cells) and not flat
        first, last, bottom = (bool(cells) and not any(cell[k] == at for cell in flat) for k, at in ((1, 0), (1, cols - 1), (0, rows - 1)))
        tick, lab, base = self.A2["tick"], self.A2["title"], self.pt(F["font_size"])
        more, more_tick = self.A2["more"], self.A2["tick_gap"]      # gaps chosen under "Axes", beyond the usual ones
        shared_x = F["sharex"] not in (None, "none", False) and len({render.against_angle(p) for _, p in cells.values()}) < 2
        shared_y = F["sharey"] not in (None, "none", False)
        any_title = any(render.shown_title(p) for _, p in cells.values())
        any_top = any(p["x_top"] for _, p in cells.values() if p.get("view") not in VIEWS3D)
        top_rows_only = F["top_labels"] == "top_row"
        slider_rows = {r for (r, _), (_, p) in cells.items() if p.get("view") == "slider"}
        # a slider panel: its own x tick labels and title, then the slider. Plotly draws the slider at a fixed
        # size plus its fonts (measured in Firefox at scales 0.5 to 1.5: 42 px + 2.5 x the tick font under
        # its top, and the two play/pause buttons 55 px + 1.8 x the tick font wide)
        self.slider_dy = tick * 1.8 + lab * 1.8 + 6 + more           # panel bottom -> slider top
        self.slider_block = self.slider_dy + 42 + tick * 2.5 + 8     # panel bottom -> below the slider
        self.buttons_px = 55 + tick * 1.8
        # heat-map and slider panels keep their own y axis in a grid with shared y: room for their tick labels
        # (and a 2D panel to the right of any channel view shows its own y labels)
        own_y = any(p.get("view", "2d") != "2d" for p in (q for _, q in cells.values()))
        # space between panels, in px: tick labels and axis titles that sit between them
        hgap = (EDGE3D if only3d else 8 if shared_y and not own_y else tick * 3.2 + lab * 1.6 + more) + F["wspace"] * 100 * self.s
        xlab_gap = 0 if shared_x or only3d else tick * 1.6 + lab * 1.6 + more
        vgap = 10 + xlab_gap + F["hspace"] * 100 * self.s
        if any_top and not top_rows_only:
            vgap += tick * 1.6 + lab * 1.6 + more
        if any_title:
            vgap += base * 1.2 * 1.6
        if slider_rows - {rows - 1}:
            vgap += max(0.0, self.slider_block - xlab_gap)
        # common labels: outside the tick labels, at these offsets from the plot area; the margins hold both
        self.sup_font = base * 1.2
        self.sup_dx, self.sup_dy = tick * 3.6 + 6 + more_tick, tick * 1.8 + 6 + more_tick
        sup_line = self.sup_font * 1.3
        if F["layout"] == "manual":
            m = F["margins"]
            ml, mr, mt, mb = m["left"] * W, (1 - m["right"]) * W, (1 - m["top"]) * H, m["bottom"] * H
        else:
            # The margins hold what sits outside the grid: the first column's y tick labels and title, the
            # bottom row's x tick labels and title (or the common labels), and the figure legend. Plotly would
            # otherwise grow them itself, which shrinks every gap below (domains are fractions of the plot area).
            sup_x, sup_y = (F[k] not in (None, "", False) for k in ("supxlabel", "supylabel"))
            ml = 10 + (self.sup_dx + sup_line if sup_y else tick * 2.6 + lab * 1.4 + more) if sup_y or not first else EDGE3D
            mr = EDGE3D if last else 14
            mt = 10 + ((tick * 1.6 + lab * 1.6 + more) if any_top else 0) + (base * 1.2 * 1.6 if any_title else 0)
            mb = 10 + (self.sup_dy + sup_line if sup_x else tick * 1.6 + lab * 1.6 + more) if sup_x or not bottom else EDGE3D
            if (rows - 1) in slider_rows:
                mb += self.slider_block
                self.sup_dy += self.slider_block           # the common x label goes under the slider
        # the figure legend sits this far outside the plot area (px), clear of the labels there
        self.leg_below = 6 if bottom else tick * 1.6 + lab * 1.8 + 6 + more
        if (rows - 1) in slider_rows:
            self.leg_below = max(self.leg_below, self.slider_block + 4)
        if F["supxlabel"] not in (None, "", False):
            self.leg_below = max(self.leg_below, self.sup_dy + sup_line + 4)
        self.leg_above = tick * 1.6 + lab * 1.8 + 6 + more if any_top else 10
        self.leg_side = 6 if first else tick * 3.4 + lab * 1.8 + more
        if self.legend_px and F["legend"]["mode"] == "figure" and F["layout"] != "manual":
            lw, lh = self.legend_px
            side = self._legend_side()
            if side == "right":
                mr = max(mr, 0.01 * W + lw + 6)
            elif side == "left":
                ml = max(ml, self.leg_side + lw + 6)
            elif side == "upper":
                mt = max(mt, self.leg_above + lh + 6)
            else:
                mb = max(mb, self.leg_below + lh + 6)
        pw, ph = max(W - ml - mr, 50.0), max(H - mt - mb, 50.0)
        gx, gy = hgap / pw, vgap / ph
        cw = (1 - gx * (cols - 1)) / cols
        rh = (1 - gy * (rows - 1)) / rows
        if cw <= 0.02 or rh <= 0.02:          # too small for the spacing: squeeze the gaps, and say so
            gx, gy = min(gx, 0.3 / max(cols - 1, 1)), min(gy, 0.3 / max(rows - 1, 1))
            cw, rh = (1 - gx * (cols - 1)) / cols, (1 - gy * (rows - 1)) / rows
            self.warnings.append("the figure is too small for the labels, sliders and legend between and around its "
                                 "panels in the Plotly view, so some overlap: make Size (in) larger")
        self.W, self.H, self.pw, self.ph = W, H, pw, ph
        self.margin = dict(l=ml, r=mr, t=mt, b=mb, pad=0)
        self.dom = {}
        # the space on the left of a panel holds the numbers and the title of its y axis: a 3D panel has none there, and takes it
        spare = max(0.0, gx - (EDGE3D + F["wspace"] * 100 * self.s) / pw)
        clamp = lambda v: min(1.0, max(0.0, round(v, 12)))     # rounding left -1e-16 at an edge
        for r in range(rows):
            for c in range(cols):
                x0 = c * (cw + gx)
                y1 = 1 - r * (rh + gy)
                left = spare if c and (r, c) in cells and cells[(r, c)][1].get("view") in VIEWS3D else 0.0
                self.dom[(r, c)] = (clamp(x0 - left), clamp(x0 + cw), clamp(y1 - rh), clamp(y1))

    # building ------------------------------------------------------
    def build(self):
        lay, F = self.lay, self.F
        self.rows, self.cols = max(1, int(F["rows"])), max(1, int(F["cols"]))
        cells = {}
        for i, p in enumerate(lay["panels"]):
            if not (0 <= p["row"] < self.rows and 0 <= p["col"] < self.cols):
                self.warnings.append(f"panel {i} at ({p['row']},{p['col']}) is outside the {self.rows}x{self.cols} grid")
                continue
            if (p["row"], p["col"]) in cells:
                self.warnings.append(f"two panels in cell ({p['row']},{p['col']}); the later one is drawn")
            cells[(p["row"], p["col"])] = (i, p)
        for (r, c), (i, p) in cells.items():
            if p.get("view", "2d") not in render.VIEWS:
                self.warnings.append(f"panel ({r},{c}): unknown view {p.get('view')!r}; drawn as 2D")
                p["view"] = "2d"
        self.cells = cells
        self.geometry(cells)
        self._sharey_warning(cells)

        # first pass: axes of the 2D panels, so shared axes can point at each other
        render.share_log(F, {cell: p for cell, (_, p) in cells.items() if p.get("view", "2d") == "2d"})
        twod = {}
        for (r, c) in sorted(cells):
            i, p = cells[(r, c)]
            if p.get("view", "2d") == "2d":
                twod[(r, c)] = self._make_axes(r, c, p)
        for r in range(self.rows):
            for c in range(self.cols):
                if (r, c) not in cells and not F["hide_empty"]:
                    x0, x1, y0, y1 = self.dom[(r, c)]
                    xa = self.new_axis("x", dict(self.base_axis(), domain=[x0, x1], anchor=self.ref("y", self.ny + 1)))
                    self.new_axis("y", dict(self.base_axis(), domain=[y0, y1], anchor=xa))
        self._share(twod)

        self.sup_x = F["supxlabel"] not in (None, "", False)
        self.sup_y = F["supylabel"] not in (None, "", False)
        self.first_auto_x = self.first_auto_y = None
        self.legend_seen = set()
        self.rank = 0                   # legend order across the figure, as matplotlib's handles
        for (r, c) in sorted(cells):
            i, p = cells[(r, c)]
            view = p.get("view", "2d")
            n0 = len(self.traces)
            if view == "2d":
                self.spins = 0                      # entries of resonance markers, after the series
                self._panel_2d(r, c, i, p, twod[(r, c)])
                self.rank += len(p["series"]) + self.spins
            else:
                self._panel_channel(r, c, i, p, view)
                for t in self.traces[n0:]:          # legend order: panels in grid order, as matplotlib
                    if "legendrank" not in t:
                        t["legendrank"] = 1000 + self.rank
                        self.rank += 1
        self._sup_labels()
        return self._figure()

    def _sharey_warning(self, cells):
        F = self.F
        if F["sharey"] not in ("all", "row"):
            return
        groups = {}
        for (r, c), (i, p) in cells.items():
            if p.get("view", "2d") == "2d":
                groups.setdefault(r if F["sharey"] == "row" else 0, set()).add((p["quantity"], render._unit(p)))
        for g, kinds in groups.items():
            if len(kinds) > 1:
                what = ", ".join(f"{'S' if q == 'S' else 'cross section'} in {u}" for q, u in sorted(kinds))
                where = f"row {g + 1}" if F["sharey"] == "row" else "the figure"
                self.warnings.append(f"shared y axis in {where} mixes {what}; set 'Share y' to no or use one quantity")

    def _make_axes(self, r, c, p):
        x0, x1, y0, y1 = self.dom[(r, c)]
        ax = dict(main_y0=y0)
        if p["residual"]["show"]:
            hr = max(0.05, float(p["residual"]["height_ratio"]))
            split = y0 + (y1 - y0) * hr / (1 + hr)
            ax["main_y0"] = split
        n = self.nx + 1
        ax["x"] = self.new_axis("x", dict(self.base_axis(p["xlog"]), domain=[x0, x1], anchor=self.ref("y", self.ny + 1)))
        ax["y"] = self.new_axis("y", dict(self.base_axis(p["ylog"]), domain=[ax["main_y0"], y1], anchor=ax["x"]))
        assert ax["x"] == self.ref("x", n)
        if p["residual"]["show"]:
            ax["xr"] = self.new_axis("x", dict(self.base_axis(p["xlog"]), domain=[x0, x1], anchor=self.ref("y", self.ny + 1)))
            ax["yr"] = self.new_axis("y", dict(self.base_axis(False), domain=[y0, ax["main_y0"]], anchor=ax["xr"]))
        return ax

    def _share(self, twod):
        for kind in ("x", "y"):
            for cells in render.share_groups(self.F, kind, {cell: self.cells[cell][1] for cell in twod}):
                for cell in cells[1:]:
                    self.axis(twod[cell][kind])["matches"] = twod[cells[0]][kind]
        for ax in twod.values():           # a residual strip shares its panel's x axis
            if "xr" in ax:
                main = self.axis(ax["x"])
                self.axis(ax["xr"])["matches"] = main.get("matches", ax["x"])

    def _legend_for(self, i, p, dom, main_y0):
        """legend id for a panel's traces (None: no legend)."""
        L = self.F["legend"]
        if L["mode"] == "none":
            return None
        if L["mode"] == "figure":
            if "legend" not in self.layout:
                self.layout["legend"] = self._figure_legend()
            return "legend"
        if not p["legend"]["show"]:
            return None
        self.nleg += 1
        lid = "legend" if self.nleg == 1 else f"legend{self.nleg}"
        loc, t = p["legend"]["loc"], p["text"]
        if loc == "best" and p["view"] == "2d" and t["show"] and t["s"] and t["x"] > 0.5 and t["y"] > 0.5:
            loc = "upper left"             # the panel label stands at the top right, where "best" is otherwise
        fx, fy, xa, ya = LEGEND_LOC.get(loc, LEGEND_LOC["best"])
        x0, x1, _, y1 = dom
        self.layout[lid] = dict(x=x0 + fx * (x1 - x0), y=main_y0 + fy * (y1 - main_y0), xanchor=xa, yanchor=ya,
                                xref="paper", yref="paper", orientation="h" if int(p["legend"]["ncol"]) > 1 else "v",
                                font=dict(size=self.pt(L["fontsize"])), itemsizing="constant", traceorder="normal",
                                **self._legend_frame())
        return lid

    def _legend_frame(self):
        L = self.F["legend"]
        if L["frameon"]:
            return dict(bgcolor="rgba(255,255,255,0.8)", bordercolor="#cccccc", borderwidth=1)
        return dict(bgcolor="rgba(0,0,0,0)", borderwidth=0)

    def _legend_side(self):
        loc = self.F["legend"]["loc"]
        if "upper" in loc:
            return "upper"
        if "lower" in loc:
            return "lower"
        if "right" in loc:
            return "right"
        if "left" in loc:
            return "left"
        return "lower"

    def _legend_horizontal(self):
        L = self.F["legend"]
        return int(L["ncol"]) > 1 or L["loc"].replace("outside ", "") in ("lower center", "upper center", "best")

    def legend_size(self):
        """Estimated (w, h) px of the figure legend from its entries (0.55 em per character, Plotly's 40 px
        symbol column, a row of 1.3 lines, 10 px of padding); None without a figure legend."""
        if self.F["legend"]["mode"] != "figure":
            return None
        names = [re.sub("<[^>]+>", "", t.get("name") or "") for t in self.traces
                 if t.get("showlegend") and t.get("legend", "legend") == "legend"]
        if not names:
            return None
        f = self.pt(self.F["legend"]["fontsize"])
        widths = [40 + 0.55 * f * len(n) for n in names]
        row_h = f * 1.3 + 4
        if self._legend_horizontal():
            ncol = int(self.F["legend"]["ncol"])
            if ncol > 1:                 # Plotly has no column count: entries wrap at the plot width
                cols = [max(widths[k::ncol]) for k in range(min(ncol, len(widths)))]
                rows = math.ceil(len(names) / ncol) if sum(cols) <= self.pw else math.ceil(sum(widths) / self.pw) + 1
                w = min(self.pw, sum(cols))
            else:
                rows, x = 1, 0.0
                for wd in widths:
                    if x and x + wd > self.pw:
                        rows, x = rows + 1, 0.0
                    x += wd
                w = min(self.pw, sum(widths))
        else:
            rows, w = len(names), max(widths)
        return (w + 10, rows * row_h + 10)

    def _panel_legend_width(self, legend):
        """The same estimate of the width for the legend of one panel, with its entries below each other."""
        names = [re.sub("<[^>]+>", "", t.get("name") or "") for t in self.traces if t.get("showlegend") and t.get("legend", "legend") == legend]
        f = self.pt(self.F["legend"]["fontsize"])
        return 50 + 0.55 * f * max(map(len, names), default=0)

    def _figure_legend(self):
        L = self.F["legend"]
        loc = L["loc"]
        below, above, side = self.leg_below / self.ph, self.leg_above / self.ph, self.leg_side / self.pw
        where = self._legend_side()
        if where == "right":
            pos = dict(x=1.01, y=0.5, xanchor="left", yanchor="middle")
        elif where == "left":
            pos = dict(x=-side, y=0.5, xanchor="right", yanchor="middle")
        elif where == "upper":
            xx = {"upper center": (0.5, "center"), "upper left": (0.0, "left"), "upper right": (1.0, "right")}.get(loc.replace("outside ", ""), (0.5, "center"))
            pos = dict(x=xx[0], xanchor=xx[1], y=1 + above, yanchor="bottom")
        else:
            xx = {"lower left": (0.0, "left"), "lower right": (1.0, "right")}.get(loc.replace("outside ", ""), (0.5, "center"))
            pos = dict(x=xx[0], xanchor=xx[1], y=-below, yanchor="top")
        horiz = self._legend_horizontal()
        return dict(pos, xref="paper", yref="paper", orientation="h" if horiz else "v",
                    font=dict(size=self.pt(L["fontsize"])), itemsizing="constant", traceorder="normal",
                    **self._legend_frame())

    def _show_in_legend(self, legend, label, i):
        if legend is None or not label:
            return False
        if legend == "legend" and self.F["legend"]["mode"] == "figure":
            if label in self.legend_seen:      # one entry per label, as matplotlib's figure legend
                return False
            self.legend_seen.add(label)
        return True

    def _group(self, label, i):
        return f"fig:{label}" if self.F["legend"]["mode"] == "figure" else f"p{i}:{label}"

    # one 2D panel --------------------------------------------------
    def _panel_2d(self, r, c, i, p, ax):
        F, W = self.F, self.warnings
        quantity, yf_panel, kinds = p["quantity"], render._yfactor(p), []
        unit = tex_to_plotly(render.UNIT_TEX[render._unit(p)])
        dom = self.dom[(r, c)]
        legend = self._legend_for(i, p, dom, ax["main_y0"])
        kin, obs0, ref_entr = None, None, None
        staged, xs_seen, res_any = [], [], False
        auto_color = 0
        for k, s in enumerate(p["series"]):
            run = self.get_run(s["run"])
            if run is None:
                if (said := f"panel ({r},{c}): {self.get_run.missing(s['run'])}") not in W:
                    W.append(said)
                continue
            got = render._series_arrays(run, s, W)
            if got is None:
                continue
            if s.get("_out"):       # its colour is taken, so that the others keep theirs
                auto_color += 1
                continue
            entr, obs, b, kind = got
            yf = 1.0 if obs in render.NO_S_FACTOR else yf_panel
            if kin is None:
                kin = run.kinematics(entr)
                obs0, ref_entr = obs, (run.output_dir, entr)
            elif (run.output_dir, entr) != ref_entr and not render.against_angle(p):
                k2 = run.kinematics(entr)
                if abs(k2.lab_factor - kin.lab_factor) > 1e-9 or abs(k2.threshold - kin.threshold) > 1e-9:
                    said = render.mixed_entrances(p, f"panel ({r},{c})")
                    if said and said not in W:
                        W.append(said)
            color = s["color"] or style.CB_PALETTE[auto_color % len(style.CB_PALETTE)]
            auto_color += 1
            if (kind == "data" and not self.show_data) or s.get("_off"):
                continue        # hidden; skipped after taking its colour, as matplotlib does
            own = run.kinematics(entr)
            kinds.append(obs)
            x = render.x_values(p, kin, b, f"panel ({r},{c})", W, own)
            xs_seen.append(x)
            at = "E = %{x:.5g} MeV" if not render.against_angle(p) else \
                f"E<sub>lab</sub> = {np.mean(run.kinematics(entr).from_ecm('Elab', b[:, 0])):.5g} MeV<br>θ<sub>c.m.</sub> = %{{x:.4g}}°"
            label = tex_to_plotly(s["label"], W, f"panel ({r},{c}) legend label") if s["label"] not in (None, "") else None
            show = bool(s["in_legend"]) and self._show_in_legend(legend, label, i)
            common = dict(xaxis=ax["x"], yaxis=ax["y"], opacity=float(s["alpha"]), legendrank=1000 + self.rank + k,
                          legendgroup=self._group(label or f"s{k}", i), name=label or f"{kind} {k + 1}",
                          showlegend=show)
            if legend:
                common["legend"] = legend
            src = self._source(run, s)
            if kind == "data":
                y, e = render.series_values("data", b, quantity, obs)
                cd = np.column_stack([own.from_ecm("Ex", b[:, 0]), b[:, 0], own.from_ecm("Elab", b[:, 0]), b[:, 2],
                                      e * yf, render.pulls(b)])
                t = self._data_trace(s, color, x, y * yf, e * yf, common, cd, src, unit)
                staged.append((3 if s["zorder"] is None else s["zorder"], [t]))
                if "yr" in ax:
                    res_any = True
                    ok, ry, re_ = render.residuals(b, p["residual"]["kind"])
                    rs = dict(s, ms=max(1.0, s["ms"] * 0.8), capsize=0)
                    rt = self._data_trace(rs, color, x[ok], ry, re_, dict(common, xaxis=ax["xr"], yaxis=ax["yr"],
                                                                         showlegend=False), cd[ok], src, "",
                                          ylab="data/fit" if p["residual"]["kind"] == "ratio" else "pull")
                    staged.append((3 if s["zorder"] is None else s["zorder"], [rt]))
            elif kind in ("fit", "extrap"):
                order = np.argsort(x)
                y = render.series_values(kind, b, quantity, obs)[0][order] * yf
                line = dict(color=_rgba(color), width=self.pt(s["lw"]))
                if DASH.get(s["ls"]):
                    line["dash"] = DASH[s["ls"]]
                t = dict(type="scatter", mode="lines", x=_vals(x[order]), y=_vals(y), line=line, **common,
                         hovertemplate=f"<b>%{{fullData.name}}</b><br>{at}<br>%{{y:.4g}} {unit}<extra></extra>")
                if DASH.get(s["ls"]) is None:
                    t["mode"] = "none"
                staged.append((4 if s["zorder"] is None else s["zorder"], [t]))
            else:  # band
                order = np.argsort(x)
                y, dy = render.series_values("band", b, quantity, obs)
                y, dy = y[order] * yf, dy[order] * yf
                xo = _vals(x[order])
                lower = dict(type="scatter", mode="lines", x=xo, y=_vals(y - dy), line=dict(width=0, color=_rgba(color)),
                             hoverinfo="skip", **dict(common, showlegend=False, opacity=1.0))
                upper = dict(type="scatter", mode="lines", x=xo, y=_vals(y + dy), fill="tonexty",
                             fillcolor=_rgba(color, s["band_alpha"]), line=dict(width=0, color=_rgba(color)),
                             customdata=_vals(np.column_stack([y, dy])),
                             hovertemplate=(f"<b>%{{fullData.name}}</b><br>{at}<br>"
                                            f"%{{customdata[0]:.4g}} ± %{{customdata[1]:.3g}} {unit}<extra></extra>"),
                             **dict(common, opacity=1.0))
                group = [lower, upper]
                if s["band_line"]:
                    line = dict(color=_rgba(color), width=self.pt(s["lw"]))
                    if DASH.get(s["ls"]):
                        line["dash"] = DASH[s["ls"]]
                    group.append(dict(type="scatter", mode="lines", x=xo, y=_vals(y), line=line, hoverinfo="skip",
                                      **dict(common, showlegend=False)))
                staged.append((2 if s["zorder"] is None else s["zorder"], group))
        if said := render.mixed_kinds(kinds, f"panel ({r},{c})"):
            W.append(said)
        # matplotlib draws by zorder (bands 2, data 3, lines 4); a band's lower edge must stay just before its fill
        for _, group in sorted(staged, key=lambda t: t[0]):
            self.traces.extend(group)

        X, Y = self.axis(ax["x"]), self.axis(ax["y"])
        for k in ("x", "y"):
            lim, log = p[k + "lim"], p[k + "log"]
            if lim and log and any(v is not None and v <= 0 for v in lim):
                W.append(f"panel ({r},{c}): {k} limits {lim} cannot be used on a log axis")
        # Every 2D axis opens on matplotlib's limits: its autoscale margins, shared groups, one-sided limits and
        # the range frozen before resonance markers, all by construction. Plotly's autorange is not used.
        mpl = self.mpl.get((r, c, "main"))
        if mpl:
            xr, yr = _range(mpl[0], p["xlog"]), _range(mpl[1], p["ylog"])
            span = sorted(mpl[0])
        else:                                   # not expected: build_plotly always passes the limits
            xr, yr = _range(p["xlim"], p["xlog"]), _range(p["ylim"], p["ylog"])
            span = sorted(p["xlim"]) if (p["xlim"] and xr) else _span(xs_seen, p["xlog"])
        if xr:
            X["range"] = xr
        if yr:
            Y["range"] = yr

        if kin is not None and span:
            marked = self._marked(p, self.get_run(p["series"][0]["run"]) if p["series"] else None, kin, span, f"panel ({r},{c})")
            if marked:
                X.setdefault("range", _range(span, p["xlog"]))     # the markers must not widen it
                self._resonances(ax, marked, p, span, dom, legend, i)

        top = p["x_top"]
        top_id = None
        if top and kin is not None:
            show_top = self.F["top_labels"] == "all" or r == 0
            T = dict(self.base_axis(p["xlog"]), overlaying=ax["x"], side="top", anchor=ax["y"],
                     matches=X.get("matches", ax["x"]), showgrid=False, mirror=False, showspikes=False)
            T.pop("minor", None)
            if span:
                lo, hi = span
                pad = (hi - lo) * 0.5 if not p["xlog"] else 0
                pos, txt = top_ticks(kin, p["x_bottom"], top, lo - pad, hi + pad, p["xlog"])
                T.update(tickmode="array", tickvals=pos, ticktext=txt)
            if show_top:
                tl = tex_to_plotly(physics.FRAME_LABELS[top]) if p["toplabel"] == "auto" else \
                    tex_to_plotly(p["toplabel"], W, f"panel ({r},{c}) top-axis label")
                if tl:
                    T["title"] = self.title(tl)
            else:
                T["showticklabels"] = False
            top_id = self.new_axis("x", T)
            # an empty trace makes Plotly draw the overlaid axis
            self.traces.append(dict(type="scatter", x=[], y=[], xaxis=top_id, yaxis=ax["y"], showlegend=False,
                                    hoverinfo="skip"))
            X["mirror"] = False

        auto_x = tex_to_plotly(physics.FRAME_LABELS[p["x_bottom"]])
        auto_y = tex_to_plotly(render._auto_ylabel(p, obs0))
        self.first_auto_x = self.first_auto_x or auto_x
        self.first_auto_y = self.first_auto_y or auto_y
        xl = auto_x if p["xlabel"] == "auto" else tex_to_plotly(p["xlabel"], W, f"panel ({r},{c}) x label")
        yl = auto_y if p["ylabel"] == "auto" else tex_to_plotly(p["ylabel"], W, f"panel ({r},{c}) y label")
        bottom = self.axis(ax["xr"]) if "xr" in ax else X
        inner_x = self.F["sharex"] not in (None, "none", False) and r < self.rows - 1 and (r + 1, c) in self.cells \
            and self.cells[(r + 1, c)][1].get("view", "2d") == "2d" and render.against_angle(self.cells[(r + 1, c)][1]) == render.against_angle(p)
        inner_y = self.F["sharey"] not in (None, "none", False) and c > 0 and (r, c - 1) in self.cells \
            and self.cells[(r, c - 1)][1].get("view", "2d") == "2d"
        if "xr" in ax:
            X["showticklabels"] = False
        if inner_x:
            bottom["showticklabels"] = False
        elif not (self.sup_x and p["xlabel"] == "auto") and xl:
            bottom["title"] = self.title(xl)
        if inner_y:
            Y["showticklabels"] = False
        elif not (self.sup_y and p["ylabel"] == "auto") and yl:
            Y["title"] = self.title(yl)
        if render.shown_title(p):
            self._panel_title(p, dom, tex_to_plotly(p["title"], W, f"panel ({r},{c}) title"),
                              has_top=bool(top_id) and (self.F["top_labels"] == "all" or r == 0))
        if "yr" in ax:
            RY = self.axis(ax["yr"])
            ref = 1.0 if p["residual"]["kind"] == "ratio" else 0.0
            self.shapes.append(dict(type="line", xref=f"{ax['xr']} domain", yref=ax["yr"], x0=0, x1=1, y0=ref, y1=ref,
                                    line=dict(color="#666666", width=self.pt(0.8)), layer="below"))
            mres = self.mpl.get((r, c, "residual"))
            rr = _range(mres[1], False) if mres else _range(p["residual"]["ylim"], False)
            if rr:
                RY["range"] = rr
            rl = p["residual"]["ylabel"]
            if rl:
                RY["title"] = self.title(("Data/Fit" if p["residual"]["kind"] == "ratio" else "Pull") if rl == "auto"
                                         else tex_to_plotly(rl, W, f"panel ({r},{c}) residual label"))
            if not res_any:
                W.append(f"panel ({r},{c}): residual strip has no data series")
        self._panel_label(r, c, p, ax)
        P = self.F["plotly"]
        if P.get("rangeslider"):
            if self.rows == 1:
                bottom["rangeslider"] = dict(visible=True, thickness=0.08)
            elif (r, c) == min(self.cells):
                W.append("the Plotly range slider needs a grid with one row; it is not drawn")
        self.meta_panels.append(dict(panel=i, row=r, col=c, view="2d", x=ax["x"], y=ax["y"], xr=ax.get("xr"),
                                     yr=ax.get("yr"), top=top_id, domain=list(dom), x_bottom=p["x_bottom"],
                                     x_top=top if top_id else None, xlog=bool(p["xlog"]), ylog=bool(p["ylog"]),
                                     threshold=kin.threshold if kin else 0.0, lab_factor=kin.lab_factor if kin else 1.0))

    def _source(self, run, s):
        try:
            order = render.resolve_segment(run, s) if s["kind"] in ("data", "fit") or (
                s["kind"] == "band" and s.get("test") is None) else None
            if order:
                seg = run.segments()[0][order - 1]
                return html.escape(f"{seg['label']}  ({seg['file']})", quote=False)
        except Exception:                      # hover text only: never fail the figure for it
            pass
        return ""

    def _data_trace(self, s, color, x, y, e, common, cd, src, unit, ylab="y"):
        mfc = s["mfc"]
        symbol = MARKERS.get(s["marker"], "circle")
        marker = dict(size=self.pt(s["ms"]), symbol=symbol)
        if isinstance(mfc, str) and mfc.lower() in ("none", ""):
            marker.update(symbol=symbol + "-open", color=_rgba(s["mec"] or color),
                          line=dict(width=self.pt(s["mew"]), color=_rgba(s["mec"] or color)))
        else:
            marker.update(color=_rgba(mfc or color), line=dict(width=self.pt(s["mew"]), color=_rgba(s["mec"] or color)))
        t = dict(type="scatter", mode="markers", x=_vals(x), y=_vals(y), marker=marker, customdata=_vals(cd),
                 meta=src, **common)
        if e is not None and s["errorbars"]:
            t["error_y"] = dict(type="data", array=_vals(e), visible=True, color=_rgba(s["ecolor"] or color),
                                thickness=self.pt(s["elinewidth"]), width=self.pt(s["capsize"]))
        ytxt = (f"%{{y:.4g}} ± %{{customdata[4]:.3g}} {unit}" if ylab == "y" else f"{ylab} = %{{y:.3g}}")
        t["hovertemplate"] = ("<b>%{fullData.name}</b><br>E<sub>x</sub> = %{customdata[0]:.5g} MeV<br>"
                              "E<sub>c.m.</sub> = %{customdata[1]:.5g} MeV<br>E<sub>lab</sub> = %{customdata[2]:.5g} MeV<br>"
                              "θ<sub>c.m.</sub> = %{customdata[3]:.2f}°<br>" + ytxt +
                              "<br>pull = %{customdata[5]:.2f}<br>%{meta}<extra></extra>")
        return t

    def _marked(self, p, own, kin, span, where, channel=None):
        """The resonance markers inside span (markers.marks). own: the run of the panel, channel: (run, exit pair) of a channel view"""
        R = p["resonances"]
        if not R["show"]:
            return []
        run = self.get_run(R["run"]) if R["run"] else own
        levels = run.levels() if run else None
        if run and run.unreadable_levels():
            self.warnings.append(f"{where}: {run.level_notes()[0]}")
        if not levels:
            self.warnings.append(f"{where}: no parameters.out levels for resonance markers")
            return []
        found = markers.marks(R, levels, kin, p["x_bottom"], span, self.warnings, where, render.marker_exits(p, self.get_run, run, channel))
        for m in found:
            m["html"] = tex_to_plotly(m["text"], self.warnings, f"{where} label of a level") if m["text"] else ""
            m["entry"] = tex_to_plotly(m["group"]) if m["group"] else None
        return found

    def _mark_line(self, m, lw=1.0):
        line = dict(color=_rgba(m["color"]), width=self.pt(m["lw"]) * lw)
        return dict(line, dash=DASH[m["ls"]]) if DASH.get(m["ls"]) else line

    def _mark_entry(self, m, legend, i):
        """The name of a marker's group: a click on its entry in the legend hides everything of that name (MARKS_JS, web/src/marks.js)"""
        return f"mark {self._group(m['entry'], i)}" if legend and m["entry"] else None

    def _resonances(self, ax, marks, p, span, dom, legend, i, layer="below"):
        R, xlog, (x0, x1) = p["resonances"], p["xlog"], sorted(span)
        top = R["label_pos"] != "bottom"
        rot = R["rotation"]
        yref = f"{ax['y']} domain"
        for m in marks:
            name = self._mark_entry(m, legend, i)
            named = dict(name=name) if name else {}
            if R["width_shade"] and m["half"] > 0:
                self.shapes.append(dict(type="rect", xref=ax["x"], yref=yref, x0=m["x"] - m["half"], x1=m["x"] + m["half"], y0=0, y1=1,
                                        fillcolor=_rgba(m["color"]), opacity=float(R["shade_alpha"]), line=dict(width=0), layer=layer, **named))
            self.shapes.append(dict(type="line", xref=ax["x"], yref=yref, x0=m["x"], x1=m["x"], y0=0, y1=1, line=self._mark_line(m),
                                    opacity=float(R["alpha"]), layer=layer, **named))
        shown = [m for m in marks if m["html"]]
        if xlog and x0 > 0:
            frac = [(math.log(m["x"]) - math.log(x0)) / (math.log(x1) - math.log(x0)) for m in shown]
        else:
            frac = [(m["x"] - x0) / (x1 - x0) for m in shown]
        width_in = max(1e-3, (dom[1] - dom[0]) * self.pw / (96.0 * self.s))
        for m, tier in zip(shown, markers.tiers(frac, R["fontsize"] * 1.4 / 72.0 / width_in)):
            step, name = 0.12 * tier, self._mark_entry(m, legend, i)
            self.annotations.append(dict(text=m["html"], x=math.log10(m["x"]) if xlog else m["x"],      # log axis: log10 for annotations
                                         y=(0.98 - step) if top else (0.02 + step), xref=ax["x"],
                                         yref=yref, showarrow=False, textangle=-float(rot),
                                         xanchor="left" if rot else "center", yanchor="top" if top else "bottom",
                                         xshift=self.pt((2 if rot else 0) + m["dx"]), yshift=self.pt(m["dy"]),
                                         font=dict(size=self.pt(R["fontsize"]), color=_rgba(m["label_color"])), **(dict(name=name) if name else {})))
        for m in markers.legend_entries(marks):         # shapes have no entry of their own that a click could switch
            if self._show_in_legend(legend, m["entry"], i):
                self.traces.append(dict(type="scatter", mode="lines", x=[None], y=[None], xaxis=ax["x"], yaxis=ax["y"], name=m["entry"], showlegend=True, legend=legend,
                                        legendgroup=self._mark_entry(m, legend, i), line=self._mark_line(m), opacity=float(R["alpha"]), hoverinfo="skip"))
                if (p["view"] or "2d") == "2d":          # after the series of the panel, whose entries have the numbers before
                    self.traces[-1]["legendrank"] = 1000 + self.rank + len(p["series"]) + self.spins
                    self.spins += 1

    def _resonances3d(self, ctx, sid, sheet, camera, length):
        """Resonance markers of a 3D panel: a line up the wall behind the box, with the name of the level at its end, that goes on over the surface
        (or from curve to curve) at that energy. The width of a level is two thin lines, at E - Γ/2 and E + Γ/2: planes would hide the surface.
        sheet: (energies, angles, values) of the surface, or None. length: of the energy axis on the screen, px."""
        p, groups, (x0, x1), i, legend = ctx["p"], ctx["groups"], ctx["lo_hi"], ctx["i"], ctx["legend"]
        marks = self._marked(p, ctx["run"], ctx["kin"], (x0, x1), f"panel ({ctx['r']},{ctx['c']})", (ctx["run"], ctx["ext"]))
        calc = [t for t in self.traces if t.get("scene") == sid and t.get("mode") != "markers"] or [t for t in self.traces if t.get("scene") == sid]
        ax, R = self.layout[sid]["zaxis"], p["resonances"]
        zlog = ax["type"] == "log"
        z = np.concatenate([np.ravel(np.asarray(t["z"], float)) for t in calc]) if calc else np.zeros(0)
        z = z[np.isfinite(z) & (z > 0 if zlog else True)]
        if not marks or not len(z) or x1 <= x0:
            return
        lo, hi = sorted(10.0 ** v if zlog else v for v in ax["range"]) if "range" in ax else (float(z.min()), float(z.max()))
        th = np.concatenate([np.ravel(np.asarray(t["y"], float)) for t in calc])
        ends = sorted((float(np.nanmin(th)), float(np.nanmax(th))), reverse=camera["eye"]["y"] > camera.get("center", {}).get("y", 0.0))
        near, far = ends                        # the angle next to the eye, and that of the wall behind

        def over(x):
            """(angles, values) of the surface at this energy, inside the vertical axis"""
            if sheet is not None:
                E, TH, Z = (np.asarray(v, float) for v in sheet)
                k = int(np.clip(np.searchsorted(E, x) - 1, 0, len(E) - 2))
                f = (x - E[k]) / (E[k + 1] - E[k])
                TH = np.broadcast_to(TH if TH.ndim == 2 else TH[:, None], Z.shape)
                a, v = (q[:, k] * (1 - f) + q[:, k + 1] * f for q in (TH, Z))
            else:
                at = [(np.interp(x, gx, gt), np.interp(x, gx, gy) * ctx["yf"]) for gx, gy, gt in map(_theory, groups) if len(gx) > 1 and gx[0] <= x <= gx[-1]]
                a, v = np.array(at).T if at else (np.zeros(0), np.zeros(0))
            v = np.where((v >= lo) & (v <= hi), v, np.nan)
            v = np.minimum(v * (hi / lo) ** LIFT3D if zlog else v + LIFT3D * (hi - lo), hi)
            order = np.argsort(a)
            return a[order], v[order]

        grey, first = render.DEFAULT_PANEL["resonances"]["color"], {id(m) for m in markers.legend_entries(marks)}

        def line(m, x, a, v, width, over):
            """Up the wall as chosen; over the surface unbroken and not see-through, and black for the usual grey: anything less is lost in it"""
            name = self._mark_entry(m, legend, i)
            entry = id(m) in first and self._show_in_legend(legend, m["entry"], i)
            first.discard(id(m))
            self.traces.append(dict(type="scatter3d", mode="lines", scene=sid, x=_vals(np.full(len(a), x)), y=_vals(a), z=_vals(v), showlegend=entry, hoverinfo="skip",
                                    line=dict(color=_rgba("#000000" if over and m["color"] == grey else m["color"]), width=width, dash="solid" if over else DASH.get(m["ls"]) or "solid"),
                                    opacity=1.0 if over else float(R["alpha"]), **(dict(name=m["entry"], legendgroup=name, legend=legend) if name else {})))

        for m in sorted(marks, key=markers.by_spin):          # the legend has them in this order
            width = max(1.5, WALL3D * self.pt(m["lw"]))
            if R["wall_line"]:
                line(m, m["x"], np.full(2, far), np.array([lo, hi]), width, False)
            a, v = over(m["x"]) if R["surface_line"] else (np.zeros(0), np.zeros(0))
            if np.isfinite(v).sum() > 1:
                line(m, m["x"], a, v, 1.5 * width, True)
            for e in (m["x"] - m["half"], m["x"] + m["half"]) if R["width_shade"] and m["half"] > 0 else ():
                a, v = over(e) if x0 <= e <= x1 else (np.zeros(0), np.zeros(0))
                if np.isfinite(v).sum() > 1:
                    line(m, e, a, v, max(1.0, 0.6 * width), True)
        if legend and markers.legend_entries(marks) and self.F["legend"]["mode"] == "panel" and p["legend"]["loc"] == "best":
            # the names of the levels stand at the top, where so long a legend would lie on them; at the bottom left a 3D view is empty
            fx, fy, xa, ya = LEGEND_LOC["lower left"]
            wx0, wx1, wy0, wy1 = ctx["dom"]
            self.layout[legend].update(x=wx0 + fx * (wx1 - wx0), y=wy0 + fy * (wy1 - wy0), xanchor=xa, yanchor=ya)
        shown = [m for m in marks if m["html"]]
        if not shown:
            return
        top, size = R["label_pos"] != "bottom", self.pt(R["fontsize"])
        turned = bool(R["rotation"])
        up = size * (0.62 * max(len(re.sub("<[^>]+>", "", m["html"])) for m in shown) + 0.5 if turned else 1.25)          # the height of one label, px
        at = lo + 1e-4 * (hi - lo) if not top else hi - 1e-4 * (hi - lo)          # plotly.js hides an annotation that is not inside the axes
        notes = []
        for m, tier in zip(shown, markers.tiers([m["x"] for m in shown], 1.3 * size * (x1 - x0) / max(length, 1.0))):
            below = top and tier > 0            # labels that would stand on another go down the wall: higher up they ran into the legend
            step, name = tier - 1 if below else tier, self._mark_entry(m, legend, i)
            notes.append(dict(text=m["html"], x=m["x"], y=far if top else near, z=math.log10(at) if zlog else at, showarrow=False, textangle=-float(R["rotation"]),
                              xanchor="left" if below else "center", yanchor="top" if below else "bottom", xshift=self.pt((2 if below else 0) + m["dx"]),
                              yshift=(-step if below else step) * up + self.pt(m["dy"]), font=dict(size=size, color=_rgba(m["label_color"])), **(dict(name=name) if name else {})))
        self.layout[sid]["annotations"] = notes

    def _panel_title(self, p, dom, text, has_top):
        F = self.F
        tick, lab = self.A2["tick"], self.A2["title"]
        shift = 4 + ((tick * 1.5 + self.A2["more"] + (lab * 1.5 if p["toplabel"] else 0)) if has_top else 0)
        x0, x1, _, y1 = dom
        self.annotations.append(dict(text=text, x=(x0 + x1) / 2, y=y1, xref="paper", yref="paper", showarrow=False,
                                     xanchor="center", yanchor="bottom", yshift=shift,
                                     font=dict(size=self.pt(F["font_size"]) * 1.2)))

    def _panel_label(self, r, c, p, ax=None, dom=None):
        T = p["text"]
        if not T.get("s") or not T.get("show", True):
            return
        fs = T["fontsize"] or self.F["label_size"]
        a = dict(text=tex_to_plotly(T["s"], self.warnings, f"panel ({r},{c}) label"), showarrow=False,
                 xanchor={"left": "left", "right": "right"}.get(T["ha"], "center"),
                 yanchor={"top": "top", "bottom": "bottom", "baseline": "bottom"}.get(T["va"], "middle"),
                 font=dict(size=self.pt(fs), color=T.get("color") or "#000000"))
        if ax is not None:
            a.update(x=T["x"], y=T["y"], xref=f"{ax['x']} domain", yref=f"{ax['y']} domain")
        else:
            x0, x1, y0, y1 = dom
            a.update(x=x0 + T["x"] * (x1 - x0), y=y0 + T["y"] * (y1 - y0), xref="paper", yref="paper")
        shape = T.get("shape") or "none"
        if shape != "none":
            pad = T.get("pad")
            pad = 4.0 / fs if pad is None else float(pad)
            lw = float(T.get("lw") or 0.0)
            a.update(bgcolor=_rgba(T.get("facecolor") or "#ffffff", T.get("alpha", 1.0)), borderpad=self.pt(pad * fs))
            if lw > 0:
                a.update(bordercolor=_rgba(T.get("edgecolor") or "#000000"), borderwidth=self.pt(lw))
            if shape != "square":
                self.warnings.append(f"panel ({r},{c}): label shape '{shape}' is drawn as a rectangle in the Plotly view")
        self.annotations.append(a)

    def _sup_labels(self):
        F = self.F
        base = self.sup_font
        if self.sup_x:
            text = self.first_auto_x if F["supxlabel"] == "auto" else tex_to_plotly(F["supxlabel"], self.warnings, "common x label")
            if text:
                self.annotations.append(dict(text=text, x=0.5, y=0, xref="paper", yref="paper", xanchor="center",
                                             yanchor="top", yshift=-self.sup_dy, showarrow=False,
                                             font=dict(size=base)))
        if self.sup_y:
            text = self.first_auto_y if F["supylabel"] == "auto" else tex_to_plotly(F["supylabel"], self.warnings, "common y label")
            if text:
                self.annotations.append(dict(text=text, x=0, y=0.5, xref="paper", yref="paper", xanchor="right",
                                             yanchor="middle", xshift=-self.sup_dx, textangle=-90,
                                             showarrow=False, font=dict(size=base)))

    # channel views -------------------------------------------------
    def _panel_channel(self, r, c, i, p, view):
        W = self.warnings
        C = p["channel"]
        dom = self.dom[(r, c)]

        def fail(msg):                  # keep the cell selectable in the page
            W.append(msg)
            self.meta_panels.append(dict(panel=i, row=r, col=c, view=view, domain=list(dom), x=None, y=None, top=None,
                                         x_bottom=p["x_bottom"]))
        quantity = p["quantity"]
        if quantity != p["quantity"]:
            p = dict(p, ylim=None)
        p = dict(p, quantity=quantity)
        run_id = C.get("run") or next((s["run"] for s in p["series"] if s.get("run")), None) \
            or next(iter(self.lay.get("runs") or {}), None)
        run = self.get_run(run_id) if run_id else None
        if run is None:
            return fail(f"panel ({r},{c}): {self.get_run.missing(run_id)}" if run_id else
                        f"panel ({r},{c}): the {render.VIEWS[view]} view needs a run; choose one under Channel")
        entr, ext = C.get("entrance"), C.get("exit")
        left = [s for s in run.segments()[0] if s["dist"] and render.segment_observable(s) == "xs_diff" and (entr is None or ext is None or (s["entrance"], s["exit"]) == (entr, ext))]
        choices = channel_choices(run) if entr is None or ext is None else None
        if choices:
            left = [s for s in left if (s["entrance"], s["exit"]) == choices[0][0]]
        if left:
            many = len(left) > 1
            W.append(f"panel ({r},{c}): {len(left)} angular distribution{'s' * many} of this channel {'are' if many else 'is'} left out, "
                     f"because {'each' if many else 'it'} was measured at one energy")
        if choices is not None:
            if not choices:
                return fail(f"panel ({r},{c}): run {run.label} has no channel with differential data at two or more angles")
            entr, ext = choices[0][0]
        for kind in ("out", "extrap") if p["extrap"]["show"] else ("out",):
            render.deck_note(run, (int(entr), int(ext)), kind, W)
        X, notes = p["extrap"], render.ExtrapNotes()
        kin, groups = channel_groups(run, int(entr), int(ext), quantity, p["x_bottom"], C.get("angles", "all"),
                                     extrap=X["show"], notes=notes, hidden=self._hidden(run, C),
                                     rng=render.extrap_range(X, run.kinematics(int(entr)), p["x_bottom"]), theta=render.angle_range(X))
        W += [f"panel ({r},{c}): {t}" for t in notes.lines()]
        for g in groups:
            g["show_ex"] = g["shown"] and len(g["ex_x"]) > 0
            g["show_fit"] = g["shown"] and len(g["fit_x"]) > 0 and (X["fit"] or not len(g["ex_x"]))
        if not groups:
            return fail(f"panel ({r},{c}): no differential data for pair {entr} -> {ext} in run {run.label}"
                        + (" inside the chosen angles" if C.get("angles") not in (None, "all") else ""))
        if not any(g["shown"] for g in groups):
            msg = f"panel ({r},{c}): every data set of this channel is switched off (Channel: Data sets)"
            if view in ("slider", "stacked"):
                return fail(msg)
            W.append(msg)
        yf = render._yfactor(p)
        unit = tex_to_plotly(render.UNIT_TEX[render._unit(p)]) + "/sr"        # a channel view is always differential
        ylab = tex_to_plotly(render._auto_ylabel(p, "xs_diff")) if p["ylabel"] == "auto" else \
            tex_to_plotly(p["ylabel"], W, f"panel ({r},{c}) y label")
        xlab = tex_to_plotly(physics.FRAME_LABELS[p["x_bottom"]]) if p["xlabel"] == "auto" else \
            tex_to_plotly(p["xlabel"], W, f"panel ({r},{c}) x label")
        spread = max(float(np.ptp(_theory(g)[2])) for g in groups)
        if view in ("surface", "heatmap") and C.get("between") == "linear" and spread > 0.5:
            W.append(f"panel ({r},{c}): theta_c.m. of one deck angle varies by up to {spread:.1f}° with energy "
                     + ("(the surface follows it point by point)" if view == "surface"
                        else "(heat-map rows sit at the mean theta_c.m. of each angle)"))
        ends = [x for g in groups for k in ("fit_x", "ex_x") if len(g[k]) for x in (g[k][0], g[k][-1])]
        lo_hi = _fill(p["xlim"], [min(ends), max(ends)])
        ctx = dict(r=r, c=c, i=i, p=p, C=C, dom=dom, run=run, kin=kin, groups=groups, yf=yf, unit=unit, ylab=ylab,
                   xlab=xlab, lo_hi=[float(v) for v in sorted(lo_hi)], ext=int(ext), legend=None)
        if view in ("surface", "stacked"):
            self._scene(view, ctx)
        elif view == "heatmap":
            self._heatmap(ctx)
        else:
            self._slider(ctx)
        if render.shown_title(p):
            self._panel_title(p, dom, tex_to_plotly(p["title"], W, f"panel ({r},{c}) title"), has_top=False)
        pair = f"{entr} → {ext}"
        self.meta_panels.append(dict(panel=i, row=r, col=c, view=view, domain=list(dom), run=run_id,
                                     entrance=int(entr), exit=int(ext), pair=pair, n_angles=len(groups),
                                     x_bottom=p["x_bottom"], x=ctx.get("x"), y=ctx.get("y"), top=None,
                                     scene=ctx.get("scene"), spin=self._spin(C, r, c) if ctx.get("scene") else None))

    @staticmethod
    def _hidden(run, C):
        """Orders of the data sets switched off in a channel view (channel.hidden: segment keys)"""
        got = (render.resolve_segment(run, {"segment_key": k}) for k in C.get("hidden") or [] if isinstance(k, dict))
        return {o for o in got if o is not None}

    def _spin(self, C, r, c):
        """How a 3D panel turns by itself (web/src/spin.js), or None. An unusable setting is the usual one."""
        S, usual = C.get("spin"), render.DEFAULT_PANEL["channel"]["spin"]
        if not isinstance(S, dict) or S.get("on") is not True:
            return None
        def ok(k, v):
            if isinstance(usual[k], str):
                return v in {"direction": ("left", "right"), "mode": ("turn", "swing")}[k]
            return isinstance(v, (int, float)) and not isinstance(v, bool) and 1 <= v <= {"seconds": 3600, "swing": 180}[k]
        out = {}
        for k in ("seconds", "direction", "mode", "swing"):
            v = S.get(k, usual[k])
            if not ok(k, v):
                self.warnings.append(f"panel ({r},{c}): turning, {k} {v!r} cannot be used; {usual[k]} instead")
                v = usual[k]
            out[k] = v
        return out

    def _data_on(self, C):
        """data points in a channel view: the panel's Channel "show" and the figure's Show data points"""
        return bool(C.get("show_data", True)) and self.show_data

    def _camera(self, C, r, c):
        """A preset name (CAMERAS) or a view kept from the page: {eye, center, up}, each {x, y, z} of plain
        numbers. The up vector is always +z: the turntable drag keeps it there and plotly.js replaces any other."""
        cam = C.get("camera") or "default"
        if isinstance(cam, str) and cam in CAMERAS:
            return copy.deepcopy(CAMERAS[cam])
        num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and abs(v) <= 1e3
        vec = lambda d: isinstance(d, dict) and all(num(d.get(a)) for a in "xyz")
        if isinstance(cam, dict) and vec(cam.get("eye")) and all(vec(cam[k]) for k in ("center", "up") if k in cam):
            eye = {a: float(cam["eye"][a]) for a in "xyz"}
            center = {a: float(cam["center"][a]) for a in "xyz"} if "center" in cam else dict(x=0.0, y=0.0, z=0.0)
            if math.dist(eye.values(), center.values()) > 1e-6:          # the eye on the centre shows nothing
                up = cam.get("up")
                if up and not (abs(up["x"]) < 1e-6 and abs(up["y"]) < 1e-6 and up["z"] > 0):
                    self.warnings.append(f"panel ({r},{c}): the camera's up vector {up} is not +z; 3D panels turn "
                                         "about z, so it is drawn with +z up")
                return dict(eye=eye, center=center, up=dict(x=0.0, y=0.0, z=1.0))
        self.warnings.append(f"panel ({r},{c}): camera {cam!r} is neither a preset ({', '.join(CAMERAS)}) nor a "
                             "kept view; drawn from the default view")
        return copy.deepcopy(CAMERAS["default"])

    def _cb_width(self, dom, tick, ctx):
        """Width (paper fraction) a channel view keeps free at the right of its cell for its colour bar:
        a gap, the bar, its tick labels and its rotated title (sizes as _colorbar)."""
        top = max((float(np.nanmax(np.abs(v))) for g in ctx["groups"] for v in (g["fit_y"], g["ex_y"]) if len(v) and np.isfinite(v).any()), default=0) * ctx["yf"]
        letters = 5.0 if not ctx["C"].get("zlog") and (top >= 1e4 or 0 < top < 1e-3) else 3.2           # 7.5x10^4 beside 7500
        px = 4 + self.pt(10) + letters * tick * 0.9 + 1.4 * tick + 4
        return min(0.35 * (dom[1] - dom[0]), px / self.pw)

    def _colorbar(self, strip, title, tick):
        """Colour bar in the strip (x0, x1, y0, y1) at the right of a cell, inside the cell."""
        x0, x1, y0, y1 = strip
        return dict(title=dict(text=title, side="right", font=dict(size=tick)),
                    x=x0 + 4 / self.pw, xanchor="left", xref="paper", y=(y0 + y1) / 2, yanchor="middle",
                    yref="paper", len=(y1 - y0), lenmode="fraction", thickness=self.pt(10),
                    exponentformat="power",         # not "8M", which reads as a unit
                    tickfont=dict(size=tick * 0.9))

    def _hover3d(self, unit):
        return ("<b>%{fullData.name}</b><br>E = %{x:.5g} MeV<br>θ<sub>c.m.</sub> = %{y:.2f}°<br>"
                f"%{{z:.4g}} {unit}<extra></extra>")

    def _box_scale(self, w, h):
        """How much larger than usual the 3D box is drawn, so that it fills a scene of w x h px and stays inside, its numbers
        and axis titles too, whatever side it is seen from. Plotly sizes the box by the scene's height only.
        Its 8 corners are put on the screen as plotly.js does (45 degrees of view over the height, the box centred on 0),
        from the usual height and distance: the size does not depend on the camera, so a view that is turned, or turns by
        itself, keeps it, and a view zoomed by hand is exported as it is on screen."""
        A = self.A3
        gaps = A["tick_gap"] + A["title_gap"]           # the axis titles stand this far out, the numbers less (seen in Chrome and Firefox)
        side = max(gaps + 1.8 * A["title"], A["tick_gap"] + 2.6 * A["tick"])
        below = max(0.7 * gaps + 0.9 * A["title"], 0.7 * A["tick_gap"] + 2.1 * A["tick"])
        half = np.array([a * b / 2 for a, b in zip(BOX3D, A["length"])])       # a longer axis makes the others shorter
        eye, look = (np.array([CAMERAS["default"][k][a] for a in "xyz"]) for k in ("eye", "center"))
        dist, sin = np.linalg.norm(eye - look), (eye - look)[2] / np.linalg.norm(eye - look)
        cos, turn = math.sqrt(1 - sin ** 2), np.radians(np.arange(0, 360, 5))
        ahead = np.array([-cos * np.sin(turn), cos * np.cos(turn), np.full(len(turn), -sin)])
        right = np.array([np.cos(turn), np.sin(turn), np.zeros(len(turn))])
        up = np.cross(right, ahead, axis=0)
        signs = np.array(list(np.ndindex(2, 2, 2))) * 2 - 1

        def inside(k):
            v = signs * half * k - look
            px = h / 2 / math.tan(math.pi / 8) / (v @ ahead + dist)
            x, y = v @ right * px, v @ up * px
            return np.abs(x).max() + side <= w / 2 and below - y.min() <= h / 2 and y.max() + EDGE3D <= h / 2
        lo, hi = 0.0, 0.9 * dist / np.linalg.norm(half)         # never with the eye inside the box
        for _ in range(20):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if inside(mid) else (lo, mid)
        return lo

    def _scene(self, view, ctx):
        p, C, dom, groups, yf, unit = ctx["p"], ctx["C"], ctx["dom"], ctx["groups"], ctx["yf"], ctx["unit"]
        r, c, i = ctx["r"], ctx["c"], ctx["i"]
        x0, x1, y0, y1 = dom
        bar = C.get("colorbar", True)
        cb_w = self._cb_width(dom, self.A3["tick"], ctx) if view == "surface" and bar else 0
        A, tsize = self.A3, self.A3["title"]
        self.nscene += 1
        sid = "scene" if self.nscene == 1 else f"scene{self.nscene}"
        ctx["scene"] = sid
        zlog = bool(C.get("zlog"))
        # plotly.js 3.1 applies the size of the numbers of a 3D axis twice (it makes them at size/12, then draws them at that size)
        font = dict(size=math.sqrt(12 * A["tick"]))
        tfont = dict(size=tsize)
        fits = self._box_scale((x1 - cb_w - x0) * self.pw, (y1 - y0) * self.ph)
        k = max(float(fits), 0.3)
        chars = len(re.sub("<[^>]+>", "", ctx["ylab"] or ""))        # the title of the vertical axis runs along the height of the panel
        if (fits < 0.3 or 0.45 * tsize * chars > (y1 - y0) * self.ph) and (A["own"] or A["length"] != [1.0, 1.0, 1.0]):
            self.warnings.append(f"panel ({r},{c}): the panel is too small for these sizes and distances of the 3D axes, so some "
                                 "text can be cut (Axes in the Plotly view)")
        elif fits < 0.3:
            self.warnings.append(f"panel ({r},{c}): the panel is too small for the titles and numbers of its 3D axes, so some can be cut: "
                                 "make Size (in) larger, or use fewer columns")
        # plotly.js has no setting for the gaps, and GAP3D by itself: others are read by the page and UPRIGHT_JS
        gaps = {n: A[g] for n, g, usual in (("tick", "tick_gap", GAP3D[0]), ("title", "title_gap", GAP3D[1]))
                if A["own_" + g] or abs(A[g] - self.pt(usual)) > 1e-9}
        if gaps:
            self.layout["meta"] = dict(az3d=gaps)
        ztitle = ctx["ylab"] or ""
        camera = self._camera(C, r, c)
        if _from_above(camera) and (y1 - y0) * self.ph < 23 * tsize and ztitle:
            ztitle = ""                         # seen end-on it lies across the panel, and would be cut
            self.warnings.append(f"panel ({r},{c}): seen from above, this panel is too low for the title of the vertical axis")
        # as many numbers as fit along each axis: the angle axis is the shortest and runs away from the eye
        long = (y1 - y0) * self.ph / (2 * math.tan(math.pi / 8) * math.dist(*(CAMERAS["default"][e].values() for e in ("eye", "center"))))
        few = {a: dict(nticks=max(3, int(long * k * d * f / (n * A["tick"])))) for a, d, f, n in zip("xyz", BOX3D, A["length"], (3.0, 2.4, 1.6))}
        wide = 0.75 * long * k * BOX3D[0] * A["length"][0]         # the energy axis on the screen, px
        self.layout[sid] = dict(
            domain=dict(x=[x0, x1 - cb_w], y=[y0, y1]),
            xaxis=dict(title=dict(text=ctx["xlab"], font=tfont), tickfont=font, **few["x"],
                       range=list(ctx["lo_hi"]) if p["xlim"] else None),
            yaxis=dict(title=dict(text=THETA, font=tfont), tickfont=font, **few["y"]),
            # follows its axis when the view is turned; UPRIGHT_JS makes it read upwards
            zaxis=dict(title=dict(text=ztitle, font=tfont), tickfont=font, **few["z"], type="log" if zlog else "linear",
                       exponentformat="power"),
            camera=camera,
            # a drag turns the scene (the layout's dragmode "zoom" is for 2D and would otherwise reach the scene);
            # uirevision: Plotly.react keeps the camera the user turned to, until the figure's camera changes
            dragmode="turntable", uirevision=f"cell {r},{c}",
            aspectmode="manual", aspectratio={a: d * f * k for a, d, f in zip("xyz", BOX3D, A["length"])})
        legend = ctx["legend"] = self._legend_for(i, p, (x0, x1 - cb_w, y0, y1), y0)     # left of the colour bar
        lg = {"legend": legend} if legend else {}
        def pos(v):
            v = np.asarray(v, float)
            return np.where(v > 0, v, np.nan) if zlog else v
        ths = [g["theta_cm"] for g in groups]
        tmin, tmax = min(ths), max(ths)
        cs = C.get("colorscale") or "Viridis"
        X = p["extrap"]
        some_ex = any(len(g["ex_x"]) for g in groups)
        if view == "surface" and len(groups) < 2:
            self.warnings.append(f"panel ({r},{c}): one {'angle' if X['show'] else 'measured angle'} in this channel "
                                 "(after the angle filter): no surface, only its curve and data")
        sheet = None
        if view == "surface" and len(groups) >= 2:
            smooth = C.get("between") != "linear"
            E, Z, TH = (smooth_grid if smooth else surface_grid)(groups, *ctx["lo_hi"])
            if smooth and np.isnan(Z).all(axis=0).mean() > 0.01:      # not for one energy at the end
                self.warnings.append(f"panel ({r},{c}): the surface has a gap where fewer than two angles have a "
                                     + ("curve or points" if X["show"] else "fit; extrapolated curves (.extrap), if the run has them, fill it"))
            Zs = pos(Z * yf)
            if smooth:                          # interpolated values: 6 figures are plenty, and half the bytes
                with np.errstate(divide="ignore", invalid="ignore"):
                    dec = np.power(10.0, 5 - np.floor(np.log10(np.abs(np.where(Zs == 0, 1.0, Zs)))))
                Zs, TH = np.round(Zs * dec) / dec, np.round(TH, 3)
            sheet = (E, TH, Zs)
            surf = dict(type="surface", scene=sid, x=_vals(E) if smooth else _vals(np.tile(E, (len(Z), 1))), y=_vals(TH), z=_vals(Zs),
                        colorscale=cs, showscale=bar,
                        **({"colorbar": self._colorbar((x1 - cb_w, x1, y0, y1), ("log<sub>10</sub> " if zlog else "") + ctx["ylab"],
                                                     A["tick"])}
                           if bar else {}),
                        name=("extrapolation" if some_ex else "fit") + " (interpolated between angles)", showlegend=False, opacity=0.92,
                        hovertemplate=self._hover3d(unit), contours=dict(x=dict(highlight=False), y=dict(highlight=False)))
            if C.get("grid", True):
                on = np.isfinite(Zs)
                if on.any():
                    surf["opacity"] = 1.0      # solid: lines on the far side would shine through and spoil the depth
                    line = dict(color=_rgba(C.get("grid_color") or "#ffffff"), width=max(1.0, self.pt(GRID3D)))     # WebGL: no line under 1 px
                    e_on = np.asarray(E, float)[on.any(axis=0)]
                    for d, v in (("x", e_on), ("y", np.asarray(TH, float)[on])):
                        g = _grid_lines(float(v.min()), float(v.max()))
                        surf["contours"][d] = dict(g, **line) if g.get("show") else g
            if zlog:
                with np.errstate(invalid="ignore", divide="ignore"):
                    surf["surfacecolor"] = _vals(np.log10(Zs))
            self.traces.append(surf)
        lines_on = view == "stacked" or bool(C.get("curves", True)) or len(groups) < 2
        if view == "surface" and lines_on:      # the fit at each measured angle, on the surface (or alone, for one angle)
            fit_color = C.get("fit_color") or "#000000"
            for k, g in enumerate([g for g in groups if g["show_fit"]]):
                self.traces.append(dict(type="scatter3d", mode="lines", scene=sid, x=_vals(g["fit_x"]), y=_vals(g["fit_th"]),
                                        z=_vals(pos(g["fit_y"] * yf)), name="fit at the measured angles",
                                        legendgroup=f"p{i}:fit", showlegend=k == 0 and bool(legend),
                                        line=dict(color=_rgba(fit_color), width=self.pt(C.get("fit_lw", 2.0))),
                                        hovertemplate=self._hover3d(unit), **lg))
        # Plotly's own "rgb(r, g, b)" strings: valid in a figure, not for matplotlib's colour parser
        cols = sample_colorscale(cs, [((t - tmin) / (tmax - tmin)) if tmax > tmin else 0.5 for t in ths])
        ex_seen = data_seen = False
        ex_name = tex_to_plotly(X["label"] or "extrapolation", self.warnings, f"panel ({r},{c}) extrapolation label")
        for k, g in enumerate(groups):
            color = cols[k]
            if g["show_ex"] and lines_on:
                # one legend entry hides every extrapolated curve; in the stacked view a curve without its fit
                # stands for the angle, and takes the angle's entry
                own = view == "stacked" and not g["show_fit"]
                ecol = X["color"] or (color if view == "stacked" else C.get("fit_color") or "#000000")
                self.traces.append(dict(type="scatter3d", mode="lines" if DASH.get(X["ls"]) else "none", scene=sid,
                                        x=_vals(g["ex_x"]), y=_vals(g["ex_th"]), z=_vals(pos(g["ex_y"] * yf)),
                                        name=_angle_name(g) if own else ex_name, text=_angle_name(g),
                                        legendgroup=f"p{i}:a{k}" if own else f"p{i}:ex",
                                        showlegend=bool(legend) and (own or not ex_seen),
                                        line=dict(color=color if ecol == color else _rgba(ecol), width=self.pt(X["lw"]),
                                                  dash=DASH.get(X["ls"]) or "solid"),
                                        hovertemplate=self._hover3d(unit).replace("%{fullData.name}", f"{ex_name}, %{{text}}"), **lg))
                ex_seen = ex_seen or not own
            if view == "stacked" and g["show_fit"]:
                self.traces.append(dict(type="scatter3d", mode="lines", scene=sid, x=_vals(g["fit_x"]), y=_vals(g["fit_th"]),
                                        z=_vals(pos(g["fit_y"] * yf)), name=_angle_name(g),
                                        legendgroup=f"p{i}:a{k}", showlegend=bool(legend),
                                        line=dict(color=color, width=self.pt(C.get("fit_lw", 2.0))),
                                        hovertemplate=self._hover3d(unit), **lg))
            if not self._data_on(C) or not g["data"]:
                continue
            dx, dth, dy, de, pull = (_cat(g, q) for q in ("x", "th", "y", "e", "pull"))
            dy, de = dy * yf, de * yf
            src = sum(([html.escape(d["seg"]["label"], quote=False)] * len(d["x"]) for d in g["data"]), [])
            dcol = C.get("data_color") or (style.CB_PALETTE[1] if view == "surface" else None)
            t = dict(type="scatter3d", mode="markers", scene=sid, x=_vals(dx), y=_vals(dth), z=_vals(pos(dy)),
                     name="data" if view == "surface" else f"data {_angle_name(g)}",
                     legendgroup=f"p{i}:data" if view == "surface" else f"p{i}:a{k}",
                     showlegend=view == "surface" and not data_seen and bool(legend),
                     marker=dict(size=self.pt(C.get("ms", 5)) * 0.6, symbol=_marker3d(C.get("marker", "o")),
                                 color=_rgba(dcol) if dcol else color,
                                 line=dict(width=self.pt(0.8), color="#000000")),
                     customdata=_vals(np.column_stack([de, pull])), text=src,
                     hovertemplate=("<b>%{text}</b><br>E = %{x:.5g} MeV<br>θ<sub>c.m.</sub> = %{y:.2f}°<br>"
                                    f"%{{z:.4g}} ± %{{customdata[0]:.3g}} {unit}<br>pull = %{{customdata[1]:.2f}}"
                                    "<extra></extra>"), **lg)
            if C.get("errorbars", True):
                t["error_z"] = dict(type="data", array=_vals(de), visible=True, thickness=self.pt(0.8),
                                    width=0, color=_rgba(dcol) if dcol else color)
            self.traces.append(t)
            data_seen = True
        self._panel_label(r, c, p, dom=(x0, x1 - cb_w, y0, y1))       # not over the colour bar
        note = view == "surface" and len(groups) >= 2 and C.get("note", True)
        if note:
            # top left of the cell, broken into as many lines as the scene's width needs (0.55 em per character
            # is a wide average glyph), so it neither leaves the cell nor runs into the colour bar
            room = (x1 - cb_w - x0) * self.pw
            size = self.pt(self.F["tick_size"]) * 0.8
            # beside a legend at the top right if it can be read there, else at the foot of the panel, where a narrow 3D view is empty
            foot, loc, beside = False, p["legend"]["loc"], 0
            if legend and legend in self.layout and self.F["legend"]["mode"] != "figure" and loc in ("best", "upper left", "upper center", "upper right"):
                beside = 0.96 * room - self._panel_legend_width(legend) if loc in ("best", "upper right") else 0
                foot = beside < 23 * 0.55 * size                # the longest line, broken as often as it can be
            room = room if foot else beside or room
            head, how = ("between the angles:", "smooth interpolation,") if smooth else \
                ("between measured angles:", "linear interpolation,")
            for lines in ([f"{head} {how} not an R-matrix calculation"], [f"{head} {how}", "not an R-matrix calculation"],
                          [head, how, "not an R-matrix calculation"], [head, *how.split(), "not an R-matrix", "calculation"]):
                widest = max(len(t) for t in lines)
                if widest * 0.55 * size <= room:
                    break
            if room / (widest * 0.55) < 0.6 * size:      # would be unreadable: say it in the preview instead
                self.warnings.append(f"panel ({r},{c}): no room for the caption; {head.rstrip(':')} the "
                                     f"surface is {how.rstrip(',')}, not an R-matrix calculation")
                lines = None
            size = min(size, room / (widest * 0.55))
        if note and lines:
            self.annotations.append(dict(text="<br>".join(lines), x=x0, y=y0 if foot else y1, xref="paper", yref="paper", xanchor="left",
                                         yanchor="bottom" if foot else "top", align="left", showarrow=False, font=dict(size=size, color="#666666")))
        self._z_axis(ctx, sid, zlog, few["z"]["nticks"])
        self._resonances3d(ctx, sid, sheet, camera, wide)
        ctx["x"] = sid

    def _z_axis(self, ctx, sid, zlog, n):
        """The vertical axis of a 3D panel, once its traces are there: the range, the numbers, the power of ten in the
        title, the lower ends of the error bars on a log axis and the colours of the surface all follow what is shown."""
        p, where = ctx["p"], f"panel ({ctx['r']},{ctx['c']})"
        ax = self.layout[sid]["zaxis"]
        drawn = [t for t in self.traces if t.get("scene") == sid]
        window = ctx["lo_hi"] if p["xlim"] else None
        vals, bars = [], []                     # inside the energy limits: values; (value, error) of the points
        for t in drawn:
            z = np.asarray(t["z"], float)
            on = np.isfinite(z) & (z > 0 if zlog else True)
            if window:
                x = np.broadcast_to(np.asarray(t["x"], float), z.shape)
                on = on & (x >= window[0]) & (x <= window[1])
            vals.append(z[on])
            if "error_z" in t:
                bars.append((z[on], np.asarray(t["error_z"]["array"], float)[on]))
        vals = np.concatenate(vals) if vals else np.array([])
        if not len(vals):
            return
        # On a log axis a bar that reaches zero has no lower end (plotly.js puts it at 1e-64, and the axis follows): it
        # ends at the bottom of the axis, which is a third of the lowest value when nothing else sets it.
        floor = vals.min() / 3 if zlog else -np.inf
        lo = min([vals.min()] + [np.nanmin(np.append(np.maximum(v - e, floor), np.inf)) for v, e in bars])
        hi = max([vals.max()] + [np.nanmax(np.append(v + e, -np.inf)) for v, e in bars])
        lim = [None if v is None or not math.isfinite(v) else float(v) for v in (p["ylim"] or (None, None))]
        if zlog and any(v is not None and v <= 0 for v in lim):
            self.warnings.append(f"{where}: a limit of the vertical axis is not above zero; left automatic on the log scale")
            lim = [None if v is None or v <= 0 else v for v in lim]
        if None in lim and lim != [None, None]:
            a, b = _fill(lim, (lo, hi))
            if not a < b:
                self.warnings.append(f"{where}: the limit of the vertical axis leaves nothing to show; not used")
                lim = [None, None]
        elif lim[0] is not None and lim[0] == lim[1]:
            self.warnings.append(f"{where}: the two limits of the vertical axis are equal; not used")
            lim = [None, None]
        user = lim != [None, None]
        if user or window:                      # otherwise Plotly's own range, which also follows the legend's clicks
            a, b = _fill(lim, (lo, hi))
            a, b = (math.log10(a), math.log10(b)) if zlog else (a, b)
            pad = (b - a) / 32 or 0.05 * (abs(a) or 1.0)                 # only at an automatic end
            ax["range"] = [a - pad if lim[0] is None else a, b + pad if lim[1] is None else b]
            lo, hi = sorted(10.0 ** v if zlog else v for v in ax["range"]) if user else (lo, hi)
        if zlog:
            floor = 10.0 ** min(ax["range"]) if "range" in ax else floor
            for t in (t for t in drawn if "error_z" in t):
                v, e = np.asarray(t["z"], float), np.asarray(t["error_z"]["array"], float)
                if (v - e < floor).any():       # never the whole value: v - (v - floor) can round to 0
                    down = np.minimum(np.minimum(e, v - floor), v * (1 - 1e-12))
                    t["error_z"].update(symmetric=False, arrayminus=_vals(np.clip(down, 0, None)))
            if hi / lo >= 100 and not self.A3["own_tick"]:
                ax["tickfont"] = dict(size=0.8 * ax["tickfont"]["size"])       # a power of ten is wide
            if 100 <= hi / lo <= 1e8:
                ax["dtick"] = 1                 # only powers of ten: Plotly's 2 and 5 run into them in 3D
        elif ax["title"]["text"]:
            self._power_in_title(ax, lo, hi, p["ylabel"] == "auto", n)
        if user:
            for t in (t for t in drawn if t["type"] == "surface"):
                t.update(zip(("cmin", "cmax"), _colour_range(lim, t.get("surfacecolor", t["z"]), zlog)))

    def _power_in_title(self, ax, lo, hi, auto, n):
        """Very large or small values on a linear 3D axis (lo to hi): the power of ten goes to the title, "S-factor
        (10^6 MeV b/sr)", and the axis has plain numbers. Numbers like 8x10^6 run into the title."""
        top = max(abs(lo), abs(hi))
        if not hi > lo or 1e-3 <= top < 1e4:
            return
        e = math.floor(math.log10(top))
        raw = (hi - lo) / n
        p10 = 10.0 ** math.floor(math.log10(raw))
        step = next(m for m in (1, 2, 5, 10) if m * p10 >= raw * 0.999) * p10
        digits = max(0, e - math.floor(math.log10(step) + 1e-9))
        if digits > 6:                          # a sliver of a large value: left to Plotly
            return
        ticks = np.arange(math.ceil(lo / step - 1e-9) - 1, math.floor(hi / step + 1e-9) + 2) * step
        ax.update(tickmode="array", tickvals=_vals(ticks),
                  ticktext=["0" if t == 0 else f"{t / 10.0 ** e:.{digits}f}".replace("-", "−") for t in ticks])
        power = f"10<sup>{str(e).replace('-', '−')}</sup>"
        text = ax["title"]["text"]
        head, sep, unit = text.rpartition("(")
        ax["title"]["text"] = f"{head}({power} {unit}" if auto and sep else f"{text} (×{power})"

    def _heatmap(self, ctx):
        p, C, dom, groups, yf, unit = ctx["p"], ctx["C"], ctx["dom"], ctx["groups"], ctx["yf"], ctx["unit"]
        r, c, i = ctx["r"], ctx["c"], ctx["i"]
        x0, x1, y0, y1 = dom
        bar = C.get("colorbar", True)
        cb_w = self._cb_width(dom, self.A2["tick"], ctx) if bar else 0
        xa = self.new_axis("x", dict(self.base_axis(p["xlog"]), domain=[x0, x1 - cb_w], anchor=self.ref("y", self.ny + 1),
                                     title=self.title(ctx["xlab"])))
        ya = self.new_axis("y", dict(self.base_axis(False), domain=[y0, y1], anchor=xa, title=self.title(THETA)))
        X = self.axis(xa)
        if p["xlim"]:
            rr = _range(ctx["lo_hi"], p["xlog"])
            if rr:
                X["range"] = rr
        if isinstance(C.get("angles"), (list, tuple)) and None not in C["angles"]:
            self.axis(ya)["range"] = sorted(float(a) for a in C["angles"])
        cbar = self._colorbar((x1 - cb_w, x1, y0, y1), "", self.A2["tick"])
        points = dict(data=[d for g in groups for d in g["data"]])
        if C.get("heat") == "pull" and not self._data_on(C):
            self.warnings.append(f"panel ({r},{c}): the pull map is made of the data points, which are hidden; "
                                 "drawn as the fit map")
        if C.get("heat") == "pull" and self._data_on(C):
            dx = _cat(points, "x")
            dth = _cat(points, "th")
            pull = _cat(points, "pull")
            src = sum(([html.escape(d["seg"]["label"], quote=False)] * len(d["x"]) for g in groups for d in g["data"]), [])
            m = float(np.nanmax(np.abs(pull))) if np.isfinite(pull).any() else 1.0
            cbar["title"]["text"] = "pull (data − fit)/err"
            self.traces.append(dict(type="scatter", mode="markers", xaxis=xa, yaxis=ya, x=_vals(dx), y=_vals(dth),
                                    marker=dict(size=self.pt(C.get("ms", 5)), color=_vals(pull), colorscale="RdBu",
                                                reversescale=True, cmin=-m, cmax=m, cmid=0, showscale=bar,
                                                **({"colorbar": cbar} if bar else {}), symbol=MARKERS.get(C.get("marker", "o"), "circle"),
                                                line=dict(width=self.pt(0.8), color="#000000")),
                                    text=src, name="pull", showlegend=False,
                                    hovertemplate=("<b>%{text}</b><br>E = %{x:.5g} MeV<br>θ<sub>c.m.</sub> = %{y:.2f}°"
                                                   "<br>pull = %{marker.color:.2f}<extra></extra>")))
        else:
            smooth = C.get("between") != "linear" and len(groups) >= 2
            if smooth:
                E, Z, TH = smooth_grid(groups, *ctx["lo_hi"], clip=False)
                rows_th = TH[:, 0]
            else:
                E, Z, _ = surface_grid(groups, *ctx["lo_hi"])
                rows_th = [g["theta_cm"] for g in groups]
            Z = Z * yf
            zlog = bool(C.get("zlog"))
            if zlog:
                with np.errstate(invalid="ignore", divide="ignore"):
                    Z = np.where(Z > 0, np.log10(np.where(Z > 0, Z, 1.0)), np.nan)
            cbar["title"]["text"] = ("log<sub>10</sub> " if zlog else "") + ctx["ylab"]
            kind = "contour" if C.get("contour") else "heatmap"
            some_ex = any(len(g["ex_x"]) for g in groups)
            row_names = ["interpolated between the angles"] * len(Z) if smooth else \
                [_angle_name(g) + (", extrapolation" if len(g["ex_x"]) else "") for g in groups]
            t = dict(type=kind, xaxis=xa, yaxis=ya, x=_vals(E), y=_vals(rows_th), z=_vals(Z), colorscale=C.get("colorscale") or "Viridis",
                     showscale=bar, **({"colorbar": cbar} if bar else {}), name="extrapolation" if some_ex else "fit",
                     showlegend=False,
                     text=[[t] * len(E) for t in row_names],
                     hovertemplate=("%{text}<br>E = %{x:.5g} MeV<br>θ<sub>c.m.</sub> = %{y:.2f}°<br>"
                                    + ("log<sub>10</sub> " if zlog else "") + f"%{{z:.4g}} {'' if zlog else unit}<extra></extra>"))
            if kind == "contour":
                t.update(connectgaps=False, line=dict(width=0.5), contours=dict(coloring="heatmap"))
            else:
                t["zsmooth"] = False
            if p["ylim"]:                       # the limits of the quantity are those of its colours here
                t.update(zip(("zmin", "zmax"), _colour_range(p["ylim"], t["z"], zlog)))
            self.traces.append(t)
            if self._data_on(C):
                dx = _cat(points, "x")
                dth = _cat(points, "th")
                self.traces.append(dict(type="scatter", mode="markers", xaxis=xa, yaxis=ya, x=_vals(dx), y=_vals(dth),
                                        marker=dict(size=self.pt(1.6), color="rgba(255,255,255,0.6)"),
                                        name="measured points", showlegend=False, hoverinfo="skip"))
        marked = self._marked(p, ctx["run"], ctx["kin"], ctx["lo_hi"], f"panel ({r},{c})", (ctx["run"], ctx["ext"]))
        if marked:                              # else the band of a wide level widens the axis
            X.setdefault("range", _range(ctx["lo_hi"], p["xlog"]))
            place = (x0, x1 - cb_w, y0, y1)
            legend = self._legend_for(ctx["i"], p, place, y0) if markers.legend_entries(marked) else None
            self._resonances(dict(x=xa, y=ya), marked, p, ctx["lo_hi"], place, legend, ctx["i"], layer="above")
        self._panel_label(r, c, p, ax=dict(x=xa, y=ya))
        ctx["x"], ctx["y"] = xa, ya

    def _slider(self, ctx):
        p, C, dom, groups, yf, unit, kin = ctx["p"], ctx["C"], ctx["dom"], ctx["groups"], ctx["yf"], ctx["unit"], ctx["kin"]
        r, c, i = ctx["r"], ctx["c"], ctx["i"]
        groups = [g for g in groups if g["shown"]]
        x0, x1, y0, y1 = dom
        xa = self.new_axis("x", dict(self.base_axis(p["xlog"]), domain=[x0, x1], anchor=self.ref("y", self.ny + 1),
                                     title=self.title(ctx["xlab"])))
        # the y title as in a 2D panel: none when the common y label stands for it
        own = not (self.sup_y and p["ylabel"] == "auto")
        ya = self.new_axis("y", dict(self.base_axis(p["ylog"]), domain=[y0, y1], anchor=xa,
                                     **({"title": self.title(ctx["ylab"])} if own else {})))
        legend = self._legend_for(i, p, dom, y0)
        lg = {"legend": legend} if legend else {}
        dcol = C.get("data_color") or style.CB_PALETTE[1]
        fcol = C.get("fit_color") or "#000000"

        def traces_for(g):
            dx, dy, de, pull, ecm, th = (_cat(g, q) for q in ("x", "y", "e", "pull", "ecm", "th"))
            dy, de = dy * yf, de * yf
            cd = np.column_stack([kin.from_ecm("Ex", ecm), ecm, kin.from_ecm("Elab", ecm), th, de, pull])
            data = dict(x=_vals(dx), y=_vals(dy), customdata=_vals(cd),
                        meta=html.escape(", ".join(d["seg"]["label"] for d in g["data"]), quote=False),
                        error_y=dict(type="data", array=_vals(de), visible=bool(C.get("errorbars", True)),
                                     color=_rgba(dcol), thickness=self.pt(1.0), width=self.pt(3)))
            on = slice(None) if g["show_fit"] else slice(0)
            fit = dict(x=_vals(g["fit_x"][on]), y=_vals(g["fit_y"][on] * yf))
            return data, fit, dict(x=_vals(g["ex_x"]), y=_vals(g["ex_y"] * yf))

        show = self._data_on(C)
        d0, f0, e0 = traces_for(groups[0])
        X, some_ex = p["extrap"], any(len(g["ex_x"]) for g in groups)
        di = len(self.traces)
        if show:
            self.traces.append(dict(type="scatter", mode="markers", xaxis=xa, yaxis=ya, name="data", showlegend=bool(legend),
                                    legendgroup=f"p{i}:data", marker=dict(size=self.pt(C.get("ms", 5)), color=_rgba(dcol),
                                                                          symbol=MARKERS.get(C.get("marker", "o"), "circle"),
                                                                          line=dict(width=self.pt(0.8), color="#000000")),
                                    hovertemplate=("<b>%{meta}</b><br>E<sub>x</sub> = %{customdata[0]:.5g} MeV<br>"
                                                   "E<sub>c.m.</sub> = %{customdata[1]:.5g} MeV<br>E<sub>lab</sub> = %{customdata[2]:.5g} MeV<br>"
                                                   f"θ<sub>c.m.</sub> = %{{customdata[3]:.2f}}°<br>%{{y:.4g}} ± %{{customdata[4]:.3g}} {unit}"
                                                   "<br>pull = %{customdata[5]:.2f}<extra></extra>"), **d0, **lg))
        fi = len(self.traces)
        self.traces.append(dict(type="scatter", mode="lines", xaxis=xa, yaxis=ya, name="R-matrix fit", showlegend=bool(legend),
                                legendgroup=f"p{i}:fit", line=dict(color=_rgba(fcol), width=self.pt(C.get("fit_lw", 2.0))),
                                hovertemplate=f"<b>fit</b><br>E = %{{x:.5g}} MeV<br>%{{y:.4g}} {unit}<extra></extra>", **f0, **lg))
        ei = len(self.traces)
        if some_ex:
            ex_name = tex_to_plotly(X["label"] or "extrapolation", self.warnings, f"panel ({r},{c}) extrapolation label")
            self.traces.append(dict(type="scatter", mode="lines" if DASH.get(X["ls"]) else "none", xaxis=xa, yaxis=ya, name=ex_name,
                                    showlegend=bool(legend), legendgroup=f"p{i}:ex",
                                    line=dict(color=_rgba(X["color"] or fcol), width=self.pt(X["lw"]), dash=DASH.get(X["ls"]) or "solid"),
                                    hovertemplate=f"<b>{ex_name}</b><br>E = %{{x:.5g}} MeV<br>%{{y:.4g}} {unit}<extra></extra>", **e0, **lg))
        names = []
        for k, g in enumerate(groups):
            d, f, e = traces_for(g)
            name = f"p{i}-a{k}"
            names.append(name)
            parts = ([(d, di)] if show else []) + [(f, fi)] + ([(e, ei)] if some_ex else [])
            self.frames.append(dict(name=name, data=[t for t, _ in parts], traces=[at for _, at in parts]))
        # fixed ranges over every angle: an animation does not re-autoscale
        shown = [(g[k + "_x"], g[k + "_y"] * yf) for g in groups for k in ("fit", "ex")
                 if len(g[k + "_x"]) and (k == "ex" or g["show_fit"])]
        allx = [x for x, _ in shown] + ([d["x"] for g in groups for d in g["data"]] if show else [])
        ally = [y for _, y in shown] + ([d["y"] * yf for g in groups for d in g["data"]] if show else [])
        xr = _range(_fill(p["xlim"], _span(allx, p["xlog"])), p["xlog"])
        if xr and p["xlim"]:                    # the heights inside the energy limits only
            a, b = sorted(_fill(p["xlim"], _span(allx, p["xlog"])))
            inside = [np.asarray(y)[(np.asarray(x) >= a) & (np.asarray(x) <= b)] for x, y in zip(allx, ally)]
            ally = inside if any(len(y) for y in inside) else ally
        yr = _range(_fill(p["ylim"], _span(ally, p["ylog"])), p["ylog"])
        if xr:
            self.axis(xa)["range"] = xr
        if yr:
            self.axis(ya)["range"] = yr
        span = sorted(10.0 ** v if p["xlog"] else v for v in xr) if xr else ctx["lo_hi"]
        self._resonances(dict(x=xa, y=ya), self._marked(p, ctx["run"], kin, span, f"panel ({r},{c})", (ctx["run"], ctx["ext"])), p, span, dom, legend, i)
        sy = y0 - self.slider_dy / self.ph
        bw = min(0.5 * (x1 - x0), (self.buttons_px + 8) / self.pw)      # the slider starts right of the buttons
        anim = dict(mode="immediate", frame=dict(duration=0, redraw=False), transition=dict(duration=0))
        self.sliders.append(dict(active=0, x=x0 + bw, len=(x1 - x0) - bw, y=sy, xanchor="left", yanchor="top",
                                 pad=dict(t=0, b=0), font=dict(size=self.pt(self.F["tick_size"]) * 0.8),
                                 currentvalue=dict(prefix="θ<sub>lab</sub> = " if all(g["theta_lab"] is not None for g in groups) else "", font=dict(size=self.pt(self.F["tick_size"]))),
                                 steps=[dict(method="animate", label=_step_name(g, groups), args=[[n], anim])
                                        for g, n in zip(groups, names)]))
        self.menus.append(dict(type="buttons", direction="left", showactive=False, x=x0, y=sy, xanchor="left",
                               yanchor="top", pad=dict(t=self.pt(14), r=4),
                               font=dict(size=self.pt(self.F["tick_size"]) * 0.9),
                               buttons=[dict(label="▶", method="animate",
                                             args=[names, dict(frame=dict(duration=700, redraw=False), fromcurrent=True,
                                                               transition=dict(duration=0), mode="immediate")]),
                                        dict(label="❚❚", method="animate", args=[[None], anim])]))
        self._panel_label(r, c, p, ax=dict(x=xa, y=ya))
        ctx["x"], ctx["y"] = xa, ya

    # assembly ------------------------------------------------------
    def _figure(self):
        P = self.F["plotly"]
        bg = "rgba(0,0,0,0)" if P.get("background") == "transparent" else "#ffffff"
        layout = dict(self.layout)
        layout.update(width=self.W, height=self.H, autosize=False, margin=self.margin, paper_bgcolor=bg,
                      plot_bgcolor=bg, font=dict(family=FONT, size=self.pt(self.F["font_size"]), color="#000000"),
                      hovermode=P.get("hovermode") or "closest", hoverlabel=dict(font=dict(family=FONT)),
                      shapes=self.shapes, annotations=self.annotations, showlegend=self.F["legend"]["mode"] != "none",
                      dragmode="zoom")
        if self.sliders:
            layout["sliders"] = self.sliders
            layout["updatemenus"] = self.menus
        _floor_fonts([self.traces, layout, self.frames])        # Plotly rejects a font under 1 px (tiny scales)
        fig = go.Figure(data=self.traces, layout=layout, frames=self.frames)   # validates every property
        out = fig.to_dict()
        meta = dict(warnings=self.warnings, panels=self.meta_panels, width=self.W, height=self.H, scale=self.s)
        return out, meta


def _floor_fonts(obj):
    """Every font size at least 1 px (in place)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.endswith("font") and isinstance(v, dict) and isinstance(v.get("size"), (int, float)):
                v["size"] = max(1.0, float(v["size"]))
            _floor_fonts(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _floor_fonts(v)


def _marker3d(m):
    """scatter3d knows fewer symbols than 2D scatter."""
    return {"o": "circle", "s": "square", "d": "diamond", "D": "diamond", "x": "x", "+": "cross"}.get(m, "circle")


def _own_text(F):
    """The text sizes chosen for the Plotly view, in the place of the figure's (in place). matplotlib keeps those."""
    T = F["plotly"].get("text")
    size = lambda k: (T or {}).get(k) if isinstance(T, dict) else None
    good = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 1
    F.update({k: float(size(k)) for k in ("font_size", "tick_size", "label_size") if good(size(k))})
    if good(size("legend_size")):
        F["legend"] = dict(F["legend"], fontsize=float(size("legend_size")))


def build_plotly(layout, get_run, quantity_override=None, scale=1.0):
    """(figure dict for plotly.js, meta). meta: warnings, and per panel its axes, domain and energy frames
    (the page uses them to select panels, keep a zoom and re-label the top axis after a zoom)."""
    lay = render.normalize(layout)
    get_run = render.readable(get_run, lay["runs"])
    _own_text(lay["figure"])
    # _Style holds RENDER_LOCK (the Run objects cache files lazily: one reader at a time) and the thesis rc
    # settings, on which matplotlib's autoscale margins depend
    with render._Style(layout):
        mpl = mpl_limits(layout, get_run, quantity_override)
        b = _Builder(copy.deepcopy(lay), get_run, quantity_override, scale, mpl)
        out = b.build()
        size = b.legend_size()
        if size and lay["figure"]["layout"] != "manual":
            # a second pass with the figure legend's room in the margins, as matplotlib's constrained layout
            out = _Builder(copy.deepcopy(lay), get_run, quantity_override, scale, mpl, legend_px=size).build()
        return out


def mpl_limits(layout, get_run, quantity_override=None):
    """{(row, col, role): (xlim, ylim)} of every axes matplotlib draws for this layout (role main or residual).
    Builds the matplotlib figure without drawing it. Call inside render._Style."""
    lay = copy.deepcopy(layout)
    for p in lay.get("panels") or []:
        v = p.get("view", "2d")
        if v in render.VIEWS and v != "2d":
            # matplotlib draws a channel panel's 2D series and shares its axes; the Plotly view does not draw
            # them, so they must not widen the shared limits (nor turn a shared axis logarithmic)
            p.update(series=[], xlog=False, ylog=False,
                     resonances=dict(p.get("resonances") or {}, show=False),
                     residual=dict(p.get("residual") or {}, show=False))
    fig, meta = render.build_figure(lay, get_run, quantity_override)
    out = {(a["row"], a["col"], a["role"]): (list(a["ax"].get_xlim()), list(a["ax"].get_ylim())) for a in meta["axes"]}
    fig.clear()
    return out


def to_json(fig):
    """Strict JSON (a NaN that slipped through raises instead of producing invalid JSON)."""
    return json.dumps(fig, allow_nan=False, separators=(",", ":"))


# The title of a vertical 3D axis reads downwards when the axis leans to the left, and Plotly has no setting for it.
# gl-axes3d has one inside: labelAlign -2 takes the direction of the axis as it is, which is upwards. It is set on the
# prototype, so that the images saved from the page (drawn from a copy of the figure) have it too. The page does the
# same (web/src/plotlyLib.js). If a later plotly.js drops this setting, the title only reads the other way again.
# The titles also move out by 40%: at Plotly's fixed 30 px they touch numbers such as "10k".
# the page has the same in web/src/marks.js. A click on a level's colour in the legend hides its lines in 3D by itself; what is no trace follows here
MARKS_JS = """
var gd = document.getElementById('{plot_id}');
gd.on('plotly_restyle', function () {
  var hidden = {}, upd = {}, F = gd._fullLayout;
  (gd._fullData || []).forEach(function (t) { if (/^mark /.test(t.legendgroup)) hidden[t.legendgroup] = t.visible === 'legendonly'; });
  function see(list, path) {
    (list || []).forEach(function (o, k) { if (o.name in hidden && (o.visible === false) !== hidden[o.name]) upd[path + '[' + k + '].visible'] = !hidden[o.name]; });
  }
  see(gd.layout.shapes, 'shapes'); see(gd.layout.annotations, 'annotations');
  Object.keys(F).filter(function (k) { return /^scene\\d*$/.test(k); }).forEach(function (k) { see((gd.layout[k] || {}).annotations, k + '.annotations'); });
  if (Object.keys(upd).length) Plotly.relayout(gd, upd);
});
"""
UPRIGHT_JS = """
var gd = document.getElementById('{plot_id}');
Object.keys(gd._fullLayout).filter(function (k) { return /^scene\\d*$/.test(k); }).forEach(function (k) {
  var gl = (gd._fullLayout[k]._scene || {}).glplot, ax = gl && gl.axes;
  if (!ax || !ax.labelAlign) return;
  var o3 = gd._fullLayout[k]._scene.axesOptions, O = Object.getPrototypeOf(o3), merge = O.merge;
  if (merge && !O.azGaps) {
    O.azGaps = function (fl) {
      var g = ((fl || {}).meta || {}).az3d || {}, three = function (v) { return [v, v, v]; };
      if (g.tick != null) this.tickPad = three(g.tick);
      if (g.title != null) this.labelPad = three(g.title / 1.4);
    };
    O.merge = function (fl, sl) { merge.call(this, fl, sl); this.azGaps(fl); };
  }
  if (o3.azGaps) o3.azGaps(gd._fullLayout);
  var P = Object.getPrototypeOf(ax), up = P.update;
  if (!P.azUpright) {
    P.azUpright = true;
    P.update = function (o) {
      up.call(this, o);
      this.labelAlign[2] = -2;
      if (o && o.labelPad) this.labelPad = o.labelPad.map(function (v) { return 1.4 * v; });
    };
  }
  gl.redraw();
});
"""


# The turning of 3D panels in the exported page: spin.js of the app's own page, and a button to stop it. Someone who asked
# their system for less motion starts with it stopped.
SPIN_JS = """
var gd = document.getElementById('{plot_id}'), turning = @SPIN@;
var still = matchMedia('(prefers-reduced-motion: reduce)').matches, b = document.createElement('button');
var say = function () { b.textContent = still ? 'Turn' : 'Pause'; };
b.type = 'button';
b.style.cssText = 'position:absolute;left:8px;bottom:8px;padding:3px 10px;font:13px system-ui,sans-serif;color:#333;background:#fffc;border:1px solid #999;border-radius:4px;cursor:pointer';
b.onclick = function () { still = !still; say(); };
gd.parentNode.style.position = 'relative';
gd.parentNode.style.width = 'fit-content';
gd.parentNode.appendChild(b);
say();
spinScenes(gd, function () { return turning; }, function () { return still; });
"""
SPIN_SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "src", "spin.js")


def _spin_script(meta):
    turning = [[p["scene"], p["spin"]] for p in meta["panels"] if p.get("spin")]
    if not turning:
        return []
    with open(SPIN_SRC, encoding="utf-8") as f:
        code = f.read().replace("export function", "function")
    return [code + SPIN_JS.replace("@SPIN@", json.dumps(turning))]


def to_html(layout, get_run, quantity_override=None, title="figure"):
    """Self-contained interactive HTML: plotly.js inlined, opens offline in any browser. Same layout, same
    bytes (fixed div id), so the command line and the page write identical files."""
    fig, meta = build_plotly(layout, get_run, quantity_override)
    page = pio.to_html(go.Figure(fig), include_plotlyjs=True, full_html=True, div_id="azplot-figure",
                       config=dict(CONFIG, toImageButtonOptions=dict(format="svg", filename=title)),
                       auto_play=False, validate=False,
                       post_script=([UPRIGHT_JS, *_spin_script(meta)] if any(k.startswith("scene") for k in fig["layout"]) else [])
                       + [MARKS_JS] * any(str(t.get("legendgroup", "")).startswith("mark ") for t in fig["data"]))
    page = page.replace("<head>", f"<head><title>{html.escape(title)}</title>", 1)
    return page.encode("utf-8"), meta
