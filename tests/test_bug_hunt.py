"""Faults found by the bug hunt of 2026-12-27, on made-up runs. Each test failed on the code before its fix (FAILURE_MODES.md)."""
import numpy as np
import pytest

from azplot import render
from azplot.run import chi2_of_block

from . import made_run as M

ECM = np.linspace(0.4, 2.0, 6)


# ------------------------------------------------------------------ errors with the sign of the value (AZURE2's own example 13N)
def test_negative_errors_count_as_in_azure2(tmp_path):
    b = M.block(ECM, 60, 0.10, [0.12, 0.08, 0.12, 0.10, 0.11, 0.3], [-0.01, 0.01, 0.02, 0.01, 0.01, 0.0])
    assert chi2_of_block(b) == pytest.approx(4 + 4 + 1 + 0 + 1)           # an error of 0 alone leaves a point out
    run = M.made_run(tmp_path, [(M.seg("a.dat"), b)])
    assert run.summary()["total_chi2"] == pytest.approx(10)
    for points, lines, *_ in M.drawn(M.panel(1), run):
        assert len(points) == 1 and len(lines) == 1
        assert points[0][2] == pytest.approx(np.abs(b[:, 6]) * 1e3)


@pytest.mark.parametrize("kind, want", [("pull", [2, -2, 1, 0, 1]), ("ratio", [1.2, 0.8, 1.2, 1.0, 1.1])])
def test_residuals_of_points_with_negative_errors(tmp_path, kind, want):
    b = M.block(ECM, 60, 0.10, [0.12, 0.08, 0.12, 0.10, 0.11, 0.3], [-0.01, 0.01, 0.02, 0.01, 0.01, 0.0])
    run = M.made_run(tmp_path, [(M.seg("a.dat"), b)])
    lay = M.panel(1, residual=dict(show=True, kind=kind))
    with render._Style(lay):
        fig, meta = render.build_figure(lay, {"r": run}.get)
        ax = next(a["ax"] for a in meta["axes"] if a["role"] == "residual")
        assert ax.containers[0].lines[0].get_ydata() == pytest.approx(want)
        fig.clear()
    from azplot import plotly_fig
    F, _ = plotly_fig.build_plotly(lay, {"r": run}.get)
    got = [t for t in F["data"] if t.get("mode") == "markers" and t.get("yaxis") != "y"]
    assert len(got) == 1 and got[0]["y"] == pytest.approx(want)


# ------------------------------------------------------------------ phase shifts and A_y have no S-factor
@pytest.mark.parametrize("isdiff, same", [(2, True), (7, True), (1, False)])
def test_only_cross_sections_become_s_factors(tmp_path, isdiff, same):
    b = M.block(ECM, 60, np.linspace(0.2, 0.9, 6), np.linspace(0.25, 0.95, 6), 0.05)
    ex = b[:, :5]
    test = f"1 1 1 0.4 2.2 0.3 60 60 0 {isdiff}" + (" 0.5 0" if isdiff == 2 else "")
    run = M.made_run(tmp_path, [(M.seg("a.dat", isdiff=isdiff), b)], tests=[test], extraps={(1, 1): [ex]})
    lay = lambda q: M.panel(1, dict(kind="extrap", test=1, label="ex"), quantity=q, y_unit={"S": "MeV b", "xs": "b"}[q])
    for xs, s in zip(M.drawn(lay("xs"), run), M.drawn(lay("S"), run)):
        assert len(xs[1]) == 2 and len(xs[0]) == 1
        for (_, y0, e0), (_, y1, e1) in zip(xs[0], s[0]):
            assert (y1 == pytest.approx(y0) and e1 == pytest.approx(e0)) == same
        for (_, y0), (_, y1) in zip(xs[1], s[1]):
            assert (y1 == pytest.approx(y0)) == same


# ------------------------------------------------------------------ a .out file that ends too early: a killed fit, a full disk, a fit that writes
def _two_sets(tmp_path):
    a, b = M.block(ECM, 60, 0.1, 0.11, 0.01), M.block(ECM, 90, 0.2, 0.22, 0.01)
    run = M.made_run(tmp_path, [(M.seg("a.dat"), a), (M.seg("b.dat", 90), b)])
    return run, a, b, tmp_path / "output" / "AZUREOut_aa=1_R=1.out"


