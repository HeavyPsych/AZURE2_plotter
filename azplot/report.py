"""A fit on a few A4 pages. The first stands alone: χ², what to check, every data set by channel, where the fit misses, and the data sets that add most
to χ². Then those data sets with their fit, all levels, and the norms."""
from __future__ import annotations

import functools
import io
import itertools
import math
import os
import re
import time

import matplotlib
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties, findfont, get_font
from matplotlib.ft2font import LoadFlags
from matplotlib.patches import Rectangle
from matplotlib.ticker import FixedLocator, FuncFormatter, LogLocator, MaxNLocator, NullFormatter, NullLocator

from . import names, physics, render
from .run import NEAR, is_distribution

W, H = 8.27, 11.69                  # inch
LEFT, RIGHT, TOP, BOTTOM = 0.75, W - 0.75, H - 0.75, 0.8
DATA, OVER, INK, DIM, LINE, BAND = "#0072B2", "#D55E00", "#111111", "#555555", "#bbbbbb", "#eeeeee"          # OVER: past a limit
WORST, SHOWN, NOTES = 10, 6, 12     # data sets in the table and in the pictures; lines of "To check"
SCALED = ("xs_diff", "xs_int", "ay_xs")          # observables that a norm can be wrong of
HALF = 0.5                          # a norm that takes more than this part of χ² away, or a point that has more than it, is said


# ------------------------------------------------------------ numbers
def jpi(J, pi):
    return f"{int(J)}" * (J == int(J)) + f"{int(2 * J)}/2" * (J != int(J)) + ("⁺" if pi > 0 else "⁻")


def _set_names(segs, blocks):
    """index -> a name that no other data set has: channel, who and when, angle or energy, and only where that is not enough the energies and the file"""
    def where(s):
        b = blocks[s["index"]]
        if s["isdiff"] == 2:
            return "phase shift"
        if s["elab"] is not None:
            return f"{s['elab']:.2f} MeV"
        if s["isdiff"] not in (1, 4, 7, 8):
            return ""
        if s["isdiff"] == 1:
            return s["angle_text"]
        return f"{round(float(np.median(b[:, 2])), 1):g}° c.m."

    who = lambda s: s["who"] or s["stem"].removeprefix(s["channel"]).strip() or s["file"]
    energies = lambda s: "{:.2f} to {:.2f} MeV".format(*s["elab_range"]) if s.get("elab_range") else ""
    parts = (lambda s: names.plain(s["short_tex"]), who, where, energies, lambda s: s["file"], lambda s: f"segment {s['index']}")
    out, left = {}, list(segs)
    for k in range(3, len(parts) + 1):
        now = {s["index"]: " ".join(t for t in (f(s) for f in parts[:k]) if t) for s in left}
        said = list(now.values())
        out.update(now)
        left = [s for s in left if said.count(now[s["index"]]) > 1]
    return out


def best_scale(b):
    """(factor on the data that fits them best, χ² with it) with the fit as it is, or None. AZURE2 multiplies the data and their errors by a norm."""
    fit, data, err = b[:, 3], b[:, 5], np.abs(b[:, 6])
    ok = (err > 0) & np.isfinite(fit + data + err)
    if ok.sum() < 3:
        return None
    f, d = fit[ok] / err[ok], data[ok] / err[ok]
    a = float(f @ d / (f @ f)) if f @ f > 0 else 0.0
    return (1 / a, float(np.sum((d - a * f) ** 2))) if a > 0 and math.isfinite(1 / a) else None


def _levels(run, lo, hi):
    """The levels in order of energy: total width, what they decay to, and the channel that is nearest to or furthest above its Wigner limit"""
    out, held = [], run.fixed_levels()
    for l in run.wigner_rows():
        short = lambda c: names.plain(run.pair_info(c["R"])["short_tex"])
        name = lambda c: f"{short(c)}, ℓ\u00a0=\u00a0{c['l']}" if c["l"] is not None else short(c)
        parts = {}
        for c in l["channels"]:
            if c["kind"] != "bound" and c["width"] and math.isfinite(c["width"]):
                key = short(c)
                parts[key] = parts.get(key, 0) + abs(c["width"])
        ratios = [(c["theta2_obs"], name(c)) for c in l["channels"] if c.get("theta2_obs") is not None and math.isfinite(c["theta2_obs"])]
        ancs = [(abs(c["anc"]), short(c)) for c in l["channels"] if c["kind"] == "bound" and c.get("anc")]
        most = max(ratios, default=(None, ""))
        out.append(dict(J=l["J"], pi=l["pi"], E=l["E"], width=l["total_width"], parts=sorted(parts.items(), key=lambda t: -t[1]), anc=max(ancs, default=None), ratio=most[0], channel=most[1],
                        fixed=l["index"] in held, near=lo is None or lo - NEAR <= l["E"] <= hi + NEAR))
    return sorted(out, key=lambda l: l["E"])


