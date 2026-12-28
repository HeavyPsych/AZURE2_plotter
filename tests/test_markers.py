"""Resonance markers: which levels, what each looks like, and that matplotlib and Plotly draw the same (azplot/markers.py)"""
import copy
import os
import re

import pytest
from matplotlib.colors import to_hex

from azplot import markers, plotly_fig, render
from azplot.run import Run, level_key

from .test_page_logic import NODE, js

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "example", "13N")
VIEWS = ("2d", "surface", "stacked", "heatmap", "slider")
RED, BLUE, GREEN = "#d55e00", "#0072b2", "#009e73"          # 1/2+, 3/2-, 5/2+


@pytest.fixture(scope="module")
def run():
    """Levels at 2.368 (1/2+, 34 keV), 3.50 (3/2-, 55 keV) and 3.55 MeV (5/2+, 49 keV) among elastic data"""
    return Run(os.path.join(HERE, "output"), os.path.join(HERE, "13N.azr"), label="13N")


def layout(run, view="2d", legend="panel", exit_=1, **res):
    order = next(s["order"] for s in run.segments()[0] if s["exit"] == exit_ and (exit_ != 1 or s["file"].startswith("meyer")))
    series = [dict(run="r", kind="data", segment=order, label="data")] if view == "2d" else []
    return dict(figure=dict(legend=dict(mode=legend)), panels=[dict(row=0, col=0, view=view, x_bottom="Ex", series=series, channel=dict(run="r", entrance=1, exit=1),
                resonances=dict(dict(show=True), **res))])


def in_mpl(run, **res):
    """[(energy, colour, style, width)], [(text, colour)], [names in the legend], warnings"""
    with render._Style(layout(run, **res)):
        fig, info = render.build_figure(layout(run, **res), {"r": run}.get)
        ax = fig.axes[0]
        up = [q for q in ax.lines if len(q.get_xdata()) == 2 and q.get_xdata()[0] == q.get_xdata()[1] and list(q.get_ydata()) == [0, 1]]
        texts = [(t.get_text(), to_hex(t.get_color())) for t in ax.texts]
        leg = [t.get_text() for t in ax.get_legend().get_texts()] if ax.get_legend() else []
        return sorted((round(float(q.get_xdata()[0]), 4), to_hex(q.get_color()), q.get_linestyle(), q.get_linewidth()) for q in up), texts, leg, info["warnings"]


def hexa(rgba):
    return "#" + "".join(f"{int(v):02x}" for v in re.findall(r"[\d.]+", rgba)[:3])


def in_plotly(run, view="2d", legend="panel", **res):
    F, info = plotly_fig.build_plotly(layout(run, view, legend, **res), {"r": run}.get)
    L, lines = F["layout"], []
    lines = [(round(s["x0"], 4), hexa(s["line"]["color"])) for s in L.get("shapes", []) if s["type"] == "line"]
    lines += [(round(t["x"][0], 4), hexa(t["line"]["color"])) for t in F["data"] if t["type"] == "scatter3d" and t.get("hoverinfo") == "skip"]
    notes = [a for a in L.get("annotations", []) + L.get("scene", {}).get("annotations", []) if "interpolat" not in a["text"]]
    return F, sorted(set(lines)), [(a["text"], hexa(a["font"]["color"])) for a in notes], [t["name"] for t in F["data"] if t.get("showlegend")], info["warnings"]


# ---------------------------------------------------------------- the colours
def test_a_spin_has_one_colour_everywhere():
    natural = [markers.jpi_color(J, pi) for J, pi in ((0, 1), (1, -1), (2, 1), (3, -1), (4, 1))]
    assert natural == ["#D55E00", "#0072B2", "#009E73", "#CC79A7", "#E69F00"]
    every = [markers.jpi_color(J, pi) for J in range(9) for pi in (1, -1)]
    assert len(set(every)) == 18 and markers.jpi_color(0.5, 1) == every[0] and markers.jpi_color(1.5, -1) == natural[1] and markers.jpi_color(9, -1) == every[0]
    assert [markers.jpi_key(*q) for q in ((0.5, 1), (3, -1), (2.5, -1))] == ["1/2+", "3-", "5/2-"]


