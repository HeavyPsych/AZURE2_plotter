"""Data of the same authors and year stand once in a legend (render.one_per_source, run.source_name)."""
import copy

import pytest

from azplot import plotly_fig, render
from azplot.run import source_name
from .test_same_data import Made


@pytest.mark.parametrize("source, file, name", [
    ("Ju.G.Mashkarov+(1975), Jour. Izv. Rossiiskoi Akademii Nauk, Ser.Fiz.", "x.dat", "Ju.G. Mashkarov et al. (1975)"),
    ("M. Mayer et. al. Nucl. Instr. Meth. B143 (1998) 244", "x.dat", "M. Mayer et al. (1998)"),
    ("K. Preketes-Sigalas et al,  Nucl. Instr. Meth. B 368 (2016) 71", "x.dat", "K. Preketes-Sigalas et al. (2016)"),
    ("K. Preketes-Sigalas et al, Nucl. Instr. Meth. B 368 (2016) 71", "x.dat", "K. Preketes-Sigalas et al. (2016)"),
    ("G.D.Symons and P.B.Treacy Nucl.Phys. v.46 (1963) 93", "x.dat", "G.D. Symons and P.B. Treacy (1963)"),
    ("G.D. Symons and P.B. Treacy, Nucl. Phys. 46 (1963) 93", "x.dat", "G.D. Symons and P.B. Treacy (1963)"),
    ("A. Smith, B. Jones and C. Doe, Phys. Rev. 12 (2001) 3", "x.dat", "A. Smith et al. (2001)"),
    ("J. van der Berg, J. Phys. G 3 (1999) 1", "x.dat", "J. van der Berg (1999)"),
    ("A. Smith, private communication", "x.dat", None),              # no year: not known to be the same
    ("", "Forsyth1965_a0_8deg.dat", "Forsyth (1965)"),
    ("", "Din1966b_n0_AD3.27MeV.dat", "Din (1966)"),
    ("", "7Li(3He,p0)9Be_author.dat", None), ("", "b1pa0S2.dat", None), ("", "run2020_a.dat", None)])
def test_authors_and_year_of_a_data_set(source, file, name):
    assert source_name(source, file) == name


def _made(*sets):
    r = Made(*[dict(file=f"{k}.dat", angle=float(a)) for k, (who, a) in enumerate(sets)])
    for s, (who, a) in zip(r.segs, sets):
        s.update(who=who, label=f"a0 {who or s['file']} {a:g}°")
    return r


def _lay(run, panels, mode="figure", **more):
    """panels: per panel a list of (segment, what differs from the usual data series), or a finished series"""
    ser = lambda n, d: dict(render.DEFAULT_SERIES, **dict(dict(run="r", kind="data", segment=n, label=run.segs[n - 1]["label"], color="#E69F00"), **d))
    return dict(figure=dict(legend=dict(mode=mode)), panels=[dict(row=0, col=c, series=[ser(*x) if isinstance(x, tuple) else x for x in p]) for c, p in enumerate(panels)])


def _entries(lay):
    return [[s["label"] if s["in_legend"] else None for s in p["series"]] for p in lay["panels"]]


def _tidy(run, *a, **k):
    lay = _lay(run, *a, **k)
    render.one_per_source(lay, {"r": run, "q": run}.get)
    return _entries(lay)


def test_one_entry_for_the_same_authors_and_year_in_a_grid():
    run = _made(("Munch (2020)", 60), ("Munch (2020)", 90), ("Mayer (1998)", 165))
    assert _tidy(run, [[(1, {})], [(2, {})], [(3, {"marker": "s"})]]) == [["Munch (2020)"], ["Munch (2020)"], ["Mayer (1998)"]]


def test_one_data_file_without_authors_is_one_source():
    run = _made((None, 115), (None, 125))
    run.segs[1].update(file="0.dat", label="a0 0.dat 125°")
    assert _tidy(run, [[(1, {})], [(2, {})]]) == [["a0 0.dat"], ["a0 0.dat"]]


def test_nothing_changes_when_no_entry_is_repeated():
    run = _made(("Munch (2020)", 60), ("Munch (2018)", 90), ("Mayer (1998)", 165))
    assert _tidy(run, [[(1, {})], [(2, {})], [(3, {})]]) == [["a0 Munch (2020) 60°"], ["a0 Munch (2018) 90°"], ["a0 Mayer (1998) 165°"]]