def _norms(drawn, called):
    """Free norms one by one, the furthest moved first; fixed ones that are not 1 together, the furthest from 1 first"""
    free = [dict(name=called[s["index"]], sets=1, low=s["norm"], high=s["norm"], now=s["norm_now"], free=True, error=s["norm_error"], pull=s["norm_pull"]) for s in drawn if s["norm_free"]]
    held, many = {}, [s["file"] for s in drawn]
    for s in drawn:                                # a file with several data sets by its name, single ones by who measured them
        if not s["norm_free"] and abs(s["norm"] - 1) > 1e-9:
            held.setdefault((names.plain(s["short_tex"]), s["file"] if many.count(s["file"]) > 1 or not s["who"] else s["who"]), []).append(s["norm"])
    fixed = [dict(name=f"{c} {f}", sets=len(v), low=min(v), high=max(v), now=None, free=False, error=0, pull=None) for (c, f), v in held.items()]
    return sorted(free, key=lambda q: -abs(q["pull"] or 0)) + sorted(fixed, key=lambda q: -abs(math.log(abs(q["low"]) or 1e-9)))


def _few(items, most=4):
    return ", ".join(items[:most]) + (f" and {len(items) - most} more" if len(items) > most else "")


def _notes(run, r, sm, free):
    """What to look at, in sentences: first what makes the numbers wrong, then the levels, then the data"""
    st, chi, notes = run.status(), run.chi_file(), []
    if st.get("running"):
        notes.append("The fit was still running: these are the numbers of its last checkpoint.")
    notes += list(dict.fromkeys(sm["problems"]))
    for q in run.left_out():
        notes.append(f"{q['n']} of {q['of']} points of {os.path.basename(q['file'])} are in no segment: a limit in the deck is rounded.")
    if chi and chi["stale"]:
        notes.append("chiSquared.out is older than the output" + (", so the norms of this fit are not known." if free else "."))
    over = sorted((l for l in r["level_list"] if (l["ratio"] or 0) > 1), key=lambda l: -l["ratio"])
    near, many = [l for l in over if l["near"]], lambda k, what: f"{k} {what}{'s' * (k > 1)}"
    if near:
        notes.append(f"{many(len(near), 'level')} in the range of the data {'are' if len(near) > 1 else 'is'} wider than the Wigner limit in one channel: "
                     + _few([f"{jpi(l['J'], l['pi'])} at {l['E']:.3f} MeV ({_num(l['ratio'], 3)} times, {l['channel']})" for l in near], 3) + ".")
    if len(over) > len(near):
        notes.append(f"{many(len(over) - len(near), 'level')} far from the data {'are' if len(over) - len(near) > 1 else 'is'} above it too, which is common for background levels."
                     if near else f"{many(len(over), 'level')} far from the data {'are' if len(over) > 1 else 'is'} wider than the Wigner limit, which is common for background levels.")
    big = [c for c in r["channels"] if c["share"] > 0.4 and c["n"] < 0.6 * c["share"] * r["n"]]
    for c in big:
        notes.append(f"{c['short']} has {100 * c['share']:.0f}% of χ² with {100 * c['n'] / r['n']:.0f}% of the points.")
    one = [s for s in r["worst"] if s["n"] >= 5 and s["chi2"] > 5 * s["n"] and s["point"] and s["point"][0] > HALF * s["chi2"]]
    if one:
        notes.append(f"In {many(len(one), 'data set')} one point has more than half of χ²: " + _few([f"{s['name']} at {s['point'][1]}" for s in one], 3).rstrip(".") + ". Look at its error.")
    off = [s for s in r["worst"] if s not in one and s["scale"] and s["n"] >= 5 and s["chi2"] > 2 * s["n"] and s["scaled"] < (1 - HALF) * s["chi2"]]
    for s in off:
        s["off"] = True                         # the table prints these in bold, and only these
    if off:
        notes.append(f"{len(off)} data set{'s' * (len(off) > 1)} would lose more than half of {'their' if len(off) > 1 else 'its'} χ² with another norm: "
                     + _few([f"{s['name']} (× {_num(s['scale'], 3)})" for s in off], 3) + ".")
    moved = [q for q in r["norms"] if q["pull"] is not None and abs(q["pull"]) > 2]
    if moved:
        notes.append(f"The fit moved {len(moved)} norm{'s' * (len(moved) > 1)} by more than twice the error: " + _few([f"{q['name']} ({q['pull']:+.1f} errors)" for q in moved], 3) + ".")
    return [n if n[-1] in ".:" else n + "." for n in notes]


