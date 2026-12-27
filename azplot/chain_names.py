"""What each column of an MCMC chain is. AZURE2 numbers the columns of samples.mcmc and names none.

param.mcmc, written beside it, holds the reduced-width amplitude of every channel of every level in AZURE2's order, for a state
that the sampler accepted near its end. That gives each column its level and its channel number. The pair, l and s of a channel are
only in the deck, which may have been edited since. So a deck is used only if it turns param.mcmc into one of the last states of the
chain: the same amplitudes, or, for a chain of widths, widths of which its channels make those amplitudes."""
from __future__ import annotations

import csv
import math
import os
import re
from dataclasses import asdict, dataclass

import numpy as np

from . import outputs, physics
from .azr import _section
from .run import SAME_LEVEL
from .tex import is_valid, tex_source

LAST = 20            # param.mcmc is written every 10 steps
SAME = 1e-6          # it has 8 digits
WIDTH = 0.02         # how well a width from its amplitude must agree: AZURE2 works out dS/dE of a closed channel to about 1 % near its threshold
SIGNED = ("width", "anc", "amplitude")          # what has a sign that the data do not fix
UNITS = {"energy": "MeV", "width": "eV", "anc": "fm^-1/2", "amplitude": "MeV^1/2", "norm": "", "shift": "MeV", "unknown": ""}
SYMBOLS = {"energy": r"E_\mathrm{x}", "width": r"\Gamma", "anc": "C", "amplitude": r"\gamma", "norm": "n", "shift": r"\Delta E"}


@dataclass
class Param:
    index: int
    kind: str = "unknown"          # a key of UNITS
    level: int | None = None       # number of the level and of its channel, in AZURE2's order
    channel: int | None = None
    E: float | None = None         # energy of the level (MeV)
    J: float | None = None         # from here on: only with a deck that fits
    pi: int | None = None
    pair: int | None = None
    l: int | None = None
    s: float | None = None
    label: str = ""                # plain text
    tex: str = ""                  # for figures and tables
    unit: str = ""
    segment: int | None = None     # a norm or an energy shift: the line of its data set in the deck, counting those switched off
    final: bool = False            # of the level in which external capture ends
    invalid: bool = False          # of a level whose widths AZURE2 cannot turn into amplitudes (its denominator is below zero)

    @property
    def symbol(self):
        return SYMBOLS.get(self.kind, "")


def level_groups(params):
    """The columns whose signs can be turned together without changing any cross section: the widths of one level. Not those of a level
    in which external capture ends: the sign of its ANC is that of the direct capture, against that of all other levels."""
    by = {}
    for i, p in enumerate(params):
        if p.kind in SIGNED and p.level is not None and not p.final:
            by.setdefault(p.level, []).append(i)
    return list(by.values())


