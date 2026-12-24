"""The .extrap switches (figure.extrap, panel.extrap): which curves are found, and what both renderers draw.
The run is the p11B snapshot with test segments and .extrap blocks written here, made from its own fit columns."""
import copy
import json
import os
import re
import shutil

import numpy as np
import pytest

from azplot import blocks, plotly_fig as pf, render
from azplot.export import export_layout
from azplot.run import Run
from tests.conftest import P11B_DECK, P11B_RUN

A0 = (1, 2)
LOW, HIGH = 0.1, 6.0            # E_c.m. range of the written curves (MeV), wider than any a0 data


def _segment(run, angle):
    return next(s for s in run.segments()[0] if (s["entrance"], s["exit"]) == A0 and abs(s["angle"] - angle) < 0.01)


def _curve(run, angle, scale=1.0, step=0.01):
    """5-column block that follows the fit of the a0 segment at this deck angle"""
    b, _ = run.block(_segment(run, angle)["order"])
    b = b[np.unique(b[:, 0], return_index=True)[1]]
    e = np.unique(np.concatenate([np.arange(LOW, HIGH, step), b[:, 0]]))
    col = lambda k: np.interp(e, b[:, 0], b[:, k])
    pairs = run.deck.pairs
    return np.column_stack([e, e + b[0, 1] - b[0, 0], blocks.theta_cm(angle, e, pairs[1], pairs[2]), scale * col(3), scale * col(4)])


def _make(folder, curves):
    """curves: (isDiff, amin, amax, astep, [curves]) -> a Run in this folder"""
    src = Run(P11B_RUN, P11B_DECK, label="src")
    out = os.path.join(folder, "output")
    shutil.copytree(P11B_RUN, out)
    deck = os.path.join(folder, "p.azr")
    text = open(P11B_DECK, encoding="utf-8").read()
    f = src.kinematics(1).lab_factor                         # the deck's energies are lab ones
    lines = "".join(f"1 1 2 {LOW * f:.6f} {HIGH * f:.6f} {0.01 * f:.6f} {lo} {hi} {st} {d} 0\n" for d, lo, hi, st, _ in curves)
    text = re.sub(r"<segmentsTest>\n.*?</segmentsTest>", lambda m: f"<segmentsTest>\n{lines}</segmentsTest>", text, flags=re.S)
    open(deck, "w", encoding="utf-8").write(text)
    for f in os.listdir(out):
        if f.endswith(".extrap"):
            os.remove(os.path.join(out, f))
    if curves:
        with open(os.path.join(out, "AZUREOut_aa=1_R=2.extrap"), "w", encoding="utf-8") as f:
            for *_, make in curves:
                for part in make(src):
                    np.savetxt(f, part, fmt="%18.10e")
                f.write("\n\n")
    return Run(out, deck, label="with curves")


@pytest.fixture(scope="module")
def run(tmp_path_factory, p11b):
    def fixed(theta):                                        # at a c.m. angle nobody measured
        def make(r):
            c = _curve(r, 160.0)
            c[:, 2] = theta
            return [c]
        return make
    return _make(str(tmp_path_factory.mktemp("ex")), [
        (1, 160, 160, 0, lambda r: [_curve(r, 160.0)]),                       # 1: at a lab angle
        (5, 67.5, 67.5, 0, fixed(67.5)),                                      # 2: 67.5 c.m.; the data at 67.5 lab are at 71 to 73
        (1, 135, 140, 5, lambda r: [_curve(r, 135.0), _curve(r, 140.0)]),     # 3: two angles in one test segment
        (5, 30, 30, 0, fixed(30.0)),                                          # 4: no data there
    ])


def _panel(run, angle, view="2d", **p):
    s = _segment(run, angle)
    q = dict(row=0, col=0, view=view, x_bottom="Ecm", series=[dict(run="r", segment=s["order"], kind="data", label="Data"),
             dict(run="r", segment=s["order"], kind="fit", label="Fit", color="#D55E00")])
    if view != "2d":
        q["channel"] = dict(run="r", entrance=1, exit=2)
    q.update(p)
    return dict(runs={}, figure=dict(rows=1, cols=1), panels=[q])


def _plotly(lay, run):
    return pf.build_plotly(copy.deepcopy(lay), {"r": run}.get)


