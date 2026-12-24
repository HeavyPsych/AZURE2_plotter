"""Bugs found by an independent review on 2026-12-23. Each test fails on the code before the fix (FAILURE_MODES.md)."""
import copy
import json
import os
import re
import shutil

import numpy as np
import pytest

from azplot import export, latex, outputs, plotly_fig as pf, render
from azplot.run import Run
from tests.conftest import P11B_DECK, P11B_RUN


def _series(run, order, kind="data", **k):
    return dict(dict(run="r", kind=kind, segment=order, segment_key=render.segment_key(run, order)), **k)


def _mpl(lay, run):
    """({(row, col): (xlim, ylim, xscale, yscale)}, warnings) of matplotlib's main axes"""
    with render._Style(lay):
        fig, meta = render.build_figure(copy.deepcopy(lay), {"r": run}.get)
        out = {(a["row"], a["col"]): (a["ax"].get_xlim(), a["ax"].get_ylim(), a["ax"].get_xscale(), a["ax"].get_yscale())
               for a in meta["axes"] if a["role"] == "main"}
        fig.clear()
    return out, meta["warnings"]


def _switch(folder, which, extra=()):
    """The snapshot's deck with some data segments (numbers in the deck) switched on or off: a run read with another deck"""
    lines = open(P11B_DECK, encoding="utf-8").read().split("\n")
    at = [i for i in range(lines.index("<segmentsData>") + 1, lines.index("</segmentsData>")) if lines[i].strip()]
    for n in which:
        m = re.match(r"(\s*)([01])(?=\s)", lines[at[n - 1]])
        lines[at[n - 1]] = m.group(1) + str(1 - int(m.group(2))) + lines[at[n - 1]][m.end(2):]
    deck = os.path.join(str(folder), "edited.azr")
    open(deck, "w", encoding="utf-8").write("\n".join(lines))
    return Run(P11B_RUN, deck, label="edited")


# ------------------------------------------------------------------ 1. which block belongs to which segment
def test_an_edited_deck_never_puts_another_data_set_under_a_label(p11b, tmp_path):
    true = {s["index"]: p11b.block(s["order"])[0] for s in p11b.segments()[0]}
    rng = np.random.default_rng(1)
    every = [s.index for s in p11b.deck.data_segments]
    for trial in range(12):
        run = _switch(tmp_path, rng.choice(every, 1 + trial % 4, replace=False))
        segs, problems = run.segments()
        right = 0
        for s in segs:
            b = run.block(s["order"])[0]
            if b is None:                                    # refused: the message names the file
                assert any(os.path.basename(outputs.output_file("", s["entrance"], s["exit"])) in p for p in problems)
            else:
                assert s["index"] in true and np.array_equal(b, true[s["index"]]), (trial, s["label"])
                right += 1
        assert right >= len(set(true) & {s["index"] for s in segs}) - 3 and problems


def test_the_figure_says_that_the_deck_has_changed(p11b, tmp_path):
    run = _switch(tmp_path, [1])
    lay = dict(figure={}, panels=[dict(row=0, col=0, series=[_series(run, 5)])])
    assert any("deck changed since the run" in w for w in _mpl(lay, run)[1])
    assert any("deck changed since the run" in w for w in pf.build_plotly(lay, {"r": run}.get)[1]["warnings"])


def test_a_healthy_run_has_no_problems(p11b):
    assert p11b.segments()[1] == [] and p11b.summary()["problems"] == []


def test_one_file_in_two_energy_ranges_is_told_apart_by_the_range(p11b):
    two = [dict(file="a.dat", exit=1, entrance=1, angle=90.0, order=i, emin_lab=lo, emax_lab=lo + 1) for i, lo in ((1, 1.0), (2, 2.0))]

    class Fake:
        def __init__(self, segs):
            self.segs = [dict(s, order=i) for i, s in enumerate(segs, 1)]

        def segments(self):
            return self.segs, []
    first, second = (render.segment_key(Fake(two), i) for i in (1, 2))
    left = Fake(two[1:])                                     # the first one switched off
    assert render.resolve_segment(left, dict(segment_key=second)) == 1
    assert render.resolve_segment(left, dict(segment_key=first)) is None