def test_no_place_to_cut_an_output_file_gives_a_wrong_number_or_an_error(tmp_path):
    from azplot import outputs
    run, a, b, f = _two_sets(tmp_path)
    full = f.read_text(encoding="utf-8")
    assert run.segments()[1] == [] and not outputs.unfinished(str(f))
    for cut in range(1, 330):                                # two lines of the second set
        f.write_text(full[:-cut], encoding="utf-8")
        outputs._cache.clear()
        cut_run = type(run)(run.output_dir, run.deck_path, "cut")
        segs, problems = cut_run.segments()
        got = cut_run.block(1)[0], cut_run.block(2)[0]
        assert np.allclose(got[0], a, rtol=1e-9) and got[1] is not None and got[1].shape[1] == 9, cut
        n = len(got[1])
        assert n >= 3 and np.allclose(got[1], b[:n], rtol=1e-9), cut               # complete points only
        assert cut == 1 and n == 6 or outputs.unfinished(str(f)), cut
        assert (problems != []) == outputs.unfinished(str(f)), (cut, problems)
        assert all("AZUREOut_aa=1_R=1.out" in p for p in problems)


def test_a_data_set_without_its_block_is_reported(tmp_path):
    from azplot import outputs
    run, a, b, f = _two_sets(tmp_path)
    f.write_text(M.text([a]) + "  1.23", encoding="utf-8")
    outputs._cache.clear()
    segs, problems = run.segments()
    assert [s["n"] for s in segs] == [6, None]
    assert any("ends in the middle" in p for p in problems) and any("b.dat" in p for p in problems)


def test_a_number_that_azure2_could_not_write_is_nan_not_an_error(tmp_path):
    from azplot import outputs
    run, a, b, f = _two_sets(tmp_path)
    lines = f.read_text(encoding="utf-8").split("\n")
    lines[2] = " ".join([*lines[2].split()[:3], "*********", *lines[2].split()[4:]])
    f.write_text("\n".join(lines), encoding="utf-8")
    outputs._cache.clear()
    assert np.isnan(run.block(1)[0][2, 3]) and any("not a number" in p for p in run.summary()["problems"])


@pytest.mark.parametrize("gone", ["deck", "folder", "damaged"])
def test_one_run_that_cannot_be_read_does_not_take_the_figure_with_it(tmp_path, monkeypatch, gone):
    from fastapi.testclient import TestClient

    import server
    monkeypatch.setattr(server, "RUNS_FILE", str(tmp_path / "runs.json"))
    a = M.block(ECM, 60, 0.1, 0.11, 0.01)
    good, bad = (M.write_run(tmp_path / n, [(M.seg("a.dat"), a)]) for n in ("good", "bad"))
    if gone == "damaged":
        open(bad[1], "w", encoding="utf-8").write("<segmentsData>\n1 x\n</segmentsData>\n")
    bad = (bad[0], str(tmp_path / "nowhere.azr")) if gone == "deck" else (str(tmp_path / "nowhere"), bad[1]) if gone == "folder" else bad
    lay = M.panel(1)
    lay["figure"] = dict(rows=1, cols=2)
    lay["panels"].append(dict(lay["panels"][0], col=1, series=[dict(s, run="b") for s in lay["panels"][0]["series"]],
                              resonances=dict(show=True)))
    lay["runs"] = {k: dict(output_dir=o, deck=d, label=k) for k, (o, d) in (("r", good), ("b", bad))}
    c = TestClient(server.app, raise_server_exceptions=False)
    r = c.post("/api/preview", json=dict(layout=lay, dpi=50))
    assert r.status_code == 200, r.text
    assert any("b" in w and ("(0,1)" in w or "run b" in w or "'b'" in w) for w in r.json()["warnings"])
    if gone != "folder":
        assert any("cannot be read" in w for w in r.json()["warnings"])
    p = c.post("/api/plotly", json=dict(layout=lay))
    assert p.status_code == 200 and sum(1 for t in p.json()["figure"]["data"] if len(t.get("x") or [])) >= 2
    assert c.post("/api/export", json=dict(layout=lay, formats=["pdf"], name="x")).status_code == 200


# ------------------------------------------------------------------ the numbers of the pairs are the deck's own
def test_same_data_under_other_pair_numbers(tmp_path):
    """The scores of two chains were not compared, because the second deck gives p + 12C* another number"""
    from azplot import chain_stats
    star, alpha = M.excited(M.P12C, 4.439), M.PAIRS[2]
    runs = [M.made_run(tmp_path / f"r{n}", [(M.seg("a.dat"), M.block(ECM, 60, 0.1, 0.11, 0.01)), (M.seg("b.dat", exit=n), M.block(ECM, 60, 0.1, 0.11, 0.01))],
                       pairs={1: M.P12C, n: q, **({2: M.PAIRS[2]} if n != 2 else {})}, label=str(k)) for k, (n, q) in enumerate([(2, star), (3, star), (4, alpha)])]
    assert chain_stats.points(runs[0]) == 12
    assert chain_stats.same_data(runs[0], runs[1]) and chain_stats.same_data(runs[1], runs[0])
    assert not chain_stats.same_data(runs[0], runs[2]) and not chain_stats.same_data(runs[1], runs[2])             # another exit
