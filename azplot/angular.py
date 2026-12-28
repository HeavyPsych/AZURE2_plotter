"""An angular distribution at any energy, made of what a run holds: the curve from AZURE2's extrapolated curves (.extrap) at single angles,
all read at one energy, and the points that were measured near it.

A run rarely has a distribution calculated at the energy one asks for, but often a curve against energy at many angles. Read at one
energy they give the distribution at those angles. Between them it is interpolated: that is no R-matrix calculation.
"""
from __future__ import annotations

import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator

from .run import is_distribution

FEWEST = 3                  # angles, for a curve through them
WIDE = 12.0                 # deg: a wider step between two calculated angles is said
STEP = 0.5                  # deg, of the curve drawn
WINDOW = 0.02               # MeV: how far from the energy a point may be measured


def _near(x, y, at, n=6):
    """y at one x by a spline through the n calculated points around it"""
    i = int(np.clip(np.searchsorted(x, at) - n // 2, 0, max(0, len(x) - n)))
    return float(PchipInterpolator(x[i:i + n], y[i:i + n])(at)) if len(x) > 1 else float(y[0])


def curves_of(run, entrance, exit_):
    """The calculated curves of a channel against energy, one per angle, by their angle"""
    from .render import extrap_curves
    out = [c for c in extrap_curves(run, entrance, exit_, "xs_diff") if len(c["b"]) > 1 and not is_distribution(c["b"])]
    return sorted(out, key=lambda c: float(np.median(c["b"][:, 2])))


def offered(run):
    """For the page: every channel with calculated curves at enough angles, as {entrance, exit, channel, angles, theta, range, step};
    range: the energies that every curve covers, in each frame"""
    out = []
    for e, x in sorted({(t["entrance"], t["exit"]) for t in run.extrap_blocks()}, key=lambda k: run._channel_place(*k)):
        found = curves_of(run, e, x)
        th = np.unique([round(float(np.median(c["b"][:, 2])), 2) for c in found])
        if len(th) < FEWEST:
            continue
        kin = run.kinematics(e)
        lo, hi = max(c["b"][0, 0] for c in found), min(c["b"][-1, 0] for c in found)
        if lo < hi:
            out.append(dict(entrance=e, exit=x, channel=run.channel_name(e, x), angles=len(th), theta=[float(th[0]), float(th[-1])],
                            range={f: [float(kin.from_ecm(f, v)) for v in (lo, hi)] for f in ("Elab", "Ecm", "Ex")}, step=float(np.diff(th).max())))
    return out


def calculated(run, entrance, exit_, ecm):
    """(block with the columns of an .extrap file, what to say about it). The block is None where there is no curve."""
    found, lab = curves_of(run, entrance, exit_), run.kinematics(entrance).lab_factor
    name = run.channel_name(entrance, exit_)
    inside = [c["b"] for c in found if c["b"][0, 0] - 1e-6 <= ecm <= c["b"][-1, 0] + 1e-6]
    if len(found) >= FEWEST and not inside:
        lo, hi = min(c["b"][0, 0] for c in found), max(c["b"][-1, 0] for c in found)
        return None, [f"{name}: E_lab = {ecm * lab:.4g} MeV is outside the calculated curves, {lo * lab:.3g} to {hi * lab:.4g} MeV"]
    th, rows = [], []
    for b in inside:
        t = float(np.interp(ecm, b[:, 0], b[:, 2]))
        if th and t - th[-1] < 0.05:                       # the same angle twice
            continue
        s = _near(b[:, 0], b[:, 3], ecm)
        k = int(np.argmin(np.abs(b[:, 0] - ecm)))
        near = b[max(0, k - 1):k + 2]
        ok = (near[:, 3] != 0) & np.isfinite(near[:, 4])
        f = np.exp(np.interp(ecm, near[ok, 0], np.log(np.abs(near[ok, 4] / near[ok, 3])))) if ok.any() else np.nan     # S / sigma depends on the energy alone
        th.append(t); rows.append((s, s * f))
    if len(th) < FEWEST:
        n = f"{len(th)} angle{'' if len(th) == 1 else 's'}"
        return None, [f"{name}: calculated curves at {n} only, and a distribution needs {FEWEST}: add test segments at more angles to the deck and "
                      "run AZURE2 without data (menu choice 3)"]
    th, (sig, S) = np.array(th), np.array(rows).T
    x = np.unique(np.concatenate([np.arange(np.ceil(th[0] / STEP) * STEP, th[-1], STEP), th]))
    p, q = run.deck.pairs.get(entrance), run.deck.pairs.get(exit_)
    elastic = entrance == exit_ and p is not None and p.z1 * p.z2 > 0
    # elastic scattering rises as 1/sin^4(theta/2) to small angles: without that part the rest is smooth
    R = (lambda v: np.sin(np.radians(v) / 2) ** 4) if elastic else np.ones_like
    y = CubicSpline(th, sig * R(th))(x) / R(x)
    if (sig > 0).all() and (y <= 0).any():                 # a spline can swing through zero beside a deep minimum
        y = PchipInterpolator(th, sig)(x)
    out = np.column_stack([np.full(len(x), ecm), np.full(len(x), np.interp(ecm, inside[0][:, 0], inside[0][:, 1])), x, y, y * np.median(S / np.where(sig == 0, np.nan, sig))])
    k = int(np.argmax(np.diff(th)))
    said = [f"{name}: the calculated angles {th[k]:.4g}° and {th[k + 1]:.4g}° are {th[k + 1] - th[k]:.3g}° apart, so the distribution between them is uncertain"] \
        if th[k + 1] - th[k] > WIDE else []
    return out, said


def measured(run, entrance, exit_, ecm, window):
    """The points of a channel measured within `window` (MeV, E_cm) of an energy, as a block of the .out file: of each data set and angle the
    one nearest to it. None without any."""
    from .render import segment_observable
    rows = []
    for s in run.segments()[0]:
        if (s["entrance"], s["exit"]) != (entrance, exit_) or segment_observable(s) != "xs_diff":
            continue
        b, _ = run.block(s["order"])
        if b is None or b.shape[1] < 9:
            continue
        d, best = np.abs(b[:, 0] - ecm), {}
        for k in np.flatnonzero(d <= window + 1e-9):
            a = round(float(b[k, 2]), 0)
            if a not in best or d[k] < d[best[a]]:
                best[a] = k
        rows += [b[k] for k in best.values()]
    return np.array(sorted(rows, key=lambda r: r[2])) if rows else None