@pytest.mark.parametrize("view", VIEWS)
def test_the_colour_says_the_spin_in_every_view(run, view):
    _, lines, texts, names, _ = in_plotly(run, view, color_by="jpi")
    got = {round(x, 2): c for x, c in lines}
    assert got == {2.37: RED, 3.5: BLUE, 3.55: GREEN} and [c for _, c in texts] == [RED, BLUE, GREEN]
    assert names[-3:] == ["1/2<sup>+</sup>", "3/2<sup>-</sup>", "5/2<sup>+</sup>"]


def test_matplotlib_and_plotly_agree(run):
    for res in (dict(color_by="jpi"), dict(color_by="parity", label="jpi+E+G"), dict(color="#7b3fb5", label="E", label_decimals=3), dict(color_by="jpi", colors={"3/2-": "#112233"}, in_legend=False),
                dict(color_by="jpi", jpi=["3/2-"]), dict(max_width=50), dict(level_opts={"4": dict(color="#112233", label="mine")}, label_color="#445566")):
        m, p = in_mpl(run, **res), in_plotly(run, **res)
        assert [q[:2] for q in m[0]] == p[1] and len(m[0]) >= 1, res
        plain = lambda t: re.sub(r"[${}^]|</?sup>", "", t)
        assert [(plain(t), c) for t, c in m[1]] == [(plain(t), c) for t, c in p[2]], res
        assert len(m[2]) == len(p[3]) and m[3] == p[4] == [], res


def test_the_legend(run):
    assert in_mpl(run, color_by="jpi")[2] == ["data", "$1/2^{+}$", "$3/2^{-}$", "$5/2^{+}$"]
    assert in_mpl(run, color_by="parity")[2] == ["data", r"$\pi=+$", r"$\pi=-$"]
    assert in_mpl(run, color_by="jpi", in_legend=False)[2] == in_mpl(run)[2] == ["data"]
    # a level with its own colour does not stand for its spin
    assert in_mpl(run, color_by="jpi", level_opts={"4": dict(color="#000000")})[2] == ["data", "$1/2^{+}$", "$5/2^{+}$"]


def test_the_series_come_first_in_the_legend(run):
    lay = layout(run, color_by="jpi")
    lay["panels"][0]["series"].append(dict(lay["panels"][0]["series"][0], kind="fit", label="fit"))
    F, _ = plotly_fig.build_plotly(lay, {"r": run}.get)
    assert [t["name"] for t in sorted((t for t in F["data"] if t.get("showlegend")), key=lambda t: t["legendrank"])] == ["data", "fit", "1/2<sup>+</sup>", "3/2<sup>-</sup>", "5/2<sup>+</sup>"]
    # one legend for two panels: the order of matplotlib
    lay["figure"].update(rows=1, cols=2, legend=dict(mode="figure"))
    lay["panels"].append(dict(copy.deepcopy(lay["panels"][0]), col=1, series=[dict(lay["panels"][0]["series"][0], label="other")]))
    F, _ = plotly_fig.build_plotly(lay, {"r": run}.get)
    names = [t["name"] for t in sorted((t for t in F["data"] if t.get("showlegend")), key=lambda t: t["legendrank"])]
    with render._Style(lay):
        fig, _ = render.build_figure(lay, {"r": run}.get)
        assert [re.sub(r"[${}^]", "", t.get_text()) for t in fig.legends[0].get_texts()] == [re.sub("</?sup>", "", n) for n in names] and names[-1] == "other"


def test_one_legend_for_the_figure_has_each_spin_once(run):
    lay = layout(run, "2d", "figure", color_by="jpi")
    lay["figure"].update(rows=1, cols=2)
    lay["panels"].append(dict(copy.deepcopy(lay["panels"][0]), col=1))
    F, _ = plotly_fig.build_plotly(lay, {"r": run}.get)
    assert [t["name"] for t in F["data"] if t.get("showlegend")] == ["data", "1/2<sup>+</sup>", "3/2<sup>-</sup>", "5/2<sup>+</sup>"]
    with render._Style(lay):
        fig, _ = render.build_figure(lay, {"r": run}.get)
        assert [t.get_text() for t in fig.legends[0].get_texts()] == ["data", "$1/2^{+}$", "$3/2^{-}$", "$5/2^{+}$"]


