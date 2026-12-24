"""Wigner limits and Coulomb functions against a report made before, with other code.

That report used the proton mass (938.272 MeV) as its mass unit, with its own reduced masses
(e.g. mu = 2.1014 u for 7Li+3He). The app uses the atomic mass unit and the deck's masses; here
we pass the report's constants explicitly to check the formulas and the Coulomb code path.
"""
import math

import pytest

from azplot import physics

MP = 938.272088


def test_formal_wigner_reproduces_report():
    # (mu from report, a from deck, gamma_W^2 from report)
    cases = [(2.1014, 4.69725, 1.3425), (0.9001, 4.31212, 3.7190), (1.609, 4.56389, 1.8572),
             (2.403, 4.766, 1.1403)]
    for mu, a, ref in cases:
        # choose m1, m2 with the given reduced mass: m1 = m2 = 2 mu
        g = physics.wigner_limit(2 * mu, 2 * mu, a, mass_unit=MP)
        assert g == pytest.approx(ref, rel=2e-3), (mu, a)


def test_formal_wigner_amu_vs_report_unit():
    g_amu = physics.wigner_limit(3.0, 7.0, 4.69725)
    g_mp = physics.wigner_limit(3.0, 7.0, 4.69725, mass_unit=MP)
    assert g_amu / g_mp == pytest.approx(MP / physics.AMU)


@pytest.mark.parametrize("l,P,S,dSdE,gobs,Gobs", [
    (0, 5.4242e-02, -1.2358, 1.1127, 0.5383, 0.0584),
    (1, 1.6664e-02, -1.7368, 8.5952e-01, 0.6233, 0.0208),
])
def test_observed_wigner_reproduces_report(l, P, S, dSdE, gobs, Gobs):
    E = 18.43 - 17.7883   # E_x - threshold, as tabulated (0.6417 MeV)
    ow = physics.observed_wigner(l, E, 2 * 2.1014, 2 * 2.1014, 6, 4.69725, mass_unit=MP)
    assert ow["S"] == pytest.approx(S, abs=6e-4)
    assert ow["dSdE"] == pytest.approx(dSdE, rel=1e-3)
    assert ow["P"] == pytest.approx(P, rel=1e-3)   # E is rounded to 0.1 keV in the report
    assert ow["gW2_obs"] == pytest.approx(gobs, abs=6e-4)
    assert ow["GammaW_obs"] == pytest.approx(Gobs, abs=6e-4)


def test_neutral_channel_is_hard_sphere():
    # l = 0 neutral: P = rho, S = 0
    P, S = physics.coulomb_PS(0, 1.0, 1.0, 9.0, 0, 4.0)
    k = (2 * physics.reduced_mass(1.0, 9.0) * physics.AMU * 1.0) ** 0.5 / physics.HBARC
    assert P == pytest.approx(k * 4.0, rel=1e-9)
    assert S == pytest.approx(0.0, abs=1e-9)


def test_kinematics_roundtrip():
    kin = physics.Kinematics(1.00782, 11.0093, 15.9572)
    for f in physics.FRAMES:
        assert kin.to_ecm(f, kin.from_ecm(f, 1.234)) == pytest.approx(1.234)
    assert kin.from_ecm("Elab", 1.6508746355) == pytest.approx(1.80200, abs=1e-5)


def test_jpi_tex():
    assert physics.jpi_tex(1.0, -1) == "$1^{-}$"
    assert physics.jpi_tex(1.5, 1) == "$3/2^{+}$"


def test_two_requests_at_once_do_not_disturb_each_other():
    """mpmath has one working precision for the whole process: two threads raised it for good, and the server came to a stop."""
    import threading
    import mpmath
    before, out = mpmath.mp.prec, []
    args = [(l, e, 7.016, 3.016, 6, 4.51) for l in (0, 1, 2) for e in (0.31, 1.13, 2.71)]
    threads = [threading.Thread(target=lambda: out.append([physics.coulomb_PS(*a) for a in args])) for _ in range(3)]
    try:
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        after = mpmath.mp.prec
    finally:
        mpmath.mp.prec = before
    assert after == before and out[0] == out[1] == out[2] == [physics.coulomb_PS(*a) for a in args]


def test_the_same_channel_is_worked_out_once():
    import time
    a = (3, 0.4321, 7.016, 3.016, 6, 4.51)
    first = physics.coulomb_PS(*a)
    t0 = time.perf_counter()
    assert all(physics.coulomb_PS(*a) == first for _ in range(100)) and time.perf_counter() - t0 < 0.05


def test_widths_and_ancs_as_azure2_makes_them():
    """Printed by AZURE2 itself (menu 3, 17F at 3.103 MeV 1/2-): an open p + 16O channel beside a closed alpha + 13N one."""
    p = physics.level_factor(1, 3.103 - 0.60027, 1.00782503, 15.99491462, 8, 5.0)
    a = physics.level_factor(0, 3.103 - 5.8187, 4.00260325, 13.00573861, 14, 5.0)
    v, slope = physics.observed([p, a, None], [0.141586, -0.056106, 0.04])
    assert v[0] == pytest.approx(21771.263, rel=2e-5) and v[1] == pytest.approx(-200.0, rel=2e-5) and math.isnan(v[2])
    # without the closed channel the width of the open one is wrong
    assert physics.observed([p], [0.141586])[0][0] == pytest.approx(21797.7, rel=2e-5)
    # the derivatives, against differences
    for d in range(2):
        g = [0.141586, -0.056106, 0.04]
        up, down = ([*g[:d], g[d] + h, *g[d + 1:]] for h in (1e-6, -1e-6))
        numeric = (physics.observed([p, a, None], up)[0] - physics.observed([p, a, None], down)[0]) / 2e-6
        assert slope[:2, d] == pytest.approx(numeric[:2], rel=1e-5)


def test_a_closed_channel_far_below_and_near_its_threshold():
    """17F ground state, bound by 600 keV: AZURE2 prints C = 1.05 fm^-1/2 for 0.805902 MeV^1/2."""
    f = physics.level_factor(2, -0.60027, 1.00782503, 15.99491462, 8, 5.0)
    assert physics.observed([f], [0.805902])[0][0] == pytest.approx(1.05, rel=2e-4)
    f = physics.level_factor(0, -20.0, 1.00866, 12.0, 0, 4.0)                        # a neutron: S = -(kappa a) for l = 0, so W = exp(-kappa a)
    k = math.sqrt(2 * physics.reduced_mass(1.00866, 12.0) * physics.AMU * 20.0) / physics.HBARC
    assert f[2] == pytest.approx(4.0 * k / (2 * 20.0), rel=1e-6) and f[1] == pytest.approx(
        2 * physics.reduced_mass(1.00866, 12.0) * physics.AMU * 4.0 / physics.HBARC ** 2 * math.exp(2 * k * 4.0), rel=1e-6)
