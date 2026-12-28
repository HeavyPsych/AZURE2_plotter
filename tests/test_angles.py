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


ELAB = r"p0 Author (2001), $E_\mathrm{lab} = %s$ MeV"


def test_the_legend_name_has_the_authors_and_the_energy(run, tmp_path):
    s = run.segments()[0]
    assert [g["legend"] for g in s] == [ELAB % "1.95", ELAB % "1.50", *(g["label"] for g in s[2:])]
    assert [g["elab"] for g in s] == [pytest.approx(1.949), pytest.approx(1.5), None, None, None]
    # two measurements of one year at one energy would have the same name: there the file tells them apart
    twice = M.made_run(tmp_path / "2", [(ad(f), dist(e)) for f, e in (("Author2001_AD1.dat", 1.95), ("Author2001b_AD1.dat", 1.95), ("Author2001_AD2.dat", 2.5), ("x_1.dat", 3))])
    assert [g["legend"].replace(r"$E_\mathrm{lab} = ", "$") for g in twice.segments()[0]] == [
        "p0 Author2001_AD1.dat, $1.95$ MeV", "p0 Author2001b_AD1.dat, $1.95$ MeV", "p0 Author (2001), $2.50$ MeV", "p0 x_1.dat, $3.00$ MeV"]


def _legend(run, mode, panels):
    """Names in the legend per panel; panels: (corner text, is it shown, [(segment, colour)], title)"""
    lay = render.normalize(dict(figure=dict(rows=1, cols=len(panels), legend=dict(mode=mode)), panels=[
        dict(row=0, col=c, title=title, text=dict(s=text, show=show), series=[dict(run="r", kind="data", segment=n, label=run.segments()[0][n - 1]["legend"], color=color, marker="o")
             for n, color in sets]) for c, (text, show, sets, *more) in enumerate(panels) for title in [more[0] if more else ""]]))
    render.one_per_source(lay, {"r": run}.get)
    return [[s["label"] if s["in_legend"] else None for s in p["series"]] for p in lay["panels"]]


def test_a_shared_legend_entry_never_loses_the_energy_of_a_distribution(run):
    a, b, one, red = ELAB % "1.95", ELAB % "1.50", "Author (2001)", "#E69F00"
    corner = lambda e: r"$E_\mathrm{lab} = %s$ MeV" % e
    for mode in ("figure", "panel"):
        assert _legend(run, mode, [("", True, [(1, red), (2, red)])]) == [[a, b]]                                    # the same look: only the names tell them apart
        assert _legend(run, mode, [(corner("1.95"), True, [(1, red), (2, red)])]) == [[a, b]]
    assert _legend(run, "figure", [(corner("1.95"), True, [(1, red)]), (corner("1.50"), True, [(2, red)])]) == [[one], [one]]        # each corner says it
    assert _legend(run, "figure", [("1.95 MeV", True, [(1, red)]), ("", True, [(2, red)], "p0 at 1.5 MeV")]) == [[one], [one]]     # own words, or a title
    assert _legend(run, "figure", [(corner("1.95"), False, [(1, red)]), (corner("1.50"), False, [(2, red)])]) == [[a], [b]]     # hidden
    assert _legend(run, "figure", [("(a)", True, [(1, red)]), ("(b)", True, [(2, red)])]) == [[a], [b]]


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


# ------------------------------------------------------------------ plots against angle, in matplotlib and Plotly alike
def against_angle(*series, **more):
    return M.panel(*series, x_bottom="angle", **more)


def test_a_distribution_against_angle(tmp_path):
    mixed = TH[[3, 0, 6, 1, 5, 2, 4]]                       # not in the order of the angles
    run = M.made_run(tmp_path, [(ad("a.dat"), dist(1.95, mixed))])
    for points, lines, ylab, xlab, warnings in M.drawn(against_angle(1), run):
        (x, y, err), (fx, fy) = points[0], lines[0]
        assert sorted(x) == pytest.approx(sorted(TH)) and list(fx) == pytest.approx(sorted(TH))         # the fit goes from angle to angle
        want = 1000 * (0.3 + 0.1 * np.cos(np.radians(fx)))                  # b/sr -> mb/sr
        assert fy == pytest.approx(want, rel=1e-6) and np.interp(x, fx, fy) + 10 == pytest.approx(y, rel=1e-6) and err == pytest.approx(np.full(7, 10))
        assert "theta" in xlab or "θ" in xlab
        assert "deg" in xlab and "Omega" in ylab.replace("Ω", "Omega") and warnings == []


