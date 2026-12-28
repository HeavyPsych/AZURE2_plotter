"""Which block of an AZURE2 output file belongs to which segment of the deck.

AZURE2 writes one block per segment, in deck order, without saying which segment it is. That order only holds while the
deck is the one that was run: switch a segment on or off afterwards (or let AZURE2 leave out an empty one) and every later
block would be drawn under the name of another data set. So each block is compared with its segment: the angle in the
file against the deck's angle, and the energies against the deck's range.
"""
from __future__ import annotations

import os

import numpy as np

from . import outputs

UCONV = 931.494088          # MeV, the value in AZURE2's Constants.h
ANGLE_TOL = 0.005           # deg
ENERGY_TOL = 0.003          # MeV (lab)
CM_ANGLES = {False: (4, 7, 8), True: (5, 7, 8)}      # isDiff whose deck angles are c.m.: data lines, test lines


def theta_cm(lab, ecm, entrance, exit_):
    """AZURE2's lab to c.m. angle (EPoint::ConvertLabAngle, ConvertLabAngleGammas) at the energies ecm, or nan."""
    t, ecm = np.radians(lab), np.asarray(ecm, float)
    with np.errstate(all="ignore"):
        if exit_.is_gamma:
            e = ecm * (entrance.m1 + entrance.m2) / entrance.m2
            beta = np.sqrt(e * (e + 2 * entrance.m1 * UCONV)) / ((entrance.m1 + entrance.m2) * UCONV + e)
            return np.degrees(np.arccos((np.cos(t) - beta) / (1 - beta * np.cos(t))))
        q = entrance.threshold - exit_.threshold
        g = np.sqrt(entrance.m1 * exit_.m1 / (entrance.m2 * exit_.m2) * ecm / (ecm + q))
        return np.degrees(t + np.arcsin(g * np.sin(t)))


def fits(deck, seg, block, test=False):
    """Can this block be the output of this segment? True also where it cannot be judged (beta decay, old files)."""
    a, b = deck.pairs.get(seg.entrance), deck.pairs.get(seg.exit)
    if a is None or block.ndim != 2 or block.shape[1] < 3 or not len(block) or not a.m2 or a.ptype == 20:
        return True
    ecm, theta = block[:, 0], block[:, 2]
    if not np.isfinite(ecm).all():
        return True
    elab = ecm * (a.m1 + a.m2) / a.m2
    slack = ENERGY_TOL + (0.0 if test else abs(seg.eshift) + (0.05 if seg.eshift_free else 0.0))
    if elab.min() < seg.emin - slack or elab.max() > seg.emax + slack:
        return False
    if test and (elab.min() > seg.emin + slack or elab.max() < seg.emax - 1.5 * abs(seg.estep) - slack):
        return False                                  # a calculated curve covers the whole range of its line
    if seg.isdiff in CM_ANGLES[test]:
        lo, hi = np.full(len(ecm), seg.amin), np.full(len(ecm), seg.amax)
    elif seg.isdiff == 1 and b is not None and b.m2:
        lo, hi = theta_cm(seg.amin, ecm, a, b), theta_cm(seg.amax, ecm, a, b)
    else:
        return True                                   # integrated, phase shift, total capture: the angle says nothing
    ok = np.isfinite(lo) & np.isfinite(hi) & np.isfinite(theta)
    lo, hi = np.minimum(lo, hi), np.maximum(lo, hi)
    return bool(np.all((theta[ok] >= lo[ok] - ANGLE_TOL) & (theta[ok] <= hi[ok] + ANGLE_TOL)))


