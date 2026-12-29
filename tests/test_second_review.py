"""Faults that an independent review of 2026-12-28 found. Every test failed before its correction."""
import copy
import json
import os

import numpy as np
import pytest
from fastapi.testclient import TestClient

import server
from azplot import outputs, render, scheme
from azplot.run import Run

from .made_run import SEP, block, drawn, made_run, panel, seg
from .test_page_logic import NODE, js

E = np.linspace(1.0, 3.0, 9)
api = TestClient(server.app, raise_server_exceptions=False)


def _one(tmp_path, **more):
    return made_run(tmp_path, [(seg("a.dat"), block(E, 60.0, 0.1, 0.11, 0.01))], **more)


def _both(lay, run, quantity):
    """(y label, common y label, warnings) of matplotlib and of Plotly for a figure drawn in another quantity"""
    from azplot import plotly_fig
    with render._Style(lay):
        fig, meta = render.build_figure(copy.deepcopy(lay), {"r": run}.get, quantity)
        ax = next(a["ax"] for a in meta["axes"] if a["role"] == "main")
        sup = fig._supylabel.get_text() if fig._supylabel else ""
        mpl = (ax.get_ylabel(), sup, meta["warnings"])
    F, info = plotly_fig.build_plotly(copy.deepcopy(lay), {"r": run}.get, quantity)
    title = ((F["layout"].get("yaxis") or {}).get("title") or {}).get("text") or ""
    return mpl, (title, " ".join(a["text"] for a in F["layout"].get("annotations") or []), info["warnings"])


# ---------------------------------------------------------------- labels and quantities
def test_the_typed_label_of_a_cross_section_is_not_that_of_the_s_factor(tmp_path):
    run, lay = _one(tmp_path), panel(1, ylabel=r"$\sigma$ (mb)")
    for label, _, warnings in _both(lay, run, "S"):
        assert "S-factor" in label and "sigma" not in label
        assert any("y label" in w and "S-factor" in w for w in warnings)
    for label, _, warnings in _both(lay, run, "xs"):              # the same quantity keeps it
        assert "S-factor" not in label and not any("y label" in w for w in warnings)


def test_the_typed_common_label_follows_the_quantity_too(tmp_path):
    run, lay = _one(tmp_path), dict(panel(1), figure=dict(supylabel="my cross section (mb)"))
    for _, sup, warnings in _both(lay, run, "S"):
        assert "S-factor" in sup and "my cross" not in sup and any("common y label" in w for w in warnings)


def test_a_quantity_that_does_not_exist_is_refused(tmp_path):
    with pytest.raises(ValueError, match="quantity"):
        render.normalize(panel(1, quantity="s_factor"))


def test_mb_and_mb_per_sr_on_one_axis_are_said(tmp_path):
    run = made_run(tmp_path, [(seg("a.dat"), block(E, 60.0, 0.1, 0.11, 0.01)), (seg("tot.dat", angle=0, isdiff=0, exit=2), block(E, 0.0, 0.1, 0.11, 0.01))])
    for view in drawn(panel(1, 2), run):
        assert any("per steradian" in w for w in view[4]), view[4]
    for view in drawn(panel(1), run):
        assert not any("per steradian" in w for w in view[4])


def test_a_limit_of_zero_on_a_log_axis_is_said_in_both_views(tmp_path):
    for view in drawn(panel(1, ylog=True, ylim=[0, 500]), _one(tmp_path)):
        assert any("log axis" in w for w in view[4]), view[4]


# ---------------------------------------------------------------- energies
def test_every_entrance_channel_has_its_own_excitation_energy(tmp_path):
    b2 = block(E, 60.0, 0.1, 0.11, 0.01)
    run = made_run(tmp_path, [(seg("a.dat"), block(E, 60.0, 0.1, 0.11, 0.01)), (seg("b.dat", entrance=2, exit=1), b2)])
    for points, lines, *_ in drawn(panel(1, 2, x_bottom="Ex", x_top=None), run):
        assert np.allclose(points[0][0], E + SEP, atol=1e-3) and np.allclose(points[1][0], E + 9.4960, atol=1e-3)
        assert np.allclose(lines[1][0], E + 9.4960, atol=1e-3)


