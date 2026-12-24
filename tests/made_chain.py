"""Made-up MCMC chains with a known answer, written the way AZURE2 writes them."""
import os

import numpy as np

SEP = 1.9435
# the pairs of tests/test_any_system.py: p + 12C (threshold 1.9435 MeV) and alpha + 9B (9.496 MeV)
PAIRS = {1: "0.5 1 0 1 0 1.00783 12 1 6 {s} {s} 0 0 0 0 4.2 0 0 0".format(s=SEP),
         2: "0 1 1.5 -1 0 4.0026 9.01333 2 5 {s} 9.4960 0 0 0 0 5.1 0 0 0".format(s=SEP),
         3: "1 1 0.5 -1 0 0 13.0057 0 7 {s} 0 0 0 0 10 0 0 0 0".format(s=SEP)}          # gamma + 13N in its ground state
HBARC = 197.3269804


def stretch(logp, start, steps, rng, a=2.0):
    """AZURE2's sampler (affine-invariant stretch move, each half against the other). start: (walkers, k); logp: (n, k) -> (n,)."""
    x = np.array(start, float)
    n, k = x.shape
    lp = logp(x)
    half = [np.arange(n)[: n // 2], np.arange(n)[n // 2:]]
    xs, lps = np.empty((steps, n, k)), np.empty((steps, n))
    for t in range(steps):
        for own, other in (half, half[::-1]):
            z = ((a - 1) * rng.random(len(own)) + 1) ** 2 / a
            y = x[rng.choice(other, len(own))]
            y = y + z[:, None] * (x[own] - y)
            new = logp(y)
            ok = np.log(rng.random(len(own))) < (k - 1) * np.log(z) + new - lp[own]
            x[own[ok]], lp[own[ok]] = y[ok], new[ok]
        xs[t], lps[t] = x, lp
    return xs, lps


def gauss_chain(rng, mean, cov, walkers, steps, start_sigma=1.0, shift=0.0):
    """stretch() on a Gaussian: (x, log likelihood)."""
    mean, inv, root = np.asarray(mean, float), np.linalg.inv(cov), np.linalg.cholesky(cov)
    logp = lambda v: -0.5 * np.einsum("ij,jk,ik->i", v - mean, inv, v - mean)
    start = mean + shift + start_sigma * rng.normal(size=(walkers, len(mean))) @ root.T
    return stretch(logp, start, steps, rng)


def ar1(rng, rho, walkers, steps):
    """Independent walkers whose autocorrelation time is known exactly: (1 + rho) / (1 - rho)."""
    e = rng.normal(size=(steps, walkers))
    x = np.empty_like(e)
    x[0] = e[0] / np.sqrt(1 - rho ** 2)
    for t in range(1, steps):
        x[t] = rho * x[t - 1] + e[t]
    return x


def write_samples(path, x, ll, prior=None, first_step=0, append=False):
    n, w, k = x.shape
    prior = np.zeros((n, w)) if prior is None else np.asarray(prior, float)
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    num = lambda v: f"{v:.17e}" if np.isfinite(v) else str(v)
    with open(path, "a" if append else "w", encoding="utf-8", newline="\n") as f:
        if not append:
            f.write("step,walker,logprob,loglikelihood,logprior," + ",".join(f"param{i}" for i in range(k)) + "\n")
        for t in range(n):
            for j in range(w):
                f.write(",".join([str(t + first_step), str(j), *map(num, (ll[t, j] + prior[t, j], ll[t, j], prior[t, j], *x[t, j]))]) + "\n")


def _bound(l, e, m1, m2, zz, a):
    """(2 mu a / (hbar W)^2, shift) of a channel at the energy e < 0, by mpmath's own derivative of the Whittaker function."""
    import mpmath as mp
    from azplot import physics
    mu = physics.reduced_mass(m1, m2) * physics.AMU
    k, eta = mp.sqrt(-2 * mu * e) / physics.HBARC, zz * physics.ALPHA * mp.sqrt(-mu / (2 * e))
    W = lambda r: mp.whitw(-eta, l + 0.5, 2 * k * r)
    return float(2 * mu * a / physics.HBARC ** 2 / W(a) ** 2), float(a * mp.diff(W, a) / W(a))


def amplitudes(E, channels):
    """The reduced-width amplitudes (MeV^1/2) that AZURE2 makes of the widths (eV) or ANCs (fm^-1/2) of one level (CNuc::TransformIn,
    without external capture). If the denominator is below zero it warns and takes its size. channels: [(pair, l, width), ...]."""
    from azplot import physics
    per, den = [], 1.0
    for pair, l, width in channels:
        t = PAIRS[pair].split()
        m1, m2, zz, a = float(t[5]), float(t[6]), int(t[7]) * int(t[8]), float(t[15])
        e, P = E - float(t[10]) - float(t[4]), None
        if width == 0:
            per.append(0.0)
        elif m1 == 0:                                        # a photon
            per.append(abs(width) / 2e6 / (e / HBARC) ** (2 * l + 1))
        elif e > 0:
            P, S = physics.coulomb_PS(l, e, m1, m2, zz, a)[0], lambda v: physics.coulomb_PS(l, v, m1, m2, zz, a)[1]
            per.append(abs(width) / 2e6 / P)
        else:
            P, S = _bound(l, e, m1, m2, zz, a)[0], lambda v: _bound(l, v, m1, m2, zz, a)[1]
            per.append(width ** 2 / P)
        if P:
            den -= per[-1] * (S(e + 1e-4) - S(e - 1e-4)) / 2e-4
    return [float(np.sign(width) * np.sqrt(v / abs(den))) for v, (_, _, width) in zip(per, channels)]


def write_run(folder, x, ll, levels, *, prior=None, reduced=False, norms=(), shifts=None, mcmc=None, output="output", state=(-1, -1)):
    """A run of AZURE2's sampler: samples.mcmc, param.mcmc and the deck; (output folder, deck).

    levels: [(J, pi, E, level_fix, [(pair, s, l, channel_fix, width), ...]), ...]; a width of 0 is not used by AZURE2.
    norms: [(varied, norm, error in %), ...], one data segment each; None for a line that is switched off.
    shifts: {number of the data segment: (energy shift in MeV, its error, varied)}, 0 and not varied for the others.
    mcmc: dict(reduced, priors=[(name, value, mean, std, use)]). state: the (step, walker) that param.mcmc holds."""
    out = os.path.join(str(folder), output)
    write_samples(os.path.join(out, "samples.mcmc"), x, ll, prior)
    last, col = x[state], 0
    par, rows = [], []
    for n, (J, pi, E, fix, chans) in enumerate(levels, 1):
        free = not fix and any(E > (SEP, 9.496)[c[0] - 1] for c in chans if c[0] < 3)
        at = last[col] if free else E
        par.append((f"energy_{n}", at))
        col += free
        widths = []
        for pair, s, l, cfix, width in chans:
            varied = bool(width and not cfix)
            widths.append((pair, l, last[col] if varied else width))
            col += varied
            rows.append(f"{J} {pi} {E} {int(fix)} 1 {pair} {2 * s:g} {2 * l} {n} 1 {int(cfix)} {width} {PAIRS[pair]}")
        par += [(f"width_{n}_{m}", v) for m, v in enumerate([w[2] for w in widths] if reduced else amplitudes(at, widths), 1)]
    for i, seg in enumerate(norms, 1):                       # AZURE2 numbers the lines, whether they are switched on or not
        if seg and seg[0]:
            par.append((f"segment_{i}_norm", last[col] if reduced else seg[1]))      # in eV mode it writes the norm of the deck
            col += 1
    shifts = {i: (shifts or {}).get(i, (0.0, 0.0, 0)) for i, seg in enumerate(norms, 1)}
    for i, seg in enumerate(norms, 1):                       # like the norm, but there is a line for each, varied or not
        if seg:
            varied = shifts[i][2]
            par.append((f"segment_{i}_energy_shift", last[col] if varied and reduced else shifts[i][0]))
            col += bool(varied)
    assert col == x.shape[2], f"the levels and norms have {col} free parameters, the chain {x.shape[2]}"
    with open(os.path.join(out, "param.mcmc"), "w", encoding="utf-8") as f:
        f.write("".join(f"{n:>20} {v:20.7e} {0:20.7e}\n" for n, v in par))
    segs = [f"{int(seg is not None)} 1 1 0.4 2.0 60 60 1 {norm} {int(vary)} {err} {' '.join(map(str, shifts[i]))} data/set{i}.dat"
            for i, seg in enumerate(norms, 1) for vary, norm, err in [seg or (False, 1.0, 0.0)]]
    block = []
    if mcmc is not None:
        block = ["<mcmc>", f"nwalkers {x.shape[1]}", f"nsteps {x.shape[0]}", "chainspread 5", "energyspread 1", "nthreads 4",
                 f"usereducedwidths {int(mcmc.get('reduced', reduced))}", "<parameters>",
                 *(f"{n} {v} {m} {s} {int(u)}" for n, v, m, s, u in mcmc.get("priors", [])), "</parameters>", "</mcmc>"]
    deck = os.path.join(str(folder), "model.azr")
    with open(deck, "w", encoding="utf-8") as f:
        f.write("\n".join(["<config>", "true", f"{output}/   #Full Path to Output Directory", "checks/", "none", "</config>", "<levels>", *rows,
                           "</levels>", "<segmentsData>", *segs, "</segmentsData>", "<segmentsTest>", "</segmentsTest>", *block, ""]))
    when = os.path.getmtime(os.path.join(out, "samples.mcmc")) - 60          # the deck was saved before the run
    os.utime(deck, (when, when))
    return out, deck


def saved_late(deck, samples):
    """The deck was saved a minute after the last sample. Setting it to "now" is not enough: Windows can give both files the same time."""
    when = os.path.getmtime(samples) + 60
    os.utime(deck, (when, when))