def collect(run):
    """What the report says, as numbers"""
    sm, segs, st = run.summary(), run.with_chi_file(run.segments()[0]), run.status()
    drawn = [s for s in segs if s.get("chi2") is not None]
    blocks = {s["index"]: run.block(s["order"])[0] for s in drawn}
    total, called = sm["total_chi2"], _set_names(drawn, blocks)
    share = lambda v: v / total if total and math.isfinite(total) else 0.0
    sets = []
    for s in drawn:
        scale = best_scale(blocks[s["index"]]) if render.segment_observable(s) in SCALED else None
        b = blocks[s["index"]]
        q = render.pulls(b) ** 2
        k = int(np.nanargmax(q)) if np.isfinite(q).any() else None
        point = None if k is None else (float(q[k]), f"{b[k, 2]:.1f}° c.m." if s["dist"] else f"Eₓ = {b[k, 1]:.3f} MeV")
        sets.append(dict(index=s["index"], order=s["order"], name=called[s["index"]], channel=s["channel"], obs=render.segment_observable(s), n=s["n"], chi2=s["chi2"], share=share(s["chi2"]),
                         scale=scale and scale[0], scaled=scale and scale[1], point=point))
    worst = sorted((s for s in sets if math.isfinite(s["chi2"])), key=lambda s: -s["chi2"])
    every = np.concatenate([np.column_stack([b[:, 1], render.pulls(b)]) for b in blocks.values()]) if blocks else np.zeros((0, 2))
    every = every[np.isfinite(every).all(axis=1)]
    lo, hi = (float(every[:, 0].min()), float(every[:, 0].max())) if len(every) else (None, None)
    calls = run.progress().get("calls") if st.get("mode") == "fit" else None
    r = dict(folder=os.path.basename(run.output_dir), deck=os.path.basename(run.deck.path), written=st.get("updated"), mode=st.get("mode"), calls=calls[-1] if calls else None,
             chi2=total, n=sm["n"], sets=len(drawn), level_list=_levels(run, lo, hi) if run.levels() else [], energies=(lo, hi), points=every,
             channels=[dict(name=names.plain(c["tex"]), short=names.plain(c["short_tex"]), n=c["n"], chi2=c["chi2"], share=share(c["chi2"]), sets=[s["chi2"] / s["n"] for s in sets if s["channel"] == c["channel"] and s["n"]]) for c in sm["channels"]],
             worst=worst, norms=_norms(drawn, called))
    r["levels"] = len(r["level_list"])
    r["notes"] = _notes(run, r, sm, any(s["norm_free"] for s in drawn))
    return r


def _num(v, sig=4):
    if v is None or not math.isfinite(v):
        return "–"
    a = abs(v)
    if a and (a < 1e-3 or a >= 1e7):
        m, e = f"{v:.{sig - 1}e}".split("e")
        return f"{m} × 10{str(int(e)).translate(str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹'))}"
    return f"{v:.{max(0, sig - 1 - math.floor(math.log10(a))) if a else 0}f}"


# ------------------------------------------------------------ paper
RAISED, LOWERED = dict(zip("⁺⁻ᐟ⁰¹²³⁴⁵⁶⁷⁸⁹", "+−/0123456789")), {"ₓ": "x", "ᴡ": "W"} | {v: k for k, v in names.DOWN.items()}          # the serif font lacks most of them: written small, higher or lower


@functools.lru_cache(20000)
def _advance(s, size, weight, family):
    """How far a text goes to the right, in inch, with the spaces at its ends"""
    font = get_font(findfont(FontProperties(family=list(family), weight=weight)))
    font.set_size(size, 72)
    wide = lambda q: (font.set_text(q, 0, flags=LoadFlags.NO_HINTING), font.get_width_height()[0] / 64 / 72)[1]
    return wide(f"|{s}|") - wide("||")


def _runs(s):
    """[(text, how much of the size it stands higher)]: "4⁺" is 4 and a small, raised +"""
    out = []
    for up, q in itertools.groupby(map(_stands, s), key=lambda t: t[1]):
        out.append(("".join(c for c, _ in q), up))
    return out


def _stands(c):
    """(character, how much of the size it stands higher)"""
    if c in RAISED or names.RAISED_AT <= ord(c) < names.LOWERED_AT:
        return RAISED.get(c) or chr(ord(c) - names.RAISED_AT), 0.36
    if c in LOWERED or names.LOWERED_AT <= ord(c) < names.LOWERED_AT + 0x800:
        return LOWERED.get(c) or chr(ord(c) - names.LOWERED_AT), -0.16
    return c, 0


class _Doc:
    """Pages that fill from the top. y: where the next line goes, in inch from the bottom of the page. said: every text, for the tests"""
    def __init__(self):
        self.figs, self.said = [], []
        self.new()

    def new(self):
        self.fig = Figure(figsize=(W, H), facecolor="white")
        FigureCanvasAgg(self.fig)
        self.figs.append(self.fig)
        self.y = TOP

    def need(self, room):
        """Begin a new page when less than this is left. Returns whether it did"""
        if self.y - room >= BOTTOM:
            return False
        self.new()
        return True

    def width(self, s, size, weight="normal", math_=False):
        if math_:
            q = self.fig.text(0, 0, s, fontsize=size, fontweight=weight)
            w = q.get_window_extent().width / self.fig.dpi
            q.remove()
            return w
        family = tuple(matplotlib.rcParams["font.family"])
        family = tuple(matplotlib.rcParams["font.serif"]) if family == ("serif",) else family
        return sum(_advance(q, 0.68 * size if up else size, weight, family) for q, up in _runs(s))

    def text(self, x, s, size=10, right=False, room=None, math_=False, color=INK, weight="normal", y=None):
        """One line of text at x inch, cut to `room` inch. math_: with $...$, for matplotlib"""
        if room and self.width(s, size, weight, math_) > room:
            lo, hi = 0, len(s)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                lo, hi = (mid, hi) if self.width(s[:mid].rstrip() + "…", size, weight, math_) <= room else (lo, mid - 1)
            s = s[:lo].rstrip() + "…"
        self.said.append(s)
        y, kw = self.y if y is None else y, dict(va="baseline", color=color, fontweight=weight)
        if math_:
            self.fig.text(x / W, y / H, s, ha="right" if right else "left", fontsize=size, **kw)
            return
        x -= self.width(s, size, weight) if right else 0
        for q, up in _runs(s):
            self.fig.text(x / W, (y + up * size / 72) / H, q, fontsize=0.68 * size if up else size, parse_math=False, **kw)
            x += self.width(q, 0.68 * size if up else size, weight)

    def down(self, d):
        self.y -= d

    def rule(self, lw=0.8, color=INK, y=None):
        self.fig.add_artist(Rectangle((LEFT / W, (self.y if y is None else y) / H), (RIGHT - LEFT) / W, 0, fill=False, lw=lw, edgecolor=color))

    def head(self, s, columns=()):
        """The title of a section with the names of its columns: (right edge, name)"""
        self.down(0.36)
        self.text(LEFT, s, 12.5, weight="bold")
        for x, name in columns:
            self.text(x, name, 9, right=True, color=DIM)
        self.down(0.07)
        self.rule()

    def wrap(self, s, size, room, math_=False):
        """The lines of a text that is `room` inch wide"""
        lines = [""]
        for word in s.split(" "):
            if lines[-1] and self.width(f"{lines[-1]} {word}", size, math_=math_) > room:
                lines.append("")
            lines[-1] = f"{lines[-1]} {word}".strip()
        return lines

    def axes(self, x, top, w, h, **kw):
        """Axes with their upper left corner at x, top inch"""
        ax = self.fig.add_axes([x / W, (top - h) / H, w / W, h / H], facecolor="none", **kw)
        ax.tick_params(which="both", direction="out", top=False, right=False, labelsize=8, width=0.6, color=DIM, labelcolor=INK, pad=2)
        ax.tick_params(which="major", length=3)
        ax.tick_params(which="minor", length=1.6)
        for s in ax.spines.values():
            s.set(linewidth=0.6, color=DIM)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(False)
        return ax


