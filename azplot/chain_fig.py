"""Every figure of the MCMC tab, in the thesis style. The page shows the PNG of the figure that is downloaded."""
from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass, field

import numpy as np
from arviz_stats.base import array_stats as az
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure

from . import chain_stats as cs
from .chain import Chain
from .chain_names import SIGNED
from .latex import fmt_num
from .render import _Style
from .style import CB_PALETTE
from .tex import tex_source

FORMATS = {"pdf": "application/pdf", "svg": "image/svg+xml", "png": "image/png"}
DEFAULT = dict(width_in=9.0, height_in=None, font_size=15, tick_size=12, label_size=16, legend_size=12, title="", unit="auto",
               shape="hist", bins=60, interval=0.68, tails="equal", ncols=None, prior=False, fit=False, wigner=False, mark=True,
               how="correlation", order="strongest", transparent=False)
_CHOICES = dict(unit=("auto", "eV", "keV", "MeV"), shape=("hist", "curve"), interval=(0.68, 0.95), tails=("equal", "shortest"),
                how=("correlation", "rank", "covariance"), order=("strongest", "file"))
_NUMBERS = dict(width_in=(2, 30), height_in=(1.5, 60), font_size=(4, 40), tick_size=(4, 40), label_size=(4, 40), legend_size=(4, 40),
                bins=(5, 400), ncols=(1, 12))
_AUTO = ("height_in", "ncols")                   # None: worked out from the rest
COLORS = [CB_PALETTE[i] for i in (4, 5, 3, 1, 6, 2)]        # one for each chain: blue, vermillion, green, orange, purple, sky blue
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


def options(opts):
    """The settings of a figure: what is missing, unknown or makes no sense becomes the default."""
    o = dict(DEFAULT)
    for k, v in (opts or {}).items():
        if k in _CHOICES:
            o[k] = v if v in _CHOICES[k] else DEFAULT[k]
        elif k in _NUMBERS:
            if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
                lo, hi = _NUMBERS[k]
                o[k] = type(lo)(min(hi, max(lo, v))) if k in ("bins", "ncols") else min(hi, max(lo, v))
        elif k == "title":
            o[k] = v if isinstance(v, str) else ""
        elif k in DEFAULT:
            o[k] = bool(v)
    return o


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
    longest = sorted(set(texts), key=lambda t: -len(re.sub(r"\\[a-zA-Z]+|[{}$^_]", "", t)))[:4]
    return max(fig.text(0, 0, t, fontsize=size).get_window_extent(r).width for t in longest) / 100


def _fitting(texts, size, room):
    """The font size at which the longest of these texts takes no more than `room` inches."""
    return size * min(1.0, room / max(1e-6, _width(texts, size)))


def _finish(fig, items, o):
    title = tex_source(o["title"])
    if title:
        fig.suptitle(title, fontsize=o["label_size"])
    if o["mark"] and any(i.verdict == cs.VERDICTS[cs.BAD] for i in items):
        w, h = fig.get_size_inches()
        top = 1 - 1.5 * o["tick_size"] / 72 / h                      # the mark has a line of its own above everything else
        if title:                                                   # a title that is put somewhere gets no room from the layout
            fig.suptitle(title, fontsize=o["label_size"], y=top)
            top -= 1.5 * o["label_size"] * (1 + title.count("\n")) / 72 / h
        x, y, width, _ = fig.get_layout_engine().get()["rect"]
        fig.get_layout_engine().set(rect=(x, y, width, top - y))
        fig.text(1 - 0.03 / w, 1 - 0.03 / h, "not converged", ha="right", va="top", fontsize=o["tick_size"], color="#B22222", style="italic")


def _clean(a):
    return a[np.isfinite(a)]


# ------------------------------------------------------------------ traces and likelihood
def _shade(ax, it):
    s = it.chain.steps
    if it.burn:
        ax.axvspan(s[0], s[min(it.burn, len(s) - 1)], color="0.86", lw=0, zorder=0)
    ax.set_xlim(s[0], s[-1])


