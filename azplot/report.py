"""A fit on one page (A4): χ² in total and by channel, the data sets that add most to it, levels above the Wigner limit, norms, and what to check."""
from __future__ import annotations

import io
import math
import os
import time

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from . import physics, render

W, H = 8.27, 11.69                  # inch
LEFT, RIGHT = 0.75, W - 0.75
BAR, INK, DIM, LINE = "#0072B2", "#111111", "#555555", "#bbbbbb"
WORST, LEVELS, NORMS, NOTES = 10, 7, 7, 9          # rows of each table; the rest is counted


def _sum(level, key):
    v = [c[key] for c in level["channels"] if c.get(key) is not None and math.isfinite(c[key])]
    return sum(v) if v else None


def collect(run):
    """What the page says, as numbers"""
    sm, segs, st = run.summary(), run.with_chi_file(run.segments()[0]), run.status()
    drawn = [s for s in segs if s.get("chi2") is not None]
    total = sm["total_chi2"]
    share = lambda v: v / total if total and math.isfinite(total) else 0.0
    worst = sorted((s for s in drawn if math.isfinite(s["chi2"])), key=lambda s: -s["chi2"])
    levels = run.wigner_rows() if run.levels() else []
    over = [dict(J=l["J"], pi=l["pi"], E=l["E"], theta2=_sum(l, "theta2_obs"), width=l["total_width"]) for l in levels]
    free = [s for s in drawn if s["norm_free"]]
    norms, held = [], {}
    for s in drawn:
        if s["norm_free"]:
            norms.append(dict(label=s["label"], now=s["norm_now"], deck=s["norm"], free=True, error=s["norm_error"], pull=s["norm_pull"]))
        elif abs(s["norm"] - 1) > 1e-9:
            held.setdefault((os.path.basename(s["file"]), s["norm"]), []).append(s)
    for (file, v), ss in sorted(held.items(), key=lambda t: -abs(math.log(abs(t[0][1]) or 1e-9))):          # the furthest from 1 first
        norms.append(dict(label=ss[0]["label"] if len(ss) == 1 else f"{file}, {len(ss)} data sets", now=v, deck=v, free=False, error=0, pull=None))
    notes = list(dict.fromkeys(sm["problems"]))
    if st.get("running"):
        notes.insert(0, "The fit was still running: these are the numbers of its last checkpoint")
    for q in run.left_out():
        notes.append(f"{q['n']} of {q['of']} points of {os.path.basename(q['file'])} are in no segment: a limit in the deck is rounded")
    chi = run.chi_file()
    if chi and chi["stale"]:
        notes.append("chiSquared.out is older than the output" + (", so the norms of this fit are not known" if free else ""))
    return dict(folder=os.path.basename(run.output_dir), deck=os.path.basename(run.deck.path), written=st.get("updated"), chi2=total, n=sm["n"], sets=len(drawn), levels=len(levels),
                channels=[dict(name=c["channel"], sets=sum(s["channel"] == c["channel"] for s in drawn), n=c["n"], chi2=c["chi2"], share=share(c["chi2"])) for c in sm["channels"]],
                worst=[dict(label=s["label"], n=s["n"], chi2=s["chi2"], share=share(s["chi2"])) for s in worst],
                over=sorted((l for l in over if l["theta2"] is not None and l["theta2"] > 1), key=lambda l: -l["theta2"]),
                norms=sorted(norms, key=lambda q: (not q["free"], -abs(q["pull"] or 0))), free=len(free), notes=notes)


def _num(v, sig=4):
    if v is None or not math.isfinite(v):
        return "–"
    a = abs(v)
    return f"{v:.{sig - 1}e}" if a and (a < 1e-3 or a >= 1e7) else f"{v:.{max(0, sig - 1 - math.floor(math.log10(a))) if a else 0}f}"