def test_s_factor_residuals_and_two_energies_against_angle(run):
    lay = against_angle(1, 2, quantity="S", residual=dict(show=True))
    for points, lines, ylab, _, warnings in M.drawn(lay, run):
        assert len(points) == len(lines) == 2 and "S-factor" in ylab and warnings == []
        s = run.block(1)[0][:, 7]
        assert sorted(points[0][1]) == pytest.approx(sorted(s), rel=1e-6)
    fig = plotly_fig.build_plotly(lay, {"r": run}.get)[0]
    strip = [t for t in fig["data"] if t.get("yaxis") == "y2" and t["mode"] == "markers"]
    assert strip[0]["x"] == pytest.approx(TH) and strip[0]["y"] == pytest.approx([1] * 7)


def test_no_top_axis_and_no_levels_against_angle(run):
    R = dict(show=True, run="r")
    lay = against_angle(1, x_top="Ecm", resonances=R)
    for got in M.drawn(lay, run):
        assert got[4] == []
    with render._Style(lay):
        meta = render.build_figure(lay, {"r": run}.get)[1]
        ax = meta["axes"][0]
        assert ax["x_top"] is None and not ax["ax"].child_axes and len(ax["ax"].get_lines()) == len(ax["ax"].containers[0].lines[1]) + 2
    fig, info = plotly_fig.build_plotly(lay, {"r": run}.get)
    assert info["panels"][0]["top"] is None and info["panels"][0]["x_bottom"] == "angle" and not fig["layout"].get("shapes")
    assert lay["panels"][0]["x_top"] == "Ecm" and lay["panels"][0]["resonances"] == R             # a change back finds them again


def test_sets_at_one_angle_are_left_out_of_a_panel_against_angle(run):
    R = dict(show=True, run="r")
    for series, n in (((3, 1, 5), 1), ((3, 5), 0)):
        for points, lines, ylab, _, warnings in M.drawn(against_angle(*series, residual=dict(show=True), resonances=R), run):
            assert len(points) == len(lines) == n and "Omega" in ylab.replace("Ω", "Omega")
            told = [w for w in warnings if "p0 lab90.dat 90°" in w and "p0 lab60.dat 60°" in w and "one angle" in w and "panel (0,0)" in w]
            assert len(told) == 1, warnings


def test_a_distribution_on_an_energy_axis_says_which_setting_to_change(run):
    for points, lines, _, _, warnings in M.drawn(M.panel(1, 3), run):
        assert len(points) == 2 and np.ptp(points[0][0]) < 1e-9
        assert [w for w in warnings if "AD1.dat 1.95 MeV" in w and "Angle (c.m.)" in w and "lab90" not in w], warnings


def test_zero_degrees_on_a_log_axis(tmp_path):
    run = M.made_run(tmp_path, [(ad("a.dat", 0, 170), dist(1.95, np.array([0, 10, 20, 90.0])))])
    for points, lines, _, _, warnings in M.drawn(against_angle(1, xlog=True), run):
        assert np.nanmin(points[0][0]) == 10 and np.nanmin(lines[0][0]) == 10
        assert len([w for w in warnings if "log" in w and "panel (0,0)" in w]) == 1, warnings
    for *_, warnings in M.drawn(against_angle(1), run):
        assert warnings == []


def grid(*kinds, **figure):
    """One column of panels, against angle ("a") or energy ("e")"""
    out = [dict(M.panel(1 if k == "a" else 3, x_bottom="angle" if k == "a" else "Ex")["panels"][0], row=r) for r, k in enumerate(kinds)]
    return dict(figure=dict(dict(rows=len(kinds), cols=1), **figure), panels=out)


def x_axes(lay, run):
    """[(axis title or "", range)] of the panels, from matplotlib and from Plotly"""
    with render._Style(lay):
        meta = render.build_figure(lay, {"r": run}.get)[1]
        mpl = [(a["ax"].get_xlabel(), a["ax"].get_xlim()) for a in meta["axes"]], meta["warnings"]
    fig, info = plotly_fig.build_plotly(lay, {"r": run}.get)
    axes = [fig["layout"]["xaxis" + p["x"][1:]] for p in info["panels"]]
    return mpl, ([((a.get("title") or {}).get("text") or "", a["range"]) for a in axes], info["warnings"])


