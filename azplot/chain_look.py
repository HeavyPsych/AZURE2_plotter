"""What can be changed about the figures of the MCMC tab: the one list of the things drawn, the settings and their check, and the ready styles.
The panel of the page is built from this list (for_page) and chain_fig.py draws with it, so the two cannot differ."""
from __future__ import annotations

import math
import re

from matplotlib.colors import to_hex

from .style import CB_PALETTE, LINESTYLES

COLORS = [CB_PALETTE[i] for i in (4, 5, 3, 1, 6, 2)]        # one for each chain: blue, vermillion, green, orange, purple, sky blue
_BLUE, _RED, _GREEN, _, _PURPLE, _ = COLORS

# What is drawn. name: in the panel; views: the figures it is in; text: its entry in the legend. A setting that is not there does not suit it.
# None: worked out by the figure ("auto" in the panel). switch: it is shown by this setting of its own, which is off at first.
PARTS = {
    "walkers":   dict(name="Single walkers", views=["trace"], color=_BLUE, lw=0.5, alpha=None, show=True),
    "band":      dict(name="68 % of the walkers", views=["likelihood"], text="68 % of the walkers", color=_BLUE, alpha=0.35, show=True),
    "posterior": dict(name="Posterior", views=["posterior"], text="posterior", color=_BLUE, lw=1.6, alpha=None, show=True),
    "compared":  dict(name="All chains", views=["compare"], lw=1.6, alpha=None),
    **{f"chain{i + 1}": dict(name=f"Chain {i + 1}", views=["compare"], color=c) for i, c in enumerate(COLORS)},
    "median":    dict(name="Median", views=["trace", "likelihood", "posterior", "corner"], text="median", color="black", lw=None, ls="-", show=True),
    "interval":  dict(name="Shaded interval", views=["posterior"], text=None, color="0.5", alpha=0.22, show=True),
    "upper":     dict(name="Upper limit", views=["posterior"], text="95 % upper limit", color="black", lw=1.4, ls="--", show=True),
    "prior":     dict(name="Prior", views=["posterior"], text="prior", color=_RED, lw=1.5, ls="--", show=False, switch="prior"),
    "fit":       dict(name="Normal fit", views=["posterior", "compare"], text="normal fit", color=_GREEN, lw=1.8, ls="-", show=False, switch="fit"),
    "error":     dict(name="Error of the fit", views=["posterior", "compare"], text="error of the fit", color=_GREEN, alpha=0.18, show=True),
    "wigner":    dict(name="Wigner limit", views=["posterior"], text="Wigner limit", color=_PURPLE, lw=1.5, ls="-.", show=False, switch="wigner"),
    "best":      dict(name="Best walker", views=["likelihood"], text="best walker", color=_RED, lw=0.9, ls="-", show=True),
    "cut":       dict(name="Steps left out", views=["trace", "likelihood"], color="0.86", alpha=1.0, show=True),
    "moves":     dict(name="Accepted moves", views=["trace"], color=_BLUE, alpha=1.0, show=True),
    "ideal":     dict(name="Best acceptance", views=["trace"], color="black", lw=1.0, ls="--", show=True),
    "spread":    dict(name="Histogram at the side", views=["likelihood"], color=_BLUE, alpha=0.6, show=True),
    "density":   dict(name="Density of a pair", views=["pair", "corner"], color=None, show=True),
    "contours":  dict(name="Contours, 68 and 95 %", views=["pair", "corner"], color="black", lw=1.2, show=True),
    "sides":     dict(name="Histograms", views=["pair", "corner"], color=_BLUE, alpha=0.55, show=True),
    "positive":  dict(name="Correlation +1", views=["matrix"], color=_RED),
    "zero":      dict(name="No correlation", views=["matrix"], color="white"),
    "negative":  dict(name="Correlation −1", views=["matrix"], color=_BLUE),
    "cells":     dict(name="Numbers in the cells", views=["matrix"], show=True),
    "lines":     dict(name="Lines between the cells", views=["matrix"], color="0.88", lw=0.4, show=True),
}
WITH_NUMBERS = 12                                # parameters: with more, a number does not fit its cell
WITH_LEGEND = ["likelihood", "posterior", "compare"]
WITH_GRID = ["trace", "likelihood", "posterior", "compare", "pair", "corner"]

