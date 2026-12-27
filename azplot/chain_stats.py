"""Every number of the MCMC tab. The standard statistics are ArviZ's (arviz_stats); what is about AZURE2 is done here:
the signs of the widths, the likelihood, and the checks of its sampler.

Arrays of samples are (steps, walkers, parameters); ArviZ calls the walkers chains and the steps draws."""
from __future__ import annotations

import math
import os
import re
import warnings
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import numpy as np
from arviz_stats.base import array_stats as az

from . import outputs, physics
from .chain_names import SIGNED, has_rows, level_groups, pair_tex
from .run import SAME_LEVEL, pair_levels

THREADS = 6
FEWEST = 10                  # steps that must stay: the statistics split them in two halves
OK, CARE, BAD = "ok", "care", "bad"
VERDICTS = {OK: "No problem found", CARE: "Use with care", BAD: "Do not use yet"}
_WORST = {BAD: 0, CARE: 1, OK: 2}


# share of the moves that AZURE2's sampler accepts on a perfect Gaussian posterior, by the number of parameters
# (measured with tests/made_chain.py): the usual "20 to 50 %" holds from about 7 to 44 parameters only
_IDEAL = {1: 0.81, 2: 0.72, 3: 0.64, 4: 0.59, 5: 0.55, 6: 0.52, 8: 0.46, 10: 0.42, 15: 0.34, 20: 0.30, 30: 0.24, 44: 0.20}


def ideal_acceptance(k):
    n = sorted(_IDEAL)
    return float(np.interp(k, n, [_IDEAL[i] for i in n])) if k <= n[-1] else _IDEAL[n[-1]] * math.sqrt(n[-1] / k)


def level_of(key, v, k=None):
    """ok, care or bad. The limits are those advised by ArviZ (rhat, ess), emcee (length, accepted) and AZURE2's manual (walkers).
    k: the number of parameters, which the share of accepted moves depends on."""
    if v is None or not math.isfinite(v):
        return BAD
    if key == "rhat":
        return OK if v <= 1.01 else CARE if v <= 1.05 else BAD
    if key == "ess":
        return OK if v >= 400 else CARE if v >= 100 else BAD
    if key == "length":                      # steps kept / autocorrelation time
        return OK if v >= 50 else CARE if v >= 20 else BAD
    if key == "accepted":
        best = ideal_acceptance(k) if k else 0.3
        return (OK if min(0.2, 0.7 * best) <= v <= max(0.5, best + 0.05) else
                CARE if min(0.1, 0.35 * best) <= v <= max(0.7, best + 0.1) else BAD)
    if key == "walkers":                     # walkers / parameters
        return OK if v >= 2 else CARE if v > 1 else BAD
    if key == "drift":                       # of the log probability, in its own spreads
        return OK if v < 0.5 else CARE if v <= 1 else BAD
    if key == "stuck":                       # share of the walkers
        return OK if v == 0 else CARE if v <= 0.1 else BAD
    raise ValueError(key)


def _each(f, k):
    """[f(0), ..., f(k - 1)], some at a time. ArviZ warns about columns that never change; they come out as nan."""
    def quiet(i):
        with np.errstate(all="ignore"):
            return f(i)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with ThreadPoolExecutor(THREADS) as ex:
            return list(ex.map(quiet, range(k)))


# ------------------------------------------------------------------ which samples, with which signs
def usable(chain, burn):
    """The chain without the walkers that have no finite probability in some step after the first `burn`. Such a walker has not moved
    since the start, where the likelihood is zero: what it holds are not samples."""
    if chain.lp is None:
        return chain
    good = np.isfinite(chain.lp[burn:]).all(0)
    if good.all():
        return chain
    if not good.any():
        raise ValueError("no walker has a finite likelihood in all of the steps kept")
    part = {n: None if getattr(chain, n) is None else np.asarray(getattr(chain, n))[:, good] for n in ("x", "lp", "ll", "prior")}
    return replace(chain, **part, left_out=int((~good).sum()))


def align(x, groups, ref, scale):
    """Flips all the widths of a level together where that brings them closer to ref: the cross sections do not change."""
    out = np.array(x, float)
    clip = lambda a: np.clip(a, -5, 5)
    with np.errstate(all="ignore"):
        for g in groups:
            d = np.nansum(clip(out[..., g] / scale[g]) * clip(ref[g] / scale[g]), -1)
            out[..., g] *= np.where(d < 0, -1.0, 1.0)[..., None]
    return out


