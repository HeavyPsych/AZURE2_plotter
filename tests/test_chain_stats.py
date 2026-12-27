"""The numbers of the MCMC tab (azplot/chain_stats.py), on chains whose answer is known."""
import functools
import os
import types

import numpy as np
import pytest

from azplot import chain_stats as cs
from azplot.chain import Chain
from azplot.chain_names import Param, name_params
from tests.made_chain import ar1, gauss_chain


def chain_of(x, ll=None, prior=None, kind="azure2"):
    x = np.asarray(x, float)
    ll = np.zeros(x.shape[:2]) if ll is None else np.asarray(ll, float)
    prior = np.zeros(x.shape[:2]) if prior is None else prior
    return Chain(x, np.arange(len(x)), ll + prior, ll, prior, kind, "made up")


def widths(k, level=1, **more):
    return [Param(i, "width", level, i + 1, 10.0, label=f"param{i}", tex=f"param{i}", unit="eV", **more) for i in range(k)]


def checks_of(d):
    return {c["key"]: c for c in d["checks"]}


@functools.lru_cache
def good():
    """24 walkers on a Gaussian of three widths, far from zero."""
    cov = np.array([[1, .6, 0], [.6, 1, -.3], [0, -.3, 1.]])
    return chain_of(*gauss_chain(np.random.default_rng(3), [20, 30, 40], cov, 24, 12000))


def test_tau_of_a_known_chain():
    assert cs.tau(ar1(np.random.default_rng(0), 0.9, 40, 20000)) == pytest.approx(19, rel=0.05)


def test_tau_like_emcee():
    emcee = pytest.importorskip("emcee")
    x = ar1(np.random.default_rng(1), 0.8, 12, 3000)
    assert cs.tau(x) == pytest.approx(emcee.autocorr.integrated_time(x[..., None], tol=0)[0], rel=1e-6)


def test_a_good_chain_passes():
    d = cs.diagnose(good(), widths(3), 2000, "size")
    assert d["verdict"] == "No problem found" and {c["level"] for c in d["checks"]} == {"ok"}, d["checks"]
    assert d["advice"] == [] and len(d["rhat"]) == len(d["bulk"]) == len(d["tail"]) == len(d["tau"]) == 3 and len(d["acceptance"]) == 24
    assert {c["key"] for c in d["checks"]} == {"walkers", "drift", "length", "accepted", "rhat", "ess", "stuck"}


def test_a_rising_chain_does_not_pass():
    c = chain_of(*gauss_chain(np.random.default_rng(4), [20, 30, 40], np.eye(3), 24, 60, shift=200))
    d = cs.diagnose(c, widths(3), 0, "size")
    assert d["verdict"] == "Do not use yet" and checks_of(d)["drift"]["level"] == "bad"
    assert d["checks"][0]["level"] == "bad", "the worst comes first"
    assert any("best sample" in a for a in d["advice"])


def test_fewer_walkers_than_parameters():
    c = chain_of(*gauss_chain(np.random.default_rng(5), 30 * np.ones(8), np.eye(8), 5, 6000))
    d = cs.diagnose(c, widths(8), 1000, "size")
    w = checks_of(d)["walkers"]
    assert w["level"] == "bad" and "only 4 of 8 directions" in w["text"] and d["verdict"] == "Do not use yet"
    assert checks_of(d)["accepted"]["level"] == "ok", "its acceptance looks healthy"
    assert d["advice"][0].startswith("Use at least 16 walkers for 8 parameters.")
    assert not any("times longer" in a for a in d["advice"])


def test_advice_for_a_short_chain():
    x = ar1(np.random.default_rng(6), 0.95, 24, 1000)[..., None] + 100          # tau 39: 25.6 times
    d = cs.diagnose(chain_of(x, -0.5 * (x[..., 0] - 100) ** 2), widths(1), 0, "size")
    n = int(np.ceil(50 * d["tau"][0] / 1000))
    assert checks_of(d)["length"]["level"] == "care" and n == 2 and "Run about 2 times longer." in d["advice"]


def test_a_constant_column_is_a_problem():
    x = good().x.copy()
    x[..., 1] = 7
    r = checks_of(cs.diagnose(chain_of(x, good().ll), widths(3), 2000, "size"))["rhat"]
    assert r["level"] == "bad" and "param1" in r["text"] and r["value"] is None


def test_a_stuck_walker():
    x, ll = good().x.copy(), good().ll.copy()
    x[:, 5], ll[:, 5] = x[0, 5], ll[0, 5]
    s = checks_of(cs.diagnose(chain_of(x, ll), widths(3), 2000, "size"))["stuck"]
    assert s["level"] == "care" and "1 of 24 walkers" in s["text"]


@pytest.mark.parametrize("key,value,level", [
    ("rhat", 1.01, "ok"), ("rhat", 1.05, "care"), ("rhat", 1.051, "bad"), ("rhat", float("nan"), "bad"), ("rhat", None, "bad"),
    ("ess", 400, "ok"), ("ess", 100, "care"), ("ess", 99, "bad"), ("length", 50, "ok"), ("length", 20, "care"), ("length", 19, "bad"),
    ("accepted", .2, "ok"), ("accepted", .5, "ok"), ("accepted", .1, "care"), ("accepted", .6, "care"), ("accepted", .09, "bad"),
    ("accepted", .71, "bad"), ("walkers", 2, "ok"), ("walkers", 1.1, "care"), ("walkers", 1, "bad"),
    ("drift", .49, "ok"), ("drift", .5, "care"), ("drift", 1, "care"), ("drift", 1.01, "bad"),
    ("stuck", 0, "ok"), ("stuck", .1, "care"), ("stuck", .11, "bad")])
def test_limits(key, value, level):
    assert cs.level_of(key, value) == level


@pytest.mark.parametrize("k,value,level", [(1, .8, "ok"), (3, .65, "ok"), (3, .05, "bad"), (44, .2, "ok"), (44, .05, "bad"), (65, .15, "ok"),
                                           (65, .03, "bad"), (44, .9, "bad"), (10, .15, "care")])
def test_accepted_moves_depend_on_the_number_of_parameters(k, value, level):
    assert cs.level_of("accepted", value, k) == level


def test_mirrored_level_is_put_back():
    c = good()
    flip = np.where(np.arange(24) % 2, -1, 1)[None, :, None]
    m = chain_of(c.x * flip, c.ll)
    got = cs.select(m, widths(3), 100, "aligned")
    ref = m.x[np.unravel_index(m.lp.argmax(), m.lp.shape)]
    assert np.array_equal(got, c.x[100:] * np.sign(ref[0]))
    assert np.array_equal(cs.select(m, widths(3), 100, "size"), c.x[100:]) and np.array_equal(cs.select(m, widths(3), 100, "stored"), m.x[100:])


def test_each_level_is_turned_on_its_own():
    c = good()
    p = widths(3)
    p[2] = Param(2, "width", 2, 1, 12.0)
    flip = np.ones((1, 24, 3))
    flip[0, ::2, :2], flip[0, ::3, 2] = -1, -1
    got = cs.select(chain_of(c.x * flip, c.ll), p, 0, "aligned")
    assert (np.sign(got) == np.sign(got[0, 0])).all() and np.array_equal(np.abs(got), c.x)