def read_mcmc_block(deck_path):
    """The sampler's settings that the AZURE2 window saves in the deck, or None."""
    with open(deck_path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    block = _section(lines, "mcmc")
    if not block:
        return None
    word = {t[0]: t[1] for t in (ln.split() for ln in block) if len(t) == 2}
    priors = []
    for ln in _section(block, "parameters"):
        t = ln.rsplit(None, 4)
        if len(t) == 5:
            priors.append((t[0], float(t[1]), float(t[2]), float(t[3]), t[4] == "1"))
    number = lambda k: int(float(word[k])) if k in word else None
    return dict(nwalkers=number("nwalkers"), nsteps=number("nsteps"), reduced=word.get("usereducedwidths") == "1", priors=priors)


# ------------------------------------------------------------------ the two sources
def _rows(source):
    """[(what, level, channel, value)] of param.mcmc: what is energy, width, norm or shift (then level is the data set).
    source: its path, or what outputs.read_paramfile gave (Chain.param)."""
    out = []
    for name, v, _ in (outputs.read_paramfile(source) if isinstance(source, (str, os.PathLike)) else source):
        m = re.fullmatch(r"energy_(\d+)|width_(\d+)_(\d+)|segment_(\d+)_(norm|energy_shift)", name)
        if not m:
            continue
        if m[1]:
            out.append(("energy", int(m[1]), None, v))
        elif m[2]:
            out.append(("width", int(m[2]), int(m[3]), v))
        else:
            out.append(("norm" if m[5] == "norm" else "shift", int(m[4]), None, v))
    return out


def has_rows(source):
    return source is not None and (not isinstance(source, (str, os.PathLike)) or os.path.exists(source))


def _levels(rows):
    """{level: [energy, number of channels]}"""
    levels = {n: [v, 0] for what, n, _, v in rows if what == "energy"}
    for what, n, _, _ in rows:
        if what == "width" and n in levels:
            levels[n][1] += 1
    return levels


def deck_levels(deck):
    """The levels as AZURE2 orders them: by J and parity in the order these appear, then in the order of the deck."""
    groups = {}
    for c in deck.channels:
        if c.active:
            groups.setdefault((c.J, c.pi), {}).setdefault((c.level_id, c.E), []).append(c)
    return [dict(J=J, pi=pi, E=E, fix=ch[0].level_fix, channels=ch) for (J, pi), lv in groups.items() for (_, E), ch in lv.items()]


def _misfit(levels, decked):
    """Why the deck is not the deck of the chain, or None. levels: {n: (energy, channels)} of param.mcmc."""
    if len(levels) != len(decked):
        return f"there are {len(levels)} levels in the chain and {len(decked)} in the deck"
    for n, d in enumerate(decked, 1):
        E, nch = levels.get(n, (None, 0))
        if nch != len(d["channels"]):
            return f"level {n} has {nch} channels in the chain and {len(d['channels'])} in the deck"
        if abs(E - d["E"]) > (1e-3 if d["fix"] else SAME_LEVEL):
            return f"level {n} is at {_mev(E)} MeV in the chain and at {_mev(d['E'])} MeV in the deck"
    return None


def _free_by_deck(rows, deck, decked):
    """The rows that AZURE2 varies, by the switches of the deck (CNuc::FillMnParams, EData::FillMnParams)."""
    out, shifted = [], {g.index for g in deck.data_segments if g.vary_eshift}
    for i, (what, n, m, v) in enumerate(rows):
        if what == "energy":
            d = decked[n - 1]
            unbound = any(d["E"] > p.threshold for p in deck.pairs.values() if p.ptype == 0)
            free = not d["fix"] and unbound
        elif what == "width":
            free = v != 0 and not decked[n - 1]["channels"][m - 1].channel_fix
        else:
            free = what == "norm" or n in shifted
        if free:
            out.append(i)
    return out


def _factor(run, c, E):
    """physics.level_factor of a channel of the deck in a level at E. For photons without its external part."""
    q = run.pair_info(c.pair)
    if q["gamma"]:
        e = E - run.deck.pairs[c.pair].threshold
        return (1.0, 2e6 * (e / physics.HBARC) ** (2 * c.l + 1), 0.0) if e > 0 else None
    return physics.level_factor(c.l, E - q["threshold"], q["m1"], q["m2"], q["z1"] * q["z2"], q["radius"])


def _from_widths(rows, run, decked, free, last):
    """(states, shown, invalid): whether the channels of the deck make the amplitudes of param.mcmc from the numbers of a state, taken as
    widths; whether any width has shown it; the levels whose denominator is below zero.

    CNuc::TransformIn: with t = width / factor (level_factor; an ANC squared) and D = 1 - sum of t dS/dE over the particle channels,
    g^2 = t / |D|. A fixed width is not in the chain, but its t is g^2 |D|. If AZURE2 adds external capture to a gamma amplitude, it
    does not follow from the width: that proves nothing, but one that does follow is a proof like that of a particle channel."""
    energy = {n: v for what, n, _, v in rows if what == "energy"}
    column = {(rows[r][1], rows[r][2]): c for c, r in enumerate(free) if rows[r][0] == "width"}
    amp = {(n, m): v for what, n, m, v in rows if what == "width"}
    fits, shown, below = np.ones(len(last), bool), np.zeros(len(last), bool), {}
    for n, d in enumerate(decked, 1):
        if not any(level == n for level, _ in column):
            continue
        A, B, t = np.ones(len(last)), 0.0, []
        for m, c in enumerate(d["channels"], 1):
            g = amp[n, m]
            q = _factor(run, c, energy[n]) if g else None
            if q and (n, m) in column:
                w = last[:, column[n, m]]
                t.append((np.abs(w) ** (1 / q[0]) / q[1], q[0], g, np.sign(w) == np.sign(g), run.deck.pairs[c.pair].is_gamma))
                A = A - t[-1][0] * q[2]
            elif q:
                B += g * g * q[2]
        here, proof, under = (np.zeros(len(last), bool) for _ in range(3))
        for sign in (1, -1):                       # D = A - B |D|
            with np.errstate(all="ignore"):
                D = A / (1 + sign * B)
                ok, one = sign * D > 0, np.zeros(len(last), bool)
                for v, power, g, same, gamma in t:
                    near = same & (np.abs((v / np.abs(D) / g ** 2) ** power - 1) <= WIDTH)
                    ok, one = (ok, one | near) if gamma else (ok & near, one | near)
            if sign < 0:
                under = ok & one & ~here                # only if a width proves it
            here, proof = here | ok, proof | (ok & one)
        fits, shown, below[n] = fits & here, shown | proof, under
    return fits, shown, below


def _agree(rows, last):
    """(amplitudes, widths): (states, rows, columns), where a column of a state can be that row of param.mcmc, if the chain holds
    amplitudes (everything equal) or widths in eV (the sign of a width; the norms and shifts are then those of the deck, not the
    sampled ones, and energies are written after AZURE2's transformation, which can move them a little)."""
    v = np.array([r[3] for r in rows])[None, :, None]
    what = np.array([r[0] for r in rows])[None, :, None]
    c = last[:, None, :]
    equal = np.abs(c - v) <= SAME * np.maximum(np.abs(v), 1e-300)
    sign = np.sign(c) == np.sign(v)
    near = np.where(what == "norm", (c > 0.2 * v) & (c < 5 * v), True)
    return equal, np.where(what == "width", sign, np.where(what == "energy", np.abs(c - v) < 0.2, near))


def _only_way(rows, last):
    """(rows that the columns are, kind) if there is exactly one way to give each column a row, in order, else (None, how it
    failed). Used when no deck says which rows AZURE2 varied."""
    used = {n for w, n, _, v in rows if w == "width" and v}
    can = [i for i, (w, n, _, v) in enumerate(rows) if (w == "energy" and n in used) or w == "norm" or (w in ("width", "shift") and v)]
    must = np.array([rows[i][0] == "norm" for i in can])           # written only when it is varied
    k = last.shape[1]
    why = "count" if sum(rows[i][0] in ("width", "norm") for i in can) < k else "signs"
    for kind, ok in zip(("amplitude", "width"), _agree([rows[i] for i in can], last)):
        ways = np.zeros((len(can) + 1, len(last), k + 1), np.int64)        # ways[r, state, c]: the first c columns in the first r rows
        ways[0, :, 0] = 1
        for r in range(len(can)):
            if not must[r]:
                ways[r + 1] = ways[r]
            ways[r + 1, :, 1:] += ways[r, :, :-1] * ok[:, r]
            np.minimum(ways[r + 1], 2, out=ways[r + 1])
        n = ways[-1, :, k]
        if not n.any():
            continue
        found = set()
        for st in np.flatnonzero(n)[:500]:
            c, pick = k, []
            for r in range(len(can), 0, -1):
                if c and ok[st, r - 1, c - 1] and ways[r - 1, st, c - 1]:
                    pick.append(can[r - 1])
                    c -= 1
            found.add(tuple(reversed(pick)))
        if n.max() == 1 and len(found) == 1:
            free = list(found.pop())
            return (None, "alike") if kind == "width" and _alike(rows, free, last[n > 0]) else (free, kind)
        why = "many"
    return None, why


def _alike(rows, free, states):
    """True if the numbers of the chain are as large as the amplitudes themselves. The signs alone do not tell a chain of widths
    from one of amplitudes that has gone on since param.mcmc was written."""
    at = [(c, rows[r][3]) for c, r in enumerate(free) if rows[r][0] == "width"]
    with np.errstate(all="ignore"):
        far = [abs(math.log10(np.median(np.abs(states[:, c])) / abs(v))) for c, v in at]
    return bool(at) and not np.median(far) > 1


def _by_deck(rows, run, last):
    """(levels of the deck, rows that the columns are, kind, None, levels whose denominator is below zero) if this is the deck of the
    chain, else (None, None, None, why not, ()), or (None, None, "alike", None, ()) if that cannot be told."""
    k, no = last.shape[1], (None, None, None)
    try:
        decked = deck_levels(run.deck)
        why = _misfit(_levels(rows), decked)
        if why:
            return *no, why, ()
        free = _free_by_deck(rows, run.deck, decked)
    except (OSError, ValueError, KeyError) as e:
        return *no, f"it cannot be read ({e})", ()
    if len(free) != k:
        return *no, f"there are {k} parameters in the chain, and {len(free)} free parameters in the deck", ()
    want = np.array([rows[i][3] for i in free])
    if (np.abs(last - want) <= SAME * np.maximum(np.abs(want), 1e-300)).all(1).any():
        return decked, free, "amplitude", None, ()
    fits, shown, below = _from_widths(rows, run, decked, free, last)
    what = np.array([rows[i][0] for i in free])
    ok = np.abs(last - want) <= SAME * np.abs(want)
    ok[:, what != "energy"] = True                               # norms and shifts are not known here, see _agree
    fits &= ok.all(1)
    if (fits & shown).any() or (fits.any() and not _alike(rows, free, last[fits])):
        at = np.flatnonzero(fits & shown if (fits & shown).any() else fits)[-1]
        return decked, free, "width", None, {n for n, v in below.items() if v[at]}
    if fits.any():
        return None, None, "alike", None, ()                      # no width that is varied could be compared
    return *no, "with its channels, param.mcmc gives neither the amplitudes nor the widths of the last states (or param.mcmc is of another state)", ()


# ------------------------------------------------------------------ text
def _mev(E):
    return f"{E:.3f}".rstrip("0").rstrip(".")


def _jpi(J, pi):
    t = int(round(2 * J))
    return (f"{t // 2}" if t % 2 == 0 else f"{t}/2") + ("+" if pi > 0 else "-")


def pair_tex(short):
    """p0 -> p with the index 0, in roman; a(3.03) -> alpha(3.03)."""
    m = re.fullmatch(r"([a-z]+)(\d*)(\([\d.]+\))?", short)
    light = {v[0]: v[1] for v in physics.LIGHT.values()} | {"g": r"\gamma"}
    if not m or m[1] not in light:
        return short
    return (f"${light[m[1]]}_{{{m[2]}}}$" if m[2] else f"${light[m[1]]}$") + (m[3] or "")


def _describe(p, twin, short):
    where = f"{_mev(p.E)} MeV" + (f" {_jpi(p.J, p.pi)}" if p.J is not None else "") + (f" (level {p.level})" if twin else "")
    where_tex = f"{_mev(p.E)} MeV" + (f" {physics.jpi_tex(p.J, p.pi)}" if p.J is not None else "") + (f" (level {p.level})" if twin else "")
    if p.kind == "energy":
        return f"{where}, energy", f"{where_tex}, energy"
    if p.pair is None:
        return f"{where}, channel {p.channel}", f"{where_tex}, channel {p.channel}"
    if p.l is None:
        return f"{where}, {short}", f"{where_tex}, {pair_tex(short)}"
    return f"{where}, {short}, ℓ = {p.l}, s = {p.s:g}", f"{where_tex}, {pair_tex(short)}, $\\ell={p.l}$, $s={p.s:g}$"


# ------------------------------------------------------------------ names
def _unknown(k):
    return [Param(i, label=f"param{i}", tex=f"param{i}") for i in range(k)]


def _from_azure2(chain, source, run):
    k = chain.x.shape[2]
    if not has_rows(source):
        return _unknown(k), ["param.mcmc is not beside the chain, so its columns cannot be named."]
    rows = _rows(source)
    levels, decked, notes, below, free, kind = _levels(rows), None, [], (), None, None
    last = np.asarray(chain.x[-LAST:]).reshape(-1, k)
    if run is None:
        notes.append("No deck is given, so the pair, l and s of the channels are not known.")
    else:
        decked, free, kind, why, below = _by_deck(rows, run, last)
        if why:
            notes.append(f"The deck {os.path.basename(run.deck_path)} does not fit this chain: {why}. "
                         "So the pair, l and s of the channels are not known. Choose the deck that the chain was made with, under File.")
    if not decked and not kind:
        free, kind = _only_way(rows, last)
    if free is None:
        wide = sum(1 for r in rows if r[0] == "width" and r[3])
        text = {"count": f"there are {k} parameters in the chain, and {wide} widths that are not zero in param.mcmc.",
                "signs": "none of the last states of the chain has the signs and values of param.mcmc, which may be from another run.",
                "alike": "param.mcmc is of another state than the last ones of the chain, so it cannot be told whether these are widths or amplitudes.",
                "many": f"there are {k} parameters in the chain and {wide} widths that are not zero, so some were fixed, and only the deck "
                        "of this chain says which."}[kind]
        return _unknown(k), [*notes, "The columns cannot be named: " + text]
    if kind == "width" and any(rows[i][0] == "norm" for i in free):
        notes.append("When AZURE2 samples widths in eV it does not use the sampled norms: the likelihood is worked out with the norms of the "
                     "deck. The posterior of a norm is then its prior, and says nothing about the data.")
    if kind == "width" and not decked:
        notes[0] += " It is also not known which channels are closed. The number of a closed channel is an ANC in fm^-1/2, not a width in eV."
    if below:
        notes.append(f"AZURE2 warns \"Denominator less than zero\" for {' and '.join(f'level {n} ({_mev(levels[n][0])} MeV)' for n in sorted(below))}: "
                     "it cannot turn widths as large as these into amplitudes, so its model does not have the widths that are sampled there.")
    ends = {(p.j2, p.pi2, round(p.e2, 3)) for p in run.deck.pairs.values() if p.is_gamma and p.ec} if decked else ()
    out = []
    for i, r in enumerate(free):
        what, n, m, _ = rows[r]
        if what in ("norm", "shift"):
            text = f"{'norm' if what == 'norm' else 'energy shift'} of data set {n}"
            out.append(Param(i, what, segment=n, label=text, tex=text, unit=UNITS[what]))
            continue
        p = Param(i, "energy" if what == "energy" else kind, n, m, levels[n][0])
        if decked:
            d = decked[n - 1]
            p.J, p.pi, p.E, p.invalid = d["J"], d["pi"], d["E"], n in below
            p.final = (p.J, p.pi, round(p.E, 3)) in ends
            if what == "width":
                c = d["channels"][m - 1]
                pr = run.deck.pairs[c.pair]
                p.pair, p.s, p.l = c.pair, c.s, c.l
                if kind == "width" and not pr.is_gamma and levels[n][0] < pr.threshold:
                    p.kind = "anc"
        p.unit = UNITS[p.kind]
        out.append(p)
    same = lambda p, n: (_mev(p.E), p.J, p.pi) == ((_mev(levels[n][0]), None, None) if not decked else
                                                   (_mev(decked[n - 1]["E"]), decked[n - 1]["J"], decked[n - 1]["pi"]))
    for p in out:
        if p.level is not None:
            twin = any(n != p.level and same(p, n) for n in levels)
            p.label, p.tex = _describe(p, twin, run.pair_info(p.pair)["short"] if p.pair is not None else "")
    return out, notes


def _from_summary(chain, summary_file):
    """The names that BRICK's scripts keep in a summary of every run: those of the run with the same means."""
    k, mean = chain.x.shape[2], np.asarray(chain.x).mean((0, 1))
    runs = {}
    if summary_file and os.path.exists(summary_file):
        with open(summary_file, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                try:
                    runs.setdefault(r["run_time"], []).append((r["parameter"], float(r["mean"])))
                except (KeyError, TypeError, ValueError):
                    continue
    for rows in runs.values():
        if len(rows) == k and np.allclose([m for _, m in rows], mean, rtol=1e-6, atol=0):
            out = []
            for i, (name, _) in enumerate(rows):
                kind = "width" if r"\Gamma" in name else "unknown"
                out.append(Param(i, kind, label=name.strip("$"), tex=name if is_valid(name) else f"param{i}", unit=UNITS[kind]))
            return out, []
    return _unknown(k), ["This file does not say what its columns are, and no posterior_summary.csv beside it has the same means. "
                         "Click a name to type your own."]


def name_params(chain, param_file=None, run=None, summary_file=None, typed=None):
    """([Param] for the columns, [what could not be named and why]). typed: {column: name} given by the user."""
    params, notes = (_from_azure2(chain, param_file, run) if chain.kind == "azure2" else _from_summary(chain, summary_file))
    return with_typed(params, typed), notes


def with_typed(params, typed):
    """The names that the user typed, {column: name}, in place of those that were found."""
    for i, name in (typed or {}).items():
        if 0 <= int(i) < len(params) and str(name).strip():
            p, t = params[int(i)], tex_source(str(name).strip())
            p.label, p.tex = str(name).strip(), t if is_valid(t) else str(name).replace("$", r"\$")
    return params


def levels_of(run, params):
    """The levels of the run's deck in AZURE2's order, if the parameters have their names from it, else None."""
    return deck_levels(run.deck) if run and any(p.J is not None for p in params) else None


def fixed_widths(source, params, run=None, decked=None):
    """{(level, channel): width} of the channels that AZURE2 used with a width other than 0 and did not vary. The width (eV, or an ANC)
    follows from param.mcmc, since the deck may have been edited; None if it cannot be worked out, as for a gamma channel, whose
    amplitude can have an external part."""
    if not has_rows(source):
        return {}
    rows, free = _rows(source), {(p.level, p.channel) for p in params}
    energy = {n: v for what, n, _, v in rows if what == "energy"}
    amp = {(n, m): v for what, n, m, v in rows if what == "width"}
    fixed = [k for k, v in amp.items() if v and k not in free]
    made = {}
    for n in {n for n, _ in fixed} if decked else ():
        channels = decked[n - 1]["channels"]
        q = [_factor(run, c, energy[n]) if amp[n, m] and not run.deck.pairs[c.pair].is_gamma else None for m, c in enumerate(channels, 1)]
        N = 1 + sum(amp[n, m] ** 2 * f[2] for m, f in enumerate(q, 1) if f)
        size = 1 / (N - 2) if any(p.invalid for p in params if p.level == n) and N > 2 else 1 / N if N > 0 else None       # |D| of _from_widths
        for m, f in enumerate(q, 1):
            if f and size:
                made[n, m] = math.copysign((f[1] * amp[n, m] ** 2 * size) ** f[0], amp[n, m])
    return {k: made.get(k) for k in fixed}


def facts(run):
    """What of a deck says what a chain is: the pairs, the levels, the data and the priors. AZURE2's window saves the deck at every start,
    with other settings of the run and other starting values, and it is the same deck for the chain if these agree."""
    deck, block = run.deck, read_mcmc_block(run.deck_path)
    levels = [(d["J"], d["pi"], d["E"], bool(d["fix"]), [(c.pair, c.s, c.l, bool(c.channel_fix), c.value if c.channel_fix else c.value != 0) for c in d["channels"]])
              for d in deck_levels(deck)]
    return dict(levels=levels, pairs={k: asdict(p) for k, p in deck.pairs.items()}, data=[asdict(g) for g in deck.data_segments],
                priors={i: (mean, std) for i, (_, _, mean, std, used) in enumerate(block["priors"]) if used} if block else {})


def model_of(source, params):
    """What tells one model from another without its deck: the number of channels of each level, the energies that are not varied, and
    what each column is. Two chains of one model have the same."""
    varied = {p.level for p in params if p.kind == "energy"}
    levels = _levels(_rows(source)) if has_rows(source) else {}
    return [[[None if n in varied else round(E, 3), count] for n, (E, count) in sorted(levels.items())],
            [["width" if p.kind == "anc" else p.kind, p.level, p.channel, p.segment] for p in params]]      # an ANC is known by the deck only


def one_model(a, b):
    """Whether two results of model_of are of one model, as far as is known: columns that could not be named are not held against it. Nor
    is then the energy of a level, which may be sampled, if it is near."""
    unknown = any(kind == "unknown" for m in (a, b) for kind, *_ in m[1])
    if not unknown:
        return a == b
    return len(a[0]) == len(b[0]) and len(a[1]) == len(b[1]) and all(
        x[1] == y[1] and (x[0] is None or y[0] is None or abs(x[0] - y[0]) <= SAME_LEVEL) for x, y in zip(a[0], b[0]))