@pytest.mark.parametrize("view", VIEWS)
def test_the_legend_goes_by_spin_and_not_by_energy(run, view):
    names = in_plotly(run, view, color_by="jpi", colors={})[3]
    lay = layout(run, view, color_by="jpi")
    real = run.levels()
    swapped = [dict(q, E={3.5: 2.4, 2.37: 3.52}.get(round(q["E"], 2), q["E"])) for q in real]          # 3/2- is now the lowest
    other = Run(run.output_dir, os.path.join(HERE, "13N.azr"), label="x")
    other.levels = lambda: swapped
    F, _ = plotly_fig.build_plotly(lay, {"r": other}.get)
    assert [t["name"] for t in F["data"] if t.get("showlegend")] == names


# ---------------------------------------------------------------- which levels
def energies(run, **res):
    got = {round(x, 2) for x, *_ in in_mpl(run, **res)[0]}
    assert got == {round(x, 2) for x, _ in in_plotly(run, **res)[1]}
    return sorted(got)


def test_the_choice_of_levels(run):
    assert energies(run) == [2.37, 3.5, 3.55]
    assert energies(run, jpi=["1/2+", "5/2+"]) == [2.37, 3.55] and energies(run, max_width=50) == [2.37, 3.55] and energies(run, max_width=35, jpi=["5/2+", "1/2+"]) == [2.37]
    index = {round(lev["E"], 2): lev["index"] for lev in run.levels()}
    assert energies(run, levels=[index[3.5]], max_width=1, jpi=["1/2+"]) == [3.5]          # what is ticked is shown


def test_a_choice_that_leaves_nothing_is_said(run):
    for said in (in_mpl(run, jpi=[])[3], in_plotly(run, jpi=[])[4]):
        assert any("none of the 3 levels" in w for w in said)


def test_only_levels_that_decay_into_the_channel(run):
    levels = [dict(index=k, J=0.5, pi=1, E=2.5 + 0.1 * k, total_width=0.01, channels=[dict(R=1, kind="particle", width=p), dict(R=2, kind="gamma", width=g)])
              for k, (p, g) in enumerate(((0.01, 1e-6), (0.01, 0.0), (0.0, 1e-6), (None, None)))]
    R, kin = dict(render.DEFAULT_PANEL["resonances"], show=True, decays=True), run.kinematics(1)
    got = lambda exits: [m["level"]["index"] for m in markers.marks(R, levels, kin, "Ex", (2, 4), [], "", exits)]
    assert got({1}) == [0, 1] and got({2}) == [0, 2] and got({1, 2}) == [0, 1, 2] and got(None) == [0, 1, 2, 3]


def test_the_exit_channels_of_a_panel(run):
    of = lambda lay, **more: render.marker_exits(render.normalize(lay)["panels"][0], {"r": run}.get, run, **more)
    assert of(layout(run)) is None and of(layout(run, decays=True)) == {1} and of(layout(run, exit_=2, decays=True)) == {2}
    assert of(layout(run, "surface", decays=True), channel=(run, 1)) == {1} and of(layout(run, decays=True), channel=(run, -1)) == {2}          # -1: every gamma
    other = Run(run.output_dir, os.path.join(HERE, "13N.azr"), label="same nuclei")
    other.output_dir = "elsewhere"
    assert of(layout(run, decays=True), channel=(other, 2)) == {2}                          # another run: by its nuclei


# ---------------------------------------------------------------- the label, and one level alone
def test_the_label_can_have_a_colour_of_its_own(run):
    lines, texts, _, _ = in_mpl(run, color_by="jpi", label_color="#445566")
    assert [q[1] for q in lines] == [RED, BLUE, GREEN] and {c for _, c in texts} == {"#445566"} and {c for _, c in in_mpl(run, color_by="jpi")[1]} == {RED, BLUE, GREEN}