def test_relative_signs_inside_a_level_stay():
    c = good()
    x = c.x * [1, -1, 1]
    got = cs.select(chain_of(x, c.ll), widths(3), 0, "aligned")
    assert np.array_equal(got * np.sign(got[0, 0, 0]) * np.sign(x[0, 0, 0]), x)


def test_energies_and_norms_keep_their_sign():
    p = [Param(0, "energy", 1, None, -5.0), Param(1, "norm"), Param(2, "unknown")]
    x = np.random.default_rng(0).normal(size=(50, 8, 3))
    for signs in ("size", "aligned", "stored"):
        assert np.array_equal(cs.select(chain_of(x), p, 0, signs), x)


@pytest.mark.parametrize("burn", [-1, 45, 50])
def test_too_little_is_left(burn):
    with pytest.raises(ValueError, match="steps to leave out"):
        cs.select(chain_of(np.zeros((50, 8, 1))), widths(1), burn, "size")


def test_samples_without_walkers():
    c = Chain(np.random.default_rng(0).normal(size=(200, 1, 2)), np.arange(200), None, None, None, "samples", "made up")
    d = cs.diagnose(c, widths(2), 0, "size")
    assert d["verdict"] is None and "cannot be checked" in d["checks"][0]["text"] and cs.best(c) is None


def test_best_sample():
    x = np.random.default_rng(0).normal(size=(30, 6, 3))
    ll = -np.abs(np.random.default_rng(1).normal(size=(30, 6))) - 5
    ll[17, 3], ll[2, 2] = -1.5, np.nan
    c = chain_of(x, ll)
    c.steps = c.steps + 100
    b = cs.best(c)
    assert (b["step"], b["walker"], b["chi2"]) == (117, 3, 3.0) and np.array_equal(b["values"], x[17, 3])


def test_what_to_leave_out():
    n = 1000
    lp = np.random.default_rng(0).normal(size=(n, 20)) + np.minimum(0, np.arange(n) - 250)[:, None]       # rises for 250 steps
    assert cs.suggest_burn(lp) == 300 or cs.suggest_burn(lp) == 100       # after 100 the last half is already flat
    assert cs.drift(lp[cs.suggest_burn(lp):]) < 0.5
    assert cs.suggest_burn(np.arange(n)[:, None] * np.ones((n, 20))) == 500


def names_of(real):
    c, run = real
    return c, name_params(c, os.path.join(run.output_dir, "param.mcmc"), run)[0]


def test_chain_a(chain_a):
    c, p = names_of(chain_a)
    d = cs.diagnose(c, p, 5000, "size")
    assert d["verdict"] == "Do not use yet" and 0.04 < d["accepted"] < 0.07
    assert {c["key"] for c in d["checks"] if c["level"] == "bad"} >= {"rhat", "ess", "length", "accepted"}


def test_chain_b(chain_b):
    c, p = names_of(chain_b)
    d = cs.diagnose(c, p, 1700, "size")
    assert d["verdict"] == "Do not use yet" and "only 4 of 65 directions" in checks_of(d)["walkers"]["text"]


# ------------------------------------------------------------------ summaries
def flat(v, walkers=20):
    """Independent samples of one parameter as a chain."""
    return chain_of(np.asarray(v).reshape(-1, walkers, 1))


def test_summary_of_a_known_posterior():
    r = cs.summary(flat(np.random.default_rng(0).normal(5, 0.5, 40000)), widths(1), 0, "size")[0]
    assert r["median"] == pytest.approx(5, abs=4 * r["mcse"]) and 0 < r["mcse"] < 0.01 and r["hi68"] - r["lo68"] == pytest.approx(0.994, rel=0.05)
    assert r["hi95"] - r["lo95"] == pytest.approx(1.96, rel=0.05) and r["upper95"] is None and r["mean"] == pytest.approx(5, abs=.02) and r["sd"] == pytest.approx(.5, rel=.05)
    assert (r["index"], r["label"], r["unit"]) == (0, "param0", "eV") and r["rhat"] < 1.01 and r["bulk"] > 30000


@pytest.mark.parametrize("signs", ["size", "aligned", "stored"])
def test_width_compatible_with_zero(signs):
    x = np.random.default_rng(1).normal(0.2, 1, 40000)
    r = cs.summary(flat(x), widths(1), 0, signs)[0]
    assert r["upper95"] == pytest.approx(np.quantile(np.abs(x), .95))


def test_a_mirrored_width_is_not_compatible_with_zero():
    """Its two signs are the same physics: half of the walkers sit at -5."""
    x = np.random.default_rng(1).normal(5, 0.5, (2000, 20, 1)) * np.where(np.arange(20) % 2, -1, 1)[None, :, None]
    assert cs.summary(chain_of(x), widths(1), 0, "size")[0]["upper95"] is None


@pytest.mark.parametrize("make,limit", [
    (lambda g: g.normal(0, 1, 40000), True), (lambda g: g.normal(1.5, 1, 40000), True), (lambda g: g.normal(2.6, 1, 40000), False),
    (lambda g: g.normal(5, .5, 40000) * g.choice([-1, 1], 40000), False),          # two solutions, neither of them zero
    (lambda g: g.lognormal(0, 1, 40000), False), (lambda g: 0 * g.random(40000), True)])
def test_when_a_width_is_compatible_with_zero(make, limit):
    assert (cs.summary(flat(make(np.random.default_rng(3))), widths(1), 0, "size")[0]["upper95"] is not None) == limit


def test_only_what_has_a_sign_gets_a_limit():
    p = [Param(0, "shift", label="shift", unit="MeV")]
    assert cs.summary(flat(np.random.default_rng(1).normal(0, 1, 4000)), p, 0, "size")[0]["upper95"] is None


def test_shortest_interval_of_a_lopsided_width():
    c = flat(np.random.default_rng(2).lognormal(0, 1, 40000))
    eti, hdi = (cs.summary(c, widths(1), 0, "size", tails)[0] for tails in ("equal", "shortest"))
    assert hdi["lo95"] < eti["lo95"] and hdi["hi95"] - hdi["lo95"] < eti["hi95"] - eti["lo95"] and hdi["median"] == eti["median"]
    with pytest.raises(ValueError, match="tails"):
        cs.summary(c, widths(1), 0, "size", "none")


def test_summary_of_samples_only():
    c = Chain(np.random.default_rng(0).normal(5, 1, size=(4000, 1, 1)), np.arange(4000), None, None, None, "samples", "made up")
    r = cs.summary(c, widths(1), 0, "size")[0]
    assert r["rhat"] is None and r["mcse"] is None and r["median"] == pytest.approx(5, abs=0.1), "without steps and walkers its error is not known"


# ------------------------------------------------------------------ derived quantities
PAIR1, PAIR2 = (1.00783, 12, 6, 4.2), (4.0026, 9.01333, 10, 5.1)
LEVELS = [(0.5, 1, 11.0, 1, [(1, 0.5, 1, 0, 5e4), (2, 0.5, 2, 0, 3e4), (1, 0.5, 3, 1, 7e3)]), (1.5, -1, 12.5, 1, [(1, 0.5, 2, 0, 2e4)])]


def decked_run(tmp_path, x, levels=LEVELS, **more):
    from azplot.chain import read_chain
    from azplot.chain_names import levels_of
    from azplot.run import Run
    from tests.made_chain import write_run
    out, deck = write_run(tmp_path, x, np.zeros(x.shape[:2]), levels, **more)
    run, file = Run(out, deck), os.path.join(out, "param.mcmc")
    c = read_chain(os.path.join(out, "samples.mcmc"))
    params = name_params(c, file, run)[0]
    return c, params, run, levels_of(run, params)