def _trace(items, chosen, o):
    it = items[0]
    chosen = _chosen(items, chosen, 24)
    fig, axes = _grid(o, len(chosen) + 1, 1 if len(chosen) < 4 else 2, 2.1)
    s, n, nw = it.chain.steps, *it.x.shape[:2]
    every = math.ceil(n / MOST_LINES)
    for ax, i in zip(axes, chosen):
        p = it.params[i]
        f, unit = unit_of(p, it.x[it.burn:, :, i], o["unit"])
        ax.plot(s[::every], it.x[::every, :, i] * f, lw=0.5, alpha=max(0.12, min(0.8, 8 / nw)), color=COLORS[0], rasterized=True)
        ax.plot(s[::every], np.median(it.x[::every, :, i], 1) * f, lw=1.3, color="black")
        _shade(ax, it)
        ax.set_ylabel(axis_text(p, unit))
        ax.set_title(p.tex, fontsize=o["tick_size"], loc="left")
        ax.set_xlabel("step")
    ax, moved = axes[-1], cs.acceptance(np.asarray(it.chain.x[it.burn:]))
    ax.bar(np.arange(nw), 100 * moved, color=COLORS[0], width=0.8)
    ax.axhline(100 * cs.ideal_acceptance(len(it.params)), color="black", ls="--", lw=1)
    ax.set_xlabel("walker")
    ax.set_ylabel("accepted (%)")
    ax.set_title(f"Accepted moves. Dashed: about the best with {len(it.params)} parameters", fontsize=o["tick_size"], loc="left")
    return fig, dict(warnings=[])


def _likelihood(items, chosen, o):
    it = items[0]
    c = it.chain
    if c.lp is None:
        raise ValueError("this file has no likelihood: it holds only the samples")
    rows, warnings = [("log probability", c.lp)], []
    if c.ll is not None:
        rows = [("log likelihood", c.ll)]
        if np.ptp(_clean(c.prior)) > 0 or _clean(c.prior)[0] != 0:
            rows = [("log probability", c.lp), ("log likelihood", c.ll), ("log prior", c.prior)]
    lost = int((~np.isfinite(c.lp)).sum())
    if lost:
        warnings.append(f"{lost} sample{'s have' if lost > 1 else ' has'} no finite likelihood and {'are' if lost > 1 else 'is'} not drawn.")
    fig = Figure(figsize=(o["width_in"], o["height_in"] or 2.5 * len(rows) + 0.5), layout="constrained")
    axes = fig.subplots(len(rows), 2, squeeze=False, width_ratios=(2.6, 1))
    for (name, v), (ax, side) in zip(rows, axes):
        v = np.where(np.isfinite(v), v, np.nan)
        with np.errstate(all="ignore"):
            lo, mid, hi = np.nanquantile(v, (0.16, 0.5, 0.84), axis=1)
        ax.fill_between(c.steps, lo, hi, color=COLORS[0], alpha=0.35, lw=0, label="68 % of the walkers")
        ax.plot(c.steps, mid, color="black", lw=1.2, label="median")
        ax.plot(c.steps, np.nanmax(v, 1), color=COLORS[1], lw=0.9, label="best walker")
        _shade(ax, it)
        ax.set_ylabel(name)
        ax.set_xlabel("step")
        kept = _clean(v[it.burn:])
        if len(kept):
            side.hist(kept, bins=o["bins"], orientation="horizontal", color=COLORS[0], alpha=0.6, density=True)
        side.set_xticks([])
        side.set_xlabel("after the cut" if it.burn else "all steps")
    axes[0][0].legend(fontsize=o["legend_size"], loc="lower right")
    if len(rows) == 1 and c.ll is not None:
        axes[0][0].set_title("The log prior is 0 everywhere: no priors were used.", fontsize=o["tick_size"], loc="left")
    return fig, dict(warnings=warnings)