def test_the_parts_of_the_label(run):
    lev = next(q for q in run.levels() if abs(q["E"] - 3.5) < 0.01)
    text = lambda label, **more: markers.label(dict(dict(label=label, label_decimals=2), **more), lev)
    assert [text(k) for k in ("jpi", "jpi+E", "E", "G", "jpi+G", "jpi+E+G", "none")] == \
        ["$3/2^{-}$", "$3/2^{-}$ 3.50", "3.50", "55.2 keV", "$3/2^{-}$ (55.2 keV)", "$3/2^{-}$ 3.50 (55.2 keV)", ""]
    assert text("E", label_decimals=0) == "4" and text("E", label_decimals=3) == "3.503"
    assert markers.label(dict(label="jpi+G", label_decimals=2), dict(lev, total_width=0)) == "$3/2^{-}$" == markers.label(dict(label="jpi+G", label_decimals=2), dict(lev, total_width=float("nan")))


def test_one_level_alone(run):
    level = next(q for q in run.levels() if abs(q["E"] - 3.5) < 0.01)
    own = {str(level["index"]): dict(color="#112233", ls="-", lw=3, label=r"$1^-_2$", dx=6, dy=-10)}
    lines, texts, _, _ = in_mpl(run, level_opts=own)
    assert lines[1] == (3.5032, "#112233", "-", 3) and lines[0][1:] == lines[2][1:] == ("#666666", "--", 1.0) and texts[1] == ("$1^-_2$", "#112233")
    F = in_plotly(run, level_opts=own)[0]
    plain, moved = (next(a for a in f["layout"]["annotations"] if round(a["x"], 2) == 3.5) for f in (in_plotly(run)[0], F))
    s = moved["xshift"] - plain["xshift"], moved["yshift"] - plain.get("yshift", 0)
    assert s[0] > 0 > s[1] and s[1] / s[0] == pytest.approx(-10 / 6) and "2" in moved["text"]
    for got in (in_mpl(run, level_opts={str(level["index"]): dict(no_label=True)}), in_plotly(run, level_opts={str(level["index"]): dict(no_label=True)})[1:]):
        assert len(got[0]) == 3 and len(got[1]) == 2


def test_a_level_keeps_its_settings_when_the_deck_gains_one(run):
    levels = run.levels()
    was = next(q for q in levels if abs(q["E"] - 3.5) < 0.01)
    moved = [dict(q, index=q["index"] + 1) for q in levels]
    R = dict(render.DEFAULT_PANEL["resonances"], show=True, level_opts={str(was["index"]): dict(color="#112233")}, level_keys={str(was["index"]): level_key(was)})
    found = markers.marks(R, moved, run.kinematics(1), "Ex", (2, 4), said := [], "")
    assert [m["color"] for m in found] == ["#666666", "#112233", "#666666"] and not said
    assert [m["color"] for m in markers.marks(R, [q for q in moved if q["index"] != was["index"] + 1], run.kinematics(1), "Ex", (2, 4), said, "")] == ["#666666"] * 2 and not said


# ---------------------------------------------------------------- 3D, and layouts from before
def test_a_legend_with_spins_leaves_the_names_free_in_3d(run):
    def place(loc="best", **res):
        lay = layout(run, "surface", **res)
        lay["panels"][0]["legend"] = dict(loc=loc)
        g = plotly_fig.build_plotly(lay, {"r": run}.get)[0]["layout"]["legend"]
        return g["yanchor"], g["y"] < 0.5
    assert place() == ("top", False) and place(color_by="jpi") == ("bottom", True) and place(color_by="jpi", in_legend=False) == ("top", False)
    assert place("upper right", color_by="jpi") == ("top", False)          # a place that was chosen stays


def test_the_lines_of_a_3d_view_have_a_switch_each(run):
    count = lambda **res: [len(t["x"]) > 2 for t in in_plotly(run, "surface", **res)[0]["data"] if t["type"] == "scatter3d" and t.get("hoverinfo") == "skip"]
    assert sorted(count()) == [False] * 3 + [True] * 3 and count(surface_line=False) == [False] * 3 and count(wall_line=False) == [True] * 3 and count(wall_line=False, surface_line=False) == []
    F = in_plotly(run, "surface", color_by="jpi", wall_line=False)[0]
    assert [t["name"] for t in F["data"] if t.get("showlegend")][-3:] == ["1/2<sup>+</sup>", "3/2<sup>-</sup>", "5/2<sup>+</sup>"]          # the first line that is there


