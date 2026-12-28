"""Made-up AZURE2 runs for the tests: any pairs, data sets and points, written as AZURE2 writes them."""
import os

import numpy as np

from azplot import blocks, outputs, physics
from azplot.azr import parse_deck
from azplot.run import Run

SEP = 1.9435                                                 # MeV, p + 12C in 13N
# J1 pi1 J2 pi2 E2 M1 M2 Z1 Z2 S_entrance S type ... radius: p+12C, alpha+9B, gamma+13N, p+12C*(4.44)
P12C, A9B = "0.5 1 0 1 0 1.00783 12 1 6 {s} {s} 0 0 0 0 4.2 0 0 0".format(s=SEP), "0 1 1.5 -1 0 4.0026 9.01333 2 5 {s} 9.4960 0 0 0 0 5.1 0 0 0".format(s=SEP)
G13N, P12C1 = "1 1 0.5 -1 0 0 13.00574 0 7 {s} 0 0 0 0 10 0 0 0 0".format(s=SEP), "0.5 1 2 1 4.4389 1.00783 12 1 6 {s} 6.3824 0 0 0 0 4.2 0 0 0".format(s=SEP)
PAIRS = {1: P12C, 2: A9B, 3: G13N, 4: P12C1}


def excited(pair, e2):
    """The same pair with its heavy nucleus at e2 MeV (the threshold moves with it)"""
    t = pair.split()
    return " ".join([*t[:4], str(e2), *t[5:10], str(float(t[10]) - float(t[4]) + e2), *t[11:]])


def seg(file, angle=60.0, isdiff=1, entrance=1, exit=1, energies=(0.1, 9.0), on=1, more="", norm=1.0, vary=0, norm_error=0.0):
    """A line of <segmentsData>. angle: one, or (lowest, highest). more: what AZURE2 reads after the file name"""
    lo, hi = angle if isinstance(angle, (tuple, list)) else (angle, angle)
    phase = " 0.5 0" if isdiff == 2 else ""
    return f"{on} {entrance} {exit} {energies[0]} {energies[1]} {lo} {hi} {isdiff}{phase} {norm} {vary} {norm_error} 0.0 0.0 0 data/{file}{more}"


def block(ecm, theta, fit, data, err, pair=P12C):
    """The nine columns of one data set in AZUREOut_*.out; the S columns are the value times E exp(2 pi eta), whatever the value is"""
    t = pair.split()
    m1, m2, z1, z2 = (float(t[k]) for k in (5, 6, 7, 8))
    ecm = np.asarray(ecm, float)
    s = ecm * np.exp(2 * np.pi * z1 * z2 / 137.036 * np.sqrt(m1 * m2 / (m1 + m2) * physics.AMU / (2 * ecm)))
    theta, fit, data, err = (np.broadcast_to(np.asarray(v, float), ecm.shape) for v in (theta, fit, data, err))
    return np.column_stack([ecm, ecm + SEP, theta, fit, fit * s, data, err, data * s, err * s])


def text(bs):
    return "".join("\n".join(" ".join(f"{x:17.10e}" for x in row) for row in b) + "\n\n" for b in bs)