# ------------------------------------------------------------------ posteriors
def _density(ax, v, o, color, label):
    """The posterior as a histogram or a smooth curve of area 1."""
    lo, hi = np.quantile(v, (0.0005, 0.9995))
    if o["shape"] == "curve":
        grid, d, _ = az.kde(v)
        ax.plot(grid, d, color=color, lw=1.6, label=label)
        ax.fill_between(grid, 0, d, color=color, alpha=0.18, lw=0)
    else:
        inside = v[(v >= lo) & (v <= hi)]
        n, edges = np.histogram(inside, bins=o["bins"], range=(lo, hi))
        ax.stairs(n / len(v) / np.diff(edges), edges, fill=True, color=color, alpha=0.55, label=label)
    return lo, hi


def _far(lo, hi, v):
    """Whether a line at v would squeeze a posterior that takes lo to hi."""
    return not lo - (hi - lo) <= v <= hi + (hi - lo)


def _fit_line(ax, fit, f, lo, hi):
    """The value of the normal fit and its error; the limits of the axis with them. An error larger than the value means nothing."""
    value, error = fit[0] * f, None if fit[1] is None else fit[1] * f
    ax.axvline(value, color=COLORS[2], lw=1.8, label="normal fit")
    if error is not None and error <= abs(value):
        ax.axvspan(value - error, value + error, color=COLORS[2], alpha=0.18, lw=0, zorder=0, label="error of the fit")
    room = 0.04 * (hi - lo)
    return min(lo, value - room), max(hi, value + room)


def _legend(fig, axes, o):
    """One legend below for all panels."""
    seen = {}
    for ax in axes:
        for h, label in zip(*ax.get_legend_handles_labels()):
            seen.setdefault(label, h)
    if seen:
        fig.legend(list(seen.values()), list(seen), loc="outside lower center", ncol=min(6, len(seen)), fontsize=o["legend_size"], frameon=False)


def _posterior(items, chosen, o):
    it = items[0]
    chosen = _chosen(items, chosen, 24)
    size = it.extra.get("signs", "size") == "size"
    fig, axes = _grid(o, len(chosen), 1 if len(chosen) == 1 else 2 if len(chosen) in (2, 4) else 3, 2.6 if len(chosen) > 1 else 4.5)
    warnings, far, fit_far = [], [], []
    named = _fitting([it.params[i].tex for i in chosen], o["tick_size"], 0.93 * o["width_in"] / fig.axes[0].get_gridspec().ncols)
    for ax, i in zip(axes, chosen):
        p = it.params[i]
        v = _clean(it.x[:, :, i].ravel())
        f, unit = unit_of(p, v, o["unit"])
        v = v * f
        ax.set_title(p.tex, fontsize=named, loc="left")
        ax.set_xlabel(axis_text(p, unit, size))
        ax.set_yticks([])
        if not len(v) or np.ptp(v) == 0:
            warnings.append(f"{p.label} never changes in these samples.")
            if len(v):
                ax.axvline(v[0], color=COLORS[0], lw=1.6)
            continue
        lo, hi = _density(ax, v, o, COLORS[0], "posterior")
        r = cs.intervals(v, o["tails"])
        if p.kind in SIGNED and cs.reaches_zero(v):
            ax.axvline(np.quantile(np.abs(v), 0.95), color="black", ls="--", lw=1.4, label="95 % upper limit")
        else:
            a, b = (r["lo68"], r["hi68"]) if o["interval"] == 0.68 else (r["lo95"], r["hi95"])
            ax.fill_between([a, b], 0, 1, transform=ax.get_xaxis_transform(), color="0.5", alpha=0.22, lw=0, zorder=0, label=f"{100 * o['interval']:.0f} %")
            ax.axvline(r["median"], color="black", lw=1.4, label="median")
        room = 0.06 * (hi - lo)
        lo, hi = max(0.0, lo - room) if v.min() >= 0 else lo - room, hi + room
        folded = size and p.kind in SIGNED
        if o["prior"] and i in it.extra.get("priors", {}):
            mean, std = (f * q for q in it.extra["priors"][i])
            x = np.linspace(lo, hi, 400)
            normal = lambda q: np.exp(-0.5 * ((q - mean) / std) ** 2) / (std * math.sqrt(2 * math.pi))
            ax.plot(x, normal(x) + (normal(-x) if folded else 0), color=COLORS[1], ls="--", lw=1.5, label="prior")
        limit = it.extra.get("wigner", {}).get(i)
        if o["wigner"] and limit is not None:
            if limit * f <= hi + (hi - lo):
                ax.axvline(limit * f, color=COLORS[4], ls="-.", lw=1.5, label="Wigner limit")
                hi = max(hi, limit * f + room)
            else:
                far.append(p.label)
        fit = it.extra.get("fit", {}).get(i)
        if o["fit"] and fit is not None:
            if _far(lo, hi, fit[0] * f):
                fit_far.append(p.label)
            else:
                lo, hi = _fit_line(ax, fit, f, lo, hi)
        ax.set_xlim(lo, hi)
        ax.set_ylim(bottom=0)
    if fit_far:
        warnings.append(f"Not drawn, because it is far from the posterior: the fit's value of {'; '.join(fit_far)}.")
    if far:
        warnings.append(f"Not drawn, because it is far above the posterior: the Wigner limit of {'; '.join(far)}.")
    _legend(fig, axes, o)
    return fig, dict(warnings=warnings)