def _lines(lay, run):
    """matplotlib's curves (dashed or solid) and x limits"""
    with render._Style(lay):
        fig, meta = render.build_figure(copy.deepcopy(lay), {"r": run}.get)
        ax = meta["axes"][0]["ax"]
        out = [(ln.get_linestyle(), ln.get_xydata().copy()) for ln in ax.get_lines() if ln.get_linestyle() in ("-", "--") and len(ln.get_xdata()) > 2]
        lim = ax.get_xlim()
        fig.clear()
    return out, lim, meta["warnings"]


def _named(fig, name):
    return [t for t in fig["data"] if t.get("name") == name]


# ------------------------------------------------------------------ finding the curve
@pytest.mark.parametrize("angle, want", [(160.0, (1, 0)), (67.5, None), (135.0, (3, 0)), (140.0, (3, 1)), (165.0, None)])
def test_a_curve_is_found_by_its_cm_angle(run, angle, want):
    s = _segment(run, angle)
    b, _ = run.block(s["order"])
    hit = render.match_extrap(render.extrap_curves(run, *A0, "xs_diff"), b, s["isdiff"])
    assert [(c["test"], c["part"]) for c in hit] == ([want] if want else [])


def test_data_at_a_fixed_cm_angle_find_the_curve_at_that_angle(run):
    """data converted to lab angles from a fixed c.m. angle: the deck angles (63.045 lab, 67.5 c.m.) never agree"""
    b, _ = run.block(_segment(run, 67.5)["order"])
    b = b.copy()
    b[:, 2] = 67.5
    curves = render.extrap_curves(run, *A0, "xs_diff")
    assert [c["test"] for c in render.match_extrap(curves, b, 1)] == [2]
    b[:, 2] = 67.8                                           # another angle, 0.3 degree away
    assert render.match_extrap(curves, b, 1) == []


def test_angles_of_a_curve_name_their_frame(run):
    labels = [e["label"] for e in run.extrap_blocks()]
    assert "160°" in labels[0] and "c.m." not in labels[0]
    assert "67.5° c.m." in labels[1] and "135-140°" in labels[2]


# ------------------------------------------------------------------ 2D panels
def test_off_by_default_and_no_curve_is_added(run):
    fig, meta = _plotly(_panel(run, 160.0), run)
    assert not _named(fig, "extrapolation") and not meta["warnings"]


@pytest.mark.parametrize("how", ["figure", "panel"])
def test_the_curve_continues_the_fit_in_both_renderers(run, how):
    lay = _panel(run, 160.0, **(dict(extrap=dict(show=True)) if how == "panel" else {}))
    if how == "figure":
        lay["figure"]["extrap"] = "all"
    fig, meta = _plotly(lay, run)
    t, = _named(fig, "extrapolation")
    b, _ = run.extrap_block(1)
    np.testing.assert_allclose(np.asarray(t["x"], float), b[:, 0])
    np.testing.assert_allclose(np.asarray(t["y"], float), b[:, 3] * 1e3)          # mb/sr, the default unit
    assert t["line"]["dash"] == "dash" and t["line"]["color"] == _named(fig, "Fit")[0]["line"]["color"]
    assert meta["warnings"] == []
    lines, lim, _ = _lines(lay, run)
    dashed, = [xy for ls, xy in lines if ls == "--"]
    np.testing.assert_allclose(dashed, np.column_stack([b[:, 0], b[:, 3] * 1e3]))
    assert lim[0] < LOW + 0.01 and lim[1] > HIGH - 0.02                            # the axes open on the whole curve
    np.testing.assert_allclose(fig["layout"]["xaxis"]["range"], lim)


def test_the_curve_can_replace_the_fit_and_take_its_own_look(run):
    lay = _panel(run, 160.0, extrap=dict(show=True, fit=False, label="calc", color="#0072B2", ls=":", lw=3))
    fig, _ = _plotly(lay, run)
    assert not _named(fig, "Fit") and _named(fig, "Data")
    t, = _named(fig, "calc")
    assert t["line"]["dash"] == "dot" and "0, 114, 178" in t["line"]["color"].replace(",", ", ").replace("  ", " ")
    # an angle without a curve keeps its fit
    fig, meta = _plotly(_panel(run, 165.0, extrap=dict(show=True, fit=False)), run)
    assert _named(fig, "Fit") and any("no .extrap curve for" in w for w in meta["warnings"])