class _Page:
    def __init__(self):
        self.fig = Figure(figsize=(W, H), facecolor="white")
        FigureCanvasAgg(self.fig)
        self.y, self.said = H - 0.75, []

    def width(self, s, **kw):
        t = self.fig.text(0, 0, s, **kw)
        w = t.get_window_extent().width / self.fig.dpi
        t.remove()
        return w

    def text(self, x, s, size=10, right=False, room=None, math_=False, color=INK, weight="normal"):
        """One line of text at x inch, cut to `room` inch"""
        kw = dict(fontsize=size, parse_math=math_, fontweight=weight)
        if room and self.width(s, **kw) > room:
            lo, hi = 0, len(s)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                lo, hi = (mid, hi) if self.width(s[:mid].rstrip() + "…", **kw) <= room else (lo, mid - 1)
            s = s[:lo].rstrip() + "…"
        self.said.append(s)
        self.fig.text(x / W, self.y / H, s, ha="right" if right else "left", va="baseline", color=color, **kw)

    def down(self, d):
        self.y -= d

    def rule(self, lw=0.8, color=INK):
        self.fig.add_artist(Rectangle((LEFT / W, self.y / H), (RIGHT - LEFT) / W, 0, fill=False, lw=lw, edgecolor=color))

    def head(self, s, columns=()):
        self.down(0.36)
        self.text(LEFT, s, 12.5, weight="bold", room=3.7)
        for x, name in columns:
            self.text(x, name, 9, right=True, color=DIM, math_="$" in name)
        self.down(0.07)
        self.rule()

    def row(self):
        self.down(0.195)

    def bar(self, share):
        room = RIGHT - 5.95
        self.fig.add_artist(Rectangle((5.95 / W, (self.y - 0.015) / H), room * min(1, max(0, share)) / W, 0.115 / H, color=BAR, lw=0))

    def wrap(self, s, size, room):
        """The lines of a text that is `room` inch wide"""
        lines = [""]
        for word in s.split():
            if lines[-1] and self.width(f"{lines[-1]} {word}", fontsize=size, parse_math=False) > room:
                lines.append("")
            lines[-1] = f"{lines[-1]} {word}".strip()
        return lines

    def more(self, left, what):
        if left > 0:
            self.row()
            self.text(LEFT, f"and {left} more {what}", 9, color=DIM)