def _power(v):
    """A number on a log axis"""
    if 1e-3 <= v < 1e5:
        return f"{v:g}"
    m, e = f"{v:.0e}".split("e")
    return rf"${m} \times 10^{{{int(e)}}}$" if m != "1" else rf"$10^{{{int(e)}}}$"


def _log_axis(axis, lo, hi):
    """Plain numbers on a log axis"""
    axis.set_major_locator(LogLocator(subs=(1,) if hi / lo > 200 else (1, 2, 5), numticks=12))
    axis.set_major_formatter(FuncFormatter(lambda v, _: _power(v)))
    axis.set_minor_formatter(NullFormatter())


def _strip(p, x, top, w, h, rows, one=True):
    """Rows of dots on one log axis with a line at 1: rows of (values, mark or None), the first at the top. Its numbers stand under the last row"""
    good = [v for vs, m in rows for v in (*vs, m) if v and math.isfinite(v) and v > 0]
    lo, hi = max(min(good, default=1), 1e-3), max(good, default=1)
    lo, hi = min(lo, 0.7) / 1.3, max(hi, 1.5) * 1.3
    ax = p.axes(x, top, w, h)
    ax.set(xscale="log", xlim=(lo, hi), ylim=(len(rows), 0))
    ax.spines["left"].set_visible(False)
    ax.yaxis.set_major_locator(NullLocator())
    _log_axis(ax.xaxis, lo, hi)
    ax.axvline(1, color=INK, lw=0.7, zorder=1)
    for k, (vs, mark) in enumerate(rows):
        v = np.clip([q for q in vs if q is not None and math.isfinite(q)], lo, None)
        ax.axhline(k + 0.5, color=LINE, lw=0.4, zorder=0)
        ax.scatter(v, np.full(len(v), k + 0.5), s=17, c=[OVER if one and q > 1 else DATA for q in v], alpha=0.9 if len(v) < 12 else 0.4, lw=0, zorder=2, clip_on=False)
        if mark:
            ax.plot([mark, mark], [k + 0.14, k + 0.86], color=INK, lw=1.6, zorder=3, solid_capstyle="butt")
    return ax


# ------------------------------------------------------------ sections
def _top(p, r, title):
    p.text(LEFT, title or r["folder"], 19, weight="bold", room=RIGHT - LEFT)
    p.down(0.25)
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(r["written"])) if r["written"] else "unknown"
    how = {"fit": "Fit" + (f" of {r['calls']} calls" if r["calls"] else ""), "calc_data": "Calculation with the parameters of the deck, not a fit"}.get(r["mode"], "AZURE2 output")
    for k, line in enumerate(p.wrap(f"{how}, written {when}. Folder {r['folder']}, deck {r['deck']}.", 10, RIGHT - LEFT)[:2]):
        p.down(0.17 * (k > 0))
        p.text(LEFT, line, 10, color=DIM, room=RIGHT - LEFT)
    p.down(0.48)
    for k, (v, name) in enumerate(((_num(r["chi2"] / r["n"] if r["n"] else None), "χ²/N"), (_num(r["chi2"], 6), "χ²"), (str(r["n"]), "points, N"), (str(r["sets"]), "data sets"), (str(r["levels"]) if r["levels"] else "–", "levels"))):
        x = LEFT + k * (RIGHT - LEFT) / 5
        p.text(x, v, 18, room=1.3)
        p.text(x, name, 9.5, color=DIM, y=p.y - 0.18)
    p.down(0.2)


