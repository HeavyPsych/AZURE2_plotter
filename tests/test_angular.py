"""The angle range of the extrapolated curves, and the angular distribution calculated at one energy from the curves of a run."""
import copy

import numpy as np
import pytest
from fastapi.testclient import TestClient

import server
from azplot import angular, plotly_fig, render

from .made_run import SEP, block, drawn, made_run, panel, seg
from .test_page_logic import NODE, js

E = np.linspace(1.0, 3.0, 81)
FEW = np.array([1.2, 1.503, 2.0, 2.6])
ANGLES = np.arange(30.0, 171.0, 10.0)
LAB = 13.00783 / 12                                   # E_lab / E_cm of p + 12C


def shape(e, th, e2=1.0):
    """A cross section with a resonance and Legendre terms, over the Rutherford shape"""
    x = np.cos(np.radians(th))
    return (0.02 / np.sin(np.radians(th) / 2) ** 4 * (1 + 0.3 * x) + 0.4 / (1 + ((e - 2.0) / 0.15) ** 2) * (1 + x ** 2)) * e2


def curve(th, e=E):
    b = block(e, th, shape(e, th), 0, 1)
    return b[:, [0, 1, 2, 3, 4]]


@pytest.fixture
def run(tmp_path):
    """Data at three angles, calculated curves at every 10 deg c.m., and one distribution measured at 2 MeV"""
    sets = [(seg(f"d{a:.0f}.dat", angle=a, isdiff=4), block(FEW, a, shape(FEW, a), shape(FEW, a) * 1.02, 0.01)) for a in (60.0, 90.0, 150.0)]
    th = np.array([40.0, 80.0, 120.0])
    sets.append((seg("ad.dat", angle=(30, 130), isdiff=4), block(np.full(3, 2.0), th, shape(2.0, th), shape(2.0, th), 0.01)))
    tests = [f"1 1 1 {1.0 * LAB:.5f} {3.0 * LAB:.5f} {0.025 * LAB:.5f} {a} {a} 0 5" for a in ANGLES]
    return made_run(tmp_path, sets, tests=tests, extraps={(1, 1): [curve(a) for a in ANGLES]})


def calc(energy, frame="Ecm", **more):
    return dict(dict(kind="calc", entrance=1, exit=1, energy=energy, eframe=frame, label="calc"), **more)


# ---------------------------------------------------------------- the angle range of the extrapolated curves
def _angles(run, X, **more):
    """The c.m. angles of the extrapolated curves that both views draw"""
    out = []
    for view in drawn(panel(dict(kind="data", segment=1, label="a"), dict(kind="data", segment=2, label="b"), dict(kind="data", segment=3, label="c"),
                            extrap=dict(dict(show=True), **X), **more), run):
        out.append(sorted(int(a) for x, y in view[1] for a in ANGLES if len(y) == len(E) and np.allclose(y, shape(E, a) * 1e3)))
    assert out[0] == out[1]
    return out[0]


@pytest.mark.parametrize("X, left", [({}, [60, 90, 150]), (dict(amin=80), [90, 150]), (dict(amax=100), [60, 90]), (dict(amin=80, amax=100), [90]),
                                     (dict(amin=100, amax=80), [90]), (dict(amin=90, amax=90), [90]), (dict(amin=160), [])])
def test_only_the_curves_at_the_chosen_angles(run, X, left):
    assert _angles(run, X) == left


def test_a_range_without_any_curve_is_said(run):
    lay = panel(dict(kind="fit", segment=2, label="b"), extrap=dict(show=True, fit=False, amin=160))
    for view in drawn(lay, run):
        assert len(view[1]) == 1 and any("chosen angle range" in w for w in view[4])        # and the fit stays


def test_the_range_holds_for_curves_added_by_hand_too(run):
    lay = panel(*[dict(kind="extrap", test=k, label=f"{k}") for k in range(1, len(ANGLES) + 1)], extrap=dict(amin=55, amax=85))
    for view in drawn(lay, run):
        assert len(view[1]) == 3 and not view[4], view[4]


def test_the_surface_is_made_of_the_curves_at_the_chosen_angles(run):
    def surface(**X):
        lay = dict(panels=[dict(row=0, col=0, view="surface", channel=dict(run="r", entrance=1, exit=1), extrap=dict(dict(show=True), **X), series=[])])
        F, _ = plotly_fig.build_plotly(copy.deepcopy(lay), {"r": run}.get)
        s = next(t for t in F["data"] if t["type"] == "surface")
        y = np.array([v for r in s["y"] for v in (r if isinstance(r, list) else [r]) if v is not None], float)
        return y.min(), y.max()
    assert surface() == pytest.approx((30, 170))
    assert surface(amin=50, amax=120) == pytest.approx((50, 150))        # the data set at 150 deg keeps the fit at its own energies