def test_a_two_angle_segment_gives_each_panel_its_own_angle(run):
    fig, _ = _plotly(_panel(run, 140.0, extrap=dict(show=True)), run)
    t, = _named(fig, "extrapolation")
    b, _ = run.extrap_block(3)
    n = len(t["x"])
    assert n < len(b)
    np.testing.assert_allclose(np.asarray(t["y"], float), b[-n:, 3] * 1e3)


def test_nowhere_hides_the_ones_added_by_hand_too(run):
    lay = _panel(run, 160.0, extrap=dict(show=True))
    lay["panels"][0]["series"].append(dict(run="r", kind="extrap", test=1, label="by hand"))
    fig, _ = _plotly(lay, run)
    assert _named(fig, "by hand") and not _named(fig, "extrapolation")             # not drawn twice
    lay["figure"]["extrap"] = "none"
    fig, _ = _plotly(lay, run)
    assert not _named(fig, "by hand") and _named(fig, "Fit")
    assert [ls for ls, _ in _lines(lay, run)[0]] == ["-"]
    lay["panels"][0]["series"] = lay["panels"][0]["series"][-1:]
    assert any("hidden, so it is empty" in w for w in _plotly(lay, run)[1]["warnings"])


def test_the_switch_leaves_the_saved_layout_alone(run, tmp_path):
    lay = _panel(run, 160.0)
    lay["figure"]["extrap"] = "all"
    lay["runs"] = {"r": dict(output_dir=run.output_dir, deck=run.deck.path, label="x")}
    export_layout(copy.deepcopy(lay), str(tmp_path), "g", formats=("png",), dpi=40)
    saved = json.load(open(tmp_path / "g.layout.json", encoding="utf-8"))
    assert len(saved["panels"][0]["series"]) == 2 and saved["figure"]["extrap"] == "all"
    assert saved["panels"][0]["extrap"]["show"] is False and "_off" not in json.dumps(saved)


# ------------------------------------------------------------------ warnings
def test_warnings_say_what_is_wrong_with_a_curve(tmp_path, p11b):
    def warned(name, blocks):
        (tmp_path / name).mkdir()
        r = _make(str(tmp_path / name), blocks)
        return " ".join(_plotly(_panel(r, 160.0, extrap=dict(show=True)), r)[1]["warnings"])

    def peak(r):                                             # one measured energy sits on a peak the grid steps over
        c = _curve(r, 160.0)
        b, _ = r.block(_segment(r, 160.0)["order"])
        c[np.argmin(np.abs(c[:, 0] - b[3, 0])), 3] *= 0.05
        return [c]
    assert "no .extrap file in with curves" in warned("none", [])
    w = warned("stale", [(1, 160, 160, 0, lambda r: [_curve(r, 160.0, scale=1.2)])])
    assert "other parameters" in w and "(20%)" in w
    w = warned("coarse", [(1, 160, 160, 0, peak)])
    assert "too wide for a narrow structure" in w and "other parameters" not in w


# ------------------------------------------------------------------ channel views
def test_channel_views_without_the_switch_know_no_curve(run):
    _, groups = pf.channel_groups(run, *A0, "xs", "Ecm")
    assert all(len(g["ex_x"]) == 0 and g["data"] for g in groups)


def test_channel_groups_with_curves(run):
    _, groups = pf.channel_groups(run, *A0, "xs", "Ecm", extrap=True)
    with_curve = {g["theta_lab"]: g for g in groups if len(g["ex_x"]) and g["data"]}
    assert set(with_curve) == {160.0, 135.0, 140.0}
    alone = [g for g in groups if not g["data"]]
    assert [round(g["theta_cm"], 3) for g in alone] == [30.0, 67.5] and all(g["theta_lab"] is None for g in alone)
    assert groups[0] is alone[0]                                                       # sorted by theta_c.m.
    _, S, TH = pf.smooth_grid(groups, LOW, 5.9)
    assert np.isfinite(S).all() and TH.min() == pytest.approx(30.0)                  # smooth: no hole anywhere
    E, Z, _ = pf.surface_grid(groups, LOW, 5.9)
    rows = {g["theta_lab"]: Z[k] for k, g in enumerate(groups)}
    assert np.isfinite(rows[160.0]).all() and np.isnan(rows[165.0]).any()           # filled where there is a curve
    np.testing.assert_allclose(rows[160.0], np.interp(E, with_curve[160.0]["ex_x"], with_curve[160.0]["ex_y"]))