def _check(p, r):
    p.head("To check")
    p.down(0.03)
    lines = [(k == 0, t) for n in r["notes"] for k, t in enumerate(p.wrap(n, 10, RIGHT - LEFT - 0.17))] or [(True, "Nothing was found wrong between the deck and the output.")]
    if len(lines) > NOTES:
        lines = lines[:NOTES - 1] + [(True, "And more: see Results in the app.")]
    for first, t in lines:
        p.down(0.185 if first else 0.165)
        if first:
            p.text(LEFT, "•", 10, color=DIM)
        p.text(LEFT + 0.17, t, 10, room=RIGHT - LEFT - 0.17)


def _by_channel(p, r):
    cs = r["channels"]
    step = 0.26 if len(cs) <= 6 else 0.185
    p.need(0.45 + step * min(len(cs), 8) + 0.45)
    p.head("By channel", ((2.6, "data sets"), (3.15, "N"), (3.75, "χ²/N"), (4.55, "part of χ²")))
    p.text(4.85, "χ²/N of every data set", 9, color=DIM, y=p.y + 0.07)
    top = p.y - 0.04
    for k, c in enumerate(cs):
        y = top - (k + 0.5) * step - 0.045
        p.text(LEFT, c["name"] if p.width(c["name"], 10) <= 1.2 else c["short"], 10, y=y, room=1.2)
        for x, t in ((2.6, str(len(c["sets"]))), (3.15, str(c["n"])), (3.75, _num(c["chi2"] / c["n"] if c["n"] else None)), (4.55, f"{100 * c['share']:.1f}%")):
            p.text(x, t, 10, right=True, y=y)
    _strip(p, 4.85, top, RIGHT - 4.95, step * len(cs), [(c["sets"], c["chi2"] / c["n"] if c["n"] else None) for c in cs], one=False)
    p.y = top - step * len(cs) - 0.33
    p.text(RIGHT, "each dot a data set, black mark: the channel", 8.5, right=True, color=DIM)