# ------------------------------------------------------------------ comparisons
def _compare(items, chosen, o):
    """The posteriors of several chains on top of each other; chosen: columns of the first one, extra["match"]: their columns in the others."""
    if len(items) > len(COLORS):
        raise ValueError(f"compare at most {len(COLORS)} chains")
    first = items[0]
    chosen = _chosen(items, chosen, 24)
    size = first.extra.get("signs", "size") == "size"
    fig, axes = _grid(o, len(chosen), 1 if len(chosen) == 1 else 2 if len(chosen) in (2, 4) else 3, 2.6 if len(chosen) > 1 else 4.5)
    named = _fitting([first.params[i].tex for i in chosen], o["tick_size"], 0.93 * o["width_in"] / fig.axes[0].get_gridspec().ncols)
    names = [it.label + (" (not converged)" if o["mark"] and it.verdict == cs.VERDICTS[cs.BAD] else "") for it in items]
    warnings, fit_far = [], []
    for ax, i in zip(axes, chosen):
        p = first.params[i]
        f, unit = unit_of(p, _clean(first.x[:, :, i].ravel()), o["unit"])
        ends = []
        for it, color, name in zip(items, COLORS, names):
            column = i if it is first else it.extra.get("match", {}).get(i)
            if column is None:
                continue
            v = _clean(it.x[:, :, column].ravel()) * f
            if not len(v) or np.ptp(v) == 0:
                warnings.append(f"{p.label} never changes in the samples of {it.label}.")
                continue
            _density(ax, v, o, color, name)
            ends.append(_span(v))
        ax.set_title(p.tex, fontsize=named, loc="left")
        ax.set_xlabel(axis_text(p, unit, size))
        ax.set_yticks([])
        if not ends:
            continue
        lo, hi = min(e[0] for e in ends), max(e[1] for e in ends)
        fit = first.extra.get("fit", {}).get(i)
        if o["fit"] and fit is not None:
            if _far(lo, hi, fit[0] * f):
                fit_far.append(p.label)
            else:
                lo, hi = _fit_line(ax, fit, f, lo, hi)
        ax.set_xlim(lo, hi)
        ax.set_ylim(bottom=0)
    if fit_far:
        warnings.append(f"Not drawn, because it is far from the posteriors: the fit's value of {'; '.join(fit_far)}.")
    _legend(fig, axes, o)
    return fig, dict(warnings=warnings, marked=True)