# ------------------------------------------------------------------ 2. and 3. shared axes
@pytest.mark.parametrize("first", [dict(resonances=dict(show=True)), dict(xlim=[None, 19.0])])
def test_markers_and_one_sided_limits_leave_room_for_the_panels_below(p11b, first):
    lay = dict(figure=dict(rows=2, cols=1, sharex="col"), panels=[
        dict(dict(row=0, col=0, x_bottom="Ex", series=[_series(p11b, 59)]), **first),
        dict(row=1, col=0, x_bottom="Ex", series=[_series(p11b, 3)])])
    low = p11b.block(3)[0][:, 1].min()
    got, _ = _mpl(lay, p11b)
    assert got[(0, 0)][0] == got[(1, 0)][0] and got[(0, 0)][0][0] < low
    fig, _ = pf.build_plotly(lay, {"r": p11b}.get)
    assert fig["layout"]["xaxis"]["range"][0] < low


def test_log_on_one_shared_panel_holds_for_all_in_both_renderers(p11b):
    lay = dict(figure=dict(rows=1, cols=2, sharey="row"), panels=[
        dict(row=0, col=0, ylog=True, series=[_series(p11b, 3)]), dict(row=0, col=1, series=[_series(p11b, 5)])])
    for swap in (False, True):
        if swap:
            for p in lay["panels"]:
                p["ylog"] = not p.get("ylog")
        got, _ = _mpl(lay, p11b)
        L = pf.build_plotly(lay, {"r": p11b}.get)[0]["layout"]
        assert {v[3] for v in got.values()} == {"log"} and L["yaxis"]["type"] == L["yaxis2"]["type"] == "log"
        assert np.allclose(10 ** np.array(L["yaxis2"]["range"]), got[(0, 1)][1], rtol=1e-6)


# ------------------------------------------------------------------ 5. and 6. nan in the output
@pytest.fixture()
def broken(p11b, tmp_path):                  # p11b: skipped without the run
    out = str(tmp_path / "output")
    shutil.copytree(P11B_RUN, out)
    return out, Run(out, P11B_DECK, label="broken")


def test_a_level_without_energy_keeps_its_channels_to_itself(p11b, broken):
    out, run = broken
    f = os.path.join(out, "parameters.out")
    text = open(f, encoding="utf-8").read()
    lines = [ln for ln in text.split("\n") if "E_level" in ln]
    open(f, "w", encoding="utf-8").write(text.replace(lines[3], re.sub(r"E_level\s*=\s*\S+", "E_level = nan", lines[3])))
    before, now = p11b.levels(), run.levels()
    assert [(v["index"], v["E"], v["total_width"], len(v["channels"])) for v in now] == \
        [(v["index"], v["E"], v["total_width"], len(v["channels"])) for v in before if v["index"] != 3]
    assert "number 4" in run.level_notes()[0] and run.level_notes()[0] in run.summary()["problems"]


def test_a_width_that_is_nan_makes_the_total_unknown(broken):
    out, run = broken
    f = os.path.join(out, "parameters.out")
    text = open(f, encoding="utf-8").read()
    open(f, "w", encoding="utf-8").write(re.sub(r"G(\s*)=\s*\S+", r"G\1= nan", text, count=1))
    assert sum(np.isnan(v["total_width"]) for v in run.levels()) == 1 and "width that is not a number" in run.level_notes()[0]
    assert "nan" not in latex.widths_table(run)


def test_a_table_says_what_it_leaves_out(p11b, broken, monkeypatch):
    from fastapi.testclient import TestClient
    import server
    out, run = broken
    f = os.path.join(out, "parameters.out")
    text = open(f, encoding="utf-8").read()
    line = [ln for ln in text.split("\n") if "E_level" in ln][3]
    open(f, "w", encoding="utf-8").write(text.replace(line, re.sub(r"E_level\s*=\s*\S+", "E_level = nan", line)))
    c = TestClient(server.app)
    for r, n in ((run, 1), (p11b, 0)):
        monkeypatch.setattr(server, "registry_run", lambda _id, r=r: ({}, r))
        got = c.post("/api/latex", json=dict(run="x", table="widths", options={})).json()
        assert len(got["problems"]) == n and got["tex"].count("% Check: ") == n
        assert got["tex"].split("% Check: ")[-1].split("\n", n)[n] == latex.widths_table(r, unit="keV")