def test_the_warning_about_two_entrances_says_what_is_wrong(tmp_path):
    run = made_run(tmp_path, [(seg("a.dat"), block(E, 60.0, 0.1, 0.11, 0.01)), (seg("b.dat", entrance=2, exit=1), block(E, 60.0, 0.1, 0.11, 0.01))])
    says = lambda **k: [any("entrance channels" in w for w in v[4]) for v in drawn(panel(1, 2, **k), run)]
    assert says(x_bottom="Ex", x_top=None) == [False, False]            # right for both
    assert says(x_bottom="Ex", x_top="Ecm") == [True, True]             # the top axis is that of the first
    assert says(x_bottom="Elab", x_top=None) == [True, True]


# ---------------------------------------------------------------- names
def test_a_set_measured_at_one_cm_angle_is_named_by_it(tmp_path):
    """Files that give the changing lab angle of one c.m. angle: the deck needs wide limits, whose middle is no angle of the data"""
    from azplot import blocks
    from azplot.azr import parse_deck
    b = block(E, 60.0, 0.1, 0.11, 0.01)
    run = made_run(tmp_path, [(seg("a.dat", angle=(55.0, 66.0)), b), (seg("b.dat", angle=60.0), block(E, 60.0, 0.1, 0.11, 0.01))])
    b[:, 2] = 67.5                                                       # what AZURE2 writes for such a file
    with open(outputs.output_file(run.output_dir, 1, 1), "r+", encoding="utf-8") as f:
        rows = f.read().split("\n")
        for k in range(len(E)):
            t = rows[k].split()
            t[2] = "67.5"
            rows[k] = " ".join(t)
        f.seek(0); f.truncate(); f.write("\n".join(rows))
    a, c = Run(run.output_dir, run.deck_path).segments()[0]
    assert a["label"].endswith("67.5° c.m.") and a["angle_text"] == "67.5° c.m." and a["old_label"].endswith("60.5°")
    assert c["label"].endswith(" 60°") and c["angle_text"] == "60°"


def test_the_e1_part_of_a_capture_cross_section_is_named_and_not_continued_by_the_whole(tmp_path):
    total = np.column_stack([E, E + SEP, 0 * E, 0 * E + 10.0, 0 * E + 1.0])
    run = made_run(tmp_path, [(seg("e1.dat", angle=0, isdiff=5, exit=3), block(E, 0.0, 4.0, 4.1, 0.1)), (seg("g.dat", angle=0, isdiff=0, exit=3), block(E, 0.0, 10.0, 10.1, 0.1))],
                   tests=["1 1 3 1.08 3.26 0.27 0 0 0 0"], extraps={(1, 3): [total]})
    one, whole = run.segments()[0]
    assert "E1" in one["label"] and "E1" not in whole["label"]
    curves = render.extrap_curves(run, 1, 3, "xs_int")
    assert len(curves) == 1 and not render.match_extrap(curves, run.block(1)[0], 5) and render.match_extrap(curves, run.block(2)[0], 0)


# ---------------------------------------------------------------- levels kept by what they are, not by their number
P = """J = {J}{pi}  E_level = {E} MeV
  R = 1  l = 0  s = 0.5  G = 30.0 keV  g_int = 0.5 MeV^(1/2)  g_ext = 0.5 MeV^(1/2)
"""


def _levels(run, levels):
    """Written again, the file is a second newer, as after a fit. The app knows a changed file by its time and size, and the clock of
    Windows stands still for some ms: two files of one size, written at once, are the same to it"""
    file = run.path("parameters.out")
    before = os.stat(file).st_mtime_ns if os.path.exists(file) else None
    with open(file, "w", encoding="utf-8") as f:
        f.write("\n".join(P.format(J=J, pi=pi, E=x) for J, pi, x in levels))
    if before is not None:
        os.utime(file, ns=(before + 10**9, before + 10**9))