# ------------------------------------------------------------------ correlations
_SIGNED_MAP = LinearSegmentedColormap.from_list("r", [CB_PALETTE[4], "white", CB_PALETTE[5]])        # blue: against each other
_SIGNED_MAP.set_bad("0.8")
_DENSITY_MAP = LinearSegmentedColormap.from_list("density", ["white", CB_PALETTE[2], CB_PALETTE[4]])
WITH_NUMBERS = 12                                # parameters: with more, a number does not fit its cell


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
    size = min(o["tick_size"], 0.8 * 72 * 0.62 * width / n)
    rows = [f"{t}   {i + 1}" for i, t in enumerate(names)]
    colours = 0.65 + 4.2 * o["tick_size"] / 72 + 1.5 * o["label_size"] / 72             # the bar on the right, its numbers and its title
    beside = _width(rows, size)
    size, beside = size * min(1.0, 0.45 * width / beside), min(beside, 0.45 * width)
    cell = min(1.0, (width - beside - colours) / n)
    fig = Figure(figsize=(width, o["height_in"] or cell * n + 0.7), layout="constrained")
    ax = fig.add_subplot()
    im = ax.imshow(np.ma.masked_invalid(r), cmap=_SIGNED_MAP, vmin=-1, vmax=1, aspect="equal", interpolation="none")
    # the names stay out of the layout, which has room for them already: it would work out each of them several times
    ax.set_yticks([])
    fig.get_layout_engine().set(rect=(beside / width, 0, 1 - beside / width, 1))
    for i, t in enumerate(rows):
        ax.annotate(t, (-0.5, i), xytext=(-4, 0), textcoords="offset points", ha="right", va="center", fontsize=size, annotation_clip=False).set_in_layout(False)
    ax.set_xticks(range(n), [str(i + 1) for i in range(n)], fontsize=size, rotation=90 if n > 20 else 0)
    ax.xaxis.tick_top()
    ax.tick_params(length=0)
    ax.vlines(np.arange(1, n) - 0.5, -0.5, n - 0.5, color="0.88", lw=0.4)
    ax.hlines(np.arange(1, n) - 0.5, -0.5, n - 0.5, color="0.88", lw=0.4)
    fig.colorbar(im, ax=ax, shrink=0.8, fraction=0.05, aspect=25, pad=0.02, label="rank correlation" if o["how"] == "rank" else "correlation")
    if n <= WITH_NUMBERS:
        c = cs.matrix(x, "covariance") * np.outer([f for f, _ in units], [f for f, _ in units]) if covariance else r
        for i in range(n):
            for j in range(n):
                if np.isfinite(c[i, j]):
                    ax.text(j, i, fmt_num(c[i, j], 3) if covariance else _minus(f"{r[i, j]:.2f}"), ha="center", va="center",
                            fontsize=min(o["tick_size"], cell * 72 / (4.6 if covariance else 3)), color="white" if abs(r[i, j]) > 0.75 else "black")
    elif covariance:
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