def test_a_distribution_is_cut_at_the_chosen_angles(run):
    for view in drawn(panel(calc(1.7), x_bottom="angle", extrap=dict(amin=50, amax=120)), run):
        assert view[1][0][0].min() == pytest.approx(50) and view[1][0][0].max() == pytest.approx(120)


# ---------------------------------------------------------------- the distribution at one energy
@pytest.mark.parametrize("ecm", [1.0125, 1.7, 2.0, 2.0137, 2.95])
def test_the_curve_is_that_of_the_calculation(run, ecm):
    for view in drawn(panel(calc(ecm), x_bottom="angle"), run):
        x, y = view[1][0]
        assert x.min() == pytest.approx(30) and x.max() == pytest.approx(170) and len(x) > 100
        assert np.allclose(y, shape(ecm, x) * 1e3, rtol=0.004), view[4]


def test_the_energy_can_be_given_in_every_frame(run):
    want = drawn(panel(calc(1.7), x_bottom="angle"), run)[0][1][0][1]
    for frame, e in (("Elab", 1.7 * LAB), ("Ex", 1.7 + SEP)):
        assert np.allclose(drawn(panel(calc(e, frame), x_bottom="angle"), run)[0][1][0][1], want, rtol=1e-4)


def test_the_s_factor_of_the_curve(run):
    got = drawn(panel(calc(1.7), x_bottom="angle", quantity="S"), run)[0][1][0]
    b = block([1.7], 90.0, shape(1.7, 90.0), 0, 1)
    assert np.interp(90.0, *got) == pytest.approx(b[0, 4], rel=2e-3)


def test_a_cross_section_that_is_not_elastic_is_interpolated_too(tmp_path):
    f = lambda e, th: 0.1 + 0.05 * np.cos(np.radians(th)) ** 2 * e
    run = made_run(tmp_path, [(seg("a.dat", angle=60.0, isdiff=4, exit=2), block(FEW, 60.0, 0.1, 0.1, 0.01))],
                   tests=[f"1 1 2 {LAB:.5f} {3 * LAB:.5f} {0.025 * LAB:.5f} {a} {a} 0 5" for a in ANGLES], extraps={(1, 2): [block(E, a, f(E, a), 0, 1)[:, :5] for a in ANGLES]})
    x, y = drawn(panel(calc(1.7, exit=2), x_bottom="angle"), run)[0][1][0]
    assert np.allclose(y, f(1.7, x) * 1e3, rtol=1e-3)


@pytest.mark.parametrize("ecm, word", [(0.5, "outside"), (9.0, "outside")])
def test_an_energy_that_was_not_calculated_is_said(run, ecm, word):
    for view in drawn(panel(calc(ecm), x_bottom="angle"), run):
        assert not view[1] and any(word in w and "1.08" in w and "3.25" in w for w in view[4]), view[4]


def test_too_few_angles_are_said(tmp_path):
    run = made_run(tmp_path, [(seg("a.dat", angle=60.0, isdiff=4), block(FEW, 60.0, 0.1, 0.1, 0.01))],
                   tests=[f"1 1 1 {LAB:.5f} {3 * LAB:.5f} {0.025 * LAB:.5f} {a} {a} 0 5" for a in (60, 90)], extraps={(1, 1): [curve(60.0), curve(90.0)]})
    for view in drawn(panel(calc(1.7), x_bottom="angle"), run):
        assert not view[1] and any("2 angles" in w and "test segments" in w for w in view[4]), view[4]


def test_angles_far_apart_are_said(tmp_path):
    a4 = (30.0, 60.0, 110.0, 160.0)
    run = made_run(tmp_path, [(seg("a.dat", angle=60.0, isdiff=4), block(FEW, 60.0, 0.1, 0.1, 0.01))],
                   tests=[f"1 1 1 {LAB:.5f} {3 * LAB:.5f} {0.025 * LAB:.5f} {a} {a} 0 5" for a in a4], extraps={(1, 1): [curve(a) for a in a4]})
    assert any("50° apart" in w for w in drawn(panel(calc(1.7), x_bottom="angle"), run)[0][4])


def test_against_an_energy_it_is_left_out_and_said(run):
    for view in drawn(panel(calc(1.7), dict(kind="fit", segment=1, label="f"), x_bottom="Ex"), run):
        assert len(view[1]) == 1 and any("Angle (c.m.)" in w for w in view[4])