def test_chi2_that_is_nan_is_reported(broken):
    out, run = broken
    f = os.path.join(out, "AZUREOut_aa=1_R=2.out")
    lines = open(f, encoding="utf-8").read().split("\n")
    t = lines[0].split()
    lines[0] = " ".join(t[:3] + ["nan"] + t[4:])
    open(f, "w", encoding="utf-8").write("\n".join(lines))
    assert any("not a number" in p for p in run.summary()["problems"])


# ------------------------------------------------------------------ 7. compare
def test_compare_pairs_the_closest_levels_first():
    import server
    lev = lambda E, J=2.0, pi=1: dict(E=E, J=J, pi=pi)
    a, b = [lev(16.0), lev(16.9), lev(25.0)], [lev(16.95), lev(20.0), lev(16.0, pi=-1)]
    got = [(x and x["E"], y and y["E"], (x or y)["pi"]) for x, y in server.pair_levels(a, b)]
    assert got == [(16.0, None, 1), (None, 16.0, -1), (16.9, 16.95, 1), (None, 20.0, 1), (25.0, None, 1)]


# ------------------------------------------------------------------ 12. and 13. saving and downloading
def test_a_layout_that_cannot_be_saved_leaves_the_saved_one(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import server
    monkeypatch.setattr(server, "LAYOUTS", str(tmp_path))
    c = TestClient(server.app, raise_server_exceptions=False)
    assert c.put("/api/layouts/keep", json=dict(figure=dict(rows=2))).status_code == 200
    assert c.put("/api/layouts/keep", json=dict(panels=[5])).status_code == 400
    assert c.get("/api/layouts/keep").json()["figure"]["rows"] == 2 and os.listdir(tmp_path) == ["keep.json"]
    json.dump({}, open(tmp_path / "keep.layout.json", "w", encoding="utf-8"))
    assert [i["name"] for i in c.get("/api/layouts").json()] == ["keep"]


def test_downloads_with_greek_names(p11b):
    from fastapi.testclient import TestClient
    import server
    c = TestClient(server.app, raise_server_exceptions=False)
    lay = dict(runs=dict(r=dict(output_dir=P11B_RUN, deck=P11B_DECK)), figure=dict(width_in=2, height_in=2),
               panels=[dict(row=0, col=0, series=[_series(p11b, 3, label="Data")])])
    for url in ("/api/export", "/api/legend"):
        r = c.post(url, json=dict(layout=lay, format="png", dpi=40, name="α0 fit"))
        assert r.status_code == 200 and "filename*=UTF-8''%CE%B10_fit" in r.headers["content-disposition"], url


# ------------------------------------------------------------------ 16. colours, 18. command line, 20. tables
def test_an_extrapolated_curve_has_the_colour_of_its_series(p11b):
    gone = dict(run="r", kind="data", segment_key=dict(file="gone.dat", exit=2, angle=1.0, entrance=1), segment=1)
    series = [render._merge(render.DEFAULT_SERIES, s) for s in (gone, _series(p11b, 3), _series(p11b, 5))]
    pal = render.style.CB_PALETTE
    assert render.auto_colors(series, {"r": p11b}.get)[1:] == pal[:2]


def test_export_command_line(p11b, tmp_path, capsys):
    lay = dict(runs=dict(r=dict(output_dir=P11B_RUN, deck=P11B_DECK)), figure=dict(width_in=2, height_in=2),
               panels=[dict(row=0, col=0, series=[_series(p11b, 3)])])
    json.dump(lay, open(tmp_path / "x.layout.json", "w", encoding="utf-8"))
    before = open(tmp_path / "x.layout.json", encoding="utf-8").read()
    assert export.main([str(tmp_path), "--formats", "png, svg", "--dpi", "40"]) == 0
    assert sorted(os.listdir(tmp_path)) == ["x.layout.json", "x.png", "x.svg"] and open(tmp_path / "x.layout.json", encoding="utf-8").read() == before
    empty = tmp_path / "empty"
    empty.mkdir()
    assert export.main([str(empty)]) == 1


def test_pair_labels_typed_without_dollars_are_latex(p11b):
    run = Run(P11B_RUN, P11B_DECK, pair_labels={"1": "^{11}B+p_0", "2": "a & b"})
    for tex in (latex.widths_table(run, pair_labels=run.pair_label_overrides), latex.datasets_table(run)):
        assert r"$\mathrm{^{11}B+p_0}$" in tex and r"a \& b" in tex