def _joint(ax, a, b, bins=64):
    """Density of the samples (a, b), and the contours that hold 68 and 95 % of them."""
    from scipy.interpolate import RegularGridInterpolator
    from scipy.ndimage import gaussian_filter
    if np.ptp(a) == 0 or np.ptp(b) == 0:
        ax.plot(a[::max(1, len(a) // 2000)], b[::max(1, len(b) // 2000)], ".", ms=2, color=COLORS[0])
        return
    edges = []
    for v in (a, b):
        lo, hi = np.quantile(v, (0.0005, 0.9995))
        room = 0.12 * (hi - lo) or 0.5 * np.ptp(v)
        edges.append(np.linspace(lo - room, hi + room, bins + 1))
    d = gaussian_filter(np.histogram2d(a, b, edges)[0], 1.3, mode="constant")
    mid = [0.5 * (e[1:] + e[:-1]) for e in edges]
    ax.pcolormesh(edges[0], edges[1], d.T, cmap=_DENSITY_MAP, rasterized=True)
    at = RegularGridInterpolator(mid, d, bounds_error=False, fill_value=0.0)(np.column_stack([a, b]))
    levels = np.unique(np.quantile(at, (0.05, 0.32)))
    levels = levels[levels > 0]
    if len(levels):
        ax.contour(mid[0], mid[1], d.T, levels=levels, colors="black", linewidths=1.2, linestyles=["--", "-"][-len(levels):])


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
    grid = fig.add_gridspec(2, 2, width_ratios=(4, 1), height_ratios=(1, 4))
    ax = fig.add_subplot(grid[1, 0])
    top, side = fig.add_subplot(grid[0, 0], sharex=ax), fig.add_subplot(grid[1, 1], sharey=ax)
    _joint(ax, v[:, 0], v[:, 1])
    for a, i, way in ((top, 0, "vertical"), (side, 1, "horizontal")):
        lo, hi = _span(v[:, i])
        a.hist(v[:, i], bins=o["bins"], range=(lo, hi), orientation=way, color=COLORS[0], alpha=0.55)
        a.axis("off")
    ax.set_xlim(*_span(v[:, 0]))
    ax.set_ylim(*_span(v[:, 1]))
    ax.set_xlabel(f"{p[0].tex}: {axis_text(p[0], scale[0][1], size)}", fontsize=o["tick_size"])
    ax.set_ylabel(f"{p[1].tex}: {axis_text(p[1], scale[1][1], size)}", fontsize=o["tick_size"])
    if not warnings:
        r, rank = (cs.matrix(v, how)[0, 1] for how in ("correlation", "rank"))
        text = _minus(f"$r$ = {r:.2f}, rank $r$ = {rank:.2f}. Lines: 68 % (solid) and 95 % (dashed) of the samples")
        top.set_title(text, fontsize=_fitting([text], o["tick_size"], 0.72 * o["width_in"]), loc="left")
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
    spans = [_span(v[:, i]) for i in range(n)]
    warnings = [f"{q.label} never changes in these samples." for i, q in enumerate(p) if np.ptp(v[:, i]) == 0]
    fig = Figure(figsize=(o["width_in"], o["height_in"] or 0.95 * o["width_in"]), layout="constrained")
    fig.get_layout_engine().set(w_pad=0.02, h_pad=0.02)
    grid = fig.add_gridspec(n, n)
    small = min(o["tick_size"], 72 * o["width_in"] / n / 9)
    for i in range(n):
        for j in range(i + 1):
            ax = fig.add_subplot(grid[i, j])
            if i == j:
                ax.hist(v[:, i], bins=o["bins"], range=spans[i], color=COLORS[0], alpha=0.55)
                ax.axvline(np.median(v[:, i]), color="black", lw=1.2)
                ax.set_yticks([])
            else:
                _joint(ax, v[:, j], v[:, i], 48)
                ax.set_ylim(*spans[i])
            ax.set_xlim(*spans[j])
            ax.locator_params(nbins=3)
            ax.tick_params(labelsize=small, labelbottom=i == n - 1, labelleft=j == 0 and i > 0)
            if i == n - 1:
                ax.set_xlabel(f"{j + 1}: {axis_text(p[j], scale[j][1], size)}", fontsize=small)
            if j == 0 and i > 0:
                ax.set_ylabel(f"{i + 1}: {axis_text(p[i], scale[i][1], size)}", fontsize=small)
            if i == j == 0:                          # the names go into the empty half
                key = min(o["tick_size"], 72 * o["width_in"] * (n - 1) / n / (0.55 * max(len(q.label) for q in p) + 3)) if n > 1 else o["tick_size"]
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
    return fig, info


def _look(o):
    return _Style({"figure": {k: o[k] for k in ("font_size", "tick_size", "label_size")}})


def build(view, items, chosen, opts):
    """(matplotlib figure, info)"""
    o = options(opts)
    with _look(o):
        return _build(view, items, chosen, o)


def draw(view, items, chosen, opts, fmt="png", dpi=110):
    """(bytes, info): info has width_px, height_px and warnings; the matrix also has the place of its cells."""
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