def test_a_chosen_level_stays_the_same_when_the_deck_gains_one(tmp_path):
    run = _one(tmp_path)
    _levels(run, [(0.5, "+", 2.365), (1.5, "-", 3.502), (2.5, "+", 3.547)])
    s = scheme.with_level_keys(scheme.normalize(dict(type="scheme", run="r", levels=[1], level_opts={"1": dict(label="this work")})), run)
    assert s["level_keys"] == {"1": dict(J=1.5, pi=-1, E=3.502)}
    _levels(run, [(0.5, "-", 1.0), (0.5, "+", 2.4), (1.5, "-", 3.49), (2.5, "+", 3.547)])
    run = Run(run.output_dir, run.deck_path)
    again, lost = scheme.same_levels(s, run.levels())
    assert again["levels"] == [2] and again["level_opts"] == {"2": dict(label="this work")} and not lost
    assert [lev["E"] for lev in scheme.select(s, run)[0]] == [3.49]


def test_a_chosen_level_that_is_gone_is_said_and_not_replaced(tmp_path):
    run = _one(tmp_path)
    _levels(run, [(0.5, "+", 2.365), (1.5, "-", 3.502)])
    s = scheme.with_level_keys(scheme.normalize(dict(type="scheme", run="r", levels=[1])), run)
    _levels(run, [(0.5, "+", 2.365), (2.5, "+", 3.547)])
    run = Run(run.output_dir, run.deck_path)
    again, lost = scheme.same_levels(s, run.levels())
    assert again["levels"] == [] and lost == ["3/2- at 3.502 MeV"]


def test_an_old_file_with_numbers_only_is_read_as_before(tmp_path):
    run = _one(tmp_path)
    _levels(run, [(0.5, "+", 2.365), (1.5, "-", 3.502)])
    s = scheme.normalize(dict(type="scheme", run="r", levels=[1]))
    assert [lev["E"] for lev in scheme.select(s, run)[0]] == [3.502]


def test_chosen_resonance_markers_stay_with_their_level(tmp_path):
    run = _one(tmp_path)
    _levels(run, [(0.5, "-", 2.9), (0.5, "+", 4.0), (1.5, "-", 4.5)])
    keys = {"0": dict(J=0.5, pi=1, E=4.02)}
    R = dict(show=True, levels=[0], level_keys=keys)
    lay = panel(1, resonances=R, x_bottom="Ex")
    with render._Style(lay):
        fig, meta = render.build_figure(lay, {"r": run}.get)
        ax = next(a["ax"] for a in meta["axes"] if a["role"] == "main")
        at = [l.get_xdata()[0] for l in ax.lines if len(l.get_xdata()) == 2 and l.get_xdata()[0] == l.get_xdata()[1]]
    assert at == pytest.approx([4.0])


# ---------------------------------------------------------------- files
def test_a_segment_that_selects_no_point_is_named_as_that(tmp_path):
    """AZURE2 leaves out a segment whose limits, rounded, miss the angle in the data file"""
    sets = [(seg("a.dat", angle=60.0), block(E, 60.0, 0.1, 0.11, 0.01)), (seg("b.dat", angle=(121.766, 122.165)), None), (seg("c.dat", angle=90.0), block(E, 90.0, 0.2, 0.21, 0.01))]
    os.makedirs(tmp_path / "data")
    for name, angles in (("a.dat", [60.0]), ("b.dat", [121.7657, 122.1653]), ("c.dat", [90.0])):
        (tmp_path / "data" / name).write_text("".join(f"{e:.4f} {a} 0.1 0.01\n" for a in angles for e in E * 1.084))
    run = made_run(tmp_path, sets)
    with open(run.path("chiSquared.out"), "w") as f:
        f.write("Segment#, Chi-Squared,  N,  Norm,  Norm-Chi-Squared \n1,9.0,9,1.0,0\n3,9.0,9,1.05,0.25\nTotal-Chi-Squared: 18 \n")
    segs, problems = run.segments()
    text = " ".join(problems)
    assert "deck changed" not in text and "b.dat" in text and "no point" in text and ("121.7657" in text or "122.1653" in text)
    assert [s["n"] for s in segs] == [9, None, 9]
    assert [s["chi2_file"] for s in run.with_chi_file(segs)] == [9.0, None, 9.0]