def write_run(folder, sets, pairs=None, tests=(), levels=((0.5, 1, 2.365), (1.5, -1, 3.502)), extraps=None, label="made", chi=None):
    """sets: [(line of seg(), block or None)], in deck order. The angles of a block are those of its data file: with isDiff 1 they are lab
    angles, and are changed here, in the block itself, to the c.m. angles that AZURE2 writes. tests: lines of <segmentsTest>, extraps: {(entrance, exit): [block, ...]}, chi: the text of chiSquared.out.
    Returns (output folder, deck)."""
    pairs = pairs or PAIRS
    out = os.path.join(str(folder), "output")
    os.makedirs(out, exist_ok=True)
    deck = os.path.join(str(folder), "fit.azr")
    rows = [f"{J} {pi} {E} 1 1 {p} 1 2 {n} 1 0 0.1 {pairs[p]}" for n, (J, pi, E) in enumerate(levels, 1) for p in pairs]
    with open(deck, "w", encoding="utf-8") as f:
        f.write("\n".join(["<config>", "true", "output/   #out", "checks/   #checks", "none", "</config>", "<levels>", *rows, "</levels>",
                           "<segmentsData>", *[s for s, _ in sets], "</segmentsData>", "<segmentsTest>", *tests, "</segmentsTest>", ""]))
    files, parsed = {}, parse_deck(deck)
    for s, (_, b) in zip(parsed.data_segments, sets):
        if b is not None and s.isdiff == 1:
            b[:, 2] = [blocks.theta_cm(th, e, parsed.pairs[s.entrance], parsed.pairs[s.exit]) for e, th in b[:, [0, 2]]]
        if s.active and b is not None:
            files.setdefault((outputs.segment_output_key(s), "out"), []).append(b)
    for key, bs in (extraps or {}).items():
        files[(key, "extrap")] = bs
    for (key, ext), bs in files.items():
        with open(outputs.output_file(out, *key, ext), "w", encoding="utf-8") as f:
            f.write(text(bs))
    if chi:                                                  # written last, as AZURE2 does
        with open(os.path.join(out, "chiSquared.out"), "w", encoding="utf-8") as f:
            f.write(chi)
    return out, deck


def made_run(folder, sets, label="made", pair_labels=None, **more):
    return Run(*write_run(folder, sets, **more), label=label, pair_labels=pair_labels)


def panel(*series, **settings):
    """A layout with one panel that shows data and fit of these data sets (numbers), or these series (dicts), of run "r" """
    out = []
    for s in series:
        out += [s] if isinstance(s, dict) else [dict(run="r", kind=k, segment=s, label=f"{k} {s}") for k in ("data", "fit")]
    return dict(panels=[dict(row=0, col=0, series=[dict(dict(run="r"), **s) for s in out], **settings)])


def drawn(lay, runs):
    """What matplotlib and Plotly draw of a layout: [(points, lines, y label, x label, warnings) of the first panel] for the two.
    points: [(x, y, error bars)], lines: [(x, y)], as lists of arrays"""
    import copy
    from azplot import plotly_fig, render
    get = runs.get if isinstance(runs, dict) else {"r": runs}.get
    with render._Style(lay):
        fig, meta = render.build_figure(copy.deepcopy(lay), get)
        ax = next((a["ax"] for a in meta["axes"] if a["role"] == "main"), None)
        points, lines = [], []
        if ax is not None:
            for c in ax.containers:
                x, y = c.lines[0].get_data()
                bars = c.lines[2][0].get_segments() if c.lines[2] else []
                points.append((np.array(x), np.array(y), np.array([(s[1][1] - s[0][1]) / 2 if len(s) == 2 else np.nan for s in bars])))
            own = {id(c.lines[0]) for c in ax.containers} | {id(k) for c in ax.containers for k in c.lines[1]}
            lines = [tuple(np.array(v) for v in l.get_data()) for l in ax.get_lines() if id(l) not in own and l.get_transform() == ax.transData]
        mpl = (points, lines, ax and ax.get_ylabel(), ax and ax.get_xlabel(), meta["warnings"])
        fig.clear()
    F, info = plotly_fig.build_plotly(copy.deepcopy(lay), get)
    val = lambda v: np.array([np.nan if x is None else x for x in v], float)
    main = [t for t in F["data"] if t.get("type") == "scatter" and len(t.get("x", ())) and t.get("yaxis", "y") == "y"]
    pts = [(val(t["x"]), val(t["y"]), val(t["error_y"]["array"]) if t.get("error_y") else np.zeros(0)) for t in main if t["mode"] == "markers"]
    lns = [(val(t["x"]), val(t["y"])) for t in main if t["mode"] == "lines"]
    title = lambda a: ((F["layout"].get(a) or {}).get("title") or {}).get("text")
    return mpl, (pts, lns, title("yaxis"), title("xaxis"), info["warnings"])