def test_angle_and_energy_never_share_an_axis(run):
    for axes, _ in x_axes(grid("a", "e", "a", sharex="all"), run):
        (a, ra), (e, re_), (b, rb) = axes
        assert tuple(ra) == tuple(rb) and ra[1] > 150 and re_[1] < 10
        assert "deg" in a and "MeV" in e and "deg" in b                    # the panel below has another axis: each needs its title
    for axes, _ in x_axes(grid("a", "a", sharex="col"), run):
        assert axes[0][0] == "" and "deg" in axes[1][0]


def test_a_common_x_label_needs_one_kind_of_axis(run):
    for axes, warnings in x_axes(grid("a", "e", supxlabel="auto"), run):
        assert "deg" in axes[0][0] and "MeV" in axes[1][0] and any("common x label" in w for w in warnings)
    for axes, warnings in x_axes(grid("a", "a", supxlabel="auto"), run):
        assert axes[0][0] == axes[1][0] == "" and warnings == []
    fig = plotly_fig.build_plotly(grid("a", "a", supxlabel="auto"), {"r": run}.get)[0]
    assert [a["text"] for a in fig["layout"]["annotations"] if "deg" in a["text"]]


def test_the_same_distribution_of_two_runs(tmp_path):
    runs = {k: M.made_run(tmp_path / k, [(ad("a.dat"), dist(1.95, fit=np.full(7, v), data=np.full(7, 0.3)))], label=k) for k, v in (("r", 0.2), ("q", 0.4))}
    lay = against_angle(1, dict(run="q", kind="fit", segment=1, label="q"))
    for points, lines, _, _, warnings in M.drawn(lay, runs):
        assert len(points) == 1 and [l[1][0] for l in lines] == pytest.approx([200, 400]) and warnings == []


# ------------------------------------------------------------------ calculated curves over the angles
def test_calculated_curves_over_the_angles_of_one_energy(tmp_path):
    """The second set has no curve at its energy; the third curve is at one angle"""
    fine = np.linspace(10, 170, 33)
    ext = lambda e, th, v: M.block(e, th, v, 0, 0)[:, :5]
    tests = ["1 1 1 1.95 1.95 0 10 170 5 5", "1 1 1 0.5 1.7 0.1 90 90 0 5"]
    run = M.made_run(tmp_path, [(ad("a.dat"), dist(1.95)), (ad("b.dat"), dist(1.5))], tests=tests,
                     extraps={(1, 1): [ext(np.full(33, 1.95 / LAB), fine, 0.3 + 0.1 * np.cos(np.radians(fine))), ext(np.linspace(0.5, 1.7, 13) / LAB, 90, 0.2)]})
    assert [t["dist"] for t in run.extrap_blocks()] == [True, False] and "(1.95 MeV lab)" in run.extrap_blocks()[0]["label"]
    assert [t["elab"] for t in run.extrap_blocks()] == [1.95, None]
    for points, lines, _, _, warnings in M.drawn(against_angle(1, 2, extrap=dict(show=True)), run):
        assert sorted(len(l[0]) for l in lines) == [7, 7, 33] and len(warnings) == 1 and "b.dat 1.50 MeV" in warnings[0] and "energy" in warnings[0], warnings
    for points, lines, _, _, warnings in M.drawn(against_angle(dict(kind="extrap", test=1, label="x"), dict(kind="extrap", test=2, label="y")), run):
        assert [len(l[0]) for l in lines] == [33] and len(warnings) == 1 and "one angle" in warnings[0], warnings
    X = dict(show=True, emin=1.0, emax=3.0)                 # an energy range without its own frame: this panel has no energy axis to take it from
    for _, lines, _, _, _ in M.drawn(against_angle(1, extrap=X), run):
        assert len(lines) == 2 or len(lines) == 1