def by(rows, kind, level=1):
    return [r for r in rows if (r["kind"], r["level"]) == (kind, level)]


def test_total_width_uses_the_correlation(tmp_path):
    cov = 1e6 * np.array([[1, -.9, 0], [-.9, 1, 0], [0, 0, 1.]])
    x = np.random.default_rng(0).multivariate_normal([5e4, 3e4, 2e4], cov, (400, 10))
    c, p, run, decked = decked_run(tmp_path, x)
    notes = []
    rows = list(cs.derived(c, p, 0, run, decked, notes=notes))
    t = by(rows, "total")[0]
    assert np.allclose(t["values"], x[..., 0] + x[..., 1] + 7e3), "the fixed width counts"
    assert t["values"].std() == pytest.approx(1e3 * np.sqrt(0.2), rel=0.1) and t["unit"] == "eV" and notes == []
    b = by(rows, "branching")
    assert [r["index"] for r in b] == [0, 1, None] and np.allclose(sum(r["values"] for r in b), 1) and by(rows, "branching", 2) == []


def test_theta2(tmp_path):
    from azplot import physics
    x = np.random.default_rng(0).normal([5e4, -3e4, 2e4], 1e3, (50, 8, 3))
    c, p, run, decked = decked_run(tmp_path, x)
    rows = list(cs.derived(c, p, 0, run, decked))
    m1, m2, zz, a = PAIR1
    g1 = physics.observed_wigner(1, 11 - 1.9435, m1, m2, zz, a)["GammaW_obs"]
    g3 = physics.observed_wigner(3, 11 - 1.9435, m1, m2, zz, a)["GammaW_obs"]
    m1, m2, zz, a = PAIR2
    g2 = physics.observed_wigner(2, 11 - 9.496, m1, m2, zz, a)["GammaW_obs"]
    t = by(rows, "theta2")
    assert t[0]["values"][0, 0] == pytest.approx(abs(x[0, 0, 0]) * 1e-6 / g1) and t[1]["values"][3, 2] == pytest.approx(abs(x[3, 2, 1]) * 1e-6 / g2)
    s = by(rows, "theta2_sum")[0]
    assert s["values"][0, 0] == pytest.approx((abs(x[0, 0, 0]) / g1 + abs(x[0, 0, 1]) / g2 + 7e3 / g3) * 1e-6)
    assert all(r["above_1"] == pytest.approx((r["values"] > 1).mean()) for r in [*t, s])


def test_amplitudes_give_formal_theta2_only(tmp_path):
    from azplot import physics
    x = np.random.default_rng(0).normal([0.4, -0.3, 0.2], 0.01, (50, 8, 3))
    c, p, run, decked = decked_run(tmp_path, x, [(*LEVELS[0][:4], LEVELS[0][4][:2]), LEVELS[1]], reduced=True)
    notes = []
    rows = list(cs.derived(c, p, 0, run, decked, notes=notes))
    assert {r["kind"] for r in rows} == {"theta2", "theta2_sum"} and "formal" in notes[0]
    m1, m2, _, a = PAIR1
    assert rows[0]["values"][0, 0] == pytest.approx(x[0, 0, 0] ** 2 / physics.wigner_limit(m1, m2, a))


def test_wigner_limits_in_the_unit_of_the_samples(tmp_path):
    x = np.random.default_rng(0).normal([5e4, -3e4, 2e4], 1e3, (50, 8, 3))
    c, p, run, decked = decked_run(tmp_path, x)
    w = cs.wigner_limits(c, p, 0, run, decked)
    t = by(list(cs.derived(c, p, 0, run, decked)), "theta2")[1]
    assert set(w) == {0, 1, 2} and w[1] == pytest.approx(abs(x[0, 0, 1]) / t["values"][0, 0]) and cs.wigner_limits(c, p, 0, run, None) == {}
    x = np.random.default_rng(0).normal([0.4, -0.3, 0.2], 0.01, (50, 8, 3))
    c, p, run, decked = decked_run(tmp_path / "b", x, [(*LEVELS[0][:4], LEVELS[0][4][:2]), LEVELS[1]], reduced=True)
    w = cs.wigner_limits(c, p, 0, run, decked)
    t = by(list(cs.derived(c, p, 0, run, decked)), "theta2")[0]
    assert (x[0, 0, 0] / w[0]) ** 2 == pytest.approx(t["values"][0, 0])