DEFAULT = dict(width_in=9.0, height_in=None, font_size=15, tick_size=12, label_size=18, legend_size=12, name_size=None, title_size=None, title="", unit="auto",
               shape="hist", bins=60, interval=0.68, tails="equal", ncols=None, prior=False, fit=False, wigner=False, mark=True,
               how="correlation", order="strongest", transparent=False, names=True, notes=True, parts={}, texts={}, axes={},
               grid=False, grid_color="#b0b0b0", grid_style=":", grid_lw=0.8, legend=True, legend_place="auto", legend_cols=None, legend_frame="auto")
_CHOICES = dict(unit=("auto", "eV", "keV", "MeV"), shape=("hist", "curve"), interval=(0.68, 0.95), tails=("equal", "shortest"),
                how=("correlation", "rank", "covariance"), order=("strongest", "file"), grid_style=tuple(LINESTYLES),
                legend_place=("auto", "below", "above", "right", "inside"), legend_frame=("auto", "on", "off"))
_NUMBERS = dict(width_in=(2, 30), height_in=(1.5, 60), font_size=(4, 40), tick_size=(4, 40), label_size=(4, 40), legend_size=(4, 40), name_size=(4, 40),
                title_size=(4, 40), bins=(5, 400), ncols=(1, 12), legend_cols=(1, 12), grid_lw=(0.1, 10))
_WHOLE = ("bins", "ncols", "legend_cols")
_PART_NUMBERS = dict(lw=(0.1, 20), alpha=(0, 1))
# a style: how things look, whatever the chain. The mark "not converged" is not in it: a style must not take a warning away unseen
LOOK = ["tick_size", "label_size", "legend_size", "name_size", "title_size", "shape", "bins", "interval", "prior", "fit", "wigner", "names", "notes", "parts",
        "grid", "grid_color", "grid_style", "grid_lw", "legend", "legend_place", "legend_cols", "legend_frame"]