@pytest.mark.parametrize("view", VIEWS)
def test_old_layouts_look_as_before(run, view):
    """All settings of before this change, and none of the new ones"""
    old = dict(levels="in_range", color="#666666", ls="--", lw=1.0, alpha=0.8, label="jpi", label_pos="top", rotation=90, fontsize=12, width_shade=False, shade_alpha=0.15)
    F, lines, texts, names, _ = in_plotly(run, view, **old)
    assert {c for _, c in lines} <= {"#666666", "#000000"} and [t for t, _ in texts] == ["1/2<sup>+</sup>", "3/2<sup>-</sup>", "5/2<sup>+</sup>"]
    assert not any("mark " in str(t.get("legendgroup")) for t in F["data"]) and not any("sup" in n for n in names)


# ---------------------------------------------------------------- the page
needs_node = pytest.mark.skipif(NODE is None, reason="node is not here")


@needs_node
def test_the_page_names_and_colours_as_python_does():
    import json
    c = json.dumps(dict(natural=markers.NATURAL, unnatural=markers.UNNATURAL))
    got = js("marks.js", f"const c = {c}, out = []; for (let n = 0; n < 20; n++) for (const pi of [1, -1]) out.push([m.jpiKey({{ J: n / 2, pi }}), m.jpiColor({{ J: n / 2, pi }}, c)]); return out;")
    assert got == [[markers.jpi_key(n / 2, pi), markers.jpi_color(n / 2, pi)] for n in range(20) for pi in (1, -1)]


@needs_node
def test_the_switches_of_the_page():
    assert js("marks.js", """const all = ["0+", "1-", "2+"], a = m.switchJpi(null, "1-", false, all), b = m.switchJpi(a, "2+", false, all);
        return [a, b, m.switchJpi(b, "1-", true, all), m.switchJpi(a, "1-", true, all), m.switchJpi(["0+"], "0+", false, all)];""") == \
        [["0+", "2+"], ["0+"], ["0+", "1-"], None, []]
    assert js("marks.js", """const a = m.withLevelOpt({}, 3, "color", "#123456"), b = m.withLevelOpt(a, 3, "lw", 0);
        return [a, b, m.withLevelOpt(b, 3, "lw", null), m.withLevelOpt(a, 3, "color", null), m.withLevelOpt(a, 3, "dx", 0)];""") == \
        [{"3": {"color": "#123456"}}, {"3": {"color": "#123456", "lw": 0}}, {"3": {"color": "#123456"}}, {}, {"3": {"color": "#123456"}}]
    assert js("marks.js", """return [m.withPart("jpi", "G", true), m.withPart("jpi+G", "E", true), m.withPart("jpi", "jpi", false), m.withPart("none", "E", true)];""") == ["jpi+G", "jpi+E+G", "none", "E"]


FIGURE = """const g = { _fullData: [{ legendgroup: "p0:data", visible: true }, { legendgroup: "mark p0:1-", visible: HIDE }, { legendgroup: "mark p0:0+", visible: true }], _fullLayout: { scene: {}, scene2: {} },
  layout: { shapes: [{ name: "mark p0:1-" }, { name: "mark p0:0+" }, {}, { name: "mark p0:1-", visible: false }], annotations: [{ text: "x" }, { name: "mark p0:1-" }], scene2: { annotations: [{ name: "mark p0:1-" }] } } };
  const sent = [], r = m.followLegend({ relayout: (_, u) => sent.push(u) }, g); return sent;"""


@needs_node
def test_a_click_in_the_legend_takes_lines_and_names_along():
    assert js("marks.js", FIGURE.replace("HIDE", '"legendonly"')) == [{"shapes[0].visible": False, "annotations[1].visible": False, "scene2.annotations[0].visible": False}]
    assert js("marks.js", FIGURE.replace("HIDE", "true")) == [{"shapes[3].visible": True}]


def test_a_saved_page_does_the_same(run):
    page = lambda **res: plotly_fig.to_html(layout(run, **res), {"r": run}.get)[0].decode()
    assert "plotly_restyle', function" in page(color_by="jpi") and "plotly_restyle', function" not in page()