def test_angles_told_apart_by_colour_keep_their_entries():
    run = _made(("Munch (2020)", 60), ("Munch (2020)", 90))
    for mode in ("figure", "panel"):
        assert _tidy(run, [[(1, {}), (2, {"color": "#56B4E9"})]], mode) == [["a0 Munch (2020) 60°", "a0 Munch (2020) 90°"]]


def test_an_angle_told_by_its_colour_is_not_merged_with_other_panels():
    run = _made(("Munch (2020)", 60), ("Munch (2020)", 90), ("Munch (2020)", 120), ("Munch (2020)", 150))
    assert _tidy(run, [[(1, {}), (2, {"color": "#56B4E9"})], [(3, {})], [(4, {})]]) == [["a0 Munch (2020) 60°", "a0 Munch (2020) 90°"], ["Munch (2020)"], ["Munch (2020)"]]


def test_sets_that_look_the_same_in_one_panel_have_one_entry():
    run = _made(("Munch (2020)", 60), ("Munch (2020)", 90), ("Mayer (1998)", 165))
    assert _tidy(run, [[(1, {}), (2, {}), (3, {"color": "#56B4E9"})], [(1, {})]], "panel") == [["Munch (2020)", None, "a0 Mayer (1998) 165°"], ["a0 Munch (2020) 60°"]]


def test_typed_names_and_hidden_entries_stay():
    run = _made(("Munch (2020)", 60), ("Munch (2020)", 90), ("Munch (2020)", 120), ("Munch (2020)", 150))
    assert _tidy(run, [[(1, {"label": "mine"})], [(2, {"in_legend": False})], [(3, {})], [(4, {})]]) == [["mine"], [None], ["Munch (2020)"], ["Munch (2020)"]]


def test_a_set_that_looks_different_in_another_panel_keeps_its_own_entry():
    run = _made(("Munch (2020)", 60), ("Munch (2020)", 90), ("Munch (2020)", 120))
    assert _tidy(run, [[(1, {})], [(2, {})], [(3, {"color": "#56B4E9"})]]) == [["Munch (2020)"], ["Munch (2020)"], ["a0 Munch (2020) 120°"]]


def test_each_run_stands_once_in_the_legend_of_a_panel():
    run = _made(("Munch (2020)", 60), ("Mayer (1998)", 165))
    fit = lambda r, n, c, ls: dict(render.DEFAULT_SERIES, run=r, kind="fit", segment=n, label=f"run {r}", color=c, ls=ls)
    two = [fit("r", 1, "#E69F00", "-"), fit("r", 2, "#56B4E9", "-"), fit("q", 1, "#E69F00", "--"), fit("q", 2, "#56B4E9", "--")]
    assert _tidy(run, [two], "panel") == [["run r", None, "run q", None]]
    assert _tidy(run, [two[:2]], "panel") == [["run r", "run r"]]                    # one run: its colours tell the data sets


def test_both_views_of_a_real_grid_have_the_authors_once(p11b):
    sets = [s for s in p11b.segments()[0] if "Munch" in s["source"]][:4]
    ser = lambda s, kind, **k: dict(run="r", kind=kind, segment=s["order"], segment_key=render.segment_key(p11b, s["order"]), **k)
    lay = dict(runs={}, figure=dict(rows=2, cols=2, width_in=8, height_in=6, legend=dict(mode="figure", ncol=2)),
               panels=[dict(row=k // 2, col=k % 2, series=[ser(s, "data", label=s["label"], color="#E69F00"), ser(s, "fit", label="R-matrix fit", color="#000000")])
                       for k, s in enumerate(sets)])
    before = copy.deepcopy(lay)
    fig, _ = plotly_fig.build_plotly(lay, lambda i: p11b)
    shown = [t["name"] for t in fig["data"] if t.get("showlegend")]
    with render._Style(render.normalize(lay)["figure"]):
        _, meta = render.build_figure(lay, lambda i: p11b)
    assert shown == [n for _, n in meta["legend_items"]] == ["M. Munch et al. (2020)", "R-matrix fit"]
    assert lay == before
