"""Angular distributions: data sets measured at one energy over many angles. Their names, and plots against angle."""
import numpy as np
import pytest

from azplot import latex, plotly_fig, render
from azplot.run import is_distribution

from . import made_run as M

TH = np.array([16.4, 40, 65, 90, 115, 140, 166.8])
E = np.linspace(0.4, 2.0, 9)
LAB = 13.00783 / 12                                        # E_lab / E_cm of p + 12C


def dist(e_lab, theta=TH, fit=None, data=None, err=0.01, pair=M.P12C):
    fit = 0.3 + 0.1 * np.cos(np.radians(theta)) if fit is None else fit
    return M.block(np.full(len(theta), e_lab / LAB), theta, fit, fit + 0.01 if data is None else data, err, pair)


def ad(file, lo=10, hi=170, isdiff=4, **more):
    return M.seg(file, (lo, hi), isdiff, **more)


def at(theta, **more):
    return M.block(E, theta, 0.1, 0.11, 0.01, **more)


@pytest.fixture()
def run(tmp_path):
    """Two distributions, a lab angle of 90, a c.m. angle of 90, and a lab angle of 60"""
    return M.made_run(tmp_path, [(ad("Author2001_AD1.dat"), dist(1.949)), (ad("Author2001_AD2.dat"), dist(1.5, TH[2:])), (M.seg("lab90.dat", 90), at(90)),
                                 (M.seg("cm90.dat", 90, 4), at(90)), (M.seg("lab60.dat", 60), at(60))])


# ------------------------------------------------------------------ what counts as one, and what it is called
def test_what_an_angular_distribution_is():
    b = dist(1.95)
    assert is_distribution(b) and not is_distribution(at(90)) and not is_distribution(b[:1]) and not is_distribution(None)
    moved = b.copy()
    moved[:, 0] += np.linspace(0, 0.0009, len(b))
    assert is_distribution(moved)                          # the energy of a beam moves a little
    moved[-1, 0] += 0.0003
    assert not is_distribution(moved)
    same = b.copy()
    same[:, 2] = 60
    assert not is_distribution(same)                       # one point measured again


def test_names_and_ranges(run):
    s = run.segments()[0]
    assert run.segments()[1] == []
    assert [g["dist"] for g in s] == [True, True, False, False, False]
    assert s[0]["theta_range"] == pytest.approx([16.4, 166.8]) and s[2]["theta_range"] is None
    assert [g["label"] for g in s] == ["p0 Author2001_AD1.dat 1.95 MeV", "p0 Author2001_AD2.dat 1.50 MeV", "p0 lab90.dat 90°", "p0 cm90.dat", "p0 lab60.dat 60°"]
    assert [g["angle"] for g in s] == [90, 90, 90, 90, 60]          # saved figures find a set by it: it must not change
    assert s[0]["old_label"] == "p0 Author2001_AD1.dat"


def test_a_distribution_over_lab_angles_is_not_named_by_their_middle(tmp_path):
    s = M.made_run(tmp_path, [(ad("a.dat", 20, 160, 1), dist(1.95, np.arange(20, 161, 20.0)))]).segments()[0][0]
    assert s["dist"] and s["label"] == "p0 a.dat 1.95 MeV" and s["old_label"] == "p0 a.dat 90°" and s["theta_range"][0] > 20.5


def test_the_latex_table_gives_the_measured_angles_and_one_energy(run):
    rows = [" ".join(r.split("&")[2:4]) for r in latex.datasets_table(run).splitlines() if ".dat" in r]
    rows = [" ".join(r.split()) for r in rows]
    assert rows == ["60 0.434--2.168", "90 0.434--2.168", "90 (c.m.) 0.434--2.168", "65 to 166.8 (c.m.) 1.500", "16.4 to 166.8 (c.m.) 1.949"]


def test_the_sets_of_one_source_stand_once_in_a_legend(run):
    lay = render.normalize(M.panel(1, 2))
    lay["figure"]["legend"]["mode"] = "panel"
    data = [s for s in lay["panels"][0]["series"] if s["kind"] == "data"]
    for s, g in zip(data, run.segments()[0]):
        s.update(label=g["label"], color="#E69F00")
    render.one_per_source(lay, {"r": run}.get)
    assert [(s["label"], s["in_legend"]) for s in lay["panels"][0]["series"] if s["kind"] == "data"] == [("Author (2001)", True), ("Author (2001)", False)]


# ------------------------------------------------------------------ the views of a channel: one curve for each angle
def test_the_views_of_a_channel_leave_distributions_out_and_keep_lab_and_cm_apart(run):
    assert plotly_fig.channel_choices(run) == [((1, 1), 3)]
    groups = plotly_fig.channel_groups(run, 1, 1, "xs", "Ecm")[1]
    assert [(g["theta_lab"], [d["seg"]["file"] for d in g["data"]]) for g in groups] == [(60.0, ["lab60.dat"]), (None, ["cm90.dat"]), (90.0, ["lab90.dat"])]
    assert "lab" not in plotly_fig._angle_name(groups[1]) and "90" in plotly_fig._angle_name(groups[1]) and "lab" in plotly_fig._angle_name(groups[2])
    assert [plotly_fig._step_name(g, groups) for g in groups] == ["60° lab", "90° c.m.", "90° lab"]


@pytest.mark.parametrize("view", ["slider", "heatmap", "surface", "stacked"])
def test_a_view_says_how_many_distributions_it_leaves_out(run, view):
    lay = dict(panels=[dict(row=0, col=0, view=view, channel=dict(run="r", entrance=1, exit=1), series=[])], runs={"r": {}})
    warnings = plotly_fig.build_plotly(lay, {"r": run}.get)[1]["warnings"]
    assert [w for w in warnings if "2 angular distributions" in w and "panel (0,0)" in w], warnings


def test_a_channel_with_distributions_only_says_so(tmp_path):
    run = M.made_run(tmp_path, [(ad("a.dat"), dist(1.95)), (ad("b.dat"), dist(1.5))])
    assert plotly_fig.channel_choices(run) == []
    for C in (dict(run="r"), dict(run="r", entrance=1, exit=1)):
        warnings = plotly_fig.build_plotly(dict(panels=[dict(row=0, col=0, view="slider", channel=C, series=[])], runs={"r": {}}), {"r": run}.get)[1]["warnings"]
        assert any("2 angular distributions" in w for w in warnings), warnings