@pytest.mark.parametrize("view", ["surface", "stacked"])
@pytest.mark.parametrize("fit", [True, False])
def test_3d_views(run, view, fit):
    n = len(pf.channel_groups(run, *A0, "xs", "Ecm")[1])
    fig, meta = _plotly(_panel(run, 160.0, view, extrap=dict(show=True, fit=fit)), run)
    lines = [t for t in fig["data"] if t.get("mode") == "lines"]
    dashed = [t for t in lines if t["line"].get("dash") == "dash"]
    assert len(dashed) == 5 and len(lines) - len(dashed) == (n if fit else n - 3)
    assert max(t["x"][-1] for t in dashed) > HIGH - 0.02
    named = [t for t in dashed if t["name"] == "extrapolation"]
    if view == "stacked":                       # a curve without a fit beside it stands for its angle in the legend
        assert len(named) == (3 if fit else 0) and any("30°" in t["name"] for t in dashed)
    if named:                                   # one legend entry shows and hides the others together
        assert sum(t["showlegend"] for t in named) == 1 and len({t["legendgroup"] for t in named}) == 1


def test_slider_steps_through_the_curves(run):
    fig, _ = _plotly(_panel(run, 160.0, "slider", extrap=dict(show=True, fit=False)), run)
    assert [t["name"] for t in fig["data"]] == ["data", "R-matrix fit", "extrapolation"]
    steps = [s["label"] for s in fig["layout"]["sliders"][0]["steps"]]
    fr = {s: f["data"] for s, f in zip(steps, fig["frames"])}
    size = lambda name: [len(t["x"]) for t in fr[name]]
    d, f, e = size("30° c.m.")
    assert (d, f) == (0, 0) and e > 500                                             # calculated only
    d, f, e = size("160° lab")
    assert d > 0 and f == 0 and e > 500                                             # the curve replaces the fit
    d, f, e = size("165° lab")
    assert d > 0 and f > 0 and e == 0                                               # no curve: the fit stays
    assert fig["layout"]["xaxis"]["range"][0] < LOW + 0.01


def test_heat_maps(run):
    lay = _panel(run, 160.0, "heatmap", extrap=dict(show=True))
    fig, _ = _plotly(lay, run)
    t = fig["data"][0]
    assert t["name"] == "extrapolation" and t["y"][0] == pytest.approx(30.0) and t["x"][0] == pytest.approx(LOW)
    lay["panels"][0]["channel"].update(heat="pull")
    assert _plotly(lay, run)[0]["data"][0]["name"] == "pull"                        # made of the data points
    lay["panels"][0]["channel"].update(angles=[20, 40])                             # only the unmeasured angle
    _plotly(lay, run)


def test_a_hidden_data_set_takes_its_extrapolated_curve_along(run):
    key = render.segment_key(run, _segment(run, 160.0)["order"])
    n = {}
    for hidden in ([], [key]):
        lay = _panel(run, 160.0, "stacked", extrap=dict(show=True))
        lay["panels"][0]["channel"]["hidden"] = hidden
        fig, _ = _plotly(lay, run)
        n[len(hidden)] = len([t for t in fig["data"] if t.get("mode") == "lines" and t["line"].get("dash") == "dash"])
    assert n == {0: 5, 1: 4}                                 # the curves at unmeasured angles stay


# ------------------------------------------------------------------ the energy range of the curves
@pytest.mark.parametrize("frame, axis", [("Ecm", "Ecm"), ("Ex", "Ecm"), ("Elab", "Ex"), (None, "Ex")])
def test_the_energy_range_cuts_the_curve_in_both_renderers(run, frame, axis):
    """limits are in their own energy (eframe), whatever the bottom axis; without one they are the axis's"""
    kin = run.kinematics(1)
    lo, hi = (float(kin.from_ecm(frame or axis, e)) for e in (1.5, 2.5))
    whole = _panel(run, 160.0, x_bottom=axis, extrap=dict(show=True))
    lay = _panel(run, 160.0, x_bottom=axis, extrap=dict(show=True, emin=lo, emax=hi, eframe=frame))
    (a,), (b,) = (_named(_plotly(q, run)[0], "extrapolation") for q in (whole, lay))
    ecm = np.asarray(kin.to_ecm(axis, np.asarray(a["x"], float)))
    keep = (ecm >= 1.5 - 1e-9) & (ecm <= 2.5 + 1e-9)
    assert 90 < keep.sum() < 0.3 * len(ecm)
    np.testing.assert_allclose(np.asarray(b["x"], float), np.asarray(a["x"], float)[keep])
    np.testing.assert_allclose(np.asarray(b["y"], float), np.asarray(a["y"], float)[keep])
    dashed, = [xy for ls, xy in _lines(lay, run)[0] if ls == "--"]
    np.testing.assert_allclose(dashed[:, 0], np.asarray(b["x"], float))