def _read_points(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            t = ln.split("#", 1)[0].split()
            if len(t) >= 4:
                out.append((float(t[0]), float(t[1])))
    return np.array(out).reshape(-1, 2)


def file_points(path):
    """(lab energy, angle) of every point of a data file, as they stand in it, or None."""
    try:
        return outputs.cached("points", path, _read_points)
    except (OSError, ValueError):
        return None


def selected(seg, points):
    """Which of these points AZURE2 reads for a data segment: those inside its energy and angle limits."""
    e, th = points[:, 0], points[:, 1]
    return (e >= seg.emin) & (e <= seg.emax) & (th >= seg.amin) & (th <= seg.amax)


def file_energies(seg):
    """Lab energies AZURE2 reads for a data segment (its points inside the energy and angle limits), or None."""
    points = file_points(seg.path)
    return None if points is None else points[selected(seg, points), 0]


JUST_OUTSIDE = 0.01         # deg: a point this close to a limit was meant to be inside; decks and files round differently


def left_out(deck):
    """Points that miss the limits of a segment by a rounding, and are in no other segment: AZURE2 fits without them. One entry for
    each data file: {file, n, of (points of the file), angles, most (how far outside the furthest one is, deg), segments (their numbers)}."""
    files, out = {}, []
    for s in deck.active_data_segments():
        files.setdefault(s.path, []).append(s)
    for path, segs in files.items():
        points = file_points(path)
        if points is None or not len(points):
            continue
        free, far, near = np.ones(len(points), bool), np.full(len(points), np.inf), np.zeros(len(points), int)
        for s in segs:
            free &= ~selected(s, points)
            e, th = points[:, 0], points[:, 1]
            d = np.where((e >= s.emin) & (e <= s.emax), np.maximum(s.amin - th, th - s.amax), np.inf)
            closer = d < far
            far[closer], near[closer] = d[closer], s.index
        lost = free & (far <= JUST_OUTSIDE)
        if lost.any():
            out.append(dict(file=os.path.basename(segs[0].raw_path), n=int(lost.sum()), of=len(points), angles=len(np.unique(points[lost, 1])),
                            most=float(far[lost].max()), segments=sorted({int(k) for k in near[lost]})))
    return out


def nothing_selected(seg):
    """Why AZURE2 leaves out a segment that has no point inside its limits, or None if it has some (or its file cannot be read)."""
    points = file_points(seg.path)
    if points is None or selected(seg, points).any():
        return None
    name, e = os.path.basename(seg.raw_path), points[:, 0]
    inside = points[(e >= seg.emin) & (e <= seg.emax), 1]
    if not len(inside):
        return f"{name}: segment {seg.index} selects no point of its file, because none is between {seg.emin:g} and {seg.emax:g} MeV"
    miss = np.maximum(seg.amin - inside, inside - seg.amax)
    return (f"{name}: segment {seg.index} selects no point of its file. Its angle limits are {seg.amin:.10g} to {seg.amax:.10g}°, "
            f"the nearest angle in the file is {inside[np.argmin(miss)]:.10g}°")


def _table(ok):
    """T[i, j]: the most pairs, in order, of the first i segments and the first j blocks."""
    n, m = ok.shape
    T = np.zeros((n + 1, m + 1), int)
    for i in range(n):
        for j in range(m):
            T[i + 1, j + 1] = max(T[i, j + 1], T[i + 1, j], T[i, j] + ok[i, j])
    return T


def match(deck, segs, blocks, test=False):
    """For each segment, in deck order: the index of its block, or None when there is none or it is not certain.
    Returns (indices, state), state being "ok" (every block in its place), "kept" (as many blocks as segments, some of
    which do not look like their segment, and no better order) or "changed" (another deck wrote this file)."""
    n, m = len(segs), len(blocks)
    in_place = [fits(deck, s, b, test) for s, b in zip(segs, blocks)]
    if n == m and all(in_place):
        return list(range(n)), "ok"
    ok = np.array([[fits(deck, s, b, test) for b in blocks] for s in segs], bool).reshape(n, m)
    if not test:                                      # two data sets at one angle: the energies in the data file decide
        for i, s in enumerate(segs):
            if ok[i].sum() > 1:
                e, a = file_energies(s), deck.pairs[s.entrance]
                f = (a.m1 + a.m2) / a.m2 if a.m2 else 1.0
                same = np.array([ok[i, j] and e is not None and len(e) == len(b) and
                                 bool(np.allclose(b[:, 0] * f, e, rtol=2e-4, atol=2e-4)) for j, b in enumerate(blocks)])
                if same.any():
                    ok[i] = same
    before, after = _table(ok), _table(ok[::-1, ::-1])[::-1, ::-1]
    best = before[n, m]
    if n == m and best <= sum(in_place):
        return list(range(n)), "kept"
    found = []
    for i in range(n):
        # the pairs of this segment that belong to some longest match, and whether one exists without this segment
        at = [j for j in range(m) if ok[i, j] and before[i, j] + 1 + after[i + 1, j + 1] == best]
        skipped = any(before[i, j] + after[i + 1, j] == best for j in range(m + 1))
        found.append(at[0] if len(at) == 1 and not skipped else None)
    return found, "changed"
