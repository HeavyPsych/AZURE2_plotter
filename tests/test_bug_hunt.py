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


# ------------------------------------------------------------------ names of channels: the state by its energy, and the entrance where a deck has two
def _named(tmp_path, *pairs, **more):
    pairs = dict(enumerate(pairs, 1))
    return M.made_run(tmp_path, [(M.seg("a.dat"), M.block(ECM, 60, 0.1, 0.11, 0.01))], pairs=pairs, **more)


def test_an_excited_state_is_named_by_its_energy(tmp_path):
    """"a1" was the lowest excited state in the deck, so 9.641 MeV was g2 in one deck and g3 in another"""
    x = M.excited
    run = _named(tmp_path, M.P12C, x(M.P12C, 4.4389), x(M.P12C, 7.6541), x(M.A9B, 2.361), x(M.G13N, 0.0004), x(M.G13N, 2.3612), x(M.G13N, 2.3649), pair_labels={3: "Hoyle"})
    assert [run.pair_info(k)["short"] for k in range(1, 8)] == ["p0", "p(4.44)", "p(7.65)", "a(2.36)", "g0", "g(2.361)", "g(2.365)"]
    assert [run.pair_info(k)["tex"] for k in (1, 2, 3, 4, 5)] == [
        r"$^{12}\mathrm{C}+\mathrm{p}_{0}$", r"$^{12}\mathrm{C}^{*}(4.44)+\mathrm{p}$", "Hoyle", r"$^{9}\mathrm{B}^{*}(2.36)+\alpha$", r"$^{13}\mathrm{N}+\gamma_{0}$"]
    assert _named(tmp_path / "alone", M.P12C, M.A9B).pair_info(1)["tex"] == r"$^{12}\mathrm{C}+\mathrm{p}$"             # one state: no index, as before
    assert run.segments()[0][0]["channel"] == "p0"


def test_two_entrance_channels_are_kept_apart(tmp_path):
    from azplot import latex
    sets = [(M.seg("a.dat"), M.block(ECM, 60, 0.1, 0.12, 0.01)), (M.seg("b.dat", entrance=2, energies=(0, 30)), M.block(ECM, 60, 0.1, 0.11, 0.01, M.A9B)),
            (M.seg("c.dat", exit=4, energies=(4, 20)), M.block(ECM + 5, 60, 0.1, 0.10, 0.01))]
    run = M.made_run(tmp_path, sets)
    segs, problems = run.segments()
    assert problems == [] and [s["channel"] for s in segs] == ["p>p0", "a>p0", "p>p(4.44)"]
    assert {c["channel"]: round(c["chi2"]) for c in run.summary()["channels"]} == {"a>p0": 6, "p>p0": 24, "p>p(4.44)": 0}
    assert [c["channel"] for c in run.summary()["channels"]] == ["a>p0", "p>p0", "p>p(4.44)"]
    assert [s["label"] for s in segs] == ["p>p0 a.dat 60°", "a>p0 b.dat 60°", "p>p(4.44) c.dat 60°"]
    tex = latex.datasets_table(run)
    assert tex.count("total") == 3 and r"(from $^{9}\mathrm{B}+\alpha$)" in tex.replace("_{0}", "")
    one = M.made_run(tmp_path / "one", sets[:1] + sets[2:])
    assert [s["channel"] for s in one.segments()[0]] == ["p0", "p(4.44)"] and "from" not in latex.datasets_table(one)


def test_the_ground_state_comes_first_in_lists(tmp_path):
    from azplot import latex
    e = {4: 5.0, 5: 11.5, 1: 0.0}
    pairs = {1: M.P12C, 4: M.P12C1, 5: M.excited(M.P12C, 10.3)}
    run = M.made_run(tmp_path, [(M.seg(f"{k}.dat", exit=k, energies=(0, 30)), M.block(ECM + e[k], 60, 0.1, 0.11, 0.01)) for k in e], pairs=pairs)
    assert [c["channel"] for c in run.summary()["channels"]] == ["p0", "p(4.44)", "p(10.30)"]
    assert [s["place"] for s in run.segments()[0]] == [1, 2, 0]
    tex = latex.datasets_table(run)
    assert tex.index("1.dat") < tex.index("4.dat") < tex.index("5.dat")