@pytest.mark.parametrize("lim, want", [((None, 2.0), (LOW, 2.0)), ((2.0, None), (2.0, HIGH)), ((3.0, 1.0), (1.0, 3.0)),
                                       (("x", True), (LOW, HIGH)), ((float("nan"), 2.0), (LOW, 2.0))])
def test_open_reversed_and_unreadable_limits(run, lim, want):
    t, = _named(_plotly(_panel(run, 160.0, extrap=dict(show=True, emin=lim[0], emax=lim[1], eframe="Ecm")), run)[0], "extrapolation")
    assert abs(t["x"][0] - want[0]) < 0.011 and abs(t["x"][-1] - want[1]) < 0.011


def test_the_energy_range_also_cuts_the_curves_added_by_hand(run):
    lay = _panel(run, 160.0, extrap=dict(show=False, emin=1.0, emax=2.0, eframe="Ecm"))
    lay["panels"][0]["series"].append(dict(run="r", kind="extrap", test=1, label="by hand"))
    t, = _named(_plotly(lay, run)[0], "by hand")
    assert min(t["x"]) >= 1.0 - 1e-9 and max(t["x"]) <= 2.0 + 1e-9
    assert [xy[-1, 0] <= 2.0 + 1e-9 for ls, xy in _lines(lay, run)[0]].count(True) == 1


def test_a_range_without_points_says_so_and_keeps_the_fit(run):
    lay = _panel(run, 160.0, extrap=dict(show=True, fit=False, emin=50, emax=60, eframe="Ecm"))
    fig, meta = _plotly(lay, run)
    assert not _named(fig, "extrapolation") and _named(fig, "Fit")
    assert [w for w in meta["warnings"] if "inside the chosen energy range" in w] and not [w for w in meta["warnings"] if "test segment" in w]
    lay = _panel(run, 160.0, view="stacked", extrap=dict(show=True, fit=False, emin=50, emax=60, eframe="Ecm"))
    assert any("inside the chosen energy range" in w for w in _plotly(lay, run)[1]["warnings"])


def test_a_bad_energy_outside_the_range_is_not_reported(tmp_path, p11b):
    """the curve is compared with the fit only where it is used"""
    def make(r):
        c = _curve(r, 160.0)
        c[c[:, 0] < 2.0, 3:] *= 2
        return [c]
    r = _make(str(tmp_path / "x"), [(1, 160, 160, 0, make)])
    warn = lambda **X: [w for w in _plotly(_panel(r, 160.0, extrap=dict(show=True, eframe="Ecm", **X)), r)[1]["warnings"] if ".extrap curve" in w]
    assert warn() and not warn(emin=2.05)


@pytest.mark.parametrize("view", ["surface", "stacked", "heatmap", "slider"])
def test_the_energy_range_in_the_channel_views(run, view):
    X = dict(show=True, emin=1.5, emax=2.5, eframe="Ecm")
    kin, groups = pf.channel_groups(run, 1, 2, "xs", "Ex", extrap=True, rng=(1.5, 2.5))
    ex = [g for g in groups if len(g["ex_x"])]
    lo, hi = (float(kin.from_ecm("Ex", e)) for e in (1.5, 2.5))
    assert len(ex) == 5 and all(lo - 1e-9 <= g["ex_x"][0] and g["ex_x"][-1] <= hi + 1e-9 for g in ex)
    assert len(pf.channel_groups(run, 1, 2, "xs", "Ex", extrap=True, rng=(50, 60))[1]) == len(pf.channel_groups(run, 1, 2, "xs", "Ex")[1])
    cut, whole = (_plotly(_panel(run, 160.0, view=view, x_bottom="Ex", extrap=x), run)[0] for x in (X, dict(show=True)))
    dashes = lambda f: np.concatenate([np.asarray(t["x"], float) for t in f["data"] if (t.get("line") or {}).get("dash") == "dash" and len(t.get("x") or [])] or [np.zeros(0)])
    if view != "heatmap":
        a, b = dashes(cut), dashes(whole)
        a, b = a[np.isfinite(a)], b[np.isfinite(b)]
        assert len(a) and a.min() >= lo - 1e-9 and a.max() <= hi + 1e-9 < b.max()