def test_points_just_outside_the_limits_are_counted(tmp_path):
    os.makedirs(tmp_path / "data")
    (tmp_path / "data" / "a.dat").write_text("".join(f"{e:.4f} {a} 0.1 0.01\n" for a in (60.0, 60.4003, 75.0) for e in E * 1.084))
    run = made_run(tmp_path, [(seg("a.dat", angle=(59.6, 60.4)), block(E, 60.0, 0.1, 0.11, 0.01))])
    (note,) = run.left_out()
    assert note["file"] == "a.dat" and note["n"] == 9 and note["of"] == 27 and note["most"] == pytest.approx(0.0003, abs=1e-6)       # 75 deg is far away: meant


@pytest.mark.parametrize("cut", [r"1,9.0,9,1.0,0" "\n3,9.", "1,9.0,9,1.0,0\n3", "Segment#, Chi", "1,9.0,9,1.0,0\n3,9.0,"])
def test_a_half_written_chi_file_costs_nothing_else(tmp_path, cut):
    p = tmp_path / "chiSquared.out"
    p.write_text(cut)
    chi = outputs.read_chi(str(p))
    assert chi["total"] is None and [r["key"] for r in chi["rows"]] in ([1], [])


def test_a_half_written_parameters_file_is_said(tmp_path):
    run = _one(tmp_path)
    _levels(run, [(0.5, "+", 2.365), (1.5, "-", 3.502)])
    whole = open(run.path("parameters.out")).read()
    assert not run.level_notes()
    for cut in (len(whole) - 30, whole.index("J = 1.5") - 40):
        with open(run.path("parameters.out"), "w") as f:
            f.write(whole[:cut])
        assert any("ends in the middle" in n for n in Run(run.output_dir, run.deck_path).level_notes()), cut


def test_output_files_of_different_runs_are_said(tmp_path):
    run = made_run(tmp_path, [(seg("a.dat"), block(E, 60.0, 0.1, 0.11, 0.01)), (seg("b.dat", exit=2), block(E, 60.0, 0.1, 0.11, 0.01))])
    assert not run.segments()[1]
    os.utime(outputs.output_file(run.output_dir, 1, 2), (1.79e9, 1.79e9))
    said = " ".join(Run(run.output_dir, run.deck_path).segments()[1])
    assert "R=2.out" in said and "older" in said


# ---------------------------------------------------------------- what the app keeps
def test_a_damaged_run_list_is_kept_and_said(tmp_path, monkeypatch):
    f = tmp_path / "runs.json"
    f.write_text('[{"id": "a", "outp')
    monkeypatch.setattr(server, "RUNS_FILE", str(f))
    assert api.get("/api/runs").json() == []
    kept = [n for n in os.listdir(tmp_path) if "damaged" in n]
    assert len(kept) == 1 and (tmp_path / kept[0]).read_text() == '[{"id": "a", "outp'
    assert "damaged" in " ".join(api.get("/api/notes").json()["notes"])


def test_saving_over_another_figure_asks_first(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "LAYOUTS", str(tmp_path))
    put = lambda name, title, **k: api.put(f"/api/layouts/{name}", params=k, json=dict(panels=[dict(row=0, col=0, title=title)]))
    assert put("fig", "first", replace=0).status_code == 200
    said = put("fig", "second", replace=0)
    assert said.status_code == 409 and "fig" in said.json()["detail"]
    assert put("fig%3A", "x", replace=0).status_code == 200                                      # fig_ is another file
    assert put("fig%3F", "y", replace=0).status_code == 409                                      # and this is that one again
    assert json.loads((tmp_path / "fig.json").read_text())["panels"][0]["title"] == "first"
    assert put("fig", "second", replace=1).status_code == 200


@pytest.mark.parametrize("name", ["S%2Fsigma", "%20", "..", "%2E%2E%2Fx"])
def test_a_name_that_cannot_be_a_file_is_refused_in_words(tmp_path, monkeypatch, name):
    monkeypatch.setattr(server, "LAYOUTS", str(tmp_path / "layouts"))
    os.makedirs(tmp_path / "layouts")
    r = api.put("/api/layouts", params=dict(name=__import__("urllib.parse", fromlist=["x"]).unquote(name)), json=dict(panels=[]))
    assert r.status_code == 200 and os.listdir(tmp_path) == ["layouts"] or r.status_code == 400 and "name" in r.json()["detail"]