def test_the_hover_of_a_distribution_has_angle_and_energy(run):
    fig = plotly_fig.build_plotly(against_angle(1), {"r": run}.get)[0]
    for t in fig["data"]:
        if t.get("x"):
            assert "θ" in t["hovertemplate"] and ("1.949" in t["hovertemplate"] or "customdata[2]" in t["hovertemplate"]) and "E = %{x" not in t["hovertemplate"]


def test_a_channel_view_with_the_angle_as_its_bottom_axis_keeps_an_energy(run):
    lay = dict(panels=[dict(row=0, col=0, view="slider", x_bottom="angle", channel=dict(run="r", entrance=1, exit=1), series=[])], runs={"r": {}})
    fig, info = plotly_fig.build_plotly(lay, {"r": run}.get)
    assert "MeV" in fig["layout"]["xaxis"]["title"]["text"] and info["panels"][0]["x_bottom"] == "Ex"


def test_an_empty_panel_does_not_take_the_common_x_label_away(run):
    """Fill grid with three distributions leaves the fourth cell with a panel against E_x, without anything in it"""
    lay = grid("a", "a", supxlabel="auto")
    lay["figure"]["rows"] = 3
    lay["panels"] += [dict(row=2, col=0, x_bottom="Ex", series=[]), dict(M.panel(3)["panels"][0], row=7)]       # empty, and outside the grid
    with render._Style(lay):
        fig, meta = render.build_figure(lay, {"r": run}.get)
        assert "deg" in fig._supxlabel.get_text() and not any("common x label" in w for w in meta["warnings"])
    fig, info = plotly_fig.build_plotly(lay, {"r": run}.get)
    assert [a for a in fig["layout"]["annotations"] if "deg" in a["text"]] and not any("common x label" in w for w in info["warnings"])


def test_compare_shows_the_measured_angles_of_a_distribution(run, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import server
    one = M.made_run(tmp_path / "one", [(M.seg("lab90.dat", 90), at(90))])
    monkeypatch.setattr(server, "registry_run", lambda k: (None, dict(a=run, b=one, c=run)[k]))
    for b, only_a in (("b", True), ("c", False)):
        rows = {r["file"]: r for r in TestClient(server.app).get(f"/api/compare?a=a&b={b}", headers={"host": "127.0.0.1"}).json()["segments"]}
        r = rows["Author2001_AD1.dat"]
        assert r["dist"] and r["theta_range"] == pytest.approx([16.4, 166.8]) and (r["n_b"] is None) == only_a
        assert not rows["lab90.dat"]["dist"] and rows["lab90.dat"]["theta_range"] is None


def test_messages_give_the_angles_of_the_deck_not_their_middle(tmp_path):
    a, b = (M.made_run(tmp_path / k, [(ad("a.dat", *lim), dist(1.95)), (M.seg("b.dat", 60), at(60))]) for k, lim in (("a", (10, 170)), ("b", (5, 175.5))))
    assert a._segment_name(a.block(1)[1], False) == "a.dat 10 to 170°" and a._segment_name(a.block(2)[1], False) == "b.dat 60°"
    c = M.made_run(tmp_path / "c", [(ad("a.dat", 5, 145), dist(1.95, TH[:-1])), (M.seg("b.dat", 60), at(60))])
    assert "5 to 145° c.m. in its deck, not 10 to 170° c.m." in render.same_set(a, 1, c)["why"]
    assert render.same_set(a, 2, c)["same"]
    near = M.made_run(tmp_path / "near", [(ad("a.dat", 66.5, 68.5), at(67.5))])
    assert near._segment_name(near.block(1)[1], False) == "a.dat 67.5°"


def test_the_plotly_legend_does_not_lie_on_the_energy_in_the_corner(run):
    def place(loc="best", **text):
        lay = against_angle(1, text=text, legend=dict(loc=loc))
        L = plotly_fig.build_plotly(lay, {"r": run}.get)[0]["layout"]["legend"]
        return L["xanchor"], L["yanchor"]
    corner = r"$E_\mathrm{lab} = 1.95$ MeV"
    assert place(s=corner) == ("left", "top") and place(s=corner, x=0.05, ha="left") == ("right", "top") and place(s=corner, y=0.05, va="bottom") == ("right", "top")
    assert place(s="") == place(s=corner, show=False) == ("right", "top")                      # as before
    assert place("upper right", s=corner) == ("right", "top")                                  # chosen by the user