def test_the_surface_of_extrapolated_curves_covers_only_the_range(run):
    """empty outside the range, and as fine as the curves inside it"""
    th = [g["theta_cm"] for g in pf.channel_groups(run, 1, 2, "xs", "Ecm", extrap=True)[1] if g["theta_lab"] in (135.0, 140.0)]
    angles = [min(th) - 0.01, max(th) + 0.01]
    groups = pf.channel_groups(run, 1, 2, "xs", "Ecm", angles, extrap=True)[1]
    assert len(groups) == 2 and all(len(g["ex_x"]) for g in groups)
    lay = _panel(run, 160.0, view="surface", x_bottom="Ecm", extrap=dict(show=True, emin=1.5, emax=2.5, eframe="Ecm"))
    lay["panels"][0]["channel"].update(angles=angles)
    s, = [t for t in _plotly(lay, run)[0]["data"] if t["type"] == "surface"]
    x, z = np.asarray(s["x"], float), np.asarray(s["z"], float)
    x = x if x.ndim == 1 else x[0]
    x = x[np.isfinite(z).any(axis=0)]
    assert 1.5 - 1e-9 <= x.min() < 1.52 and 2.48 < x.max() <= 2.5 + 1e-9
    assert np.diff(x).max() < 0.0101                          # the curves have steps of 0.01 MeV


# ------------------------------------------------------------------ curves added by hand (ticked in the panel editor)
def _by_hand(run, *tests, **p):
    lay = _panel(run, 160.0, **p)
    for t in tests:
        lay["panels"][0]["series"].append(dict(run="r", kind="extrap", test=t, label=f"curve {t}", color="#009E73", ls="--"))
    return lay


@pytest.mark.parametrize("frame, axis", [("Ecm", "Ex"), ("Ex", "Elab"), ("Elab", "Ecm")])
def test_a_curve_at_an_angle_without_data_can_be_added_in_both_renderers(run, frame, axis):
    kin = run.kinematics(1)
    lo, hi = (float(kin.from_ecm(frame, e)) for e in (1.5, 2.5))
    lay = _by_hand(run, 4, x_bottom=axis, extrap=dict(show=False, emin=lo, emax=hi, eframe=frame))
    fig, meta = _plotly(lay, run)
    t, = _named(fig, "curve 4")
    b, _ = run.extrap_block(4)
    b = b[(b[:, 0] >= 1.5 - 1e-9) & (b[:, 0] <= 2.5 + 1e-9)]
    lines, _, w = _lines(lay, run)
    drawn, = [xy for ls, xy in lines if ls == "--"]
    for x, y in ((t["x"], t["y"]), drawn.T):
        np.testing.assert_allclose(np.asarray(x, float), kin.from_ecm(axis, b[:, 0]))
        np.testing.assert_allclose(np.asarray(y, float), b[:, 3] * 1e3)
    assert len(b) > 90 and meta["warnings"] == w == []


@pytest.mark.parametrize("show", [False, True])
def test_a_two_angle_segment_added_by_hand_is_two_lines(run, show):
    """one block holds both angles: sorted by energy as a whole, its line would jump between them at every energy"""
    lay = _by_hand(run, 3, extrap=dict(show=show))
    b, _ = run.extrap_block(3)
    n = int(np.flatnonzero(np.diff(b[:, 0]) < 0)[0]) + 1
    want = [b[:n, 3] * 1e3, b[n:, 3] * 1e3]
    fig, _ = _plotly(lay, run)
    for got in ([np.asarray(t["y"], float) for t in _named(fig, "curve 3")],
                [xy[:, 1] for ls, xy in _lines(lay, run)[0] if ls == "--" and len(xy) in (n, len(b) - n)][:2]):
        assert len(got) == 2
        for g, w in zip(got, want):
            np.testing.assert_allclose(g, w)
    assert [t.get("showlegend") is not False for t in _named(fig, "curve 3")] == [True, False]        # one legend entry


def test_a_two_angle_segment_added_by_hand_is_not_drawn_again(run):
    lay = _panel(run, 140.0, extrap=dict(show=True))
    lay["panels"][0]["series"].append(dict(run="r", kind="extrap", test=3, label="curve 3"))
    fig, _ = _plotly(lay, run)
    assert len(_named(fig, "curve 3")) == 2 and not _named(fig, "extrapolation")