def test_a_total_capture_curve_is_found_whatever_its_exit_key(tmp_path):
    total = np.column_stack([E, E + SEP, 0 * E, 0 * E + 10.0, 0 * E + 1.0])
    run = made_run(tmp_path, [(seg("tot.dat", angle=0, isdiff=3, exit=3), block(E, 0.0, 10.0, 10.1, 0.1))], tests=["1 1 3 1.08 3.26 0.27 0 0 0 4"], extraps={(1, -1): [total]})
    (t,) = run.extrap_blocks()
    assert t["exit"] == -1 and "R-1" not in t["label"]
    lay = panel(1, extrap=dict(show=True))
    for view in drawn(lay, run):
        assert len(view[1]) == 2, view[4]                                # the fit and the curve


# ---------------------------------------------------------------- LaTeX
def test_an_empty_table_and_a_wide_one_say_what_it_is():
    from azplot import latex
    pdf, log = latex.compile_pdf("% (no data sets selected for: Data sets)\n")
    assert pdf is None and "no rows" in log and "sty" not in log
    log = "Overfull \\hbox (99.0pt too wide) in paragraph at lines 1--2"
    assert "names of the data sets" in latex._stands_out("Channel & Source & x\n\n", log)[0] and "Levels per table" in latex._stands_out("$J^\\pi$ & x\n\n", log)[0]


# ---------------------------------------------------------------- the page
@pytest.mark.skipif(NODE is None, reason="needs Node.js")
def test_the_page_keeps_chosen_levels_as_the_server_does():
    got = js("levels.js", """
      const lev = (...x) => x.map(([J, pi, E], index) => ({ index, J, pi, E }));
      const old = lev([0.5, 1, 2.365], [1.5, -1, 3.502], [2.5, 1, 3.547]);
      const first = m.keepLevels({ levels: [1], opts: { 1: { label: "a" } }, keys: undefined }, old);
      const same = m.keepLevels({ levels: first.levels, opts: first.opts, keys: first.keys }, old);
      const more = lev([0.5, -1, 1.0], [0.5, 1, 2.4], [1.5, -1, 3.49], [2.5, 1, 3.547]);
      const less = lev([0.5, 1, 2.365], [2.5, 1, 3.547]);
      return { first, still: same.levels === first.levels && same.opts === first.opts && same.keys === first.keys,
        moved: m.keepLevels(first, more), gone: m.keepLevels(first, less), name: m.jpiText(old[1]) };""")
    assert got["first"]["levels"] == [1] and got["first"]["keys"] == {"1": dict(J=1.5, pi=-1, E=3.502)} and got["still"]
    assert got["moved"]["levels"] == [2] and got["moved"]["opts"] == {"2": dict(label="a")} and got["moved"]["keys"]["2"]["E"] == 3.49
    assert got["gone"]["levels"] == [] and got["gone"]["opts"] == {} and got["gone"]["gone"][0]["E"] == 3.502 and got["name"] == "3/2⁻"


@pytest.mark.skipif(NODE is None, reason="needs Node.js")
def test_a_new_figure_has_a_free_name_and_no_file():
    got = js("layout.js", """
      const L = m.startOf({ figure: {}, panels: [], runs: {} }, "open");
      return { free: [m.freeName([]), m.freeName(["figure"]), m.freeName(["figure", "figure-2"])], sent: m.embedRuns(L, []), start: L.start };""")
    assert got["free"] == ["figure", "figure-2", "figure-3"] and got["start"].startswith("open ") and "start" not in got["sent"]


@pytest.mark.skipif(NODE is None, reason="needs Node.js")
def test_a_series_is_named_by_its_own_data_set_after_the_deck_lost_one():
    got = js("layout.js", """
      const key = (file, angle) => ({ file, entrance: 1, exit: 1, angle, occurrence: 0 });
      const segs = { r: { segments: [{ order: 1, segment_key: key("b.dat", 60) }, { order: 2, segment_key: key("c.dat", 90) }] } };
      return m.setOf({ run: "r", kind: "data", segment: 2, segment_key: key("b.dat", 60) }, segs)?.order;""")
    assert got == 1
