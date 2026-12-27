"""Every figure of the MCMC tab, in the thesis style. The page shows the PNG of the figure that is downloaded.
Colours, lines, what is shown and own texts come from chain_look.py: nothing of that is fixed here."""
from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass, field

import numpy as np
from arviz_stats.base import array_stats as az
from matplotlib.colors import LinearSegmentedColormap, to_rgb
from matplotlib.figure import Figure

from . import chain_stats as cs
from .chain import Chain
from .chain_look import COLORS, DEFAULT, WITH_NUMBERS, options             # noqa: F401 (also for mcmc_api.py)
from .chain_names import SIGNED
from .latex import fmt_num
from .render import _Style, _tex
from .style import CB_PALETTE

FORMATS = {"pdf": "application/pdf", "svg": "image/svg+xml", "png": "image/png"}
MOST_LINES = 2000                                # points of a trace that are drawn; nothing is left out of the statistics


@dataclass
class Item:
    label: str
    chain: Chain
    params: list
    x: np.ndarray                                # chain_stats.select(...); for "trace" with nothing left out
    burn: int
    verdict: str | None
    extra: dict = field(default_factory=dict)    # signs; by column: priors (mean, std), wigner (limit in the unit of the samples), fit


# ------------------------------------------------------------------ units and text
_UNIT_TEX = {"fm^-1/2": r"fm$^{-1/2}$", "MeV^1/2": r"MeV$^{1/2}$"}


def unit_of(p, x, unit="auto"):
    """(factor, unit) to show the values x of a parameter: widths are stored in eV."""
    if p.kind != "width":
        return 1.0, p.unit
    if unit == "auto":
        m = np.nanmedian(np.abs(x))
        unit = "MeV" if m >= 1e6 else "keV" if m >= 1e3 else "eV"
    return {"eV": 1.0, "keV": 1e-3, "MeV": 1e-6}[unit], unit


def axis_text(p, unit, size=False):
    """size: only the size of a parameter that has a sign is shown."""
    sym = f"${p.symbol}$" if p.symbol else "value"
    if size and p.kind in ("anc", "amplitude"):                 # a width is a size anyway
        sym = f"$|{p.symbol}|$"
    return f"{sym} ({_UNIT_TEX.get(unit, unit)})" if unit else sym


def _chosen(items, chosen, most=None, what="one figure"):
    k = len(items[0].params)
    out = []
    for i in chosen or []:
        if not isinstance(i, int) or not 0 <= i < k:
            raise ValueError(f"there is no parameter {i}")
        if i not in out:
            out.append(i)
    if not out:
        raise ValueError("choose at least one parameter")
    if most and len(out) > most:
        raise ValueError(f"choose at most {most} parameters for {what}")
    return out


def _grid(o, n, ncols, row_in, **kw):
    """(figure, n axes); the height follows the number of rows unless it is given."""
    nc = min(n, o["ncols"] or ncols)
    nr = math.ceil(n / nc)
    fig = Figure(figsize=(o["width_in"], o["height_in"] or row_in * nr + 0.4), layout="constrained")
    axes = fig.subplots(nr, nc, squeeze=False, **kw).ravel()
    for a in axes[n:]:
        a.remove()
    return fig, list(axes[:n])