def _where(p, r):
    """χ² per point against energy, with the levels, and how far the points are from the fit"""
    e, q = r["points"].T if len(r["points"]) else (np.zeros(0), np.zeros(0))
    if not len(q):
        return
    p.need(2.75)
    p.head("Where the fit misses")
    top, h, (lo, hi) = p.y - 0.5, 1.45, r["energies"]
    small = 1.95 if hi - lo > 0.01 else RIGHT - LEFT - 0.4
    if hi - lo > 0.01:
        p.text(LEFT, "χ² per point against energy, and the levels", 9, color=DIM, y=p.y - 0.17)
        ax = p.axes(LEFT + 0.4, top, RIGHT - LEFT - small - 0.95, h)
        bins = np.linspace(lo, hi, min(40, max(8, len(q) // 8)) + 1)
        n, s = np.histogram(e, bins)[0], np.histogram(e, bins, weights=q ** 2)[0]
        v = np.where(n > 0, s / np.maximum(n, 1), np.nan)
        ax.axhline(1, color=INK, lw=0.7)
        ax.stairs(v, bins, color=DATA, lw=1.4, baseline=None)
        ax.set_xlim(lo, hi)
        good = v[np.isfinite(v) & (v > 0)]
        if len(good) and max(good.max(), 1) / min(good.min(), 1) > 20:
            a, b = min(good.min(), 1) / 1.4, max(good.max(), 1) * 1.4
            ax.set(yscale="log", ylim=(a, b))
            _log_axis(ax.yaxis, a, b)
        else:
            ax.set_ylim(0, max([1.2, *good * 1.1]))
        ax.set_xlabel(r"$E_x$ (MeV)", fontsize=9, labelpad=1)
        free = -1.0                                # where the last name ends, in inch
        for l in (l for l in r["level_list"] if lo <= l["E"] <= hi):
            at = (l["E"] - lo) / (hi - lo)
            ax.plot([at, at], [1.0, 1.05], transform=ax.transAxes, color=INK, lw=0.8, clip_on=False)
            name, x = jpi(l["J"], l["pi"]), LEFT + 0.4 + at * (RIGHT - LEFT - small - 0.95)
            w = p.width(name, 8)
            if x - w / 2 > free + 0.04:
                p.text(x - w / 2, name, 8, y=top + 0.11)
                free = x + w / 2
    x0 = RIGHT - small
    p.text(x0, "(data − fit) / error of every point", 9, color=DIM, y=p.y - 0.17)
    ax, edge = p.axes(x0, top, small - 0.1, h), 6
    bins = np.linspace(-edge, edge, 25)
    n = np.histogram(np.clip(q, -edge, edge), bins)[0]
    ax.bar(bins[:-1], n, width=np.diff(bins) * 0.88, align="edge", color=DATA, lw=0)
    g = np.linspace(-edge, edge, 121)
    ax.plot(g, len(q) * (bins[1] - bins[0]) * np.exp(-g ** 2 / 2) / math.sqrt(2 * math.pi), color=INK, lw=1)
    ax.set(xlim=(-edge, edge), ylim=(0, None))
    ax.yaxis.set_major_locator(NullLocator())
    ax.spines["left"].set_visible(False)
    ax.xaxis.set_major_locator(FixedLocator([-6, -4, -2, 0, 2, 4, 6]))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: {-6: "≤ −6", 6: "≥ 6"}.get(v, f"{v:g}".replace("-", "−"))))
    inside = [100 * np.mean(np.abs(q) < k) for k in (1, 2)]
    for k, (v, much) in enumerate(zip(inside, (68, 95))):
        p.text(RIGHT, f"{v:.0f}% within {k + 1} error{'s' * k} ({much}% expected)", 8.5, right=True, color=DIM, y=top - h - 0.33 - 0.15 * k)
    p.y = top - h - 0.42


def _worst(p, r):
    if not r["worst"]:
        return
    p.need(0.43 + 0.195 * min(len(r["worst"]), 4))
    ws = r["worst"][:min(WORST, int((p.y - BOTTOM - 0.43) / 0.195) - 1)]          # what is left of the page
    cols = ((4.35, "N"), (5.0, "χ²/N"), (5.8, "part of χ²"), (6.6, "best norm"), (RIGHT, "χ²/N with it"))
    p.head("Data sets that add most to χ²", cols)
    for k, s in enumerate(ws, 1):
        p.down(0.195)
        p.text(LEFT + 0.16, str(k), 10, right=True, color=DIM)
        p.text(LEFT + 0.26, s["name"], 10, room=2.95)
        gain = s.get("off", False)
        for x, t in ((4.35, str(s["n"])), (5.0, _num(s["chi2"] / s["n"] if s["n"] else None)), (5.8, f"{100 * s['share']:.1f}%")):
            p.text(x, t, 10, right=True)
        for x, t in ((6.6, f"× {_num(s['scale'], 3)}" if s["scale"] else "–"), (RIGHT, _num(s["scaled"] / s["n"] if s["scale"] else None))):
            p.text(x, t, 10, right=True, weight="bold" if gain else "normal")
    rest = r["worst"][len(ws):]
    if rest:
        p.down(0.195)
        p.text(LEFT + 0.26, f"and {len(rest)} more data sets with {100 * sum(s['share'] for s in rest):.0f}% together", 9, color=DIM)


UNITS = ((1.0, "b"), (1e3, "mb"), (1e6, "μb"), (1e9, "nb"), (1e12, "pb"))


def _unit(top, obs):
    """(factor, label) for values up to `top`, in b or b/sr"""
    if obs in ("phase", "ay", "ratio"):
        return 1.0, {"phase": "phase shift (°)", "ay": r"$A_y$", "ratio": "ratio"}[obs]
    f, name = next((u for u in UNITS if top * u[0] >= 1), UNITS[-1] if top > 0 else UNITS[0])
    return f, {"xs_int": rf"$\sigma$ ({name})", "xs_diff": rf"$d\sigma/d\Omega$ ({name}/sr)", "ay_xs": rf"$P\,d\sigma/d\Omega$ ({name}/sr)"}[obs]


def _picture(p, k, s, b, x, top, w):
    """One data set with its fit, and under it (data - fit) / error"""
    p.text(x, str(k), 10, weight="bold", y=top - 0.13)
    p.text(x + 0.17, s["name"], 10, room=w - 0.17, y=top - 0.13)
    p.text(x + 0.17, f"χ²/N {_num(s['chi2'] / s['n'])}, {s['n']} points", 8.5, color=DIM, y=top - 0.28)
    angles = is_distribution(b)
    b = b[np.argsort(b[:, 2] if angles else b[:, 1], kind="stable")]
    v, fit, d, err = b[:, 2] if angles else b[:, 1], b[:, 3], b[:, 5], np.abs(b[:, 6])
    seen = np.concatenate([d, fit])
    seen = seen[np.isfinite(seen)]
    f, label = _unit(float(np.max(np.abs(seen), initial=0)), s["obs"])
    ax, low = p.axes(x + 0.5, top - 0.38, w - 0.55, 1.7), p.axes(x + 0.5, top - 2.15, w - 0.55, 0.47)
    ax.errorbar(v, d * f, err * f, fmt="o", ms=2.6, mew=0, color=DATA, ecolor=DATA, elinewidth=0.6, capsize=0, zorder=2)
    mixed = not angles and np.ptp(b[:, 2]) > 10          # many angles and energies in one: no line goes through them
    ax.plot(v, fit * f, color=INK, lw=0 if mixed else 1.2, marker="_" if mixed else "", ms=4, zorder=3)
    good = seen[seen > 0] * f
    if s["obs"] in SCALED and len(good) == len(seen) > 0 and good.max() / good.min() > 30:
        ax.set(yscale="log", ylim=(good.min() / 1.6, good.max() * 1.6))
        _log_axis(ax.yaxis, *ax.get_ylim())
    elif len(seen):
        a, z = seen.min() * f, seen.max() * f
        pad = 0.08 * (z - a) or 0.1 * abs(z) or 1
        ax.set_ylim(min(a - pad, 0) if a >= 0 and s["obs"] in SCALED else a - pad, z + pad)
        ax.yaxis.set_major_locator(MaxNLocator(4))
    ax.tick_params(labelbottom=False)
    q = render.pulls(b)
    most = max(3.0, float(np.nanmax(np.abs(q)))) if np.isfinite(q).any() else 3.0
    low.axhspan(-2, 2, color=BAND, lw=0, zorder=0)
    low.axhline(0, color=INK, lw=0.7, zorder=1)
    low.plot(v, q, "o", ms=2.2, mew=0, color=DATA, zorder=2)
    low.set_ylim(-1.15 * most, 1.15 * most)
    ten = 10 ** math.floor(math.log10(most))
    step = max(m * ten for m in (1, 2, 5) if m * ten <= most)
    low.yaxis.set_major_locator(FixedLocator([-step, 0, step]))
    low.yaxis.set_major_formatter(FuncFormatter(lambda t, _: f"{t:g}".replace("-", "−")))
    span = float(np.ptp(v)) or 1.0
    for a in (ax, low):
        a.set_xlim(v.min() - 0.03 * span, v.max() + 0.03 * span)
        a.xaxis.set_major_locator(MaxNLocator(5))
    low.set_xlabel(r"$\theta_\mathrm{c.m.}$ (°)" if angles else r"$E_x$ (MeV)", fontsize=9, labelpad=1)
    ax.set_ylabel(label, fontsize=9)
    for a in (ax, low):
        a.yaxis.set_label_coords(-0.4 / (w - 0.55), 0.5)
    low.set_ylabel("pull", fontsize=9)


def _pictures(p, run, r):
    ws = r["worst"][:SHOWN]
    if not ws:
        return
    p.new()
    p.y += 0.36
    p.head("The data sets that add most to χ², with the fit")
    p.down(0.17)
    p.text(LEFT, "Blue: data. Black: fit, at the points of the data. Pull: (data − fit) / error, grey up to 2 errors. Cross sections are c.m. values.", 9, color=DIM, room=RIGHT - LEFT)
    p.down(0.12)
    w = (RIGHT - LEFT - 0.35) / 2
    for k, s in enumerate(ws):
        if k % 2 == 0 and k:
            p.down(3.17)
        _picture(p, k + 1, s, run.block(s["order"])[0], LEFT + (k % 2) * (w + 0.35), p.y, w)
    p.down(3.0)


def _level_table(p, r):
    ls = [l for l in r["level_list"] if l["parts"] or l["anc"] or l["width"]]
    bare = [l for l in r["level_list"] if l not in ls]
    p.new()
    p.y += 0.36
    cols = ((1.95, "Eₓ (MeV)"), (2.75, "Γ (keV)"), (5.0, "largest Γ/Γᴡ"))
    if not r["level_list"]:
        p.head("Levels")
        p.down(0.2)
        p.text(LEFT, "Not known: this run has no parameters.out.", 10)
        return
    left, first = list(ls), True
    while left:
        if not first:
            p.new()
            p.y += 0.36
        p.head("Levels" if first else "Levels, continued", cols)
        p.text(2.95, "decays to", 9, color=DIM, y=p.y + 0.07)
        fit_in = max(1, int((p.y - BOTTOM - 0.55) / 0.195))
        now, left, first = left[:fit_in], left[fit_in:], False
        top = p.y - 0.04
        for k, l in enumerate(now):
            y = top - (k + 0.5) * 0.195 - 0.045
            p.text(LEFT, jpi(l["J"], l["pi"]), 10, y=y)
            p.text(1.95, f"{l['E']:.3f}", 10, right=True, y=y, color=DIM if l["fixed"] else INK)
            total = sum(v for _, v in l["parts"])
            p.text(2.75, _num(l["width"] * 1e3) if total else "bound" if l["anc"] else "–", 10, right=True, y=y)
            if total:
                said = ""
                for n, v in l["parts"]:                # the largest, as many as there is room for
                    more = f"{said}{', ' * bool(said)}{n} {100 * v / total:.0f}%"
                    if v / total < 0.01 or p.width(more, 9) > 1.5:
                        break
                    said = more
                p.text(2.95, said, 9, y=y)
            elif l["anc"]:
                p.text(2.95, f"ANC {_num(l['anc'][0])} fm⁻¹ᐟ² ({l['anc'][1]})", 9, y=y)
            over = (l["ratio"] or 0) > 1
            p.text(5.0, _num(l["ratio"], 3), 10, right=True, y=y, weight="bold" if over else "normal")
            if l["ratio"] is not None:
                p.text(5.08, l["channel"], 9, y=y, room=0.95, color=DIM)
        _strip(p, 6.05, top, RIGHT - 6.15, 0.195 * len(now), [([l["ratio"]] if l["ratio"] else [], None) for l in now])
        p.y = top - 0.195 * len(now) - 0.27
        lo, hi = r["energies"]
        if bare and not left:
            at = {}
            for l in bare:
                at.setdefault(f"{l['E']:.3f}", []).append(jpi(l["J"], l["pi"]))
            for t in p.wrap("Without any width, and not in the table: " + "; ".join(f"{', '.join(js)} at {e} MeV" for e, js in at.items()) + ".", 9, RIGHT - LEFT):
                p.text(LEFT, t, 9, y=p.y - 0.17)
                p.down(0.16)
            p.down(0.03)
            said_at = p.y - 0.15
        else:
            said_at = p.y
        said = [f"The data cover {lo:.2f} to {hi:.2f} MeV." if lo is not None else "", "Energies in grey are held fixed in the deck." if any(l["fixed"] for l in now) else ""]
        p.text(LEFT, " ".join(t for t in said if t), 9, color=DIM, room=RIGHT - LEFT if bare and not left else 5.1, y=said_at)
        p.y = said_at


def _norm_table(p, r):
    free, fixed = [q for q in r["norms"] if q["free"]], [q for q in r["norms"] if not q["free"]]
    cols = ((5.35, "in the deck"), (6.3, "now"), (RIGHT, "moved by"))
    if free:
        p.need(1.0)
        p.head("Free norms", cols)
    for q in free:
        if p.need(0.2):
            p.y += 0.36
            p.head("Free norms, continued", cols)
        p.down(0.195)
        far = q["pull"] is not None and abs(q["pull"]) > 2
        p.text(LEFT, q["name"], 10, room=3.4)
        p.text(5.35, _num(q["low"]) + (f" ± {q['error']:g}%" if q["error"] else ""), 10, right=True)
        p.text(6.3, _num(q["now"]), 10, right=True)
        p.text(RIGHT, "–" if q["now"] is None else "no error" if q["pull"] is None else f"{q['pull']:+.1f} errors".replace("-", "−"), 10, right=True, weight="bold" if far else "normal")
    if not fixed:
        if not free:
            p.need(0.8)
            p.head("Norms")
            p.down(0.2)
            p.text(LEFT, "Every norm is fixed at 1.", 10)
        return
    left, first, w = list(fixed), True, (RIGHT - LEFT - 0.35) / 2          # two columns, read down
    while left:
        if p.need(1.0) or not first:
            p.y += 0.36
        rows = min(math.ceil(len(left) / 2), max(1, int((p.y - BOTTOM - 0.5) / 0.195)))
        now, left = left[:2 * rows], left[2 * rows:]
        p.head("Fixed norms that are not 1" if first else "Fixed norms, continued", ((RIGHT, "norm"), (LEFT + w, "norm"))[0 if len(now) > rows else 1:])
        top, first = p.y, False
        for k, q in enumerate(now):
            x, y = LEFT + (k // rows) * (w + 0.35), top - 0.195 * (k % rows + 1)
            norm = _num(q["low"]) if q["high"] - q["low"] < 1e-3 * abs(q["low"]) else f"{_num(q['low'], 3)} to {_num(q['high'], 3)}"
            sets = f", {q['sets']} data sets" if q["sets"] > 1 else ""
            p.text(x + w, norm, 10, right=True, y=y)
            room = w - p.width(norm, 10) - 0.12
            sets = sets if p.width(q["name"] + sets, 10) <= room else sets.replace(" data sets", "")
            p.text(x, q["name"], 10, room=room - p.width(sets, 10), y=y)
            p.text(x + min(p.width(q["name"], 10), room - p.width(sets, 10)), sets, 10, color=DIM, y=y)
        p.y = top - 0.195 * rows
        if left:
            p.new()


ABOUT = ("χ² is summed from the columns of the output. AZURE2 does not say whether a fit has converged, and a low χ² does not show that the model is right.",
         "Angles of data are lab angles unless they say c.m., and energies of data sets are lab energies.",
         "Best norm: the factor on the data of this set alone that gives the lowest χ² with the fit as it is. A large gain points to the scale of the data, a small one to the shape.",
         r"$\Gamma/\Gamma_W$: the observed width of a channel over its Wigner limit $\Gamma_W=2P\gamma_W^2/(1+\gamma_W^2\,dS/dE)$ with $\gamma_W^2=3\hbar^2/(2\mu a^2)$ and the channel radius $a$ of the deck.")


def _about(p):
    lines = [(k == 0, "$" in n, t) for n in ABOUT for k, t in enumerate(p.wrap(n, 9, RIGHT - LEFT - 0.17, "$" in n))]
    p.need(0.5 + 0.18 * len(lines))
    p.head("How to read this")
    p.down(0.02)
    for first, math_, t in lines:
        p.down(0.18 if first else 0.155)
        p.text(LEFT + (0 if first else 0.17), t, 9, math_=math_)


def _draw(run, title):
    r, p = collect(run), _Doc()
    _top(p, r, title)
    _check(p, r)
    _by_channel(p, r)
    _where(p, r)
    _worst(p, r)
    _pictures(p, run, r)
    _level_table(p, r)
    _norm_table(p, r)
    _about(p)
    for k, p.fig in enumerate(p.figs, 1):
        p.rule(0.5, LINE, y=0.62)
        p.text(LEFT, f"{title or r['folder']}. Made with AZURE2 Plotter on {time.strftime('%Y-%m-%d')}.", 8.5, color=DIM, room=5.5, y=0.46)
        p.text(RIGHT, f"page {k} of {len(p.figs)}", 8.5, right=True, color=DIM, y=0.46)
    return p


def _style():
    return render._Style({"figure": {"font_size": 10}})


def figures(run, title):
    with _style():
        return _draw(run, title).figs


def texts(run, title):
    """Every line of the report"""
    with _style():
        return _draw(run, title).said


def page(run, title, kind="pdf"):
    """The report as a file: all pages as PDF, the first one as PNG"""
    with _style():
        out, figs = io.BytesIO(), _draw(run, title).figs
        if kind == "pdf":
            with PdfPages(out, metadata={"Title": f"{title} (fit report)"}) as pdf:
                for f in figs:
                    pdf.savefig(f)
        else:
            figs[0].savefig(out, format=kind, dpi=150)
        return out.getvalue()