def reference(chain):
    """(ref, scale) for align: the best sample, and the usual size of each parameter."""
    flat = np.asarray(chain.x).reshape(-1, chain.x.shape[2])
    b = best(chain)
    scale = np.nanmedian(np.abs(flat[:: max(1, len(flat) // 20000)]), 0)
    return (flat[0] if b is None else b["values"]), np.where(scale > 0, scale, 1.0)


def select(chain, params, burn, signs, ref=None):
    """The samples after the first `burn` steps. signs: "size" (|width|), "aligned" or "stored"."""
    n = len(chain.x)
    if not 0 <= burn <= n - FEWEST:
        raise ValueError(f"the steps to leave out must be from 0 to {max(0, n - FEWEST)}: the chain has {n}")
    x = np.array(chain.x[burn:], float)
    if signs == "size":
        i = [j for j, p in enumerate(params) if p.kind in SIGNED]
        x[..., i] = np.abs(x[..., i])
    elif signs == "aligned":
        x = align(x, level_groups(params), *(ref or reference(chain)))
    elif signs != "stored":
        raise ValueError(f"unknown choice of signs {signs!r}")
    return x


def best(chain):
    """The sample with the highest probability, or None without a likelihood."""
    if chain.lp is None or not np.isfinite(chain.lp).any():
        return None
    t, w = np.unravel_index(np.argmax(np.where(np.isfinite(chain.lp), chain.lp, -np.inf)), chain.lp.shape)
    ll = None if chain.ll is None else float(chain.ll[t, w])
    return dict(step=int(chain.steps[t]), walker=int(w), lp=float(chain.lp[t, w]), ll=ll, chi2=None if ll is None else -2 * ll,
                values=np.array(chain.x[t, w], float))


# ------------------------------------------------------------------ has it converged?
def tau(x):
    """Integrated autocorrelation time of one parameter (steps, walkers), as emcee works it out (window of 5 tau). Its walkers
    move together, so ArviZ's effective sample size, made for independent chains, can be too good."""
    n = len(x)
    m = 2 ** math.ceil(math.log2(2 * n))
    f = np.fft.rfft(x - x.mean(0), m, axis=0)
    a = np.fft.irfft(f * f.conj(), m, axis=0)[:n]
    moving = a[0] > 0
    if not moving.any():
        return float("nan")
    t = 2 * np.cumsum((a[:, moving] / a[0, moving]).mean(1)) - 1
    past = np.arange(n) >= 5 * t
    return float(t[np.argmax(past)] if past.any() else t[-1])


def drift(lp):
    """How far the median log probability moves between the last two quarters, in standard deviations of the two together."""
    q = len(lp) // 4
    a, b = lp[2 * q:3 * q], lp[3 * q:]
    a, b = a[np.isfinite(a)], b[np.isfinite(b)]
    if not len(a) or not len(b):
        return float("nan")
    move, spread = abs(np.median(b) - np.median(a)), np.std(np.concatenate([a, b]))
    return 0.0 if move == 0 else float(move / spread)


def suggest_burn(lp):
    """The shortest cut (10 to 50 % of the steps) after which the log probability no longer drifts; half if none does."""
    for tenths in range(1, 6):
        n = len(lp) * tenths // 10
        if level_of("drift", drift(lp[n:])) == OK:
            return n
    return len(lp) // 2


def acceptance(x):
    """Share of the steps in which each walker moved."""
    return (np.diff(x, axis=0) != 0).any(-1).mean(0)


def statistics(x):
    """R-hat, effective sample size (bulk and tail) and autocorrelation time of each parameter."""
    c, k = np.moveaxis(x, 1, 0), x.shape[2]
    rhat = _each(lambda i: float(az.rhat(c[:, :, i], chain_axis=0, draw_axis=1)), k)
    bulk = _each(lambda i: float(az.ess(c[:, :, i], chain_axis=0, draw_axis=1, method="bulk")), k)
    tail = _each(lambda i: float(az.ess(c[:, :, i], chain_axis=0, draw_axis=1, method="tail", prob=(0.05, 0.95))), k)
    return dict(rhat=rhat, bulk=bulk, tail=tail, tau=_each(lambda i: tau(x[:, :, i]), k))


def _names(params, which, most=3):
    t = [params[i].label for i in which]
    return ", ".join(t[:most]) + (f" and {len(t) - most} more" if len(t) > most else "")


def _count(n, one, many):
    return f"{n} {one if n == 1 else many}"


def surely_bad(chain, burn):
    """True if a check of `diagnose` that takes no time already says "Do not use yet"."""
    if chain.kind == "samples":
        return False
    n, nw, k = chain.x[burn:].shape
    return (level_of("walkers", nw / k) == BAD or level_of("drift", drift(np.asarray(chain.lp[burn:]))) == BAD
            or level_of("accepted", float(acceptance(np.asarray(chain.x[burn:])).mean()), k) == BAD)


def diagnose(chain, params, burn, signs):
    """Can this chain be used? verdict (the worst check), checks, advice, and the statistics of each parameter."""
    if chain.kind == "samples":
        return dict(verdict=None, advice=[], rhat=None, bulk=None, tail=None, tau=None, accepted=None, acceptance=None, checks=[
            dict(key="none", level=CARE, value=None, text="This file holds samples only, without steps, walkers or likelihood, "
                                                          "so convergence cannot be checked here.")])
    x = select(chain, params, burn, signs)
    n, nw, k = x.shape
    st = statistics(x)
    moved = acceptance(np.asarray(chain.x[burn:]))
    checks = []

    def check(key, value, text):
        checks.append(dict(key=key, level=level_of(key, value, k), value=None if value is None or not math.isfinite(value) else float(value), text=text))

    text = f"{_count(nw, 'walker', 'walkers')} for {_count(k, 'parameter', 'parameters')}"
    if nw <= k:
        text += f": they can reach only {nw - 1} of {k} directions, so this chain can never give the posterior, however long it runs."
    elif nw < 2 * k:
        text += f". AZURE2's manual advises at least twice as many as parameters ({2 * k})."
    else:
        text += ", at least twice as many."
    check("walkers", nw / k, text)

    d = drift(np.asarray(chain.lp[burn:]))
    how = ("The log probability no longer changes" if level_of("drift", d) == OK else "The log probability is still changing")
    check("drift", d, f"{how}: its median moves by {d:.2f} times its spread between the last two quarters.")

    long = np.array(st["tau"])
    worst = float(np.nanmax(long)) if np.isfinite(long).any() else float("nan")
    check("length", n / worst if worst > 0 else None,
          f"The {n} steps kept are {_round(n / worst)} autocorrelation times long (50 or more advised)." if worst > 0
          else "The autocorrelation time cannot be worked out: nothing moves.")

    share = float(moved.mean())
    check("accepted", share, f"{100 * share:.0f} % of the moves were accepted. On a simple posterior with {_count(k, 'parameter', 'parameters')} "
                             f"this sampler accepts about {100 * ideal_acceptance(k):.0f} %.")

    r = np.array(st["rhat"])
    dead = np.flatnonzero(~np.isfinite(r))
    if len(dead):
        check("rhat", None, f"{_names(params, dead)}: no R-hat, because the samples do not change or are not numbers.")
    else:
        over = np.flatnonzero(r > 1.01)
        check("rhat", float(r.max()), f"The largest R-hat is {r.max():.3g}" + (
            f"; it is above 1.01 for {len(over)} of {k} parameters." if len(over) else ": the walkers agree with each other."))
    e = np.minimum(st["bulk"], st["tail"])
    low = int(np.nanargmin(e)) if np.isfinite(e).any() else 0
    check("ess", float(e[low]), f"The smallest effective sample size is {_round(e[low])}, for {params[low].label} (400 or more advised).")

    still, lost = int((moved == 0).sum()), chain.left_out
    text = f"{still} of {nw + lost} walkers never {'moves' if still == 1 else 'move'}." if still else "Every walker moves."
    if lost:
        text = (f"{text} " if still else "") + (f"{lost} of {nw + lost} walkers {'has' if lost == 1 else 'have'} no finite likelihood in some of the "
                                                f"steps kept and {'is' if lost == 1 else 'are'} left out of everything.")
    check("stuck", (still + lost) / (nw + lost), text)

    level = {c["key"]: c["level"] for c in checks}
    advice = []
    if level["walkers"] == BAD:
        advice.append(f"Use at least {2 * k} walkers for {_count(k, 'parameter', 'parameters')}. More steps cannot repair this chain.")
    else:
        if level["walkers"] == CARE:
            advice.append(f"Use at least {2 * k} walkers for {_count(k, 'parameter', 'parameters')}.")
        if level["length"] != OK and worst > 0:
            advice.append(f"Run about {math.ceil(50 * worst / n)} times longer.")
    if level["drift"] != OK:
        advice.append("Start the next run from the best sample of this chain, with a small spread, or leave out more steps.")
    if level["accepted"] != OK and share < ideal_acceptance(k):
        advice.append("Few moves are accepted. Fix the parameters that the data do not determine, or give them priors.")
    if level["stuck"] != OK:
        advice.append("A walker that never moves often started where the likelihood is zero: use a smaller spread at the start.")
    checks.sort(key=lambda c: _WORST[c["level"]])
    return dict(verdict=VERDICTS[checks[0]["level"]], checks=checks, advice=advice, accepted=share, acceptance=moved.tolist(), **st)


def _round(v):
    return "–" if not math.isfinite(v) else f"{v:.0f}" if v >= 10 else f"{v:.2g}"


# ------------------------------------------------------------------ what the samples say about each parameter
def intervals(v, tails="equal"):
    """median, mean, sd and the 68 and 95 % intervals of samples of any shape. tails: "equal" or "shortest"."""
    if tails not in ("equal", "shortest"):
        raise ValueError(f"unknown choice of tails {tails!r}")
    v = np.asarray(v, float).ravel()
    v = v[np.isfinite(v)]
    if not len(v):
        return dict.fromkeys(("median", "mean", "sd", "lo68", "hi68", "lo95", "hi95"))
    lo95, lo68, mid, hi68, hi95 = np.quantile(v, (0.025, 0.16, 0.5, 0.84, 0.975))
    if tails == "shortest" and len(v) > 1:
        lo68, hi68 = az.hdi(v, prob=0.68)
        lo95, hi95 = az.hdi(v, prob=0.95)
    return {k: float(x) for k, x in dict(median=mid, mean=v.mean(), sd=v.std(ddof=1) if len(v) > 1 else 0.0, lo68=lo68, hi68=hi68,
                                         lo95=lo95, hi95=hi95).items()}


def reaches_zero(v):
    """True if a width is compatible with zero: the density of its size is higher at zero than at its own 95 % limit. For a
    Gaussian that is when its centre is less than two standard deviations from zero. The signs are not asked: they are not
    fixed by the data, and a width with two solutions of opposite sign is not zero."""
    s = np.abs(v[np.isfinite(v)])
    if not len(s):
        return False
    mid, a, b = np.quantile(s, (0.5, 0.94, 0.96))
    near = 0.02 * mid
    return bool(mid == 0 or (b > a and (s < near).mean() / near > 0.02 / (b - a)))


def summary(chain, params, burn, signs, tails="equal", stats=None):
    """One dict for each parameter: index, label, tex, unit, the values of `intervals`, upper95 (a 95 % limit on the size, only
    for a width that reaches_zero), mcse (the Monte Carlo
    error of the median), rhat, bulk and tail. stats: what diagnose() gave for the same samples, so it is not worked out twice."""
    x = select(chain, params, burn, signs)
    k, walkers = x.shape[2], chain.kind != "samples"
    st = (stats or statistics(x)) if walkers else {}
    c = np.moveaxis(x, 1, 0)

    def one(i):
        p, v = params[i], x[:, :, i]
        return dict(index=i, kind=p.kind, label=p.label, tex=p.tex, unit=p.unit, **intervals(v, tails),
                    upper95=float(np.nanquantile(np.abs(v), 0.95)) if p.kind in SIGNED and reaches_zero(v) else None,
                    mcse=float(az.mcse(c[:, :, i], chain_axis=0, draw_axis=1, method="median")) if walkers else None,
                    **{key: (st[key][i] if st.get(key) else None) for key in ("rhat", "bulk", "tail")})
    return _each(one, k)


def _energy(chain, params, burn, p):
    """Energy of the level of p: the median of its samples if it was varied."""
    return next((float(np.median(chain.x[burn:, :, i])) for i, q in enumerate(params) if q.kind == "energy" and q.level == p.level), p.E)


def _wigner(l, energy, pair, formal):
    """The Wigner limit in the unit of the samples: of the observed width (eV), or of the reduced-width amplitude (MeV^1/2)."""
    if pair["gamma"]:
        return None
    if formal:
        return math.sqrt(physics.wigner_limit(pair["m1"], pair["m2"], pair["radius"]))
    w = physics.observed_wigner(l, energy - pair["threshold"], pair["m1"], pair["m2"], pair["z1"] * pair["z2"], pair["radius"])
    return None if w is None else 1e6 * w["GammaW_obs"]


def wigner_limits(chain, params, burn, run, decked):
    """{column: Wigner limit} in the unit of the samples, for the channels that have one; {} without the deck of the chain."""
    if not decked:
        return {}
    out = {i: _wigner(p.l, _energy(chain, params, burn, p), run.pair_info(p.pair), p.kind == "amplitude")
           for i, p in enumerate(params) if p.kind in ("width", "amplitude") and p.l is not None}
    return {i: v for i, v in out.items() if v is not None}


def derived(chain, params, burn, run=None, decked=None, fixed=None, notes=None):
    """What follows from the widths, sample by sample, so that their correlations count. A generator of dicts: kind ("total",
    "branching", "theta2", "theta2_sum"), level, index (the parameter, None for a fixed width or a sum), label, tex, unit, values
    (steps, walkers), above_1 (share of the samples above 1, for the Wigner factors).

    decked: chain_names.levels_of(...), the levels of the run's deck if it is the deck of this chain. fixed: chain_names.fixed_widths,
    {(level, channel): width or None}; without it those of the deck are taken. notes: a list that gets what could not be done."""
    notes = [] if notes is None else notes
    if fixed is None:
        own = {(p.level, p.channel) for p in params}
        fixed = {(n, m): ch.value for n, d in enumerate(decked or [], 1) for m, ch in enumerate(d["channels"], 1) if ch.value and (n, m) not in own}
    size = np.abs(np.asarray(chain.x[burn:], float))
    levels = {}
    for i, p in enumerate(params):
        if p.level is not None and p.kind in ("width", "amplitude"):
            levels.setdefault(p.level, {})[p.channel] = i
    formal = any(p.kind == "amplitude" for p in params)
    if levels and not decked:
        notes.append("Without the deck of this chain the pairs are not known, nor which channels are closed: their number is an ANC, not a width. "
                     "So there are no total widths, branching ratios or Wigner factors.")
        return
    if formal:
        notes.append("This chain holds reduced-width amplitudes, so θ² = γ²/γ_W² is the formal one, and there are no total widths or branching ratios.")
    for n, own in sorted(levels.items()):
        first = params[next(iter(own.values()))]
        where, where_tex = first.label.split(", ")[0], first.tex.split(", ")[0]
        energy = _energy(chain, params, burn, first)
        parts = [(i, size[:, :, i], params[i].label, params[i].tex, m) for m, i in sorted(own.items())]
        if not formal:
            for m, ch in enumerate(decked[n - 1]["channels"], 1):
                pair = run.pair_info(ch.pair)
                if m not in own and (n, m) in fixed and (pair["gamma"] or energy > pair["threshold"]):          # below: an ANC
                    value = fixed[n, m] if fixed[n, m] is not None else ch.value                                # a gamma channel
                    text = f"{pair['short']}, ℓ = {ch.l}, s = {ch.s:g} (fixed)"
                    parts.append((None, np.full(size.shape[:2], abs(value)), f"{where}, {text}",
                                  f"{where_tex}, {pair_tex(pair['short'])}, $\\ell={ch.l}$, $s={ch.s:g}$ (fixed)", m))
        if not formal:
            total = sum(v for _, v, *_ in parts)
            yield dict(kind="total", level=n, index=None, label=f"{where}, total width", tex=f"{where_tex}, total width", unit="eV", values=total)
            if len(parts) > 1:
                with np.errstate(all="ignore"):
                    for i, v, label, tex, _ in parts:
                        yield dict(kind="branching", level=n, index=i, label=label, tex=tex, unit="", values=v / total)
        summed, count = 0.0, 0
        for i, v, label, tex, m in parts:
            ch = decked[n - 1]["channels"][m - 1]
            pair = run.pair_info(ch.pair)
            limit = _wigner(ch.l, energy, pair, formal)
            if limit is None:
                continue
            t = (v / limit) ** 2 if formal else v / limit
            summed, count = summed + t, count + 1
            yield dict(kind="theta2", level=n, index=i, label=label, tex=tex, unit="", values=t, above_1=float((t > 1).mean()))
        if formal and any(level == n for level, _ in fixed):
            notes.append(f"Level {n} ({where}) also has fixed amplitudes: they are not in its sum of θ².")
        if count:
            yield dict(kind="theta2_sum", level=n, index=None, label=f"{where}, sum over its channels", tex=f"{where_tex}, sum over its channels",
                       unit="", values=summed, above_1=float((summed > 1).mean()))


# ------------------------------------------------------------------ priors
def prior_of(chain, params, block, deck):
    """The Gaussian priors of the parameters: dict(state "none", "known" or "unknown", text, gauss {index: (mean, std)}).
    block: chain_names.read_mcmc_block of the deck. The deck may have been edited since, so its priors count only if they give
    the log prior that is written in the chain.

    AZURE2 (AZURECalcMCMC::BuildAutoPriors) takes the priors of energies and widths from the deck, where its window writes them in the
    order of the columns, and those of norms and energy shifts always from the data: the nominal value and its error."""
    if chain.prior is None:
        return dict(state="unknown", text="This file has no log prior, so it is not known whether priors were used.", gauss={})
    lp = np.asarray(chain.prior, float).ravel()
    if not lp[np.isfinite(lp)].any():
        return dict(state="none", text="No priors were used: the log prior is 0 everywhere.", gauss={})
    if deck is None:
        return dict(state="unknown", text="Priors were used, but only the deck of this chain says which. Choose it under File.", gauss={})
    gauss, segs = {}, {g.index: g for g in deck.data_segments}
    for i, p in enumerate(params):
        mean = std = 0.0
        if p.segment is not None:
            if p.segment in segs:
                g = segs[p.segment]
                mean, std = (g.norm, g.norm / 100 * g.norm_error) if p.kind == "norm" else (g.eshift, g.eshift_error)
        elif block and i < len(block["priors"]):
            _, _, mean, std, used = block["priors"][i]
            std = std if used else 0.0
        if std > 0:
            gauss[i] = (mean, std)
    at = np.flatnonzero(np.isfinite(lp))
    at = at[np.linspace(0, len(at) - 1, min(100, len(at))).astype(int)]
    x = np.asarray(chain.x).reshape(-1, chain.x.shape[2])[at].astype(float)
    mine = sum((-0.5 * ((x[:, i] - m) / s) ** 2 - math.log(s * math.sqrt(2 * math.pi)) for i, (m, s) in gauss.items()), np.zeros(len(at)))
    if not np.allclose(mine, lp[at], rtol=1e-6, atol=1e-6):
        return dict(state="unknown", text="The priors in the deck do not reproduce the log prior of this chain, so they are not drawn.", gauss={})
    return dict(state="known", gauss=gauss, text=f"Gaussian priors on {len(gauss)} of {_count(len(params), 'parameter', 'parameters')}, from the deck. "
                                                 "They reproduce the log prior of the chain.")


def sensitivity(x, log_prior):
    """How far each posterior follows the prior (ArviZ's power-scaling test): above 0.05, making the prior a little stronger or
    weaker moves it visibly. x: (steps, walkers, parameters), log_prior: (steps, walkers)."""
    low, up = 0.8, 1.25
    lp = np.where(np.isfinite(log_prior), log_prior, -1e300).T
    w = [np.exp(az.power_scale_lw(lp, alpha=a, axis=(-2, -1), prob=(0.05, 0.95))[0]) for a in (low, up)]
    c = np.moveaxis(np.asarray(x, float), 1, 0)
    return _each(lambda i: float(az.power_scale_sense(c[:, :, i], w[0], w[1], low, up, chain_axis=0, draw_axis=1)), c.shape[2])


# ------------------------------------------------------------------ correlations
MATRICES = ("correlation", "rank", "covariance")


def matrix(x, how):
    """The (parameters, parameters) matrix of samples of any shape (..., parameters). A parameter that never changes has no
    correlation: its row is nan."""
    if how not in MATRICES:
        raise ValueError(f"unknown matrix {how!r}")
    v = np.asarray(x, float).reshape(-1, np.shape(x)[-1])
    v = v[np.isfinite(v).all(1)]
    if len(v) < 2:
        raise ValueError("there are not enough samples for a correlation")
    still = np.ptp(v, axis=0) == 0
    if how == "rank":
        from scipy.stats import rankdata
        v = rankdata(v, axis=0)
    v = v - v.mean(0)
    c = v.T @ v / (len(v) - 1)
    if how == "covariance":
        return c
    s = np.sqrt(np.diag(c))
    s[still] = np.nan
    m = np.clip(c / np.outer(s, s), -1, 1)
    np.fill_diagonal(m, np.where(still, np.nan, 1.0))
    return m


def strongest(m, n=20):
    """The n pairs with the largest correlation: [(i, j, r)] with i < j."""
    i, j = np.triu_indices(len(m), 1)
    r = m[i, j]
    at = np.argsort(-np.nan_to_num(np.abs(r), nan=-1.0), kind="stable")
    return [(int(i[q]), int(j[q]), float(r[q])) for q in at if np.isfinite(r[q])][:n]


def order(m):
    """The rows by their largest correlation with another parameter, the strongest first."""
    a = np.abs(np.where(np.eye(len(m), dtype=bool), np.nan, m))
    return [int(i) for i in np.argsort(-np.where(np.isfinite(a), a, -1.0).max(1), kind="stable")]


# ------------------------------------------------------------------ comparisons
SAME_STATE = 0.1             # MeV: the energy of an excited state can differ by this between two decks


def same_pairs(run_a, run_b):
    """{pair of run a: pair of run b} with the same two nuclei in the same state, found by charge, mass and excitation energy. Neither
    the number of a pair nor a name like a1 (the first excited state that the deck has) means the same in two decks."""
    def nuclei(p):
        return p.is_gamma, *((p.z2, round(p.m2)) if p.is_gamma else sorted([(p.z1, round(p.m1)), (p.z2, round(p.m2))]))
    near = sorted((abs(p.e2 - q.e2), i, j) for i, p in run_a.deck.pairs.items() for j, q in run_b.deck.pairs.items()
                  if nuclei(p) == nuclei(q) and abs(p.e2 - q.e2) <= SAME_STATE)
    out = {}
    for _, i, j in near:
        if i not in out and j not in out.values():
            out[i] = j
    return out


def same_sets(run_a, run_b):
    """{number of a data set of run a: number in run b} of the same file, pairs and angles. A file can have several lines, one for each
    range of energies: these are the same only if both decks have as many."""
    pairs = same_pairs(run_a, run_b)

    def lines(run, to):
        out = {}
        for g in sorted(run.deck.data_segments, key=lambda g: (g.emin, g.emax)):
            out.setdefault((os.path.basename(g.raw_path), to(g.entrance), to(g.exit), g.amin, g.amax, g.isdiff), []).append(g.index)
        return out
    a, b = lines(run_a, lambda k: pairs.get(k) if k in run_a.deck.pairs else k), lines(run_b, lambda k: k)
    return {i: j for k, v in a.items() if len(v) == len(b.get(k, ())) for i, j in zip(v, b[k])}


def match_params(a, b, pairs=None, same_model=True, sets=None):
    """[(column of a, column of b)]: the same quantity in two chains. With full names: the same J^pi, the closest energy, and the same
    pair, l and s. pairs: same_pairs of their decks, or None if they have one deck. same_model: whether all their levels and channels
    agree (chain_names.model_of). Only then do the numbers of levels and channels mean the same, so only then do columns without full
    names match. Other columns match only by a name that was typed. Norms and energy shifts belong to a data set: sets is same_sets of
    the decks, and without it (None) their numbers count, in one model."""
    to = lambda k: k if pairs is None or k is None else pairs.get(k, -1)
    own = lambda n: sets.get(n) if sets is not None else n if same_model else None
    out = [(i, j) for i, p in enumerate(a) for j, q in enumerate(b) if p.segment is not None and p.kind == q.kind and q.segment == own(p.segment)]
    mine, theirs = ([(i, p) for i, p in enumerate(v) if p.segment is None] for v in (a, b))
    if same_model and not any(p.kind == "unknown" for _, p in mine) and [(p.kind, p.label, to(p.pair)) for _, p in mine] == [(p.kind, p.label, p.pair) for _, p in theirs]:
        return sorted(out + [(i, j) for (i, _), (j, _) in zip(mine, theirs)])
    for i, p in enumerate(a):
        for j, q in enumerate(b):
            if p.kind == q.kind == "unknown" and p.label == q.label and not re.fullmatch(r"param\d+", p.label):
                out.append((i, j))
            if same_model and p.kind == q.kind and p.level is not None and p.J is None and q.J is None and (p.level, p.channel) == (q.level, q.channel):
                out.append((i, j))
    levels = [{p.level: dict(n=p.level, J=p.J, pi=p.pi, E=p.E) for p in v if p.J is not None and p.level is not None} for v in (a, b)]
    for x, y in pair_levels(*(list(v.values()) for v in levels)):
        if x and y:
            theirs = {(q.kind, q.pair, q.l, q.s): j for j, q in enumerate(b) if q.J is not None and q.level == y["n"]}
            mine = {i: (p.kind, to(p.pair), p.l, p.s) for i, p in enumerate(a) if p.J is not None and p.level == x["n"]}
            out += [(i, theirs[k]) for i, k in mine.items() if k in theirs]
    return sorted(out)


def two_chains(xa, xb, pairs):
    """For each pair of columns: shift (difference of the medians in units of the mean half width of the 68 % intervals) and the
    R-hat of the walkers of both chains together. Above 1.01 they do not show the same posterior."""
    n, out = min(len(xa), len(xb)), []
    for i, j in pairs:
        a, b = xa[..., i], xb[..., j]
        (la, ma, ha), (lb, mb, hb) = (np.quantile(v[np.isfinite(v)], (0.16, 0.5, 0.84)) for v in (a, b))
        half = 0.25 * (ha - la + hb - lb)
        both = np.concatenate([a[-n:], b[-n:]], axis=1).T
        out.append(dict(a=i, b=j, shift=float((ma - mb) / half) if half > 0 else None,
                        rhat=_number(az.rhat(both, chain_axis=0, draw_axis=1)) if np.ptp(both) > 0 else None))
    return out


def _number(v):
    return float(v) if np.isfinite(v) else None


def scores(chain, burn, k, n_points):
    """Approximate measures of a model, or None without a likelihood. chi2 of the best sample; AIC and BIC from it; DIC is the mean
    chi2 of the samples plus p_v, half its variance: the number of parameters that the data hold."""
    if chain.ll is None or not np.isfinite(chain.ll).any():
        return None
    best2 = -2 * float(np.max(chain.ll[np.isfinite(chain.ll)]))
    d = -2 * np.asarray(chain.ll[burn:], float)
    d = d[np.isfinite(d)]
    p_v = 0.5 * float(np.var(d)) if len(d) else None
    return dict(chi2=best2, k=k, n=n_points, aic=best2 + 2 * k, bic=best2 + k * math.log(n_points) if n_points else None,
                dic=float(np.mean(d)) + p_v if len(d) else None, p_v=p_v)


LEFT_OVER = 3600             # s: AZURE2 writes all its output files together, so one this much older is from another calculation


def left_over(run):
    """The data sets whose output was not written by the last calculation, though the file of an earlier one is still there.
    AZURE2 only warns of a data file that it cannot read, and goes on without it."""
    segs, when = run.segments()[0], {}
    for s in segs:
        f = outputs.output_file(run.output_dir, s["entrance"], -1 if s["isdiff"] == 3 else s["exit"])
        when[s["entrance"], s["exit"], s["isdiff"] == 3] = os.path.getmtime(f) if os.path.exists(f) else None
    newest = max((t for t in when.values() if t is not None), default=0)
    old = {k for k, t in when.items() if t is not None and t < newest - LEFT_OVER}
    return [s for s in segs if (s["entrance"], s["exit"], s["isdiff"] == 3) in old]


def left_over_note(run):
    old = left_over(run)
    lost = list(dict.fromkeys(s["file"] for s in old or run.segments()[0] if not os.path.exists(s["path"])))
    if not old:
        return lost and (f"The deck names {', '.join(lost)}, which {'is' if len(lost) == 1 else 'are'} not there now. AZURE2 leaves out a data file that "
                         "it cannot find and only warns, so check that the calculation used it.") or None
    names = list(dict.fromkeys(s["channel"] for s in old))
    return (f"The last calculation in this folder wrote no output for {', '.join(names)} ({len(old)} data set{'s' * (len(old) > 1)}), so these data were most "
            f"likely not used." + (f" The deck names {', '.join(lost)}, which {'is' if len(lost) == 1 else 'are'} not there." if lost else ""))


def _used(run):
    segs, old = run.segments()[0], [(s["file"], s["entrance"], s["exit"], s["angle"]) for s in left_over(run)]
    return [s for s in segs if (s["file"], s["entrance"], s["exit"], s["angle"]) not in old]


def points(run):
    """Number of data points of the last calculation of a run, or None if the output of one of its data sets is missing."""
    n = [s["n"] for s in _used(run)]
    return None if None in n else sum(n) or None


def same_data(run_a, run_b):
    """Whether two runs were fitted to the same data sets with the same number of points. False if that is not known."""
    if run_a is None or run_b is None or points(run_a) is None or points(run_b) is None:
        return False
    pairs = same_pairs(run_a, run_b)               # the number of a pair is only the place it has in its own deck
    key = [sorted((str(s["file"]), str(to(s["entrance"])), str(to(s["exit"])), str(s["angle"]), str(s["isdiff"]), s["n"]) for s in _used(r))
           for r, to in ((run_a, lambda k: pairs.get(k, f"{k} of the first") if k in run_a.deck.pairs else k), (run_b, lambda k: k))]
    return bool(key[0]) and key[0] == key[1]


# ------------------------------------------------------------------ the normal fit
FORMULA = 1e-3               # the app's width must agree this well with the one that AZURE2 printed


def _observed(run, channels, g, E):
    """physics.observed for the channels of a level of parameters.out, with the amplitudes g."""
    factors = []
    for c, v in zip(channels, g):
        q = run.pair_info(c["R"]) if v and c["kind"] != "gamma" else None
        factors.append(q and physics.level_factor(c["l"], E - q["threshold"], q["m1"], q["m2"], q["z1"] * q["z2"], q["radius"]))
    return physics.observed(factors, g)


def _reproduces(run, level):
    """Whether the formula gives the widths and ANCs that AZURE2 printed for this level, from the amplitudes printed beside them."""
    mine, _ = _observed(run, level["channels"], [c["g_int"] or 0.0 for c in level["channels"]], level["E"])
    theirs = [c["anc"] if c["width"] is None else 1e6 * c["width"] for c in level["channels"]]
    checks = [abs(abs(m) - abs(t)) <= (FORMULA + 1e-6 / abs(c["g_int"])) * abs(t)               # g has six decimals, and a width no sign
              for m, t, c in zip(mine, theirs, level["channels"]) if np.isfinite(m) and t and c["g_int"]]
    return bool(checks) and all(checks)


def _fit_covariance(run, params, at):
    """(matrix or None, row of each column, why there is none). AZURE2 writes covariance.dat (of the amplitudes and energies, already
    multiplied by the reduced chi2 if that is above 1) only when a fit also calculates the uncertainty band. at: _places."""
    free = [i for i, p in enumerate(params) if p.kind in ("energy", *SIGNED)]
    file = run.path("covariance.dat")
    if not os.path.isfile(file):
        return None, {}, "The run has no covariance.dat, which AZURE2 writes only when a fit also calculates the uncertainty band."
    sav = run.path("param.sav")
    if os.path.isfile(sav) and os.path.getmtime(file) < os.path.getmtime(sav) - 60:
        return None, {}, "covariance.dat is older than param.sav, so it belongs to another fit."
    try:
        m = np.loadtxt(file, ndmin=2)
    except (OSError, ValueError):
        return None, {}, "covariance.dat cannot be read."
    if m.shape != (len(free), len(free)):
        return None, {}, f"covariance.dat has {m.shape[0]} rows, but the chain has {len(free)} free widths and energies."
    if any(i not in at for i in free):
        return None, {}, "The fit does not have all the parameters of the chain, so the rows of covariance.dat are not known."
    rows = {i: r for r, i in enumerate(sorted(free, key=lambda i: (at[i][0], at[i][1] or 0)))}
    error = {n: abs(e) for n, _, e in outputs.read_paramfile(sav)} if os.path.isfile(sav) else {}       # beside each value: 0 for a fixed one
    if any(error.values()):
        e = np.array([error.get(f"energy_{at[i][0]}" if at[i][1] is None else "width_%d_%d" % at[i], 0.0) for i in rows])
        with np.errstate(all="ignore"):
            ratio = np.sqrt(np.diag(m)[list(rows.values())]) / e                                        # one number, sqrt(chi2/N) or 1
        if not (np.isfinite(ratio).all() and ratio.max() <= 1.5 * ratio.min()):
            return None, {}, "covariance.dat does not go with the errors in param.sav: the fit varied other parameters than the chain."
    return m, rows, ""


def _structure(rows):
    """The names of the levels and channels in a parameter file of AZURE2."""
    return {n for n, *_ in rows if re.fullmatch(r"energy_\d+|width_\d+_\d+", n)}


def _places(run, printed, params, energy, chain_run, notes):
    """{column: (level, channel or None)} of the fit that is the same quantity. With full names it is found by J^pi, energy, pair, l and s,
    which parameters.out prints; without them only by its number. energy: {level: energy in the fit}."""
    at = {}
    if any(p.J is not None for p in params):
        pairs = None if chain_run in (None, run) else same_pairs(chain_run, run)
        to = lambda k: k if pairs is None else pairs.get(k, -1)
        mine = {p.level: dict(n=p.level, J=p.J, pi=p.pi, E=p.E) for p in params if p.J is not None}
        theirs = [dict(n=n, J=v["J"], pi=v["pi"], E=energy[n]) for n, v in printed.items()]
        for x, y in pair_levels(list(mine.values()), theirs):
            if x and y:
                name = lambda c: (c["R"], int(re.sub(r"\D", "", c["mult"])) if c["kind"] == "gamma" else c["l"], c["s"])
                have = {name(c): m for m, c in enumerate(printed[y["n"]]["channels"], 1)}
                for i, p in enumerate(params):
                    if p.level == x["n"]:
                        m = None if p.kind == "energy" else have.get((to(p.pair), p.l, p.s))
                        if m or p.kind == "energy":
                            at[i] = (y["n"], m)
    else:
        for i, p in enumerate(params):
            if p.level in printed and abs(energy[p.level] - p.E) <= SAME_LEVEL and (p.channel or 1) <= len(printed[p.level]["channels"]):
                at[i] = (p.level, p.channel)
        if at:
            notes.append("The deck of the chain is not known, so the fit is set beside it by the number of each level and channel only.")
    return at


def fit_values(run, params, notes=None, source=None, chain_run=None):
    """{column: dict(value, error or None, note)}: what the normal fit of this run gives for the parameters of the chain, in their
    units. The values are those of param.sav: AZURE2's sampler writes its own over parameters.out. A width follows from its amplitude
    by the app's formula, if that reproduces the widths that AZURE2 printed for the level; otherwise the printed width is taken, if it
    belongs to the same amplitudes. Columns whose value is not known are left out; notes takes the reason if there is none at all.
    source: the param.mcmc of the chain (a path, or Chain.param) and chain_run: the run with its deck, if the chain is not of this run."""
    notes = [] if notes is None else notes
    try:
        run.deck
    except (OSError, ValueError):
        notes.append(f"The deck of {run.label} cannot be read, and its fit means nothing without it.")
        return {}
    printed = {lev["index"] + 1: lev for lev in run.levels() or []}              # those without an energy are left out, and keep their number
    file, source = run.path("param.sav"), run.path("param.mcmc") if source is None else source
    sav = {n: v for n, v, _ in outputs.read_paramfile(file)} if os.path.isfile(file) else None
    if not printed:
        notes.append("This run has no result of a normal fit.")
        return {}
    ours = _structure(outputs.read_paramfile(source) if isinstance(source, str) else source) if has_rows(source) else None
    fit = _structure((n,) for n in sav) if sav is not None else \
        {f"energy_{n}" for n in printed} | {f"width_{n}_{m}" for n, v in printed.items() for m in range(1, len(v["channels"]) + 1)}
    if ours is not None and ours != fit:
        count = [sum(n.startswith("energy") for n in v) for v in (fit, ours)]
        notes.append(f"The fit in this folder has other levels or channels than the chain ({count[0]} levels against {count[1]}), so it is of another model.")
        return {}
    energy = {n: v["E"] if sav is None else sav.get(f"energy_{n}", v["E"]) for n, v in printed.items()}
    if any(abs(energy[n] - v["E"]) > SAME_LEVEL for n, v in printed.items()):
        notes.append("param.sav and parameters.out of this run have their levels at other energies, so they are not of one model.")
        return {}
    at = _places(run, printed, params, energy, chain_run, notes)
    if not at and not any(p.segment is not None for p in params):
        notes.append("The fit has none of the levels and channels of this chain.")
    cov, rows, why = _fit_covariance(run, params, at)
    try:
        with open(run.path("parameters.out"), encoding="utf-8", errors="replace") as f:
            moved = any(int(n) for n in re.findall(r"ITERATIONS =\s*(\d+)", f.read()))      # the printed amplitudes have another boundary condition
    except OSError:
        moved = False
    sets = None if chain_run in (None, run) else same_sets(chain_run, run)
    out, known = {}, {}
    sigma = lambda i: math.sqrt(cov[rows[i], rows[i]]) if cov is not None and cov[rows[i], rows[i]] > 0 else None

    def level(n):
        """(amplitudes, derivatives, widths, whether the formula holds, whether parameters.out is of this fit)"""
        lev = printed[n]
        g = [c["g_int"] for c in lev["channels"]] if sav is None else [sav.get(f"width_{n}_{m}") for m in range(1, len(lev["channels"]) + 1)]
        if any(v is None for v in g):
            return None
        mine = all(abs(v - c["g_int"]) <= 6e-7 + 1e-6 * abs(v) for v, c in zip(g, lev["channels"]))
        holds = _reproduces(run, lev) and (mine or not moved)
        return (g, *(_observed(run, lev["channels"], g, energy[n]) if holds else (None, None)), holds, mine)

    for i, p in enumerate(params):
        if p.segment is not None:
            v = (sav or {}).get(f"segment_{p.segment if sets is None else sets.get(p.segment)}_{'norm' if p.kind == 'norm' else 'energy_shift'}")
            if v is not None:
                out[i] = dict(value=v, error=None, note="covariance.dat does not hold norms and energy shifts.")
            continue
        if i not in at:
            continue
        n, m = at[i]
        if n not in known:
            known[n] = level(n)
        if known[n] is None:
            continue
        g, widths, slope, holds, mine = known[n]
        lev = printed[n]
        if p.kind != "energy" and not g[m - 1]:             # AZURE2 does not use a width of 0: it was not free in the fit
            continue
        if p.kind == "energy":
            out[i] = dict(value=energy[n], error=sigma(i), note=why)
        elif p.kind == "amplitude":
            out[i] = dict(value=g[m - 1], error=sigma(i), note=why)
        elif p.kind in ("width", "anc"):
            c = lev["channels"][m - 1]
            if (p.kind == "anc") != (c["kind"] == "bound"):           # the level lies on the other side of the threshold in the fit
                continue
            if holds and np.isfinite(widths[m - 1]):
                var = 0.0
                if cov is not None:
                    d = np.zeros(len(rows))
                    for j, q in enumerate(params):
                        if j in rows and at[j][0] == n:
                            if q.kind == "energy":
                                up, down = (_observed(run, lev["channels"], g, energy[n] + h)[0][m - 1] for h in (1e-4, -1e-4))
                                d[rows[j]] = (up - down) / 2e-4 if np.isfinite(up - down) else 0.0
                            else:
                                d[rows[j]] = slope[m - 1, at[j][1] - 1]
                    var = float(d @ cov @ d)
                out[i] = dict(value=float(widths[m - 1]), error=math.sqrt(var) if var > 0 else None, note=why)
            elif mine or sav is None:
                v = c["anc"] if p.kind == "anc" else None if c["width"] is None else 1e6 * c["width"]
                if v is not None:
                    out[i] = dict(value=math.copysign(v, g[m - 1]), error=None,
                                  note="No error: the app's formula does not give what AZURE2 printed for this level to 0.1 %.")
    for f in out.values():
        if f["error"] is not None and f["error"] > abs(f["value"]):
            f["note"] = "The error is larger than the value, so the covariance of the fit cannot be trusted here."
    return out
