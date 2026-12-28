"""Resonance markers in the views of a whole channel: 3D surface, 3D curves, heat map and slider"""
import copy
import os

import numpy as np
import pytest

from azplot import markers, plotly_fig
from azplot.run import Run

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "example", "13N")


@pytest.fixture(scope="module")
def run():
    """The example of the app: p + 12C at three angles, with levels at 2.37, 3.50 and 3.55 MeV among the data"""
    return Run(os.path.join(HERE, "output"), os.path.join(HERE, "13N.azr"), label="13N")


def build(run, view, res=None, **channel):
    lay = dict(panels=[dict(row=0, col=0, view=view, x_bottom="Ex", series=[], channel=dict(dict(run="r", entrance=1, exit=1), **channel), resonances=dict(dict(show=True), **(res or {})))])
    F, info = plotly_fig.build_plotly(copy.deepcopy(lay), {"r": run}.get)
    return F, info


def inside(run, F):
    """The levels among the energies of the data"""
    x = np.concatenate([np.ravel(np.asarray(t["x"], float)) for t in F["data"] if t.get("mode") == "markers"])
    return [l for l in sorted(run.levels(), key=lambda l: l["E"]) if x.min() <= l["E"] <= x.max()]


def lines(F):
    """The lines of the markers: [(energy, angles, values)]"""
    out = [t for t in F["data"] if t["type"] == "scatter3d" and t["mode"] == "lines" and t.get("hoverinfo") == "skip"]
    assert all(len(set(t["x"])) == 1 and not t["showlegend"] for t in out)
    return [(t["x"][0], np.asarray(t["y"], float), np.asarray(t["z"], float)) for t in out]


@pytest.mark.parametrize("zlog", [False, True])
@pytest.mark.parametrize("view", ["surface", "stacked"])
def test_every_level_has_its_line_and_its_name(run, view, zlog):
    F, info = build(run, view, zlog=zlog)
    want = inside(run, F)
    assert len(want) >= 2 and sorted({x for x, _, _ in lines(F)}) == pytest.approx([l["E"] for l in want])
    notes = F["layout"]["scene"]["annotations"]
    assert [n["x"] for n in notes] == pytest.approx([l["E"] for l in want]) and notes[0]["text"] == "1/2<sup>+</sup>"
    # plotly.js hides a note outside the axes, which end at what is drawn, and wants the logarithm on a log axis
    top = max(np.nanmax(np.asarray(t["z"], float)) for t in F["data"] if t.get("mode") != "markers")
    assert all((10 ** n["z"] if zlog else n["z"]) < top for n in notes) and all((10 ** n["z"] if zlog else n["z"]) > 0.9 * top for n in notes)


def test_the_line_lies_on_the_surface(run):
    F, _ = build(run, "surface")
    s = next(t for t in F["data"] if t["type"] == "surface")
    E, TH, Z = (np.asarray(s[k], float) for k in "xyz")
    high = np.nanmax(Z) - np.nanmin(Z)
    over = [q for q in lines(F) if len(q[1]) > 2]
    assert len(over) == len(inside(run, F))
    for x, a, v in over:
        k = int(np.argmin(abs(E - x)))
        between = np.minimum(Z[:, max(k - 1, 0)], Z[:, k + 1]) - 0.01 * high, np.maximum(np.maximum(Z[:, max(k - 1, 0)], Z[:, k + 1]), Z[:, k]) + 0.01 * high
        on = np.isfinite(v)
        assert on.sum() > 10 and (v[on] >= between[0][on]).all() and (v[on] <= between[1][on]).all()


def test_the_wall_is_the_one_behind_the_box(run):
    """The names stand at the far end of the angles, from whichever side one looks"""
    for eye, end in ((dict(x=1.8, y=-1.8, z=0.8), max), (dict(x=1.8, y=1.8, z=0.8), min)):
        F, _ = build(run, "surface", camera=dict(eye=eye))
        a = np.concatenate([np.ravel(np.asarray(t["y"], float)) for t in F["data"] if t["type"] == "surface"])
        assert all(n["y"] == pytest.approx(float(end(a[np.isfinite(a)])), abs=0.01) for n in F["layout"]["scene"]["annotations"])