# ------------------------------------------------------------------ the check of what comes in
def _number(v, lo, hi):
    """v within its limits, or None if it is no number."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return min(hi, max(lo, v))


def _color(v):
    return v.lower() if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) else None


def _dict(v):
    return v if isinstance(v, dict) else {}


def _parts(v):
    out = {}
    for key, given in _dict(v).items():
        has, got = PARTS.get(key, {}), {}
        for k, x in _dict(given).items():
            if k not in has or k in ("name", "views", "text", "switch"):
                continue
            x = (_color(x) if k == "color" else (x if isinstance(x, str) and x in LINESTYLES else None) if k == "ls" else (x if isinstance(x, bool) else None) if k == "show"
                 else _number(x, *_PART_NUMBERS[k]))
            if x is not None:
                got[k] = x
        if got:
            out[key] = got
    return out


def _axes(v):
    """{axis: {label, range}}; an axis is the column of a parameter, or a name such as "step". Limits are in the unit of the samples."""
    out = {}
    for key, given in _dict(v).items():
        given, got = _dict(given), {}
        if isinstance(given.get("label"), str) and given["label"].strip():
            got["label"] = given["label"]
        r = given.get("range")
        if isinstance(r, (list, tuple)) and len(r) == 2:
            ends = [_number(x, -1e300, 1e300) for x in r]
            if ends != [None, None] and all(x is None or e is not None for x, e in zip(r, ends)):
                got["range"] = ends
        if got:
            out[str(key)] = got
    return out


class Look(dict):
    """The settings of a figure, and what they mean for each thing drawn. While it is drawn it gathers the axes (drawn), the warnings (said), the entries
    of the legend, and where that is (place) if it is outside the panels."""
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.drawn, self.said, self.entries, self.place = [], [], {}, None

    def _get(self, key, what, auto=None):
        v = self["parts"].get(key, {}).get(what)
        v = PARTS[key].get(what) if v is None else v
        return auto if v is None else v

    def on(self, key):
        switch = PARTS[key].get("switch")
        return self[switch] if switch else self._get(key, "show")

    def color(self, key, auto=None):
        return self._get(key, "color", auto)

    def alpha(self, key, auto=None):
        return self._get(key, "alpha", auto)

    def lw(self, key, auto=None):
        return self._get(key, "lw", auto)

    def line(self, key, auto=None):
        """How a line is drawn."""
        return dict(color=self.color(key), lw=self.lw(key, auto), ls=self._get(key, "ls", "-"))

    def text(self, key, auto=None):
        """Its entry in the legend."""
        return self["texts"].get(key) or PARTS[key]["text"] or auto

    @property
    def name_size(self):
        return self["name_size"] or self["tick_size"]


def options(opts):
    """The settings of a figure: what is missing, unknown or makes no sense becomes the default."""
    o = Look(DEFAULT)
    for k, v in _dict(opts).items():
        if k in _CHOICES:
            o[k] = v if not isinstance(v, bool) and v in _CHOICES[k] else DEFAULT[k]
        elif k in _NUMBERS:
            x = _number(v, *_NUMBERS[k])
            if x is not None:
                o[k] = int(x) if k in _WHOLE else x
        elif k == "title":
            o[k] = v if isinstance(v, str) else ""
        elif k == "grid_color":
            o[k] = _color(v) or DEFAULT[k]
        elif k == "parts":
            o[k] = _parts(v)
        elif k == "texts":
            o[k] = {i: t for i, t in _dict(v).items() if "text" in PARTS.get(i, {}) and isinstance(t, str) and t.strip()}
        elif k == "axes":
            o[k] = _axes(v)
        elif k in DEFAULT:
            o[k] = bool(v)
    return o


# ------------------------------------------------------------------ styles
def look_of(opts):
    """The part of these settings that is a style: only what differs from the default."""
    o = options(opts)
    return {k: o[k] for k in LOOK if o[k] != DEFAULT[k]}


def _greys():
    dark, mid, pale = "#262626", "#737373", "#b3b3b3"
    chains = ["#1a1a1a", "#8c8c8c", "#bfbfbf", "#595959", "#a6a6a6", "#d9d9d9"]
    c = dict(walkers=mid, band=mid, posterior=mid, spread=mid, sides=mid, moves=mid, best=dark, density="#404040", error=mid, positive="#000000", zero="#999999", negative="#ffffff",
             **{f"chain{i + 1}": x for i, x in enumerate(chains)})
    parts = {k: dict(color=v) for k, v in c.items()}
    parts["best"].update(ls=":", lw=1.4)
    parts["interval"] = dict(color=pale, alpha=0.4)
    parts["prior"] = dict(color=dark, ls="--")
    parts["fit"] = dict(color="#000000", ls=":", lw=2.4)
    parts["wigner"] = dict(color=mid, ls="-.")
    return parts


READY = [
    dict(name="Standard", look={}),
    dict(name="Greyscale for print", look=dict(parts=_greys())),
    dict(name="Large text for slides", look=dict(tick_size=16, label_size=24, legend_size=16, name_size=16, title_size=26, parts=dict(
        median=dict(lw=2.4), walkers=dict(lw=0.8), best=dict(lw=1.8), prior=dict(lw=2.4), fit=dict(lw=2.8), wigner=dict(lw=2.4), upper=dict(lw=2.4), contours=dict(lw=2.0),
        posterior=dict(lw=2.6), compared=dict(lw=2.6)))),
]


def for_page():
    """The list for the panel. Colours as #rrggbb, which is what a colour input takes; None: the density has three colours by itself."""
    parts = {k: {**p, **({"color": to_hex(p["color"])} if p.get("color") else {})} for k, p in PARTS.items()}
    return dict(parts=parts, ready=[dict(s, look=look_of(s["look"])) for s in READY], look=LOOK, legend=WITH_LEGEND, grid=WITH_GRID, numbers_up_to=WITH_NUMBERS, limits=dict(_NUMBERS, **_PART_NUMBERS))