def _width(texts, size):
    """Width in inches of the longest of these texts. Measuring one takes about 10 ms, so only the few with most letters are."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig = Figure(dpi=100)
    r = FigureCanvasAgg(fig).get_renderer()
    longest = sorted(dict.fromkeys(texts), key=lambda t: -len(re.sub(r"\\[a-zA-Z]+|[{}$^_]", "", t)))[:4]
    return max(fig.text(0, 0, t, fontsize=size).get_window_extent(r).width for t in longest) / 100


def _fitting(texts, size, room):
    """The font size at which the longest of these texts takes no more than `room` inches."""
    return size * min(1.0, room / max(1e-6, _width(texts, size)))


# ------------------------------------------------------------------ what was typed for an axis, and the parts all figures share
def _label(o, key, text):
    """The title of an axis: the one that was typed, or `text`."""
    own = o["axes"].get(str(key), {}).get("label")
    return text if own is None else _tex(own, o.said, "The title")


def _tell(o, key, name, text, lo=None, hi=None, unit="", f=1.0):
    """What the panel shows of this axis: its automatic title and limits, these in the unit shown (that of the samples times f)."""
    if not any(a["key"] == str(key) for a in o.drawn):
        o.drawn.append(dict(key=str(key), name=name, text=text, lo=None if lo is None else float(lo), hi=None if hi is None else float(hi), unit=unit, factor=f))


def _typed(o, key, f, lo, hi):
    """The limits that were typed for an axis, in the unit shown; an end that was left empty is that of (lo, hi)."""
    return tuple(auto if x is None else x * f for x, auto in zip(o["axes"].get(str(key), {}).get("range") or (None, None), (lo, hi)))


def _limits(o, key, name, text, lo, hi, unit="", f=1.0, values=None):
    """The limits of an axis: those that were typed, or (lo, hi). values: the samples that it shows."""
    _tell(o, key, name, text, lo, hi, unit, f)
    a, b = _typed(o, key, f, lo, hi)
    if (a, b) == (lo, hi):
        return lo, hi
    if a >= b:
        o.said.append(f"The limits of {name} are not used: the lower one must be below the upper one.")
        return lo, hi
    if values is not None and not ((values >= a) & (values <= b)).any():
        o.said.append(f"There is no sample of {name} within its limits.")
    return a, b


def _within(o, key, f, lo, hi):
    """The part of lo to hi that the typed limits show: a histogram spends its bins on it."""
    a, b = _typed(o, key, f, lo, hi)
    a, b = max(a, lo), min(b, hi)
    return (a, b) if a < b else (lo, hi)


def _gridlines(o, *axes, over=False):
    """over: on top of what fills the panel."""
    for ax in axes if o["grid"] else ():
        ax.grid(True, color=o["grid_color"], linestyle=o["grid_style"], linewidth=o["grid_lw"])
        ax.set_axisbelow("line" if over else True)


def _entry(o, key, artist, auto=None):
    """artist gets a line in the legend; the same thing in another panel does not get a second one."""
    text = _tex(o.text(key, auto), o.said, "The legend entry") if auto is None or key in o["texts"] else auto
    artist.set_label(text)
    o.entries.setdefault(key, (artist, text))
    return artist


def _legend(fig, ax, o, inside=False):
    """One legend for all panels. inside: in the panel ax, unless another place was chosen."""
    if not o["legend"] or not o.entries:
        return
    handles, said = zip(*o.entries.values())
    place = o["legend_place"] if o["legend_place"] != "auto" else "corner" if inside else "below"
    frame = {"on": True, "off": False}.get(o["legend_frame"], place in ("corner", "inside"))
    many = o["legend_cols"] or (min(6, len(said)) if place in ("below", "above") else 1)
    look = dict(fontsize=o["legend_size"], frameon=frame, ncol=many)
    if place in ("corner", "inside"):
        ax.legend(handles, said, loc="lower right" if place == "corner" else "best", **look)
        return
    o.place = place
    while True:
        leg = fig.legend(handles, said, loc={"below": "outside lower center", "above": "outside upper center", "right": "outside right upper"}[place], **look)
        if _inches(fig, leg)[0] <= o["width_in"]:
            return
        if o["legend_cols"] or look["ncol"] == 1:
            o.said.append("The legend is wider than the figure. Fewer columns, a smaller text or a wider figure make it fit.")
            return
        leg.remove()
        look["ncol"] -= 1


def _inches(fig, artist):
    """(width, height)"""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    b = artist.get_window_extent(FigureCanvasAgg(fig).get_renderer())
    return b.width / fig.dpi, b.height / fig.dpi


def _finish(fig, items, o):
    title, size = _tex(o["title"], o.said, "The title"), o["title_size"] or o["label_size"]
    marked = o["mark"] and any(i.verdict == cs.VERDICTS[cs.BAD] for i in items)
    if title:
        fig.suptitle(title, fontsize=size)
    moved = fig.legends[0] if o.place in ("above", "right") else None   # a legend at the upper edge goes below the title and the mark
    if marked or (title and moved):
        w, h = fig.get_size_inches()
        top = 1 - 1.5 * o["tick_size"] / 72 / h if marked else 1.0   # the mark has a line of its own above everything else
        if title:                                                   # a title that is put somewhere gets no room from the layout
            fig.suptitle(title, fontsize=size, y=top if marked else 0.98)
            top -= 1.5 * size * (1 + title.count("\n")) / 72 / h
        x, y, width, _ = fig.get_layout_engine().get()["rect"]
        if moved:                                                   # the layout has no room for a legend that is put somewhere
            moved.set_bbox_to_anchor((0, 0, 1, top), transform=fig.transFigure)
            wide, high = (q + o["legend_size"] / 72 for q in _inches(fig, moved))
            top, width = (top - high / h, width) if o.place == "above" else (top, width - wide / w)
        fig.get_layout_engine().set(rect=(x, y, width, top - y))
    if marked:
        fig.text(1 - 0.03 / w, 1 - 0.03 / h, "not converged", ha="right", va="top", fontsize=o["tick_size"], color="#B22222", style="italic")


def _clean(a):
    return a[np.isfinite(a)]


# ------------------------------------------------------------------ traces and likelihood
def _steps(o, it, *axes):
    """The axes that show the steps: those that were left out are shaded."""
    s = it.chain.steps
    lo, hi = _limits(o, "step", "the steps", "step", s[0], s[-1], values=s)
    for ax in axes:
        if it.burn > 0 and o.on("cut"):
            ax.axvspan(s[0], s[min(it.burn, len(s) - 1)], color=o.color("cut"), alpha=o.alpha("cut"), lw=0, zorder=0)
        ax.set_xlim(lo, hi)
        ax.set_xlabel(_label(o, "step", "step"))


_LINE_NAMES = {"-": "Line", "--": "Dashed", "-.": "Dash-dotted", ":": "Dotted"}


def _trace(items, chosen, o):
    it = items[0]
    chosen = _chosen(items, chosen, 24)
    moves = o.on("moves")
    fig, axes = _grid(o, len(chosen) + moves, 1 if len(chosen) < 4 else 2, 2.1)
    s, n, nw = it.chain.steps, *it.x.shape[:2]
    every = math.ceil(n / MOST_LINES)
    for ax, i in zip(axes, chosen):
        p = it.params[i]
        f, unit = unit_of(p, it.x[it.burn:, :, i], o["unit"])
        if o.on("walkers"):
            ax.plot(s[::every], it.x[::every, :, i] * f, lw=o.lw("walkers"), alpha=o.alpha("walkers", max(0.12, min(0.8, 8 / nw))), color=o.color("walkers"), rasterized=True)
        if o.on("median"):
            ax.plot(s[::every], np.median(it.x[::every, :, i], 1) * f, **o.line("median", 1.3))
        text = axis_text(p, unit)
        ax.set_ylim(*_limits(o, i, p.label, text, *ax.get_ylim(), unit, f, it.x[:, :, i] * f))
        ax.set_ylabel(_label(o, i, text))
        if o["names"]:
            ax.set_title(p.tex, fontsize=o.name_size, loc="left")
    _steps(o, it, *axes[:len(chosen)])
    if moves:
        ax, moved = axes[-1], cs.acceptance(np.asarray(it.chain.x[it.burn:]))
        ax.bar(np.arange(nw), 100 * moved, color=o.color("moves"), alpha=o.alpha("moves"), width=0.8)
        said = "Accepted moves"
        if o.on("ideal"):
            line = o.line("ideal")
            ax.axhline(100 * cs.ideal_acceptance(len(it.params)), **line)
            said += f". {_LINE_NAMES[line['ls']]}: about the best with {len(it.params)} parameters"
        for key, name, text, put in (("walker", "the walkers", "walker", ax.set_xlabel), ("accepted", "the accepted moves", "accepted (%)", ax.set_ylabel)):
            _tell(o, key, name, text)
            put(_label(o, key, text))
        if o["notes"]:
            ax.set_title(said, fontsize=o["tick_size"], loc="left")
    _gridlines(o, *axes)
    return fig, dict(warnings=[])


def _likelihood(items, chosen, o):
    it = items[0]
    c = it.chain
    if c.lp is None:
        raise ValueError("this file has no likelihood: it holds only the samples")
    rows, warnings = [("lp", "log probability", c.lp)], []
    if c.ll is not None:
        rows = [("ll", "log likelihood", c.ll)]
        if np.ptp(_clean(c.prior)) > 0 or _clean(c.prior)[0] != 0:
            rows = [("lp", "log probability", c.lp), ("ll", "log likelihood", c.ll), ("lprior", "log prior", c.prior)]
    lost = int((~np.isfinite(c.lp)).sum())
    if lost:
        warnings.append(f"{lost} sample{'s have' if lost > 1 else ' has'} no finite likelihood and {'are' if lost > 1 else 'is'} not drawn.")
    beside = o.on("spread")
    fig = Figure(figsize=(o["width_in"], o["height_in"] or 2.5 * len(rows) + 0.5), layout="constrained")
    axes = fig.subplots(len(rows), 2, squeeze=False, width_ratios=(2.6, 1)) if beside else fig.subplots(len(rows), 1, squeeze=False)
    _steps(o, it, *axes[:, 0])
    for (key, name, v), row in zip(rows, axes):
        ax = row[0]
        v = np.where(np.isfinite(v), v, np.nan)
        with np.errstate(all="ignore"):
            lo, mid, hi = np.nanquantile(v, (0.16, 0.5, 0.84), axis=1)
        if o.on("band"):
            _entry(o, "band", ax.fill_between(c.steps, lo, hi, color=o.color("band"), alpha=o.alpha("band"), lw=0))
        if o.on("median"):
            _entry(o, "median", ax.plot(c.steps, mid, **o.line("median", 1.2))[0])
        if o.on("best"):
            _entry(o, "best", ax.plot(c.steps, np.nanmax(v, 1), **o.line("best"))[0])
        auto = ax.get_ylim()
        shown = _limits(o, key, f"the {name}", name, *auto, values=v)
        ax.set_ylim(*shown)
        ax.set_ylabel(_label(o, key, name))
        if beside:
            side, kept = row[1], _clean(v[it.burn:])
            if len(kept):
                span = None if shown == auto else _within(o, key, 1.0, kept.min(), kept.max())
                side.hist(kept, bins=o["bins"], range=span, orientation="horizontal", color=o.color("spread"), alpha=o.alpha("spread"), density=True)
            if shown != auto:
                side.set_ylim(*shown)
            side.set_xticks([])
            text = "after the cut" if it.burn else "all steps"
            side.set_xlabel(_label(o, "spread", text))
    if beside:
        _tell(o, "spread", "the histogram at the side", text)
    _gridlines(o, *axes.ravel())
    _legend(fig, axes[0][0], o, inside=True)
    if len(rows) == 1 and c.ll is not None and o["notes"]:
        axes[0][0].set_title("The log prior is 0 everywhere: no priors were used.", fontsize=o["tick_size"], loc="left")
    return fig, dict(warnings=warnings)


# ------------------------------------------------------------------ posteriors
def _density(ax, v, o, key, color, i, f):
    """The posterior v of parameter i as a histogram or a smooth curve of area 1. key: whose thickness and opacity it has.
    Returns (what gets a line in the legend, its ends)."""
    lo, hi = np.quantile(v, (0.0005, 0.9995))
    if o["shape"] == "curve":
        grid, d, _ = az.kde(v)
        line = ax.plot(grid, d, color=color, lw=o.lw(key))[0]
        ax.fill_between(grid, 0, d, color=color, alpha=o.alpha(key, 0.18), lw=0)
        return line, lo, hi
    a, b = _within(o, i, f, lo, hi)
    n, edges = np.histogram(v[(v >= a) & (v <= b)], bins=o["bins"], range=(a, b))
    return ax.stairs(n / len(v) / np.diff(edges), edges, fill=True, color=color, alpha=o.alpha(key, 0.55)), lo, hi


def _far(lo, hi, v):
    """Whether a line at v would squeeze a posterior that takes lo to hi."""
    return not lo - (hi - lo) <= v <= hi + (hi - lo)


def _fit_line(ax, fit, f, lo, hi, o):
    """The value of the normal fit and its error; the limits of the axis with them. An error larger than the value means nothing."""
    value, error = fit[0] * f, None if fit[1] is None else fit[1] * f
    _entry(o, "fit", ax.axvline(value, **o.line("fit")))
    if error is not None and error <= abs(value) and o.on("error"):
        _entry(o, "error", ax.axvspan(value - error, value + error, color=o.color("error"), alpha=o.alpha("error"), lw=0, zorder=0))
    room = 0.04 * (hi - lo)
    return min(lo, value - room), max(hi, value + room)


def _posterior(items, chosen, o):
    it = items[0]
    chosen = _chosen(items, chosen, 24)
    size = it.extra.get("signs", "size") == "size"
    fig, axes = _grid(o, len(chosen), 1 if len(chosen) == 1 else 2 if len(chosen) in (2, 4) else 3, 2.6 if len(chosen) > 1 else 4.5)
    warnings, far, fit_far = [], [], []
    named = _fitting([it.params[i].tex for i in chosen], o.name_size, 0.93 * o["width_in"] / fig.axes[0].get_gridspec().ncols)
    for ax, i in zip(axes, chosen):
        p = it.params[i]
        v = _clean(it.x[:, :, i].ravel())
        f, unit = unit_of(p, v, o["unit"])
        v = v * f
        text = axis_text(p, unit, size)
        if o["names"]:
            ax.set_title(p.tex, fontsize=named, loc="left")
        ax.set_xlabel(_label(o, i, text))
        ax.set_yticks([])
        if not len(v) or np.ptp(v) == 0:
            warnings.append(f"{p.label} never changes in these samples.")
            if len(v):
                ax.axvline(v[0], color=o.color("posterior"), lw=1.6)
            continue
        if o.on("posterior"):
            drawn, lo, hi = _density(ax, v, o, "posterior", o.color("posterior"), i, f)
            _entry(o, "posterior", drawn)
        else:
            lo, hi = np.quantile(v, (0.0005, 0.9995))
        r = cs.intervals(v, o["tails"])
        if p.kind in SIGNED and cs.reaches_zero(v):
            if o.on("upper"):
                _entry(o, "upper", ax.axvline(np.quantile(np.abs(v), 0.95), **o.line("upper")))
        else:
            a, b = (r["lo68"], r["hi68"]) if o["interval"] == 0.68 else (r["lo95"], r["hi95"])
            if o.on("interval"):
                _entry(o, "interval", ax.fill_between([a, b], 0, 1, transform=ax.get_xaxis_transform(), color=o.color("interval"), alpha=o.alpha("interval"), lw=0, zorder=0),
                       f"{100 * o['interval']:.0f} %")
            if o.on("median"):
                _entry(o, "median", ax.axvline(r["median"], **o.line("median", 1.4)))
        room = 0.06 * (hi - lo)
        lo, hi = max(0.0, lo - room) if v.min() >= 0 else lo - room, hi + room
        folded = size and p.kind in SIGNED
        if o.on("prior") and i in it.extra.get("priors", {}):
            mean, std = (f * q for q in it.extra["priors"][i])
            x = np.linspace(*sorted(_typed(o, i, f, lo, hi)), 400)
            normal = lambda q: np.exp(-0.5 * ((q - mean) / std) ** 2) / (std * math.sqrt(2 * math.pi))
            _entry(o, "prior", ax.plot(x, normal(x) + (normal(-x) if folded else 0), **o.line("prior"))[0])
        limit = it.extra.get("wigner", {}).get(i)
        if o.on("wigner") and limit is not None:
            if limit * f <= hi + (hi - lo):
                _entry(o, "wigner", ax.axvline(limit * f, **o.line("wigner")))
                hi = max(hi, limit * f + room)
            else:
                far.append(p.label)
        fit = it.extra.get("fit", {}).get(i)
        if o.on("fit") and fit is not None:
            if _far(lo, hi, fit[0] * f):
                fit_far.append(p.label)
            else:
                lo, hi = _fit_line(ax, fit, f, lo, hi, o)
        ax.set_xlim(*_limits(o, i, p.label, text, lo, hi, unit, f, v))
        ax.set_ylim(bottom=0)
    if fit_far:
        warnings.append(f"Not drawn, because it is far from the posterior: the fit's value of {'; '.join(fit_far)}.")
    if far:
        warnings.append(f"Not drawn, because it is far above the posterior: the Wigner limit of {'; '.join(far)}.")
    _gridlines(o, *axes)
    _legend(fig, axes[0], o)
    return fig, dict(warnings=warnings)


# ------------------------------------------------------------------ comparisons
def chain_colors(o):
    return [o.color(f"chain{i + 1}") for i in range(len(COLORS))]


def _compare(items, chosen, o):
    """The posteriors of several chains on top of each other; chosen: columns of the first one, extra["match"]: their columns in the others."""
    if len(items) > len(COLORS):
        raise ValueError(f"compare at most {len(COLORS)} chains")
    first = items[0]
    chosen = _chosen(items, chosen, 24)
    size = first.extra.get("signs", "size") == "size"
    fig, axes = _grid(o, len(chosen), 1 if len(chosen) == 1 else 2 if len(chosen) in (2, 4) else 3, 2.6 if len(chosen) > 1 else 4.5)
    named = _fitting([first.params[i].tex for i in chosen], o.name_size, 0.93 * o["width_in"] / fig.axes[0].get_gridspec().ncols)
    names = [it.label + (" (not converged)" if o["mark"] and it.verdict == cs.VERDICTS[cs.BAD] else "") for it in items]
    warnings, fit_far = [], []
    for ax, i in zip(axes, chosen):
        p = first.params[i]
        f, unit = unit_of(p, _clean(first.x[:, :, i].ravel()), o["unit"])
        ends, shown = [], []
        for k, (it, color, name) in enumerate(zip(items, chain_colors(o), names)):
            column = i if it is first else it.extra.get("match", {}).get(i)
            if column is None:
                continue
            v = _clean(it.x[:, :, column].ravel()) * f
            if not len(v) or np.ptp(v) == 0:
                warnings.append(f"{p.label} never changes in the samples of {it.label}.")
                continue
            _entry(o, f"chain{k + 1}", _density(ax, v, o, "compared", color, i, f)[0], name)
            ends.append(_span(v))
            shown.append(v)
        text = axis_text(p, unit, size)
        if o["names"]:
            ax.set_title(p.tex, fontsize=named, loc="left")
        ax.set_xlabel(_label(o, i, text))
        ax.set_yticks([])
        if not ends:
            continue
        lo, hi = min(e[0] for e in ends), max(e[1] for e in ends)
        fit = first.extra.get("fit", {}).get(i)
        if o.on("fit") and fit is not None:
            if _far(lo, hi, fit[0] * f):
                fit_far.append(p.label)
            else:
                lo, hi = _fit_line(ax, fit, f, lo, hi, o)
        ax.set_xlim(*_limits(o, i, p.label, text, lo, hi, unit, f, np.concatenate(shown)))
        ax.set_ylim(bottom=0)
    if fit_far:
        warnings.append(f"Not drawn, because it is far from the posteriors: the fit's value of {'; '.join(fit_far)}.")
    _gridlines(o, *axes)
    _legend(fig, axes[0], o)
    return fig, dict(warnings=warnings, marked=True)


# ------------------------------------------------------------------ correlations
def _signed_map(o):
    m = LinearSegmentedColormap.from_list("r", [o.color(k) for k in ("negative", "zero", "positive")])
    m.set_bad("0.8")
    return m


def _density_map(o):
    dark = o.color("density")
    pale = CB_PALETTE[2] if dark is None else [0.5 + 0.5 * c for c in to_rgb(dark)]
    return LinearSegmentedColormap.from_list("density", ["white", pale, dark or CB_PALETTE[4]])


def _ink(o, r, colors):
    """The colour of a number on the cell of the correlation r."""
    if not any(k in o["parts"] for k in ("negative", "zero", "positive")):
        return "white" if abs(r) > 0.75 else "black"
    red, green, blue = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in colors(0.5 + 0.5 * r)[:3])
    return "white" if 0.2126 * red + 0.7152 * green + 0.0722 * blue < 0.179 else "black"




def _minus(text):
    return text.replace("-", "\N{MINUS SIGN}")


def _matrix(items, chosen, o):
    it = items[0]
    chosen = _chosen(items, chosen or list(range(len(it.params))))
    x = it.x[:, :, chosen]
    r = cs.matrix(x, "rank" if o["how"] == "rank" else "correlation")
    row = cs.order(r) if o["order"] == "strongest" else list(range(len(chosen)))
    r, x, shown = r[np.ix_(row, row)], x[:, :, row], [chosen[i] for i in row]
    params, n, covariance = [it.params[i] for i in shown], len(shown), o["how"] == "covariance"
    units = [unit_of(p, x[:, :, i], o["unit"]) for i, p in enumerate(params)]
    names = [p.tex + (f" ({_UNIT_TEX.get(u, u)})" if covariance and u else "") for p, (_, u) in zip(params, units)]
    warnings = [f"{p.label} never changes in these samples, so it has no correlation." for i, p in enumerate(params) if np.isnan(r[i, i])]

    width = o["width_in"]
    size = min(o.name_size, 0.8 * 72 * 0.62 * width / n)
    rows = [f"{t}   {i + 1}" for i, t in enumerate(names)]
    colours = 0.65 + 4.2 * o["tick_size"] / 72 + 1.5 * o["label_size"] / 72             # the bar on the right, its numbers and its title
    beside = _width(rows, size)
    size, beside = size * min(1.0, 0.45 * width / beside), min(beside, 0.45 * width)
    cell = min(1.0, (width - beside - colours) / n)
    fig = Figure(figsize=(width, o["height_in"] or cell * n + 0.7), layout="constrained")
    ax = fig.add_subplot()
    im = ax.imshow(np.ma.masked_invalid(r), cmap=_signed_map(o), vmin=-1, vmax=1, aspect="equal", interpolation="none")
    # the names stay out of the layout, which has room for them already: it would work out each of them several times
    ax.set_yticks([])
    fig.get_layout_engine().set(rect=(beside / width, 0, 1 - beside / width, 1))
    for i, t in enumerate(rows):
        ax.annotate(t, (-0.5, i), xytext=(-4, 0), textcoords="offset points", ha="right", va="center", fontsize=size, annotation_clip=False).set_in_layout(False)
    ax.set_xticks(range(n), [str(i + 1) for i in range(n)], fontsize=size, rotation=90 if n > 20 else 0)
    ax.xaxis.tick_top()
    ax.tick_params(length=0)
    if o.on("lines"):
        for lines in (ax.vlines, ax.hlines):
            lines(np.arange(1, n) - 0.5, -0.5, n - 0.5, color=o.color("lines"), lw=o.lw("lines"))
    text = "rank correlation" if o["how"] == "rank" else "correlation"
    _tell(o, "bar", "the colours", text)
    fig.colorbar(im, ax=ax, shrink=0.8, fraction=0.05, aspect=25, pad=0.02, label=_label(o, "bar", text))
    if n <= WITH_NUMBERS and o.on("cells"):
        c = cs.matrix(x, "covariance") * np.outer([f for f, _ in units], [f for f, _ in units]) if covariance else r
        for i in range(n):
            for j in range(n):
                if np.isfinite(c[i, j]):
                    ax.text(j, i, fmt_num(c[i, j], 3) if covariance else _minus(f"{r[i, j]:.2f}"), ha="center", va="center",
                            fontsize=min(o["tick_size"], cell * 72 / (4.6 if covariance else 3)), color=_ink(o, r[i, j], im.cmap))
    elif covariance and n > WITH_NUMBERS:
        warnings.append(f"The colours are those of the correlation. The covariances are written in the cells for up to {WITH_NUMBERS} parameters; the CSV has them all.")

    def place(w, h):
        p = ax.get_position()
        dx, dy = p.width * w / n, p.height * h / n
        return [dict(a=shown[i], b=shown[j], x=p.x0 * w + j * dx, y=(1 - p.y1) * h + i * dy, w=dx, h=dy) for i in range(n) for j in range(n)]
    return fig, dict(warnings=warnings, place=place)


def _span(v):
    """What an axis shows of these samples. Sizes do not go below zero."""
    lo, hi = np.quantile(v, (0.0005, 0.9995))
    if lo == hi:
        room = 0.05 * abs(lo) or 1.0
        return lo - room, hi + room
    room = 0.06 * (hi - lo)
    return (max(0.0, lo - room) if v.min() >= 0 else lo - room), hi + room


def _joint(ax, a, b, o, bins=64):
    """Density of the samples (a, b), and the contours that hold 68 and 95 % of them."""
    from scipy.interpolate import RegularGridInterpolator
    from scipy.ndimage import gaussian_filter
    if np.ptp(a) == 0 or np.ptp(b) == 0:
        ax.plot(a[::max(1, len(a) // 2000)], b[::max(1, len(b) // 2000)], ".", ms=2, color=o.color("density", COLORS[0]))
        return
    edges = []
    for v in (a, b):
        lo, hi = np.quantile(v, (0.0005, 0.9995))
        room = 0.12 * (hi - lo) or 0.5 * np.ptp(v)
        edges.append(np.linspace(lo - room, hi + room, bins + 1))
    d = gaussian_filter(np.histogram2d(a, b, edges)[0], 1.3, mode="constant")
    mid = [0.5 * (e[1:] + e[:-1]) for e in edges]
    if o.on("density"):
        ax.pcolormesh(edges[0], edges[1], d.T, cmap=_density_map(o), rasterized=True)
    _gridlines(o, ax, over=True)
    if not o.on("contours"):
        return
    at = RegularGridInterpolator(mid, d, bounds_error=False, fill_value=0.0)(np.column_stack([a, b]))
    levels = np.unique(np.quantile(at, (0.05, 0.32)))
    levels = levels[levels > 0]
    if len(levels):
        ax.contour(mid[0], mid[1], d.T, levels=levels, colors=[o.color("contours")], linewidths=o.lw("contours"), linestyles=["--", "-"][-len(levels):])


def _pair(items, chosen, o):
    it = items[0]
    chosen = _chosen(items, chosen)
    if len(chosen) != 2:
        raise ValueError("choose two parameters")
    size = it.extra.get("signs", "size") == "size"
    p = [it.params[i] for i in chosen]
    v = it.x[:, :, chosen].reshape(-1, 2)
    v = v[np.isfinite(v).all(1)]
    scale = [unit_of(q, v[:, i], o["unit"]) for i, q in enumerate(p)]
    v = v * [f for f, _ in scale]
    warnings = [f"{q.label} never changes in these samples, so it has no correlation." for i, q in enumerate(p) if np.ptp(v[:, i]) == 0]
    fig = Figure(figsize=(o["width_in"], o["height_in"] or 0.75 * o["width_in"]), layout="constrained")
    sides = o.on("sides")
    grid = fig.add_gridspec(2, 2, width_ratios=(4, 1), height_ratios=(1, 4)) if sides else fig.add_gridspec(1, 1)
    ax = top = fig.add_subplot(grid[-1, 0])
    texts = [f"{q.tex}: {axis_text(q, unit, size)}" for q, (_, unit) in zip(p, scale)]
    spans = [_limits(o, i, q.label, t, *_span(v[:, k]), unit, f, v[:, k]) for k, (i, q, t, (f, unit)) in enumerate(zip(chosen, p, texts, scale))]
    if sides:
        top, side = fig.add_subplot(grid[0, 0], sharex=ax), fig.add_subplot(grid[1, 1], sharey=ax)
    _joint(ax, v[:, 0], v[:, 1], o)
    for a, i, way in ((top, 0, "vertical"), (side, 1, "horizontal")) if sides else ():
        a.hist(v[:, i], bins=o["bins"], range=_within(o, chosen[i], scale[i][0], *_span(v[:, i])), orientation=way, color=o.color("sides"), alpha=o.alpha("sides"))
        a.axis("off")
    ax.set_xlim(*spans[0])
    ax.set_ylim(*spans[1])
    ax.set_xlabel(_label(o, chosen[0], texts[0]), fontsize=o.name_size)
    ax.set_ylabel(_label(o, chosen[1], texts[1]), fontsize=o.name_size)
    if not warnings and o["notes"]:
        r, rank = (cs.matrix(v, how)[0, 1] for how in ("correlation", "rank"))
        text = _minus(f"$r$ = {r:.2f}, rank $r$ = {rank:.2f}") + (". Lines: 68 % (solid) and 95 % (dashed) of the samples" if o.on("contours") else "")
        top.set_title(text, fontsize=_fitting([text], o["tick_size"], (0.72 if sides else 0.9) * o["width_in"]), loc="left")
    return fig, dict(warnings=warnings)


def _corner(items, chosen, o):
    it = items[0]
    chosen = _chosen(items, chosen, 8, "a corner plot")
    size, n = it.extra.get("signs", "size") == "size", len(chosen)
    p = [it.params[i] for i in chosen]
    v = it.x[:, :, chosen].reshape(-1, n)
    v = v[np.isfinite(v).all(1)]
    scale = [unit_of(q, v[:, i], o["unit"]) for i, q in enumerate(p)]
    v = v * [f for f, _ in scale]
    texts = [axis_text(q, unit, size) for q, (_, unit) in zip(p, scale)]
    spans = [_limits(o, i, q.label, t, *_span(v[:, k]), unit, f, v[:, k]) for k, (i, q, t, (f, unit)) in enumerate(zip(chosen, p, texts, scale))]
    warnings = [f"{q.label} never changes in these samples." for i, q in enumerate(p) if np.ptp(v[:, i]) == 0]
    fig = Figure(figsize=(o["width_in"], o["height_in"] or 0.95 * o["width_in"]), layout="constrained")
    fig.get_layout_engine().set(w_pad=0.02, h_pad=0.02)
    grid = fig.add_gridspec(n, n)
    small, named = (min(q, 72 * o["width_in"] / n / 9) for q in (o["tick_size"], o.name_size))
    for i in range(n):
        for j in range(i + 1):
            ax = fig.add_subplot(grid[i, j])
            if i == j:
                if o.on("sides"):
                    ax.hist(v[:, i], bins=o["bins"], range=_within(o, chosen[i], scale[i][0], *_span(v[:, i])), color=o.color("sides"), alpha=o.alpha("sides"))
                if o.on("median"):
                    ax.axvline(np.median(v[:, i]), **o.line("median", 1.2))
                ax.set_yticks([])
                _gridlines(o, ax)
            else:
                _joint(ax, v[:, j], v[:, i], o, 48)
                ax.set_ylim(*spans[i])
            ax.set_xlim(*spans[j])
            ax.locator_params(nbins=3)
            ax.tick_params(labelsize=small, labelbottom=i == n - 1, labelleft=j == 0 and i > 0)
            if i == n - 1:
                ax.set_xlabel(f"{j + 1}: {_label(o, chosen[j], texts[j])}", fontsize=named)
            if j == 0 and i > 0:
                ax.set_ylabel(f"{i + 1}: {_label(o, chosen[i], texts[i])}", fontsize=named)
            if i == j == 0:                          # the names go into the empty half
                key = min(o.name_size, 72 * o["width_in"] * (n - 1) / n / (0.55 * max(len(q.label) for q in p) + 3)) if n > 1 else o.name_size
                ax.annotate("\n".join(f"{q + 1}: {t.tex}" for q, t in enumerate(p)), (1.0, 1.0), xytext=(14, 0), xycoords="axes fraction", textcoords="offset points",
                            ha="left", va="top", fontsize=key, annotation_clip=False).set_in_layout(n == 1)
    return fig, dict(warnings=warnings)


# ------------------------------------------------------------------ one figure
VIEWS = {"trace": _trace, "likelihood": _likelihood, "posterior": _posterior, "matrix": _matrix, "pair": _pair, "corner": _corner, "compare": _compare}


def _build(view, items, chosen, o):
    if view not in VIEWS:
        raise ValueError(f"unknown view {view!r}")
    if not items:
        raise ValueError("choose a chain first")
    fig, info = VIEWS[view](items, chosen, o)
    _finish(fig, [] if info.pop("marked", False) else items, o)          # a comparison says in its legend which chain it is
    info.update(warnings=list(dict.fromkeys(info["warnings"] + o.said)), axes=o.drawn)
    return fig, info


def _look(o):
    return _Style({"figure": {k: o[k] for k in ("font_size", "tick_size", "label_size")}})


def build(view, items, chosen, opts):
    """(matplotlib figure, info)"""
    o = options(opts)
    with _look(o):
        return _build(view, items, chosen, o)


def draw(view, items, chosen, opts, fmt="png", dpi=110):
    """(bytes, info): info has width_px, height_px, warnings and axes (_tell); the matrix also has the place of its cells."""
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}")
    if not 20 <= dpi <= 1200:
        raise ValueError("dpi must be from 20 to 1200")
    o = options(opts)
    with _look(o):
        fig, info = _build(view, items, chosen, o)
        md = ({"Creator": "azure2_plotter", "CreationDate": None} if fmt == "pdf" else
              {"Creator": "azure2_plotter", "Date": None} if fmt == "svg" else None)
        buf = io.BytesIO()
        fig.savefig(buf, format=fmt, dpi=dpi, metadata=md, transparent=o["transparent"])
        w, h = fig.get_size_inches()
        info.update(width_px=round(w * dpi), height_px=round(h * dpi))
        if "place" in info:                      # known only now that the layout is settled
            info["cells"] = info.pop("place")(w * dpi, h * dpi)
        return buf.getvalue(), info