def _draw(run, title):
    r, p = collect(run), _Page()
    p.text(LEFT, title or r["folder"], 19, weight="bold", room=RIGHT - LEFT)
    p.down(0.25)
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(r["written"])) if r["written"] else "unknown"
    p.text(LEFT, f"AZURE2 output of {when}, folder {r['folder']}, deck {r['deck']}", 10, color=DIM, room=RIGHT - LEFT)
    p.down(0.48)
    for k, (v, name) in enumerate(((_num(r["chi2"] / r["n"] if r["n"] else None), "χ²/N"), (_num(r["chi2"], 6), "χ²"), (str(r["n"]), "points, N"), (str(r["sets"]), "data sets"), (str(r["levels"]) if r["levels"] else "–", "levels"))):
        x = LEFT + k * (RIGHT - LEFT) / 5
        p.text(x, v, 18, room=1.3)
        p.y -= 0.18
        p.text(x, name, 9.5, color=DIM)
        p.y += 0.18
    p.down(0.24)
    cols = ((4.0, "N"), (4.75, "χ²/N"), (5.8, "part of χ²"))

    def line(name, n, chi2, share, room):
        p.row()
        p.text(LEFT, name, 10, room=room)
        p.text(4.0, str(n), 10, right=True)
        p.text(4.75, _num(chi2 / n if n else None), 10, right=True)
        p.text(5.8, f"{100 * share:.1f}%", 10, right=True)
        p.bar(share / top if top else 0)

    top = max((c["share"] for c in r["channels"]), default=0)          # the longest bar of each table is its largest part
    p.head("By channel", ((3.45, "data sets"), *cols))
    for c in r["channels"][:WORST]:
        line(c["name"], c["n"], c["chi2"], c["share"], 2.0)
        p.text(3.45, str(c["sets"]), 10, right=True)
    p.more(len(r["channels"]) - WORST, "channels")
    top = max((s["share"] for s in r["worst"]), default=0)
    p.head("Data sets that add most to χ²", cols)
    for s in r["worst"][:WORST]:
        line(s["label"], s["n"], s["chi2"], s["share"], 2.85)
    rest = r["worst"][WORST:]
    if rest:
        p.row()
        p.text(LEFT, f"and {len(rest)} more data sets with {100 * sum(s['share'] for s in rest):.0f}% together", 9, color=DIM)

    p.head("Levels above the Wigner limit", ((4.0, r"$E_x$ (MeV)"), (4.9, r"$\Gamma$ (keV)"), (5.8, r"sum of $\Gamma/\Gamma_W$")) if r["over"] else ())
    for l in r["over"][:LEVELS]:
        p.row()
        p.text(LEFT, physics.jpi_tex(l["J"], l["pi"]), 10, math_=True)
        p.text(4.0, f"{l['E']:.3f}", 10, right=True)
        p.text(4.9, _num(l["width"] * 1e3), 10, right=True)
        p.text(5.8, _num(l["theta2"], 3), 10, right=True)
    if not r["over"]:
        p.row()
        p.text(LEFT, "None: the observed widths of every level stay below it." if r["levels"] else "Not known: this run has no parameters.out.", 10)
    p.more(len(r["over"]) - LEVELS, "levels")

    p.head("Norms", ((4.0, "in the deck"), (4.75, "now"), (5.8, "moved by")) if r["norms"] else ())
    for q in r["norms"][:NORMS]:
        p.row()
        p.text(LEFT, q["label"], 10, room=2.5)
        p.text(4.0, _num(q["deck"]) + (f" ± {q['error']:g}%" if q["free"] and q["error"] else ""), 10, right=True)
        p.text(4.75, _num(q["now"]), 10, right=True)
        p.text(5.8, "fixed" if not q["free"] else "free, no error" if q["pull"] is None and q["now"] is not None else "–" if q["pull"] is None else f"{q['pull']:+.1f} errors", 10, right=True,
               color="#D55E00" if q["pull"] is not None and abs(q["pull"]) > 2 else INK)
    if not r["norms"]:
        p.row()
        p.text(LEFT, "Every norm is fixed at 1.", 10)
    p.more(len(r["norms"]) - NORMS, "norms")

    p.head("To check")
    lines = [(k == 0, t) for n in r["notes"] for k, t in enumerate(p.wrap(n, 9.5, RIGHT - LEFT - 0.15))] or [(True, "Nothing was found wrong between the deck and the output.")]
    room = max(1, min(NOTES, int((p.y - 0.95) / 0.175)))
    if len(lines) > room:
        lines = lines[:room - 1] + [(True, "and more: see Results in the app")]
    for first, t in lines:
        p.down(0.02 if first else 0)
        p.down(0.165)
        p.text(LEFT + (0 if first else 0.12), t, 9.5, room=RIGHT - LEFT)
    p.y = 0.62
    p.rule(0.5, LINE)
    for t in (f"χ² is summed from the output columns. The Wigner limit is that of the observed width. Made with AZURE2 Plotter on {time.strftime('%Y-%m-%d')}.",
              "AZURE2 does not say whether a fit has converged, and a low χ² does not show that the model is right."):
        p.down(0.155)
        p.text(LEFT, t, 8.5, color=DIM, room=RIGHT - LEFT)
    return p


def _style():
    return render._Style({"figure": {"font_size": 10}})


def figure(run, title):
    with _style():
        return _draw(run, title).fig


def texts(run, title):
    """Every line of the page"""
    with _style():
        return _draw(run, title).said


def page(run, title, kind="pdf"):
    """The page as a file"""
    with _style():
        out = io.BytesIO()
        _draw(run, title).fig.savefig(out, format=kind, dpi=150, metadata={"Title": f"{title} (fit report)"} if kind == "pdf" else None)
        return out.getvalue()