def test_nowhere_hides_it_as_it_hides_the_curves_it_is_made_of(run):
    lay = dict(panel(calc(1.7), x_bottom="angle"), figure=dict(extrap="none"))
    assert all(not v[1] for v in drawn(lay, run))


# ---------------------------------------------------------------- the points measured near that energy
def test_the_points_near_the_energy_stand_with_the_curve(run):
    near = calc(1.5, kind="near", window=0.01, label="data")
    for view in drawn(panel(calc(1.5), near, x_bottom="angle"), run):
        x, y, bars = view[0][0]
        assert sorted(np.round(x)) == [60, 90, 150] and np.allclose(sorted(y), sorted(shape(1.503, x) * 1020), rtol=1e-6) and np.allclose(bars, 10.0)


def test_a_measured_distribution_counts_and_one_point_per_angle(run):
    for view in drawn(panel(calc(2.0, kind="near", window=0.7, label="data"), x_bottom="angle"), run):
        assert sorted(np.round(view[0][0][0])) == [40, 60, 80, 90, 120, 150]          # the nearest energy of each set, not all in the window


def test_no_point_near_the_energy_is_said(run):
    for view in drawn(panel(calc(1.7), calc(1.7, kind="near", window=0.01, label="data"), x_bottom="angle"), run):
        assert len(view[1]) == 1 and any("no point" in w and "0.01 MeV" in w for w in view[4])


def test_what_the_page_gets_to_offer(run, monkeypatch):
    monkeypatch.setattr(server, "registry_run", lambda i: ({}, run))
    got = TestClient(server.app).get("/api/runs/r/segments").json()
    assert got["angular"] == [dict(entrance=1, exit=1, channel="p0", angles=15, theta=[30.0, 170.0], step=10.0,
                                   range=dict(Ecm=pytest.approx([1, 3]), Elab=pytest.approx([1.084, 3.252], abs=1e-3), Ex=pytest.approx([1 + SEP, 3 + SEP], abs=1e-3)))]
    assert got["extrap"][3]["theta"] == [60.0, 60.0]


def test_a_layout_with_it_can_be_saved_and_read(run):
    lay = render.normalize(panel(calc(1.7), calc(1.7, kind="near")))
    s, n = lay["panels"][0]["series"]
    assert (s["energy"], s["eframe"], n["window"]) == (1.7, "Ecm", 0.02) and render.normalize(lay) == lay


def test_wide_numbers_get_room_beside_the_colour_bar(run):
    def width(unit):
        lay = dict(panels=[dict(row=0, col=0, view="heatmap", y_unit=unit, channel=dict(run="r", entrance=1, exit=1), extrap=dict(show=True), series=[])])
        return plotly_fig.build_plotly(copy.deepcopy(lay), {"r": run}.get)[0]["layout"]["xaxis"]["domain"][1]
    assert width("ub") < width("b") - 0.02                 # 5x10^6 beside 5


# ---------------------------------------------------------------- the page
@pytest.mark.skipif(NODE is None, reason="needs Node.js")
def test_what_the_page_adds_and_which_curves_it_lists():
    got = js("layout.js", r"""
      const meta = { palette: ["#000000", "#E69F00", "#56B4E9"], defaults: { series: { label: null, color: null } } }, ch = { entrance: 1, exit: 2 };
      const both = m.angularSeries(meta, [], "r", ch, { energy: 2.5, eframe: "Elab", window: 0.02 });
      const one = m.angularSeries(meta, both, "r", ch, { energy: 3, eframe: "Ex", window: 0 });
      const own = { ...both[0], label: "mine" }, X = { amin: 60, amax: null };
      return { kinds: [...both, ...one].map((s) => [s.kind, s.color, s.label]), moved: m.setAngular(both[1], { energy: 3 }).label, mine: m.setAngular(own, { energy: 3 }).label,
        inside: [[30, 30], [60, 60], [40, 90], null].map((theta) => m.insideAngles({ theta }, X)), open: m.insideAngles({ theta: [30, 30] }, undefined) };""")
    assert got["kinds"] == [["near", "#E69F00", r"$E_\mathrm{lab} = 2.5 \pm 0.02$ MeV"], ["calc", "#E69F00", r"$E_\mathrm{lab} = 2.5$ MeV"], ["calc", "#56B4E9", "$E_x = 3$ MeV"]]
    assert got["moved"] == r"$E_\mathrm{lab} = 3$ MeV" and got["mine"] == "mine" and got["inside"] == [False, True, True, True] and got["open"]