def test_the_settings_hold(run):
    F, _ = build(run, "surface", dict(show=False))
    assert not lines(F) and not F["layout"]["scene"].get("annotations")
    level = inside(run, F)[1]
    F, _ = build(run, "surface", dict(levels=[level["index"]], label="jpi+E", color="#d55e00", rotation=0))
    assert {x for x, _, _ in lines(F)} == {level["E"]} and F["layout"]["scene"]["annotations"][0]["text"].endswith(f"{level['E']:.2f}")
    F, _ = build(run, "surface", dict(label="none"))
    assert lines(F) and not F["layout"]["scene"].get("annotations")


def test_the_usual_grey_is_black_over_the_surface(run):
    for color, over in ((None, "0,0,0"), ("#d55e00", "213,94,0")):
        F, _ = build(run, "surface", dict(color=color) if color else None)
        got = {(len(t["x"]) > 2, t["line"]["color"].replace(" ", ""), t["opacity"]) for t in F["data"] if t["type"] == "scatter3d" and t.get("hoverinfo") == "skip"}
        assert any(long and over in c and alpha == 1 for long, c, alpha in got) and all(over in c and alpha == 1 for long, c, alpha in got if long), got
        assert all(alpha == 0.8 and ("102,102,102" if color is None else over) in c for long, c, alpha in got if not long), got


def test_the_width_is_two_thin_lines(run):
    F, _ = build(run, "surface", dict(levels=[inside(run, build(run, "surface")[0])[0]["index"]], width_shade=True))
    level = inside(run, F)[0]
    assert sorted({x for x, _, _ in lines(F)}) == pytest.approx([level["E"] - level["total_width"] / 2, level["E"], level["E"] + level["total_width"] / 2])


def test_the_markers_do_not_change_the_axes(run):
    for view, zlog in (("surface", False), ("surface", True), ("stacked", False)):
        ends = []
        for on in (False, True):
            F, _ = build(run, view, dict(show=on, width_shade=True), zlog=zlog)
            drawn = [t for t in F["data"] if t.get("scene")]
            ends.append([f(np.nanmin(np.asarray(t[k], float)) if f is min else np.nanmax(np.asarray(t[k], float)) for t in drawn) for k in "xyz" for f in (min, max)])
        assert ends[0] == pytest.approx(ends[1])


@pytest.mark.parametrize("view", ["heatmap", "slider"])
def test_flat_views(run, view):
    F, _ = build(run, view, dict(width_shade=True, alpha=1.0))
    want, L = inside(run, F) if view == "slider" else None, F["layout"]
    at = sorted(s["x0"] for s in L["shapes"] if s["type"] == "line")
    assert len(at) >= 2 and at[0] == pytest.approx(2.368, abs=0.002) and (want is None or at == pytest.approx([l["E"] for l in want]))
    assert {s["layer"] for s in L["shapes"]} == {"above" if view == "heatmap" else "below"} and len(L["annotations"]) >= len(at)
    a, b = L["xaxis"]["range"]                 # the band of a wide level must not widen the axis
    assert 1.9 < a < 2.4 and 3.5 < b < 5


def test_crowded_names_go_down_the_wall_and_not_up(run):
    F, _ = build(run, "surface", dict(label="jpi+E", fontsize=200))          # so large that all three crowd
    shift = [(n["yanchor"], n["yshift"]) for n in F["layout"]["scene"]["annotations"]]
    assert [a for a, _ in shift] == ["bottom", "top", "top"] and shift[0][1] == shift[1][1] == 0 and shift[2][1] < 0, shift


def test_crowded_names_do_not_stand_on_each_other():
    assert markers.tiers([0.0, 0.01, 0.02, 0.5, 0.505], 0.05) == [0, 1, 2, 0, 1]