def test_derived_without_a_deck():
    """A number of a closed channel is an ANC, and only the deck says which channels are closed: nothing can be added up."""
    c, notes = good(), []
    p = [Param(i, "width", 1 + i // 2, i + 1, 10.0 + i // 2, label=f"w{i}", unit="eV") for i in range(3)]
    assert list(cs.derived(c, p, 0, notes=notes)) == [] and len(notes) == 1 and "deck" in notes[0] and "ANC" in notes[0]


def test_nothing_is_derived_without_levels():
    assert list(cs.derived(good(), [Param(i) for i in range(3)], 0)) == []


def test_fixed_widths(tmp_path):
    """Their values are those that AZURE2 used, and not what the deck says now."""
    from azplot.chain_names import fixed_widths
    x = np.random.default_rng(0).normal([5e4, 3e4, 2e4], 1e3, (50, 8, 3))
    c, p, run, decked = decked_run(tmp_path, x)
    file = run.path("param.mcmc")
    assert fixed_widths(file, p, run, decked) == {(1, 3): pytest.approx(7e3, rel=1e-4)} and fixed_widths(file, p) == {(1, 3): None}
    total = lambda: next(r for r in cs.derived(c, p, 0, run, decked, fixed_widths(file, p, run, decked)) if r["kind"] == "total")["values"]
    before = total()
    text = open(run.deck_path, encoding="utf-8").read()
    with open(run.deck_path, "w", encoding="utf-8") as f:
        f.write(text.replace(" 7000.0 ", " 90000.0 "))
    os.utime(run.deck_path, (1, 1))
    from azplot.chain_names import levels_of
    params, decked = name_params(c, file, run)[0], levels_of(run, p)
    assert params == p and decked[0]["channels"][2].value == 9e4 and np.allclose(total(), before)


# ------------------------------------------------------------------ tables
@pytest.mark.parametrize("v,out", [
    ((0.4123, 0.371, 0.462), "$0.412^{+0.050}_{-0.041}$"), ((41230., 37100., 46200.), "$41200^{+5000}_{-4100}$"),
    ((4.123e-6, 3.71e-6, 4.62e-6), r"$(4.12^{+0.50}_{-0.41})\times10^{-6}$"), ((-0.4123, -0.462, -0.371), "$-0.412^{+0.041}_{-0.050}$"),
    ((7., 7., 7.), "$7.000$"), ((0., -.2, .3), "$0.00^{+0.30}_{-0.20}$"), ((None, 1, 2), "--"), ((float("nan"), 1, 2), "--"), ((5., 5., 5.3), "$5.00^{+0.30}_{-0.00}$")])
def test_interval_text(v, out):
    from azplot.chain_tables import tex_interval
    assert tex_interval(*v) == out


def table_rows():
    x = np.stack([np.random.default_rng(0).normal(5e4, 5e3, (2000, 20)), np.random.default_rng(1).normal(0, 1, (2000, 20))], -1)
    p = [Param(0, "width", 1, 1, 10.0, .5, 1, 1, 1, .5, "10 MeV 1/2+, p0, ℓ = 1, s = 0.5", r"10 MeV $1/2^{+}$, $\mathrm{p}_{0}$, $\ell=1$, $s=0.5$", "eV"),
         Param(1, "width", 1, 2, 10.0, .5, 1, 2, 2, .5, "10 MeV 1/2+, a0, ℓ = 2, s = 0.5", r"10 MeV $1/2^{+}$, $\alpha_{0}$, $\ell=2$, $s=0.5$", "eV")]
    return cs.summary(chain_of(x), p, 0, "size")


def test_tables_carry_the_verdict():
    from azplot import chain_tables as ct
    rows = ct.in_unit(table_rows(), "auto")
    assert rows[0]["unit"] == "keV" and rows[0]["median"] == pytest.approx(50, abs=.5) and rows[0]["mcse"] < 1 and rows[1]["unit"] == "eV"
    text = ct.to_csv(rows, "Do not use yet").splitlines()
    assert text[0].startswith("parameter,unit,median") and text[0].endswith(",verdict") and text[1].endswith(",Do not use yet") and len(text) == 3
    tex = ct.to_latex(rows, "Do not use yet", "Posterior widths", "tab:mcmc")
    assert "not converged" in tex and r"$<" in tex and r"\Gamma" in tex and tex.count("10 MeV") == 1
    assert "not converged" not in ct.to_latex(rows, "No problem found", "c", "l") and "care" in ct.to_latex(rows, "Use with care", "c", "l")
    assert ct.in_unit(table_rows(), "MeV")[0]["median"] == pytest.approx(.05, rel=.01)


def test_latex_compiles():
    import shutil
    from azplot import chain_tables as ct, latex
    if shutil.which("pdflatex") is None:
        pytest.skip("pdflatex not installed")
    rows = ct.in_unit(table_rows(), "auto") * 40                      # more than a page
    pdf, log = latex.compile_pdf(ct.to_latex(rows, "Do not use yet", r"5 % of _this_ & that", "tab:mcmc"))
    assert pdf and pdf.startswith(b"%PDF"), log


# ------------------------------------------------------------------ priors
def gauss_lp(v, mean, std):
    return -0.5 * ((v - mean) / std) ** 2 - np.log(std * np.sqrt(2 * np.pi))


NORMS = [(True, 1.1, 5.0), (True, 1.0, 0.0), (False, 1.0, 3.0)]
USER = [("width a", 5e4, 5.1e4, 2e3, True), ("width b", 3e4, 1.0, 1.0, False), ("width c", 2e4, 2e4, 4e3, True)]


def with_priors(tmp_path, priors=USER, off=0.0):
    from azplot.chain_names import read_mcmc_block
    from azplot.run import Run
    from tests.made_chain import write_run
    x = np.random.default_rng(0).normal([5e4, 3e4, 2e4, 1.1, 1.0], [1e3, 1e3, 1e3, .02, .02], (60, 12, 5))
    lp = gauss_lp(x[..., 0], 5.1e4, 2e3) + gauss_lp(x[..., 2], 2e4, 4e3) + gauss_lp(x[..., 3], 1.1, .055) + off
    out, deck = write_run(tmp_path, x, np.zeros(x.shape[:2]), LEVELS, prior=lp, norms=NORMS, mcmc=dict(priors=priors))
    from azplot.chain import read_chain
    run, c = Run(out, deck), read_chain(os.path.join(out, "samples.mcmc"))
    return c, name_params(c, run.path("param.mcmc"), run)[0], read_mcmc_block(deck), run.deck


def test_priors_of_the_deck(tmp_path):
    """Two widths by the user, one norm by its error; the norm without an error has none."""
    p = cs.prior_of(*with_priors(tmp_path))
    assert p["state"] == "known" and p["gauss"] == {0: (5.1e4, 2e3), 2: (2e4, 4e3), 3: (pytest.approx(1.1), pytest.approx(.055))} and "3 of 5" in p["text"]


@pytest.mark.parametrize("change", [dict(priors=[("width a", 5e4, 5.2e4, 2e3, True), *USER[1:]]), dict(priors=USER[1:]), dict(off=1e-3)])
def test_a_deck_with_other_priors(tmp_path, change):
    p = cs.prior_of(*with_priors(tmp_path, **change))
    assert p == dict(state="unknown", gauss={}, text="The priors in the deck do not reproduce the log prior of this chain, so they are not drawn.")


def test_the_prior_of_a_norm_after_a_line_that_is_switched_off(tmp_path, monkeypatch):
    """AZURE2 counts every line of the data sets, so the first norm is number 2 here."""
    import tests.test_chain_stats as me
    monkeypatch.setattr(me, "NORMS", [None, *NORMS])
    c, params, block, deck = me.with_priors(tmp_path)
    p = cs.prior_of(c, params, block, deck)
    assert [q.segment for q in params[3:]] == [2, 3] and p["state"] == "known" and p["gauss"][3] == (pytest.approx(1.1), pytest.approx(.055))


def test_priors_that_cannot_be_known(tmp_path):
    c, params, _, _ = with_priors(tmp_path)
    p = cs.prior_of(c, params, None, None)
    assert p["state"] == "unknown" and p["gauss"] == {} and "deck" in p["text"]
    c.prior = None
    assert cs.prior_of(c, params, None, None)["state"] == "unknown"


def test_no_priors():
    p = cs.prior_of(good(), widths(3), None, None)
    assert p["state"] == "none" and p["gauss"] == {} and "No priors were used" in p["text"]


@pytest.mark.parametrize("wide,above", [(1, True), (100, False)])
def test_how_far_a_result_follows_its_prior(wide, above):
    """Likelihood N(0, 1) times prior N(1, wide): the posterior is known."""
    precision = 1 + 1 / wide ** 2
    x = np.random.default_rng(0).normal(1 / wide ** 2 / precision, precision ** -0.5, (2000, 10, 1))
    assert (cs.sensitivity(x, gauss_lp(x[..., 0], 1, wide))[0] > 0.05) == above


# ------------------------------------------------------------------ correlations
COV = np.array([[4.0, -1.5, 0.3], [-1.5, 1.0, 0.2], [0.3, 0.2, 9.0]])


def test_covariance_and_correlation_of_a_known_gaussian():
    x, _ = gauss_chain(np.random.default_rng(1), [10, -5, 100], COV, 40, 6000)
    m, sd = cs.matrix(x[500:], "covariance"), np.sqrt(np.diag(COV))
    assert np.allclose(m / np.outer(sd, sd), COV / np.outer(sd, sd), atol=0.05)
    assert np.allclose(cs.matrix(x[500:], "correlation"), COV / np.outer(sd, sd), atol=0.05)


def test_rank_correlation():
    from scipy.stats import spearmanr
    x = np.random.default_rng(2).normal(size=(200, 6, 3))
    x[..., 1] = np.exp(3 * x[..., 0]) + 0.1 * x[..., 1]
    assert np.allclose(cs.matrix(x, "rank"), spearmanr(x.reshape(-1, 3)).statistic)
    with pytest.raises(ValueError, match="unknown"):
        cs.matrix(x, "x")


def test_a_constant_column_has_no_correlation():
    x = np.random.default_rng(2).normal(size=(200, 6, 4))
    x[..., 2] = 0.1
    x[..., 3] = -x[..., 0] + 0.5 * x[..., 1]
    for how in ("correlation", "rank"):
        with np.errstate(all="raise"):
            m = cs.matrix(x, how)
        assert np.isnan(m[2]).all() and np.isnan(m[:, 2]).all() and np.isfinite(np.delete(np.delete(m, 2, 0), 2, 1)).all()
        pairs = cs.strongest(m)
        assert pairs[0][:2] == (0, 3) and pairs[0][2] == pytest.approx(m[0, 3]) and len(pairs) == 3 and not any(2 in p[:2] for p in pairs)
        assert cs.order(m) == [0, 3, 1, 2] and len(cs.strongest(m, 1)) == 1


def test_a_sample_that_is_not_finite_is_left_out_of_the_matrix():
    x = np.random.default_rng(2).normal(size=(200, 6, 2))
    y = x.copy()
    y[3, 2, 0] = np.inf
    assert np.isfinite(cs.matrix(y, "correlation")).all() and np.allclose(cs.matrix(y, "correlation"), cs.matrix(x, "correlation"), atol=0.01)


# ------------------------------------------------------------------ comparisons
def named_like(levels, pair=1, l=1, s=0.5, kind="width"):
    """One width for each (J, pi, E)."""
    from azplot.chain_names import Param
    return [Param(i, kind, i + 1, 1, E, J, pi, pair, l, s, f"{E} MeV {J} {pi}", "", "eV") for i, (J, pi, E) in enumerate(levels)]


def test_the_same_parameters_of_two_models():
    a = named_like([(0.5, 1, 11.0), (1.5, -1, 12.5), (0.5, 1, 14.0)])
    b = named_like([(1.5, -1, 12.6), (0.5, 1, 11.2), (0.5, -1, 14.0)])
    assert cs.match_params(a, b) == [(0, 1), (1, 0)]
    assert cs.match_params(a, named_like([(0.5, 1, 11.0)], l=3)) == [] and cs.match_params(a, named_like([(0.5, 1, 11.0)], kind="amplitude")) == []
    assert cs.match_params(a, a) == [(0, 0), (1, 1), (2, 2)]


def test_a_pair_is_known_by_its_name_and_not_by_its_number():
    a, b = named_like([(0.5, 1, 11.0)], pair=1), named_like([(0.5, 1, 11.0)], pair=2)
    assert cs.match_params(a, b) == [] and cs.match_params(a, b, {1: 2}) == [(0, 0)] and cs.match_params(a, a, {}) == []


def deck_with(tmp_path, name, *pairs):
    """A run whose deck has these pairs: (lines of made_chain.PAIRS), one level with a channel of each."""
    from azplot.run import Run
    os.makedirs(tmp_path / name)
    rows = [f"0.5 1 14.0 1 1 {k} 1 0 1 1 0 5.0 {p}" for k, p in enumerate(pairs, 1)]
    text = ["<config>", "true", "out/", "checks/", "none", "</config>", "<levels>", *rows, "</levels>", "<segmentsData>", "</segmentsData>", ""]
    (tmp_path / name / "m.azr").write_text("\n".join(text), encoding="utf-8")
    return Run(str(tmp_path / name / "out"), str(tmp_path / name / "m.azr"))


def test_a_pair_is_known_by_its_nuclei_and_its_state(tmp_path):
    """"a1" is the first excited state that a deck has: 2.186 MeV in one, 3.56 MeV in the other, which leaves 2.186 out."""
    p, a = "0.5 1 0 1 0 1.00783 12 1 6 1.9 1.9 0 0 0 0 4.2 0 0 0", "0 1 1.5 -1 {} 4.0026 9.01333 2 5 1.9 9.4960 0 0 0 0 5.1 0 0 0"
    full, less = deck_with(tmp_path, "full", p, a.format(0), a.format(2.186), a.format(3.56)), deck_with(tmp_path, "less", a.format(3.57), a.format(0), p)
    assert full.pair_info(3)["old_short"] == less.pair_info(1)["old_short"] == "a1"               # the names until 2026-12-27
    assert full.pair_info(3)["short"] == "a(2.19)" and less.pair_info(1)["short"] == "a(3.57)"
    assert cs.same_pairs(full, less) == {1: 3, 2: 2, 4: 1} and cs.same_pairs(less, full) == {1: 4, 2: 2, 3: 1}
    x = named_like([(0.5, 1, 14.0)], pair=3)                    # a1 of the first is not a1 of the second
    assert cs.match_params(x, named_like([(0.5, 1, 14.0)], pair=1), cs.same_pairs(full, less)) == []
    near = deck_with(tmp_path, "near", a.format(3.049), a.format(2.98))
    assert cs.same_pairs(near, deck_with(tmp_path, "far", a.format(2.99), a.format(3.05))) == {1: 2, 2: 1}, "the closest state"
    gamma = "1 1 0 1 0 0 13 0 7 1.9 0 0 0 0 10 0 0 0 0"
    assert cs.same_pairs(deck_with(tmp_path, "g", gamma), deck_with(tmp_path, "h", p)) == {}


def test_levels_only_never_match_full_names():
    from azplot.chain_names import Param
    levels_only = [Param(0, "width", 1, 1, 11.0, label="11 MeV, channel 1")]
    assert cs.match_params(levels_only, named_like([(0.5, 1, 11.0)])) == [] and cs.match_params(levels_only, levels_only) == [(0, 0)]
    other = [Param(0, "width", 1, 1, 11.3, label="11.3 MeV, channel 1")]
    assert cs.match_params(levels_only, other, same_model=False) == []


def test_without_a_deck_only_chains_of_one_model_match():
    """Channel 2 of one need not be channel 2 of the other: the numbers mean something only if all levels and channels agree."""
    from azplot.chain_names import Param, model_of
    rows = lambda n: [("energy_1", 14.0, 0), *((f"width_1_{m}", 0.1, 0) for m in range(1, n + 1))]
    a = [Param(i, "width", 1, i + 1, 14.0, label=f"14 MeV, channel {i + 1}") for i in range(2)]
    three, two = (model_of(rows(n), a) for n in (3, 2))
    assert three != two and cs.match_params(a, a, same_model=False) == [] and cs.match_params(a, a, same_model=True) == [(0, 0), (1, 1)]
    free = [Param(0, "energy", 1, None, 14.0), *a]
    assert model_of(rows(2), free) == model_of([("energy_1", 14.2, 0), *rows(2)[1:]], free) and model_of(rows(2), a) != model_of([("energy_1", 14.2, 0), *rows(2)[1:]], a)


def test_columns_without_a_name_match_only_by_a_typed_one():
    from azplot.chain_names import Param
    a, b = [Param(0, label="param0"), Param(1, label="mass")], [Param(0, label="mass"), Param(1, label="param1")]
    assert cs.match_params(a, b) == [(1, 0)] and cs.match_params([Param(0, label="param0")], [Param(0, label="param0")]) == []


def test_norms_match_only_within_one_model():
    from azplot.chain_names import Param
    n = Param(1, "norm", segment=1, label="norm of data set 1")
    a = [*named_like([(0.5, 1, 11.0)]), n]
    b = [*named_like([(0.5, 1, 11.0), (1.5, 1, 12.0)]), Param(2, "norm", segment=1, label="norm of data set 1")]
    assert cs.match_params(a, a) == [(0, 0), (1, 1)] and cs.match_params(a, b, same_model=False) == [(0, 0)]


def test_norms_match_by_their_data(tmp_path):
    """The number of a line is not the data set: somebody can put a data set in between, or type a name for a width."""
    from azplot.chain_names import Param
    from azplot.run import Run

    def decks(name, *rows):
        out = deck_with(tmp_path, name, "0.5 1 0 1 0 1.00783 12 1 6 1.9 1.9 0 0 0 0 4.2 0 0 0").output_dir
        f = str(tmp_path / name / "m.azr")
        text = open(f, encoding="utf-8").read()
        open(f, "w", encoding="utf-8").write(text.replace("<segmentsData>", "\n".join(["<segmentsData>", *rows])))
        return Run(out, f)
    line = "1 1 1 {} 60 60 1 1.0 1 5.0 0.0 0.0 1 data/{}.dat".format
    a = decks("a", line("0.4 2.0", "one"), line("0.4 1.0", "two"), line("1.0 2.0", "two"))
    b = decks("b", line("1.0 2.0", "two"), line("0.4 1.1", "two"), line("0.4 2.0", "new"), line("0.4 1.9", "one"))
    assert cs.same_sets(a, b) == {1: 4, 2: 2, 3: 1} and cs.same_sets(a, a) == {1: 1, 2: 2, 3: 3}
    p = lambda n: [*named_like([(0.5, 1, 11.0)]), *(Param(i, kind, segment=i, label=f"{kind} of data set {i}") for i in range(1, n + 1) for kind in ("norm",)), Param(9, "shift", segment=1)]
    x, y = p(3), p(4)
    assert cs.match_params(x, y, {1: 1}, True, cs.same_sets(a, b)) == [(0, 0), (1, 4), (2, 2), (3, 1)], "the shift of 'one' is not varied in the other"
    x[0].label = "typed"
    assert cs.match_params(x, p(3)) == [(i, i) for i in range(5)]
    assert cs.match_params(x, p(3), {1: 1}, True, {}) == [(0, 0)]


def test_the_norm_of_the_fit_is_that_of_the_same_data(tmp_path):
    run, params, _ = fitted(tmp_path)
    from azplot.chain_names import Param
    params = [*params, Param(2, "norm", segment=1), Param(3, "norm", segment=2)]
    with open(run.path("param.sav"), "a", encoding="utf-8") as f:
        f.write("segment_1_norm 1.1 0\nsegment_2_norm 0.9 0\n")
    seg = lambda i, name: type("G", (), dict(index=i, raw_path=name, entrance=1, exit=1, amin=0, amax=0, emin=0, emax=1, isdiff=1))()
    other = lambda *names: type("R", (), dict(deck=type("D", (), dict(pairs=run.deck.pairs, data_segments=[seg(i, n) for i, n in enumerate(names, 1)]))()))()
    run.deck.data_segments[:] = other("a.dat", "b.dat").deck.data_segments
    norms = lambda chain_run: {i: f["value"] for i, f in cs.fit_values(run, params, None, None, chain_run).items() if i > 1}
    assert norms(None) == {2: 1.1, 3: 0.9} and norms(other("b.dat", "c.dat")) == {2: 0.9}


def test_a_covariance_of_other_parameters(tmp_path):
    """As many rows, but the fit varied others: the errors that param.sav has beside its values show it."""
    run, params, _ = fitted(tmp_path)
    good = [f["error"] for f in cs.fit_values(run, params).values()]
    def errors(*e):
        rows = [ln.split() for ln in open(run.path("param.sav"), encoding="utf-8")]
        new = dict(zip(("width_1_1", "width_2_1"), e))
        open(run.path("param.sav"), "w", encoding="utf-8").write("".join(f"{n} {v} {new.get(n, 0)}\n" for n, v, _ in rows))
    errors(1e-4, 1.02e-4)                                      # sqrt(cov) is 2e-4 for both: twice the error, as with a chi2/N of 4
    assert [f["error"] for f in cs.fit_values(run, params).values()] == good
    errors(1e-4, 3e-3)
    f = cs.fit_values(run, params)
    assert all(v["error"] is None and "other parameters" in v["note"] for v in f.values())
    errors(1e-4, 0)
    assert all(v["error"] is None and "other parameters" in v["note"] for v in cs.fit_values(run, params).values()), "it was fixed in the fit"


def test_two_halves_of_one_posterior_agree():
    x = np.random.default_rng(0).normal(5, 1, (4000, 20, 2))
    for r in cs.two_chains(x[:2000], x[2000:3500], [(0, 0), (1, 1)]):
        assert abs(r["shift"]) < 0.1 and r["rhat"] < 1.01


def test_a_shifted_chain_does_not():
    x = np.random.default_rng(0).normal(5, 1, (2000, 20, 1))
    r = cs.two_chains(x + 3, x, [(0, 0)])[0]
    assert r["shift"] == pytest.approx(3, abs=0.2) and r["rhat"] > 1.05
    same = np.full((100, 5, 1), 2.0)
    assert cs.two_chains(same, same, [(0, 0)])[0]["shift"] is None


def test_walkers_without_a_finite_likelihood_are_left_out():
    """A walker that starts where the likelihood is zero does not move until it finds a better place: it holds no sample."""
    rng = np.random.default_rng(0)
    x, lp = rng.normal(5, 1, (400, 20, 2)), -np.ones((400, 20))
    x[:, 3], lp[:, 3] = 900.0, -np.inf
    x[:50, 7], lp[:50, 7] = 700.0, -np.inf                       # this one gets away after 50 steps
    c = Chain(x, np.arange(400), lp, lp, 0 * lp, "azure2", "made up", key="k")
    u = cs.usable(c, 100)
    assert (u.x.shape[1], u.left_out, u.key, u.ll.shape) == (19, 1, "k", (400, 19)) and u.x[100:].max() < 20
    assert cs.usable(c, 10).left_out == 2 and cs.usable(c, 10).x.max() < 20 and c.left_out == 0
    d = cs.diagnose(u, widths(2), 100, "size")
    assert "1 of 20 walkers" in checks_of(d)["stuck"]["text"] and "left out" in checks_of(d)["stuck"]["text"] and checks_of(d)["stuck"]["level"] == "care"
    fine = Chain(x[:, 8:], np.arange(400), lp[:, 8:], lp[:, 8:], 0 * lp[:, 8:], "azure2", "made up")
    assert cs.usable(fine, 0) is fine
    lp[:] = -np.inf
    with pytest.raises(ValueError, match="no walker"):
        cs.usable(c, 100)


def test_scores():
    rng = np.random.default_rng(0)
    d = 100 + rng.chisquare(3, (4000, 20))                 # chi2 of three free Gaussian parameters: mean 3, variance 6
    d[0, 0] = 100.0
    c = Chain(rng.normal(size=(4000, 20, 3)), np.arange(4000), -0.5 * d, -0.5 * d, 0 * d, "azure2", "made up")
    s = cs.scores(c, 100, 3, 50)
    assert s["chi2"] == pytest.approx(100) and s["aic"] == pytest.approx(106) and s["bic"] == pytest.approx(100 + 3 * np.log(50))
    assert s["dic"] == pytest.approx(d[100:].mean() + 3, rel=0.05) and s["p_v"] == pytest.approx(3, rel=0.1) and (s["k"], s["n"]) == (3, 50)
    assert cs.scores(c, 100, 3, None)["bic"] is None
    c.ll = None
    assert cs.scores(c, 100, 3, 50) is None


class Data:
    output_dir = "nowhere"
    deck = types.SimpleNamespace(pairs={})

    def __init__(self, *segs):
        self.s = [dict(file=f, entrance=1, exit=e, angle=a, isdiff=1, n=n) for f, e, a, n in segs]

    def segments(self):
        return self.s, None


def test_same_data():
    a = [("a.dat", 1, 60.0, 10), ("b.dat", 2, 90.0, 20)]
    assert cs.same_data(Data(*a), Data(*a[::-1])) and not cs.same_data(Data(*a), Data(a[0])) and not cs.same_data(Data(*a), Data(a[0], ("b.dat", 2, 90.0, 21)))
    assert not cs.same_data(None, Data(*a)) and not cs.same_data(Data(), Data())


TWO = [(0.5, 1, 11.0, 1, [(1, 0.5, 1, 0, 5e4)]), (1.5, -1, 12.5, 1, [(1, 0.5, 2, 0, 2e4)])]


def write_fit(run, levels, g, change=1.0, shown=1.0, cov=None):
    """param.sav, parameters.out and covariance.dat of a fit with the amplitudes g of its levels; {(level, channel): width or ANC}.
    shown: parameters.out holds the amplitudes times this, because the sampler wrote over it."""
    from azplot import physics
    out, sav, made = ["PHYSICAL LEVEL PARAMETERS", ""], [], {}
    for n, ((J, pi, E, _, ch), y) in enumerate(zip(levels, g), 1):
        info = [run.pair_info(c[0]) for c in ch]
        f = [physics.level_factor(c[2], E - q["threshold"], q["m1"], q["m2"], q["z1"] * q["z2"], q["radius"]) for c, q in zip(ch, info)]
        printed = np.array(y) * shown
        v, w = physics.observed(f, y)[0], physics.observed(f, printed)[0] * change
        out.append(f"J = {J}{'+' if pi > 0 else '-'}  E_level =  {E:.4f} MeV  ITERATIONS =     0")
        sav.append((f"energy_{n}", E))
        for m, (c, q) in enumerate(zip(ch, info), 1):
            made[n, m] = v[m - 1]
            text = f"G  =  {w[m - 1] / 1e3:.6f} keV      " if E > q["threshold"] else f"C  =  {abs(w[m - 1]):.6f} fm^(-1/2)"
            out.append(f"  R =  {c[0]}  l =   {c[2]}  s =  {c[1]}  {text}  g_int =     {printed[m - 1]:.6f} MeV^(1/2)   g_ext =  (0.000000,0.000000) MeV^(1/2) ")
            sav.append((f"width_{n}_{m}", y[m - 1]))
        out.append("")
    os.makedirs(run.output_dir, exist_ok=True)
    write = lambda n, t: open(run.path(n), "w", encoding="utf-8").write(t)
    write("parameters.out", "\n".join(out))
    write("param.sav", "".join(f"{n} {v:.7e} 1e-3\n" for n, v in sav))
    if cov is not None:
        write("covariance.dat", "".join(" ".join(map(str, r)) + "\n" for r in cov))
    return made


def fitted(tmp_path, change=1.0, gamma=(0.012, None), cov=(4e-8, 1e-9, 4e-8), sampled=False):
    """A run with a fit of two widths, one for each level."""
    from azplot import physics
    x = np.random.default_rng(0).normal([5e4, 2e4], 1e3, (50, 8, 2))
    c, params, run, _ = decked_run(tmp_path, x, TWO)
    g, info = [gamma[0], 0.02], run.pair_info(1)
    made = write_fit(run, TWO, [[v] for v in g], change, 1.3 if sampled else 1.0, cov and [[cov[0], cov[1]], [cov[1], cov[2]]])
    slope = [physics.level_factor(v[4][0][2], v[2] - info["threshold"], info["m1"], info["m2"], info["z1"] * info["z2"], info["radius"])[2] for v in TWO]
    return run, params, [(made[1, 1], g[0], slope[0]), (made[2, 1], g[1], slope[1])]


def another_fit(tmp_path, levels, g, cov=None):
    """The fit of another run, with its own deck."""
    from azplot.run import Run
    from tests.made_chain import write_run
    k = sum(len(v[4]) for v in levels)
    out, deck = write_run(tmp_path, np.ones((20, 4, k)) * [c[4] for v in levels for c in v[4]], np.zeros((20, 4)), levels)
    os.remove(os.path.join(out, "param.mcmc"))
    run = Run(out, deck)
    return run, write_fit(run, levels, g, cov=cov)


def test_a_fit_with_its_levels_in_another_order(tmp_path):
    _, params, own, _ = decked_run(tmp_path / "chain", np.random.default_rng(0).normal([5e4, 2e4], 1e3, (50, 8, 2)), TWO)
    run, made = another_fit(tmp_path / "fit", TWO[::-1], [[0.05], [0.10]], cov=[[1e-6, 0], [0, 4e-6]])
    f = cs.fit_values(run, params, None, own.path("param.mcmc"), own)
    assert f[0]["value"] == pytest.approx(made[2, 1]) and f[1]["value"] == pytest.approx(made[1, 1])
    one = cs.fit_values(*another_fit(tmp_path / "same", TWO, [[0.10], [0.05]], cov=[[4e-6, 0], [0, 1e-6]])[:1], params, None, own.path("param.mcmc"), own)
    assert [f[i]["error"] for i in (0, 1)] == [pytest.approx(one[i]["error"]) for i in (0, 1)], "each with its own row of the covariance"


def test_a_fit_without_a_common_level(tmp_path):
    """As many levels and channels, but others: nothing of it belongs beside the chain."""
    _, params, own, _ = decked_run(tmp_path / "chain", np.random.default_rng(0).normal([5e4, 2e4], 1e3, (50, 8, 2)), TWO)
    run, _ = another_fit(tmp_path / "fit", [(2.5, 1, 15.0, 1, [(1, 0.5, 2, 0, 5e4)]), (3.5, -1, 17.5, 1, [(1, 0.5, 3, 0, 2e4)])], [[0.05], [0.10]])
    notes = []
    assert cs.fit_values(run, params, notes, own.path("param.mcmc"), own) == {} and "none of the levels and channels" in notes[0]


def test_a_closed_channel_in_the_fit(tmp_path):
    """It is in the sum over the channels of the level, so it changes the width of the open one. Its own value is an ANC."""
    levels = [(0.5, 1, 9.0, 1, [(1, 0.5, 1, 0, 5e4), (2, 0.5, 0, 0, 1.0)])]
    _, params, run, _ = decked_run(tmp_path, np.random.default_rng(0).normal([5e4, 1.0], [1e3, 0.1], (50, 8, 2)), levels)
    assert [p.kind for p in params] == ["width", "anc"]
    alone = write_fit(run, levels, [[0.3, 0.0005]])[1, 1]
    made = write_fit(run, levels, [[0.3, 1.0]], shown=np.array([1.0, 0.0005]), cov=[[1e-6, 0], [0, 1e-6]])
    f = cs.fit_values(run, params)
    assert f[0]["value"] == pytest.approx(made[1, 1]) and f[1]["value"] == pytest.approx(made[1, 2]) and abs(alone / made[1, 1] - 1) > 0.05
    assert f[0]["error"] > 0 and f[1]["error"] > 0


def test_a_level_of_the_fit_without_an_energy(tmp_path):
    run, params, widths = fitted(tmp_path)
    text = open(run.path("parameters.out"), encoding="utf-8").read()
    with open(run.path("parameters.out"), "w", encoding="utf-8") as f:
        f.write(text.replace("11.0000 MeV", "nan MeV"))
    f = cs.fit_values(run, params)
    assert list(f) == [1] and f[1]["value"] == pytest.approx(widths[1][0], rel=1e-5)


def test_fit_error_from_the_covariance(tmp_path):
    run, params, widths = fitted(tmp_path)
    for i, f in cs.fit_values(run, params).items():
        width, g, dS = widths[i]
        assert f["value"] == pytest.approx(width, rel=1e-5) and f["error"] == pytest.approx(2 * f["value"] * 2e-4 / g / (1 + g * g * dS), rel=1e-3) and not f["note"]


def test_fit_error_only_when_the_formula_holds(tmp_path):
    run, params, widths = fitted(tmp_path, change=1.01)
    f = cs.fit_values(run, params)[0]
    assert f["value"] == pytest.approx(1.01 * widths[0][0], rel=1e-5) and f["error"] is None and "0.1 %" in f["note"]


def test_the_sampler_wrote_over_the_widths_of_the_fit(tmp_path):
    """AZURE2's sampler rewrites parameters.out, so the values of the fit are those of param.sav."""
    run, params, widths = fitted(tmp_path, sampled=True)
    f = cs.fit_values(run, params)
    assert f[0]["value"] == pytest.approx(widths[0][0], rel=1e-5) and f[0]["error"] is not None
    run, params, _ = fitted(tmp_path / "b", sampled=True, change=1.01)
    assert cs.fit_values(run, params) == {}, "neither the formula nor the printed width gives the fit"


def test_fit_without_a_covariance_that_belongs_to_it(tmp_path):
    run, params, widths = fitted(tmp_path, cov=None)
    f = cs.fit_values(run, params)[0]
    assert f["value"] == pytest.approx(widths[0][0], rel=1e-5) and f["error"] is None and "covariance.dat" in f["note"]
    with open(run.path("covariance.dat"), "w", encoding="utf-8") as h:
        h.write("1e-8 0 0\n0 1e-8 0\n0 0 1e-8\n")
    f = cs.fit_values(run, params)[0]
    assert f["error"] is None and "3" in f["note"] and "2" in f["note"]
    with open(run.path("covariance.dat"), "w", encoding="utf-8") as h:
        h.write("1e-8 0\n0 1e-8\n")
    old = os.path.getmtime(run.path("param.sav")) - 3600
    os.utime(run.path("covariance.dat"), (old, old))
    f = cs.fit_values(run, params)[0]
    assert f["error"] is None and "older" in f["note"]


def test_a_fit_of_another_model_in_the_same_folder(tmp_path):
    """A later fit with other levels leaves its files beside the chain."""
    run, params, _ = fitted(tmp_path)
    text = open(run.path("param.sav"), encoding="utf-8").read()
    with open(run.path("param.sav"), "w", encoding="utf-8") as f:
        f.write(text + "energy_3 14.0 0\nwidth_3_1 0.1 0\n")
    notes = []
    assert cs.fit_values(run, params, notes) == {} and notes == ["The fit in this folder has other levels or channels than the chain (3 levels against 2), so it is of another model."]


def test_a_width_that_the_fit_did_not_use_has_no_value(tmp_path):
    run, params, _ = fitted(tmp_path, gamma=(0.0, None))
    assert list(cs.fit_values(run, params)) == [1]


def test_a_negative_amplitude_of_the_fit(tmp_path):
    """AZURE2 prints the width of a negative amplitude without its sign."""
    run, params, widths = fitted(tmp_path, gamma=(-0.012, None))
    text = open(run.path("parameters.out"), encoding="utf-8").read()
    with open(run.path("parameters.out"), "w", encoding="utf-8") as f:
        f.write(text.replace("G  =  -", "G  =  "))
    f = cs.fit_values(run, params)[0]
    assert f["value"] == pytest.approx(widths[0][0], rel=1e-5) and f["value"] < 0 and f["error"] > 0


def test_data_that_nobody_counted_are_not_the_same():
    seg = dict(file="a.dat", entrance=1, exit=1, angle=0, isdiff=1)
    runs = [type("R", (), {"segments": lambda self, n=n: ([dict(seg, n=n)], []), "output_dir": "nowhere", "deck": Data.deck})() for n in (5, 5, None, None)]
    assert cs.same_data(runs[0], runs[1]) and not cs.same_data(runs[2], runs[3]) and not cs.same_data(runs[0], runs[2])


def test_output_left_from_an_earlier_calculation(tmp_path):
    """AZURE2 writes the output of every data set that it could read. A file much older than the others was not written by the last calculation."""
    segs = [dict(file="p0.dat", path=str(tmp_path / "p0.dat"), entrance=1, exit=2, angle=0, isdiff=1, n=200, channel="p0"),
            dict(file="n0.dat", path=str(tmp_path / "n0.dat"), entrance=1, exit=7, angle=0, isdiff=1, n=115, channel="n0")]
    (tmp_path / "p0.dat").write_text("1 2 3 4\n")
    for r, when in ((2, 2_000_000_000), (7, 2_000_000_000 - 4_000)):
        f = tmp_path / f"AZUREOut_aa=1_R={r}.out"
        f.write_text("1\n")
        os.utime(f, (when, when))
    run = type("R", (), {"segments": lambda self: ([dict(s) for s in segs], []), "output_dir": str(tmp_path)})()
    assert [s["channel"] for s in cs.left_over(run)] == ["n0"] and cs.points(run) == 200
    note = cs.left_over_note(run)
    assert note == ("The last calculation in this folder wrote no output for n0 (1 data set), so these data were most likely not used. "
                    "The deck names n0.dat, which is not there.")
    os.utime(tmp_path / "AZUREOut_aa=1_R=7.out", (2_000_000_000, 2_000_000_000))
    (tmp_path / "n0.dat").write_text("1 2 3 4\n")
    assert cs.left_over(run) == [] and cs.points(run) == 315 and cs.left_over_note(run) is None


def test_a_data_file_that_is_not_there(tmp_path):
    """Without output of an earlier calculation there is no other sign that AZURE2 left it out."""
    segs = [dict(file=n, path=str(tmp_path / n), entrance=1, exit=2, angle=0, isdiff=1, n=5, channel="p0") for n in ("p0.dat", "gone.dat")]
    (tmp_path / "p0.dat").write_text("1 2 3 4\n")
    (tmp_path / "AZUREOut_aa=1_R=2.out").write_text("1\n")
    run = type("R", (), {"segments": lambda self: ([dict(s) for s in segs], []), "output_dir": str(tmp_path)})()
    note = cs.left_over_note(run)
    assert "gone.dat" in note and "p0.dat" not in note and "not there" in note
    (tmp_path / "gone.dat").write_text("1 2 3 4\n")
    assert cs.left_over_note(run) is None