def test_compare_joins_channels_by_nuclei_and_nearest_energy(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    import server
    monkeypatch.setattr(server, "RUNS_FILE", str(tmp_path / "runs.json"))
    c = TestClient(server.app)
    b = lambda e: M.block(ECM + e, 60, 0.1, 0.11, 0.01)
    x, ids = M.excited, []
    decks = [{1: M.P12C, 2: x(M.P12C, 1.64), 3: x(M.P12C, 2.4), 4: M.A9B}, {1: M.P12C, 2: x(M.P12C, 3.0), 5: x(M.P12C, 1.68), 6: M.A9B}]
    for n, (pairs, exits) in enumerate(zip(decks, ((1, 2, 3), (1, 5, 2)))):
        out, deck = M.write_run(tmp_path / str(n), [(M.seg(f"{k}.dat", exit=q, energies=(0, 30)), b(5)) for k, q in enumerate(exits)], pairs=pairs)
        ids.append(c.post("/api/runs", json=dict(output_dir=out, deck=deck, label=str(n))).json()["id"])
    r = c.get(f"/api/compare?a={ids[0]}&b={ids[1]}").json()
    assert [(q["name"], q["a"] and q["a"]["n"], q["b"] and q["b"]["n"]) for q in r["channels"]] == [
        ("p0", 6, 6), ("p(1.64) / p(1.68)", 6, 6), ("p(2.40)", 6, None), ("p(3.00)", None, 6)]
    assert [(s["file"], s["n_a"], s["n_b"]) for s in r["segments"]] == [("0.dat", 6, 6), ("1.dat", 6, 6), ("2.dat", 6, None), ("2.dat", None, 6)]
    assert r["channels"][1]["a"]["chi2"] == pytest.approx(6) and [s["place"] for s in r["segments"]] == [0, 1, 2, 3]


def test_legend_texts_of_saved_figures_are_still_known(tmp_path):
    """A figure that was saved with "p1 ..." is tidied as before: the two sets of one source stand once in the legend"""
    sets = [(M.seg(f"Author2001_{k}.dat", 60 + 30 * k, exit=4, energies=(0, 30)), M.block(ECM + 5, 60 + 30 * k, 0.1, 0.11, 0.01)) for k in (0, 1)]
    run = M.made_run(tmp_path, sets)
    segs = run.segments()[0]
    assert [s["old_label"] for s in segs] == ["p1 Author2001_0.dat 60°", "p1 Author2001_1.dat 90°"]
    for name in ("old_label", "label"):
        lay = render.normalize(M.panel(1, 2))
        lay["figure"]["legend"]["mode"] = "panel"
        data = [s for s in lay["panels"][0]["series"] if s["kind"] == "data"]
        for s, g in zip(data, segs):
            s.update(label=g[name], color="#E69F00")
        render.one_per_source(lay, {"r": run}.get)
        assert [(s["label"], s["in_legend"]) for s in lay["panels"][0]["series"] if s["kind"] == "data"] == [("Author (2001)", True), ("Author (2001)", False)], name


def test_mcmc_writes_the_state_in_roman_letters():
    from azplot.chain_names import pair_tex
    assert pair_tex("a0") == r"$\alpha_{0}$" and pair_tex("a(3.03)") == r"$\alpha$(3.03)" and pair_tex("g(9.64)") == r"$\gamma$(9.64)"


# ------------------------------------------------------------------ ratio data: "... file 1 1 2 1 1 60 1 4 60" (advanced, operation 1), from AZURE2's SegLine.h
@pytest.mark.parametrize("more, ratio", [(" 1 1 1 1 2 60", True), (" 1 1 -1 1 1 2 60 0.5", True), (" 1 0 1 1 2 60", False), (" 0 1", False), ("", False)])
def test_ratio_segments_of_the_deck(tmp_path, more, ratio):
    from azplot.azr import parse_deck
    deck = parse_deck(M.write_run(tmp_path, [(M.seg("a_b.dat", more=more), None)], tests=[
        f"1 1 1 0.4 2.0 0.1 60 60 0 1{more}", f"1 1 1 0.4 2.0 0.1 0 0 0 2 0.5 0{more}", f"1 1 1 0.4 2.0 0.1 0 0 0 3 4{more}"])[1])
    assert [s.ratio for s in deck.data_segments] == [ratio] and [t.ratio for t in deck.test_segments] == [ratio] * 3
    assert deck.data_segments[0].raw_path == "data/a_b.dat"


@pytest.mark.parametrize("quantity", ["xs", "S"])
def test_ratios_are_drawn_as_they_are(tmp_path, quantity):
    """1.5 was drawn as 1500 mb/sr, and as an S-factor in a panel of S-factors"""
    values = np.linspace(0.5, 1.5, 6)
    run = M.made_run(tmp_path, [(M.seg("a.dat", more=" 1 1 1 1 4 60"), M.block(ECM, 60, values, values, 0.05))], tests=["1 1 1 0.4 2.2 0.1 60 60 0 1 1 1 1 1 4 60"],
                     extraps={(1, 1): [M.block(np.arange(0.4, 2.21, 0.1) * 12 / 13.00783, 60, 0.7, 0, 0)[:, :5]]})
    assert run.segments()[0][0]["ratio"] and run.extrap_blocks()[0]["ratio"]
    for points, lines, ylabel, _, warnings in M.drawn(M.panel(1, dict(kind="extrap", test=1), quantity=quantity, unit="ub" if quantity == "xs" else "auto"), run):
        assert np.allclose(points[0][1], values) and any(np.allclose(y[:3], 0.7) for _, y in lines), warnings
        assert ylabel == "Ratio"


def test_ratios_are_not_in_the_views_of_a_channel(tmp_path):
    from azplot import plotly_fig
    b = lambda: M.block(ECM, 60, 0.1, 0.11, 0.01)
    run = M.made_run(tmp_path, [(M.seg("a.dat"), b()), (M.seg("r.dat", 90, more=" 1 1 1 1 4 90"), b())])
    groups = plotly_fig.channel_groups(run, 1, 1, "xs", "Ecm")[1]
    assert [d["seg"]["file"] for g in groups for d in g["data"]] == ["a.dat"] and plotly_fig.channel_choices(run) == []
