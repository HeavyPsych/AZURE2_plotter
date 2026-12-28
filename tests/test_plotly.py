"""Plotly view: the same numbers as the matplotlib renderer, TeX conversion, the four channel views,
HTML export and the HTTP endpoints."""
import copy
import json
import math
import re

import numpy as np
import pytest

from azplot import physics, plotly_fig as pf, render
from azplot.export import export_layout
from tests.conftest import P11B_DECK, P11B_RUN

RUNS = {"r1": {"output_dir": P11B_RUN, "deck": P11B_DECK, "label": "grad fit"}}


def _one(p11b, channel="p0", k=0, **panel):
    segs, _ = p11b.segments()
    s = [t for t in segs if t["channel"] == channel][k]
    q = {"row": 0, "col": 0, "x_bottom": "Ex", "x_top": "Elab",
         "series": [{"run": "r1", "segment": s["order"], "kind": "data", "label": "Data"},
                    {"run": "r1", "segment": s["order"], "kind": "fit", "label": "Fit"}]}
    q.update(panel)
    return {"runs": RUNS, "figure": {"rows": 1, "cols": 1}, "panels": [q]}, s


def _build(lay, p11b, **kw):
    return pf.build_plotly(copy.deepcopy(lay), {"r1": p11b}.get, **kw)


def _traces(fig, mode=None, axis="x"):
    return [t for t in fig["data"] if t.get("xaxis", "x") == axis and (mode is None or t.get("mode") == mode)
            and t.get("type", "scatter") == "scatter" and len(t.get("x") or [])]


# ------------------------------------------------------------------ TeX
@pytest.mark.parametrize("tex, want", [
    (r"$E_\mathrm{x}$ (MeV)", "<i>E</i><sub>x</sub> (MeV)"),
    (r"$E_\mathrm{c.m.}$ (MeV)", "<i>E</i><sub>c.m.</sub> (MeV)"),
    (r"$150^\circ$", "150<sup>°</sup>"),
    (r"$\theta = 150^\circ$", "θ = 150<sup>°</sup>"),
    (r"$\mu$b", "μb"),
    (r"$d\sigma/d\Omega_\mathrm{c.m.}$ (mb/sr)", "<i>d</i>σ/<i>d</i>Ω<sub>c.m.</sub> (mb/sr)"),
    (r"$3/2^{-}$", "3/2<sup>-</sup>"),
    (r"$A_y$", "<i>A</i><sub><i>y</i></sub>"),
    ("a < b & c", "a &lt; b &amp; c"),
    (r"cost \$5", "cost $5"),                    # an escaped dollar is a dollar, as in matplotlib
    ("(a)", "(a)"),
])
def test_tex_to_plotly(tex, want):
    w = []
    assert pf.tex_to_plotly(tex, w) == want
    assert w == []


def test_tex_problems_warn_and_show_text():
    w = []
    out = pf.tex_to_plotly(r"$\foo x$", w, "label")
    assert "\\foo" in out and len(w) == 1 and "\\foo" in w[0]
    w = []
    assert pf.tex_to_plotly("$x", w) == "$x" and "unmatched" in w[0]


def test_every_automatic_label_converts_cleanly():
    labels = list(physics.FRAME_LABELS.values()) + list(render.UNIT_TEX.values())
    for q in ("xs", "S"):
        for u in (list(render.XS_UNITS) if q == "xs" else list(render.S_UNITS)):
            for obs in ("xs_diff", "xs_int", "ay", "ay_xs", "phase"):
                labels.append(render._auto_ylabel({"quantity": q, "y_unit": u}, obs))
    labels += [physics.jpi_tex(j / 2, pi) for j in range(0, 9) for pi in (1, -1)]
    for s in labels:
        w = []
        out = pf.tex_to_plotly(s, w)
        assert "$" not in out and "\\" not in out and w == [], (s, out, w)


# ------------------------------------------------------------------ 2D: same numbers as matplotlib
@pytest.mark.parametrize("quantity, unit, frame", [("xs", "ub", "Elab"), ("S", "keV b", "Ecm"), ("xs", None, "Ex")])
def test_2d_series_equal_matplotlib_arrays(p11b, quantity, unit, frame):
    lay, seg = _one(p11b, quantity=quantity, y_unit=unit, x_bottom=frame, x_top=None)
    fig, meta = _build(lay, p11b)
    data = _traces(fig, "markers")[0]
    fit = _traces(fig, "lines")[0]
    with render._Style(lay):
        mfig, mmeta = render.build_figure(copy.deepcopy(lay), {"r1": p11b}.get)
        ax = mmeta["axes"][0]["ax"]
        mdata = [l for l in ax.get_lines() if l.get_marker() not in (None, "None", "")][0]
        mfit = [l for l in ax.get_lines() if l.get_linestyle() == "-"][0]
    np.testing.assert_allclose(data["x"], mdata.get_xdata(), rtol=1e-14)
    np.testing.assert_allclose(data["y"], mdata.get_ydata(), rtol=1e-14)
    np.testing.assert_allclose(fit["x"], mfit.get_xdata(), rtol=1e-14)
    np.testing.assert_allclose(fit["y"], mfit.get_ydata(), rtol=1e-14)
    # and against the .out file itself (independent of both renderers' code paths)
    b, _ = p11b.block(seg["order"])
    f = (render.XS_UNITS if quantity == "xs" else render.S_UNITS)[unit or ("mb" if quantity == "xs" else "MeV b")]
    np.testing.assert_allclose(data["y"], b[:, 5 if quantity == "xs" else 7] * f, rtol=1e-14)
    np.testing.assert_allclose(data["error_y"]["array"], b[:, 6 if quantity == "xs" else 8] * f, rtol=1e-14)
    assert meta["warnings"] == []


def test_draw_order_follows_matplotlib_zorder(p11b):
    lay, _ = _one(p11b, x_top=None)
    lay["panels"][0]["series"].reverse()                     # fit listed first, data second
    fig, _ = _build(lay, p11b)
    kinds = [t["mode"] for t in _traces(fig)]
    assert kinds == ["markers", "lines"]                     # data (zorder 3) under the fit line (4)
    lay["panels"][0]["series"][1]["zorder"] = 10             # an explicit zorder wins
    fig, _ = _build(lay, p11b)
    assert [t["mode"] for t in _traces(fig)] == ["lines", "markers"]
    names = {t["name"]: t["legendrank"] for t in _traces(fig)}
    assert names["Fit"] < names["Data"]                      # the legend keeps the series order


def test_top_axis_ticks_sit_at_their_energies(p11b):
    for xlog in (False, True):
        lay, _ = _one(p11b, x_bottom="Ex", x_top="Elab", xlog=xlog)
        fig, meta = _build(lay, p11b)
        top = [v for k, v in fig["layout"].items() if k.startswith("xaxis") and v.get("overlaying")]
        assert len(top) == 1 and top[0]["side"] == "top" and top[0]["type"] == ("log" if xlog else "linear")
        kin = p11b.kinematics(1)
        assert len(top[0]["tickvals"]) >= 3
        for pos, txt in zip(top[0]["tickvals"], top[0]["ticktext"]):
            assert kin.convert(pos, "Ex", "Elab") == pytest.approx(float(txt), rel=1e-9, abs=1e-12)
        assert top[0]["matches"] == "x"          # zooming the bottom axis moves the top one with it


def test_limits_and_log_axes(p11b):
    lay, _ = _one(p11b, xlog=True, ylog=True, xlim=[18.0, 19.0], ylim=[10.0, 1000.0])
    fig, _ = _build(lay, p11b)
    X, Y = fig["layout"]["xaxis"], fig["layout"]["yaxis"]
    assert X["type"] == Y["type"] == "log"
    np.testing.assert_allclose(X["range"], [math.log10(18), math.log10(19)])
    np.testing.assert_allclose(Y["range"], [1.0, 3.0])


def test_s_override_drops_cross_section_ylim(p11b):
    lay, _ = _one(p11b, ylim=[0, 5])
    fig, _ = _build(lay, p11b, quantity_override="S")
    _, info = render.render(copy.deepcopy(lay), {"r1": p11b}.get, quantity_override="S", with_axes=True)
    assert fig["layout"]["yaxis"]["range"] != [0, 5]
    np.testing.assert_allclose(fig["layout"]["yaxis"]["range"], info["axes"][0]["ylim"], rtol=1e-12)


def _grid_like_users(p11b, ylog=False):
    """2x2, shared y, resonance markers pinning one panel's x range, top axes, a residual strip and a
    one-sided y limit: the layout shape that made Plotly fall back to its empty range [-1, 4]."""
    segs, _ = p11b.segments()
    p0 = [s for s in segs if s["channel"] == "p0"][:4]
    panels = []
    for k, s in enumerate(p0):
        panels.append({"row": k // 2, "col": k % 2, "x_bottom": "Ex", "x_top": "Elab" if k >= 2 else None,
                       "ylog": ylog,
                       "series": [{"run": "r1", "segment": s["order"], "kind": "data", "label": "Data"},
                                  {"run": "r1", "segment": s["order"], "kind": "fit", "label": "Fit"}]})
    panels[3]["resonances"] = {"show": True, "levels": "in_range"}
    panels[1]["residual"] = {"show": True, "kind": "pull"}
    if not ylog:
        panels[2]["ylim"] = [0, None]
    return {"runs": RUNS, "figure": {"rows": 2, "cols": 2, "sharey": "all"}, "panels": panels}


@pytest.mark.parametrize("scale", [0.5, 1.0, 2.0])
@pytest.mark.parametrize("sizes", [(15, 12), (10, 8), (24, 20)])
def test_common_labels_lie_inside_the_figure(p11b, scale, sizes):
    """The common x and y labels sit outside the tick labels; the margins must leave room for both, or the
    label is drawn off the canvas (it was: 63.6 px left of the plot area with a 53.2 px margin)."""
    lay = _grid_like_users(p11b)
    lay["figure"].update(supxlabel="auto", supylabel="auto", font_size=sizes[0], tick_size=sizes[1])
    fig, _ = _build(lay, p11b, scale=scale)
    L = fig["layout"]
    m = L["margin"]
    ann = {a["text"]: a for a in L["annotations"] if a.get("xref") == "paper" and a.get("yref") == "paper"}
    ylab = next(a for a in ann.values() if a.get("textangle") == -90)
    xlab = next(a for a in ann.values() if a.get("textangle") is None and a["yanchor"] == "top")
    line = lambda a: a["font"]["size"] * 1.3                    # a line of text, with its leading
    assert -ylab["xshift"] + line(ylab) <= m["l"] + 1e-9          # left edge of the rotated label >= 0
    assert -xlab["yshift"] + line(xlab) <= m["b"] + 1e-9          # bottom edge of the label >= 0
    tick = L["yaxis"]["tickfont"]["size"]
    assert -ylab["xshift"] >= tick * 3                           # and it clears the tick labels


@pytest.mark.parametrize("scale", [0.5, 1.0, 1.5])
def test_slider_and_figure_legend_get_their_room(p11b, scale):
    """Room is reserved, not left to Plotly: Plotly grows a margin that is too small, which shrinks every gap
    (domains are fractions of the plot area) and put the slider on the row below. The sizes are the ones
    measured in Firefox: the slider is 42 px + 2.5 tick fonts tall under its top."""
    lay = _grid_like_users(p11b)
    for q in lay["panels"]:
        q.pop("residual", None)
        q["x_top"] = None                # top-axis labels on row 2 would add slack to the same gap
    lay["panels"][1].update(view="slider", channel={"run": "r1", "entrance": 1, "exit": 1})
    lay["figure"].update(legend={"mode": "figure", "loc": "outside lower center", "ncol": 3}, width_in=10, height_in=8)
    fig, meta = _build(lay, p11b, scale=scale)
    assert not [w for w in meta["warnings"] if "too small" in w]
    L = fig["layout"]
    ph = L["height"] - L["margin"]["t"] - L["margin"]["b"]
    tick = L["xaxis"]["tickfont"]["size"]
    P = {(q["row"], q["col"]): q for q in meta["panels"]}
    gap = (P[(0, 1)]["domain"][2] - P[(1, 1)]["domain"][3]) * ph
    top = (P[(0, 1)]["domain"][2] - L["sliders"][0]["y"]) * ph               # panel bottom -> slider top
    assert gap >= top + 42 + 2.5 * tick + 4 - 1e-6                         # 4 px clear of the row below
    menu = L["updatemenus"][0]
    pw = L["width"] - L["margin"]["l"] - L["margin"]["r"]
    assert (L["sliders"][0]["x"] - menu["x"]) * pw >= 55 + 1.8 * tick - 1e-6   # slider starts right of the buttons
    leg = L["legend"]
    shown = [t for t in fig["data"] if t.get("showlegend") and t.get("legend", "legend") == "legend"]
    rows = math.ceil(len(shown) / 3)
    assert L["margin"]["b"] >= -leg["y"] * ph + rows * leg["font"]["size"] * 1.3 - 1e-6


def test_a_figure_too_small_for_its_labels_warns(p11b):
    lay = _grid_like_users(p11b)
    lay["panels"][1].update(view="slider", channel={"run": "r1", "entrance": 1, "exit": 1})
    lay["figure"].update(width_in=4, height_in=3)
    _, meta = _build(lay, p11b)
    assert [w for w in meta["warnings"] if "too small" in w]
    lay["figure"].update(width_in=10, height_in=8)
    _, meta = _build(lay, p11b)
    assert not [w for w in meta["warnings"] if "too small" in w]


@pytest.mark.parametrize("ylog", [False, True])
def test_2d_ranges_equal_matplotlib_limits(p11b, ylog):
    """Every 2D axis opens on matplotlib's limits (autoscale margins, shared groups, frozen ranges, one-sided
    limits). Plotly's own autorange is not used: it breaks on shared axes next to a fixed range."""
    lay = _grid_like_users(p11b, ylog)
    fig, meta = _build(lay, p11b)
    _, info = render.render(copy.deepcopy(lay), {"r1": p11b}.get, with_axes=True)
    L = fig["layout"]
    key = lambda ref: ("xaxis" if ref[0] == "x" else "yaxis") + ref[1:]
    lg = lambda v, log: [math.log10(t) for t in v] if log else v
    checked = 0
    for a in info["axes"]:
        P = next(q for q in meta["panels"] if (q["row"], q["col"]) == (a["row"], a["col"]))
        if a["role"] == "main":
            np.testing.assert_allclose(L[key(P["x"])]["range"], a["xlim"], rtol=1e-12)
            np.testing.assert_allclose(L[key(P["y"])]["range"], lg(a["ylim"], ylog), rtol=1e-12)
        else:
            np.testing.assert_allclose(L[key(P["yr"])]["range"], a["ylim"], rtol=1e-12)
        checked += 1
    assert checked == 5
    if not ylog:
        assert L["yaxis"]["range"][0] == 0.0                     # the one-sided limit [0, None]


def test_label_shape_fallback_warns_only_for_non_rectangles(p11b):
    for shape, n in (("square", 0), ("none", 0), ("round", 1), ("sawtooth", 1)):
        lay, _ = _one(p11b, text={"s": "$150^\\circ$", "shape": shape, "lw": 1.0})
        fig, meta = _build(lay, p11b)
        assert sum("drawn as a rectangle" in w for w in meta["warnings"]) == n, shape
        ann = [a for a in fig["layout"]["annotations"] if a["text"] == "150<sup>°</sup>"]
        assert len(ann) == 1 and ann[0]["xref"] == "x domain"
        assert ("bgcolor" in ann[0]) == (shape != "none")


def test_resonance_markers_match_matplotlib(p11b):
    lay, _ = _one(p11b, x_bottom="Elab", x_top=None, resonances={"show": True, "levels": "in_range"})
    fig, _ = _build(lay, p11b)
    xs = sorted(s["x0"] for s in fig["layout"]["shapes"] if s["type"] == "line" and s["xref"] == "x")
    with render._Style(lay):
        _, mmeta = render.build_figure(copy.deepcopy(lay), {"r1": p11b}.get)
        ax = mmeta["axes"][0]["ax"]
        mxs = sorted(l.get_xdata()[0] for l in ax.get_lines() if l.get_linestyle() == "--")
    assert len(xs) == len(mxs) > 0
    np.testing.assert_allclose(xs, mxs, rtol=1e-12)


def test_residual_pulls_sum_to_segment_chi2(p11b):
    lay, seg = _one(p11b, residual={"show": True, "kind": "pull"})
    fig, meta = _build(lay, p11b)
    xr = meta["panels"][0]["xr"]
    pulls = np.array([t for t in fig["data"] if t.get("xaxis") == xr and t.get("mode") == "markers"][0]["y"], float)
    assert np.sum(pulls ** 2) == pytest.approx(seg["chi2"], rel=1e-9)
    assert fig["layout"][f"xaxis{xr[1:]}"]["matches"] == "x"


def test_shared_axes_and_figure_legend(p11b):
    segs, _ = p11b.segments()
    p0 = [s for s in segs if s["channel"] == "p0"][:4]
    panels = [{"row": k // 2, "col": k % 2, "series": [{"run": "r1", "segment": s["order"], "kind": "data", "label": "Data"},
                                                        {"run": "r1", "segment": s["order"], "kind": "fit", "label": "Fit"}]}
              for k, s in enumerate(p0)]
    lay = {"runs": RUNS, "figure": {"rows": 2, "cols": 2, "sharex": "all", "sharey": "row",
                                    "legend": {"mode": "figure"}}, "panels": panels}
    fig, meta = _build(lay, p11b)
    L = fig["layout"]
    mains = [m["x"] for m in meta["panels"]]
    assert all(L["xaxis" + x[1:]].get("matches") == "x" for x in mains[1:])
    assert L["yaxis2"].get("matches") == "y"                     # same row
    assert L["yaxis4"].get("matches") == "y3"
    shown = [t["name"] for t in fig["data"] if t.get("showlegend")]
    assert sorted(shown) == ["Data", "Fit"]                       # one entry per label, as matplotlib


# ------------------------------------------------------------------ channel views
def test_channel_groups_cover_every_segment(p11b):
    segs, _ = p11b.segments()
    for (entr, ext), n in pf.channel_choices(p11b):
        kin, groups = pf.channel_groups(p11b, entr, ext, "xs", "Ex")
        mine = [s for s in segs if s["entrance"] == entr and s["exit"] == ext
                and render.observable(s["isdiff"]) == "xs_diff"]
        assert len(groups) == n == len({round(s["angle"], 1) for s in mine})
        assert sum(len(d["x"]) for g in groups for d in g["data"]) == sum(s["n"] for s in mine)
        assert [g["theta_cm"] for g in groups] == sorted(g["theta_cm"] for g in groups)


def test_surface_grid_interpolates_and_leaves_gaps():
    x = np.array([0.0, 1, 2, 3, 10, 11, 12])
    g = dict(fit_x=x, fit_y=x ** 2, fit_th=np.full(len(x), 30.0), theta_cm=30.0)
    h = dict(fit_x=np.array([4.0, 5, 6]), fit_y=np.array([1.0, 2, 3]), fit_th=np.array([40.0, 41, 42]), theta_cm=41.0)
    E, Z, TH = pf.surface_grid([g, h], 0, 12, n=121)
    at = lambda e: int(round(e * 10))
    assert Z[0, at(0.5)] == pytest.approx(0.5)                # linear between measured energies
    assert Z[0, at(2.0)] == 4.0 and Z[0, at(11.0)] == 121.0   # a measured energy gives the fit itself
    assert np.isnan(Z[0, at(6.0)])                            # inside the 3 -> 10 gap
    assert np.isnan(Z[1, at(3.0)]) and np.isnan(Z[1, at(7.0)])  # outside that angle's range
    assert TH[1, at(5.5)] == pytest.approx(41.5)              # theta_cm follows the points


def _channel(view, **C):
    return {"runs": RUNS, "figure": {"rows": 1, "cols": 1},
            "panels": [{"row": 0, "col": 0, "view": view, "x_bottom": "Ex",
                        "channel": dict({"run": "r1", "entrance": 1, "exit": 1}, **C)}]}


@pytest.mark.parametrize("view", ["surface", "heatmap"])
@pytest.mark.parametrize("scale", [0.66, 1.0])
def test_colorbar_and_caption_stay_in_their_cell(p11b, view, scale):
    """In a grid the colour bar sits in the strip its cell keeps free, not on the next panel, and the surface
    caption fits in the cell (both overflowed in the first browser check)."""
    lay = _channel(view)
    lay["figure"] = {"rows": 1, "cols": 2}
    segs, _ = p11b.segments()
    s = [t for t in segs if t["channel"] == "p0"][0]
    lay["panels"].append({"row": 0, "col": 1, "series": [{"run": "r1", "segment": s["order"], "kind": "data"}]})
    fig, meta = _build(lay, p11b, scale=scale)
    L = fig["layout"]
    pw = L["width"] - L["margin"]["l"] - L["margin"]["r"]
    x0, x1 = meta["panels"][0]["domain"][:2]
    cb = next(t.get("colorbar") or t["marker"]["colorbar"] for t in fig["data"]
              if t.get("colorbar") or (t.get("marker") or {}).get("colorbar"))
    room = (x1 - cb["x"]) * pw                                   # px from the bar's left edge to the cell edge
    need = cb["thickness"] + 3.2 * cb["tickfont"]["size"] + (1.4 * cb["title"]["font"]["size"] if cb["title"]["text"] else 0)
    assert x0 < cb["x"] and room >= need - 1e-9, (room, need)
    if view == "surface":
        cap = next(a for a in L["annotations"] if "interpolation" in a["text"])
        widest = max(len(re.sub("<[^>]+>", "", line)) for line in cap["text"].split("<br>"))
        assert cap["xref"] == "paper" and x0 <= cap["x"] and cap["xanchor"] == "left"
        assert widest * 0.55 * cap["font"]["size"] <= (cb["x"] - cap["x"]) * pw + 1e-9   # clear of the colour bar
        assert cap["font"]["size"] >= 0.6 * L["yaxis"]["tickfont"]["size"] if "yaxis" in L else True


def test_surface_view_draws_the_out_fit(p11b):
    fig, meta = _build(_channel("surface", between="linear"), p11b)
    kin, groups = pf.channel_groups(p11b, 1, 1, "xs", "Ex")
    surf = [t for t in fig["data"] if t["type"] == "surface"]
    assert len(surf) == 1 and np.shape(surf[0]["z"]) == np.shape(surf[0]["x"]) and np.shape(surf[0]["z"])[0] == len(groups)
    assert pf.SURFACE_POINTS <= np.shape(surf[0]["z"])[1] <= 1000
    lines = [t for t in fig["data"] if t["type"] == "scatter3d" and t["mode"] == "lines"]
    assert len(lines) == len(groups)
    for t, g in zip(lines, groups):                           # the measured-angle curves are the .out fit, in mb/sr
        np.testing.assert_allclose(t["z"], g["fit_y"] * 1e3, rtol=1e-14)
        np.testing.assert_allclose(t["y"], g["fit_th"], rtol=1e-14)
    pts = [t for t in fig["data"] if t["type"] == "scatter3d" and t["mode"] == "markers"]
    assert sum(len(t["z"]) for t in pts) == sum(len(d["x"]) for g in groups for d in g["data"])
    assert any("interpolation" in a["text"] for a in fig["layout"]["annotations"])
    assert meta["panels"][0]["view"] == "surface" and fig["layout"]["scene"]["zaxis"]["type"] == "linear"


def test_stacked_view_has_one_curve_per_angle(p11b):
    fig, _ = _build(_channel("stacked", zlog=True), p11b)
    _, groups = pf.channel_groups(p11b, 1, 1, "xs", "Ex")
    lines = [t for t in fig["data"] if t["type"] == "scatter3d" and t["mode"] == "lines"]
    assert len(lines) == len(groups) and len({t["line"]["color"] for t in lines}) == len(groups)
    assert fig["layout"]["scene"]["zaxis"]["type"] == "log"


@pytest.mark.parametrize("view", ["surface", "stacked"])
def test_3d_shows_the_s_factor_of_azure2(p11b, view):
    """The S-factor in 3D is AZURE2's own column, not a conversion made here."""
    lay = _channel(view, exit=2)
    lay["panels"][0].update(quantity="S", x_bottom="Ecm")
    fig, _ = _build(lay, p11b)
    assert fig["layout"]["scene"]["zaxis"]["title"]["text"] == "S-factor (MeV b/sr)"
    with open(f"{P11B_RUN}/AZUREOut_aa=1_R=2.out", encoding="utf-8") as f:
        raw = np.array([[float(v) for v in ln.split()] for ln in f if ln.strip()])
    points = [t for t in fig["data"] if t.get("mode") == "markers"]
    assert sum(len(t["z"]) for t in points) > 500
    for t in points:
        assert "MeV b/sr" in t["hovertemplate"]
        for e, th, s in list(zip(t["x"], t["y"], t["z"]))[::9]:
            row = raw[(np.abs(raw[:, 0] - e) < 1e-9) & (np.abs(raw[:, 2] - th) < 1e-6)]
            assert np.min(np.abs(row[:, 7] / s - 1)) < 1e-9


def test_an_error_bar_down_to_zero_does_not_stretch_a_log_axis(p11b):
    """One alpha_0 point has an error larger than its value: its bar went to 1e-64 on a log axis, and the axis with it."""
    def lowest(**C):
        lay = _channel("stacked", exit=2, zlog=True)
        lay["panels"][0].update(quantity="S", **C)
        fig, _ = _build(lay, p11b)
        t = [t for t in fig["data"] if "error_z" in t]
        ends = [np.subtract(q["z"], q["error_z"].get("arrayminus", q["error_z"]["array"])).min() for q in t]
        assert any((np.array(q["error_z"]["array"]) > q["z"]).any() for q in t)          # the case is in the data
        return min(ends), min(min(q["z"]) for q in t), fig["layout"]["scene"]["zaxis"]
    end, low, _ = lowest()
    assert low / 3.001 <= end < low
    end, _, ax = lowest(ylim=[1e-4, 1])
    assert end == pytest.approx(1e-4) and ax["range"] == pytest.approx([-4, 0])


def test_large_values_put_their_power_in_the_3d_title(p11b):
    lay = _channel("stacked")
    lay["panels"][0]["y_unit"] = "ub"
    ax = _build(lay, p11b)[0]["layout"]["scene"]["zaxis"]
    assert ax["title"]["text"].endswith("(10<sup>5</sup> μb/sr)")
    assert float(ax["ticktext"][ax["tickvals"].index(2e5)]) == 2
    lay["panels"][0]["ylabel"] = "my title"
    assert _build(lay, p11b)[0]["layout"]["scene"]["zaxis"]["title"]["text"] == "my title (×10<sup>5</sup>)"
    lay["panels"][0].update(ylabel="auto", y_unit="mb")
    assert "ticktext" not in _build(lay, p11b)[0]["layout"]["scene"]["zaxis"]


def _z3d(p11b, view="surface", panel=(), **C):
    """(z axis, traces, warnings) of a one-panel 3D figure"""
    lay = _channel(view, **C)
    lay["panels"][0].update(panel)
    fig, meta = _build(lay, p11b)
    return fig["layout"]["scene"]["zaxis"], fig["data"], meta["warnings"]


@pytest.mark.parametrize("zlog", [False, True])
def test_an_empty_3d_panel_does_not_stop_the_figure(p11b, zlog):
    """One angle and no data set shown: no surface, no curve, no points (found by review: ValueError)."""
    lay = _channel("surface", zlog=zlog)
    _, groups = pf.channel_groups(p11b, 1, 1, "xs", "Ex")
    one = groups[0]
    th = one["theta_cm"]
    lay["panels"][0]["channel"].update(angles=[th - 0.05, th + 0.05], show_data=False,
                                       hidden=[render.segment_key(p11b, d["seg"]["order"]) for g in groups for d in g["data"]])
    fig, meta = _build(lay, p11b)
    assert not [t for t in fig["data"] if t.get("scene")] and meta["warnings"]


@pytest.mark.parametrize("view", ["surface", "stacked"])
def test_energy_limits_rescale_the_3d_height(p11b, view):
    ax, data, _ = _z3d(p11b, view, dict(xlim=[16.5, 17.5]), exit=2)
    full, _, _ = _z3d(p11b, view, {}, exit=2)
    inside = np.concatenate([np.asarray(t["z"], float)[(np.asarray(t["x"], float) >= 16.5) & (np.asarray(t["x"], float) <= 17.5)]
                             for t in data if t["type"] == "scatter3d"])
    outside = np.concatenate([np.asarray(t["z"], float) for t in data if t["type"] == "scatter3d"])
    assert np.nanmax(outside) > 1.2 * np.nanmax(inside)                      # the case is in the data
    assert np.nanmax(inside) <= ax["range"][1] < np.nanmax(outside) and "range" not in full


def test_energy_limits_rescale_the_slider_height(p11b):
    def top(**panel):
        lay = _channel("slider", exit=2)
        lay["panels"][0].update(panel)
        return _build(lay, p11b)[0]["layout"]["yaxis"]["range"][1]
    assert top(xlim=[16.5, 17.5]) < 0.8 * top()


def test_one_sided_and_unusable_vertical_limits_in_3d(p11b):
    ax, data, w = _z3d(p11b, panel=dict(ylim=[None, 100], y_unit="mb"))
    surf = next(t for t in data if t["type"] == "surface")
    assert ax["range"][1] == 100 and ax["range"][0] < 13 and surf["cmax"] == 100 and surf["cmin"] > 0 and not any("limit" in m for m in w)
    low = min(np.nanmin(np.asarray(t["z"], float)) for t in data if t.get("scene"))
    assert ax["range"][0] > low - 10                          # the margin is that of the range shown, not of all values
    ax, _, w = _z3d(p11b, panel=dict(ylim=[None, 1e-9]))
    assert "range" not in ax and any("nothing to show" in m for m in w)
    ax, _, w = _z3d(p11b, panel=dict(ylim=[0, 100]), zlog=True)
    assert ax["range"][1] == pytest.approx(2) and ax["range"][0] > 0 and any("not above zero" in m for m in w)
    ax, data, _ = _z3d(p11b, panel=dict(ylim=[None, 5e4], y_unit="ub"))      # the numbers fit the axis that is drawn
    on = [t for t in ax["tickvals"] if ax["range"][0] <= t <= ax["range"][1]]
    assert 4 <= len(on) <= 9 and max(on) - min(on) > 0.6 * (ax["range"][1] - ax["range"][0])


def test_vertical_limits_set_the_colours_of_the_heat_map(p11b):
    for zlog, want in ((False, (20, 100)), (True, (math.log10(20), 2))):
        lay = _channel("heatmap", zlog=zlog)
        lay["panels"][0]["ylim"] = [20, 100]
        t = next(t for t in _build(lay, p11b)[0]["data"] if t["type"] == "heatmap")
        assert (t["zmin"], t["zmax"]) == pytest.approx(want)


def test_large_values_keep_their_power_without_a_title(p11b):
    ax, _, _ = _z3d(p11b, panel=dict(y_unit="ub", ylabel=""))
    assert "ticktext" not in ax and ax["exponentformat"] == "power"


def test_an_error_bar_never_reaches_zero_on_a_very_deep_log_axis(p11b):
    """v - (v - floor) rounds to 0 when the floor is below 1e-16 v, and the axis would run to 1e-64 again."""
    _, data, _ = _z3d(p11b, "stacked", dict(ylim=[1e-40, 10]), exit=2, zlog=True)
    for t in (t for t in data if "error_z" in t):
        assert (np.subtract(t["z"], t["error_z"].get("arrayminus", t["error_z"]["array"])) > 0).all()


def test_the_3d_box_and_title_follow_the_view_not_its_name(p11b):
    """A preset and the same view kept as numbers (as an export of a turned view is) give the same panel."""
    for name in ("front", "top"):
        out = []
        for cam in (name, dict(pf.CAMERAS[name], center=pf.CAMERAS[name].get("center", dict(x=0, y=0, z=0)))):
            lay = _channel("surface", camera=cam)
            lay["figure"].update(rows=2, cols=1, width_in=6.5, height_in=9.5)
            sc = _build(lay, p11b)[0]["layout"]["scene"]
            out.append((sc["aspectratio"], sc["zaxis"]["title"]["text"] or ""))
        assert out[0] == out[1] and (out[0][1] == "") == (name == "top")


def test_heatmap_fit_and_pull(p11b):
    fig, _ = _build(_channel("heatmap", between="linear"), p11b)
    _, groups = pf.channel_groups(p11b, 1, 1, "xs", "Ex")
    hm = [t for t in fig["data"] if t["type"] == "heatmap"][0]
    assert np.shape(hm["z"]) == (len(groups), len(hm["x"])) and pf.SURFACE_POINTS <= len(hm["x"]) <= 1000
    np.testing.assert_allclose(hm["y"], [g["theta_cm"] for g in groups])
    fig, _ = _build(_channel("heatmap", heat="pull"), p11b)
    sc = [t for t in fig["data"] if t["type"] == "scatter" and t.get("name") == "pull"][0]
    want = np.concatenate([d["pull"] for g in groups for d in g["data"]])
    np.testing.assert_allclose(np.array(sc["marker"]["color"], float), want, rtol=1e-14)
    assert sc["marker"]["cmin"] == -sc["marker"]["cmax"]          # diverging scale centred on 0


def test_slider_view_frames_step_through_angles(p11b):
    fig, _ = _build(_channel("slider"), p11b)
    _, groups = pf.channel_groups(p11b, 1, 1, "xs", "Ex")
    assert len(fig["frames"]) == len(groups)
    steps = fig["layout"]["sliders"][0]["steps"]
    assert [s["label"] for s in steps] == [f"{g['theta_lab']:g}°" for g in groups]
    for fr, g in zip(fig["frames"], groups):
        np.testing.assert_allclose(fr["data"][0]["y"], np.concatenate([d["y"] for d in g["data"]]) * 1e3, rtol=1e-14)
        np.testing.assert_allclose(fr["data"][1]["y"], g["fit_y"] * 1e3, rtol=1e-14)


def test_channel_view_angle_filter_and_auto_channel(p11b):
    fig, meta = _build(_channel("heatmap", entrance=None, exit=None), p11b)
    (entr, ext), n = pf.channel_choices(p11b)[0]
    assert (meta["panels"][0]["entrance"], meta["panels"][0]["exit"]) == (entr, ext)
    fig, meta = _build(_channel("stacked", angles=[140, 160]), p11b)
    _, groups = pf.channel_groups(p11b, 1, 1, "xs", "Ex", angles=[140, 160])
    assert 0 < meta["panels"][0]["n_angles"] == len(groups) < n
    assert all(140 <= g["theta_cm"] <= 160 for g in groups)


def test_matplotlib_draws_2d_and_warns_for_plotly_views(p11b):
    lay, _ = _one(p11b, view="surface")
    png, info = render.render(lay, {"r1": p11b}.get, "png", dpi=40)
    assert any("shown only in the Plotly view" in w for w in info["warnings"])


def test_old_layouts_get_the_new_defaults():
    n = render.normalize({"panels": [{"row": 0, "col": 0}]})
    assert n["panels"][0]["view"] == "2d" and n["panels"][0]["channel"]["colorscale"] == "Viridis"
    assert n["figure"]["plotly"]["hovermode"] == "closest"


# ------------------------------------------------------------------ JSON, HTML, HTTP
def test_json_is_strict_and_nan_free(p11b):
    fig, _ = _build(_channel("surface"), p11b)
    s = pf.to_json(fig)
    assert "NaN" not in s and json.loads(s)["data"]


def test_html_export_is_self_contained_and_deterministic(p11b, tmp_path):
    lay, _ = _one(p11b)
    a, _ = pf.to_html(copy.deepcopy(lay), {"r1": p11b}.get, title="fig")
    b, _ = pf.to_html(copy.deepcopy(lay), {"r1": p11b}.get, title="fig")
    assert a == b
    page = a.decode()
    assert "plotly.js v3" in page and "<title>fig</title>" in page
    assert not re.search(r"<script[^>]*\bsrc=", page)              # nothing fetched from the network
    paths, _ = export_layout(lay, str(tmp_path), "fig", formats=("html",))
    assert open(paths[0], "rb").read() == a                        # command line == page export


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import server
    monkeypatch.setattr(server, "LAYOUTS", str(tmp_path))
    monkeypatch.setattr(server, "RUNS_FILE", str(tmp_path / "runs.json"))
    return TestClient(server.app, raise_server_exceptions=False)


def test_http_plotly_endpoints(p11b, client):
    lay, _ = _one(p11b)
    r = client.post("/api/plotly", json={"layout": lay, "seq": 1, "client": "t", "scale": 0.5})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["figure"]["data"] and j["meta"]["panels"][0]["x"] == "x"
    assert j["figure"]["layout"]["width"] == pytest.approx(7.5 * 96 * 0.5)
    r = client.post("/api/plotly", json={"layout": lay, "seq": 0, "client": "t"})
    assert r.json() == {"superseded": True}                         # an older request from the same page
    js = client.get("/api/plotly.min.js")
    assert js.status_code == 200 and js.text.startswith("/**\n* plotly.js v3")
    h = client.post("/api/export", json={"layout": lay, "format": "html", "name": "f"})
    assert h.status_code == 200 and h.headers["content-type"].startswith("text/html")
    assert h.headers["content-disposition"].startswith("attachment")         # how the page (api.js) knows it from its own HTML
    assert 'filename="f.html"' in h.headers["content-disposition"]
    assert client.get("/api/meta").json()["views"]["surface"] == "3D surface"


# ------------------------------------------------------------------ review findings (2026-12-17)
def _fonts(obj, path=""):
    """every font size in a figure dict"""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.endswith("font") and isinstance(v, dict) and v.get("size") is not None:
                yield path + "." + k, v["size"]
            yield from _fonts(v, path + "." + k)
    elif isinstance(obj, list):
        for k, v in enumerate(obj):
            yield from _fonts(v, f"{path}[{k}]")


def test_figure_legend_with_more_columns_than_entries(p11b):
    lay, _ = _one(p11b)
    lay["figure"]["legend"] = {"mode": "figure", "loc": "outside lower center", "ncol": 3}
    fig, _ = _build(lay, p11b)
    assert fig["layout"]["legend"]["orientation"] == "h"


@pytest.mark.parametrize("view", ["surface", "stacked", "heatmap", "slider"])
def test_one_sided_limits_in_channel_views(p11b, view):
    lay = _channel(view, angles=[150, None])
    lay["panels"][0].update(xlim=[18.0, None], ylim=[0, None])
    fig, meta = _build(lay, p11b)
    if view in ("heatmap", "slider"):
        assert fig["layout"]["xaxis"]["range"][0] == 18.0
    if view == "slider":
        assert fig["layout"]["yaxis"]["range"][0] == 0.0
        th = [s["label"] for s in fig["layout"]["sliders"][0]["steps"]]
        assert th and all(float(t.rstrip("°")) >= 140 for t in th)      # the open-ended angle filter is applied


@pytest.mark.parametrize("scale", [0.2, 0.5])
def test_fonts_never_below_one_px(p11b, scale):
    for view in ("surface", "slider"):
        lay = _channel(view)
        lay["figure"] = {"rows": 1, "cols": 3, "tick_size": 4,
                         "legend": {"mode": "figure", "loc": "outside center right"}}
        fig, _ = _build(lay, p11b, scale=scale)
        small = [(p, s) for p, s in _fonts(fig) if s < 1]
        assert not small, small[:3]


def test_resonance_labels_on_a_log_x_axis(p11b):
    lay, _ = _one(p11b, x_top=None, xlog=True, resonances={"show": True, "levels": "in_range"})
    fig, _ = _build(lay, p11b)
    L = fig["layout"]
    lines = sorted(s["x0"] for s in L["shapes"] if s["type"] == "line" and s["xref"] == "x")
    labels = sorted(a["x"] for a in L["annotations"] if a.get("xref") == "x")
    assert lines and len(labels) == len(lines)
    np.testing.assert_allclose(labels, np.log10(lines), rtol=1e-12)    # annotations take log10 on a log axis
    lo, hi = L["xaxis"]["range"]
    assert all(lo <= v <= hi for v in labels)


@pytest.mark.parametrize("bad", ["Surface", None, "3d"])
def test_unknown_view_is_drawn_as_2d_with_a_warning(p11b, bad):
    lay, _ = _one(p11b, view=bad)
    fig, meta = _build(lay, p11b)
    assert meta["panels"][0]["view"] == "2d"
    assert any("unknown view" in w for w in meta["warnings"])
    _, info = render.render(copy.deepcopy(lay), {"r1": p11b}.get)
    assert not any("only in the Plotly view" in w for w in info["warnings"])


def test_shared_limits_ignore_the_hidden_series_of_channel_panels(p11b):
    """matplotlib draws a channel panel's 2D series; Plotly does not, so they must not widen shared limits."""
    segs, _ = p11b.segments()
    p0 = [s for s in segs if s["channel"] == "p0"]
    small, big = p0[0], max(p0, key=lambda s: s["n"])
    lay = {"runs": RUNS, "figure": {"rows": 1, "cols": 2, "sharey": "all"}, "panels": [
        {"row": 0, "col": 0, "view": "heatmap", "channel": {"run": "r1", "entrance": 1, "exit": 1},
         "series": [{"run": "r1", "segment": big["order"], "kind": "data"}]},
        {"row": 0, "col": 1, "series": [{"run": "r1", "segment": small["order"], "kind": "data"}]}]}
    fig, meta = _build(lay, p11b)
    alone = copy.deepcopy(lay)
    alone["panels"][0]["series"] = []
    _, info = render.render(alone, {"r1": p11b}.get, with_axes=True)
    want = next(a for a in info["axes"] if (a["row"], a["col"]) == (0, 1))["ylim"]
    P = next(q for q in meta["panels"] if q["col"] == 1)
    np.testing.assert_allclose(fig["layout"]["yaxis" + P["y"][1:]]["range"], want, rtol=1e-12)


def test_legend_order_follows_matplotlib(p11b):
    segs, _ = p11b.segments()
    p0 = [s for s in segs if s["channel"] == "p0"][:2]
    panels = [{"row": 0, "col": k, "series": [
        {"run": "r1", "segment": s["order"], "kind": "data", "label": f"Data {k}"},
        {"run": "r1", "segment": s["order"], "kind": "fit", "label": "Fit"}]} for k, s in enumerate(p0)]
    lay = {"runs": RUNS, "figure": {"rows": 1, "cols": 2, "legend": {"mode": "figure", "ncol": 3}}, "panels": panels}
    fig, _ = _build(lay, p11b)
    shown = sorted((t["legendrank"], t["name"]) for t in fig["data"] if t.get("showlegend"))
    with render._Style(lay):
        _, mmeta = render.build_figure(copy.deepcopy(lay), {"r1": p11b}.get)
    assert [n for _, n in shown] == [l for _, l in mmeta["legend_items"]] == ["Data 0", "Fit", "Data 1"]
    legends = [v for k, v in fig["layout"].items() if k.startswith("legend")]
    assert legends and all(L.get("traceorder") == "normal" for L in legends)


def test_2d_panel_next_to_a_channel_view_gets_a_full_gap(p11b):
    segs, _ = p11b.segments()
    s = [t for t in segs if t["channel"] == "p0"][0]
    lay = {"runs": RUNS, "figure": {"rows": 1, "cols": 2, "sharey": "all"}, "panels": [
        {"row": 0, "col": 0, "view": "surface", "channel": {"run": "r1", "entrance": 1, "exit": 1}},
        {"row": 0, "col": 1, "series": [{"run": "r1", "segment": s["order"], "kind": "data"}]}]}
    fig, meta = _build(lay, p11b)
    L = fig["layout"]
    pw = L["width"] - L["margin"]["l"] - L["margin"]["r"]
    d0, d1 = (q["domain"] for q in sorted(meta["panels"], key=lambda q: q["col"]))
    tick = L["xaxis"]["tickfont"]["size"]
    assert (d1[0] - d0[1]) * pw >= tick * 3.2


def test_surface_legend_keeps_off_the_colour_bar(p11b):
    lay = _channel("surface")
    fig, _ = _build(lay, p11b)
    L = fig["layout"]
    cb = next(t["colorbar"] for t in fig["data"] if t.get("type") == "surface")
    leg = L["legend"]
    assert leg["xanchor"] == "right" and leg["x"] <= cb["x"] + 1e-12


def test_one_angle_gives_curves_and_a_warning_not_an_empty_surface(p11b):
    _, groups = pf.channel_groups(p11b, 1, 1, "xs", "Ex")
    th = groups[len(groups) // 2]["theta_cm"]
    lay = _channel("surface", angles=[th - 0.05, th + 0.05])
    fig, meta = _build(lay, p11b)
    assert not [t for t in fig["data"] if t.get("type") == "surface"]
    assert [t for t in fig["data"] if t.get("type") == "scatter3d" and t.get("mode") == "lines"]
    assert any("one measured angle" in w for w in meta["warnings"])


def test_a_failing_style_does_not_keep_the_render_lock():
    bad = {"figure": {"font_size": None}, "panels": []}
    with pytest.raises(Exception):
        with render._Style(bad):
            pass
    assert render.RENDER_LOCK.acquire(blocking=False)
    render.RENDER_LOCK.release()


def test_channel_panel_that_fails_can_still_be_selected(p11b):
    lay = _channel("surface", entrance=9, exit=9)
    fig, meta = _build(lay, p11b)
    assert any("no differential data" in w for w in meta["warnings"])
    assert [(q["row"], q["col"]) for q in meta["panels"]] == [(0, 0)]
    assert len(meta["panels"][0]["domain"]) == 4


def test_http_plotly_bad_input_is_400(p11b, client):
    for body in ({"layout": {}, "scale": "abc"}, {"layout": {}, "seq": "x"}, {"scale": 1}, {"layout": "nope"}):
        assert client.post("/api/plotly", json=body).status_code == 400, body


# ------------------------------------------------------------------ mouse camera, fits only (2026-12-17)
@pytest.mark.parametrize("view", ["surface", "stacked"])
def test_3d_scenes_turn_with_the_mouse_and_keep_their_view(p11b, view):
    """the layout's dragmode "zoom" (for 2D) must not reach 3D scenes: plotly.js would make a drag zoom, not turn"""
    fig, meta = _build(_channel(view), p11b)
    L = fig["layout"]
    assert L["dragmode"] == "zoom"
    assert L["scene"]["dragmode"] == "turntable"
    assert L["scene"].get("uirevision") not in (None, "")       # react keeps the user's camera
    assert meta["panels"][0]["scene"] == "scene"
    assert pf.CONFIG["scrollZoom"] == "gl3d"                  # the wheel zooms 3D scenes only


def test_a_kept_camera_is_drawn_and_a_bad_one_warns(p11b):
    cam = {"eye": {"x": 0.3, "y": -1.9, "z": 0.7}, "center": {"x": 0.0, "y": 0.0, "z": -0.1},
           "up": {"x": 0.0, "y": 0.0, "z": 1.0}}
    fig, meta = _build(_channel("surface", camera=cam), p11b)
    got = fig["layout"]["scene"]["camera"]
    for k in cam:
        assert got[k] == pytest.approx(cam[k])
    assert not any("camera" in w for w in meta["warnings"])
    for bad in ({"eye": {"x": "a", "y": 0, "z": 1}}, 5, "sideways", {"eye": {"x": 1, "y": 1}},
                {"eye": {"x": "nan", "y": 0, "z": 1}}, {"eye": {"x": 1, "y": 0, "z": 1}, "up": {"x": 0, "y": 0, "z": float("inf")}},
                # not plain numbers (float() would take them), the eye on the centre, out of any zoom's reach
                {"eye": {"x": True, "y": 0, "z": 1}}, {"eye": {"x": "1.5", "y": 0, "z": 1}},
                {"eye": {"x": 0, "y": 0, "z": 0}}, {"eye": {"x": 1, "y": 0, "z": 1}, "center": {"x": 1, "y": 0, "z": 1}},
                {"eye": {"x": 1e300, "y": 0, "z": 1}}):
        fig, meta = _build(_channel("surface", camera=bad), p11b)
        assert fig["layout"]["scene"]["camera"]["eye"] == pytest.approx(pf.CAMERAS["default"]["eye"]), bad
        assert any("camera" in w for w in meta["warnings"]), bad


@pytest.mark.parametrize("name", sorted(pf.CAMERAS))
def test_camera_presets_suit_the_turntable_drag(p11b, name):
    """3D scenes turn as a turntable, and plotly.js then forces the up vector to +z (lookAt(.., [0,0,1]) when
    the mode is set). The old "top" preset asked for up = +y: it was drawn rotated (E_x upright), and its live
    camera never matched the figure's, so "Keep this camera" showed with no interaction."""
    fig, meta = _build(_channel("surface", camera=name), p11b)
    cam = fig["layout"]["scene"]["camera"]
    up = cam.get("up", {"x": 0, "y": 0, "z": 1})
    assert (up["x"], up["y"], up["z"]) == pytest.approx((0, 0, 1))
    eye, ctr = cam["eye"], cam.get("center", {"x": 0, "y": 0, "z": 0})
    assert math.hypot(eye["x"] - ctr["x"], eye["y"] - ctr["y"]) > 1e-3     # off the z axis: the screen's up is defined
    if name == "top":
        assert eye["z"] > 100 * math.hypot(eye["x"], eye["y"])            # still from above (within 0.6 degree)
        assert abs(eye["x"]) < 1e-9 and eye["y"] < 0                       # E_x across the screen, theta up it
    assert not meta["warnings"] or not any("camera" in w for w in meta["warnings"])


def test_a_kept_camera_with_another_up_vector_is_drawn_upright_and_says_so(p11b):
    cam = {"eye": {"x": 0.3, "y": -1.9, "z": 0.7}, "up": {"x": 0.0, "y": 1.0, "z": 0.0}}
    fig, meta = _build(_channel("surface", camera=cam), p11b)
    got = fig["layout"]["scene"]["camera"]
    assert got["eye"] == pytest.approx(cam["eye"])
    assert got["up"] == pytest.approx({"x": 0, "y": 0, "z": 1})
    assert any("up" in w and "camera" in w for w in meta["warnings"])


def test_fits_only_in_a_2d_panel(p11b):
    lay, _ = _one(p11b, residual={"show": True, "kind": "pull"})
    shown, _ = _build(lay, p11b)
    lay["figure"]["show_data"] = False
    fig, meta = _build(lay, p11b)
    assert [t for t in shown["data"] if t.get("mode") == "markers"]
    assert not [t for t in fig["data"] if t.get("mode") == "markers"]
    fits = lambda f: [(t["name"], t["line"]["color"]) for t in f["data"] if t.get("name") == "Fit"]
    assert fits(fig) and fits(fig) == fits(shown)                       # fit colours do not move
    ny = lambda f: len([k for k in f["layout"] if re.fullmatch(r"yaxis\d*", k)])
    assert ny(shown) == 2 and ny(fig) == 1                               # the residual strip goes with the data
    _, info = render.render(copy.deepcopy(lay), {"r1": p11b}.get, with_axes=True)
    want = next(a for a in info["axes"] if a.get("role", "main") == "main")["ylim"]
    np.testing.assert_allclose(fig["layout"]["yaxis"]["range"], want, rtol=1e-12)   # axes rescaled to the fits


def test_fits_only_warns_for_a_panel_with_only_data(p11b):
    lay, _ = _one(p11b)
    lay["panels"][0]["series"] = lay["panels"][0]["series"][:1]
    lay["figure"]["show_data"] = False
    _, meta = _build(lay, p11b)
    assert any("only data" in w for w in meta["warnings"])


@pytest.mark.parametrize("view", ["surface", "stacked", "heatmap", "slider"])
@pytest.mark.parametrize("how", ["figure", "channel"])
def test_channel_views_without_data(p11b, view, how):
    lay = _channel(view, **({"show_data": False} if how == "channel" else {}))
    if how == "figure":
        lay["figure"]["show_data"] = False
    fig, meta = _build(lay, p11b)
    assert not [t for t in fig["data"] if "markers" in (t.get("mode") or "")], view
    assert not [d for fr in fig.get("frames") or [] for d in fr["data"] if "error_y" in d or "customdata" in d]
    assert [t for t in fig["data"] if t.get("type") in ("surface", "heatmap", "contour") or "lines" in (t.get("mode") or "")]


def test_pull_heat_map_without_data_draws_the_fit(p11b):
    lay = _channel("heatmap", heat="pull")
    lay["figure"]["show_data"] = False
    fig, meta = _build(lay, p11b)
    assert [t for t in fig["data"] if t.get("type") in ("heatmap", "contour")]
    assert not [t for t in fig["data"] if "markers" in (t.get("mode") or "")]
    assert any("pull" in w and "data" in w for w in meta["warnings"])


# ------------------------------------------------------------------ smooth surface, data sets, look of the 3D plots
def test_smooth_surface_covers_every_angle_without_holes(p11b):
    """the default: a regular grid of angles, cut clean at the angles covered at each energy"""
    fig, _ = _build(_channel("surface"), p11b)
    surf, = [t for t in fig["data"] if t["type"] == "surface"]
    Z, TH = np.array(surf["z"], float), np.array(surf["y"], float)
    assert Z.shape == (pf.SURFACE_ANGLES, len(surf["x"])) and pf.SURFACE_POINTS <= len(surf["x"]) <= 1000
    on = np.isfinite(Z)
    assert (on.all(axis=0) | ~on.any(axis=0)).all() and on.any(axis=0).mean() > 0.95       # no hole inside
    _, groups = pf.channel_groups(p11b, 1, 1, "xs", "Ex")
    assert np.nanmin(TH[on]) >= min(g["fit_th"].min() for g in groups) - 1e-3
    assert np.nanmax(TH[on]) <= max(g["fit_th"].max() for g in groups) + 1e-3
    E, Z0, _ = pf.smooth_grid(groups, surf["x"][0], surf["x"][-1])                           # written with 6 figures
    np.testing.assert_allclose(Z[on], Z0[on] * 1e3, rtol=6e-6)
    assert any("smooth interpolation" in a["text"] and "not an R-matrix" in a["text"].replace("<br>", " ")
               for a in fig["layout"]["annotations"])


def _wave(theta, x):
    """a cross section with a few partial waves in cos(theta)"""
    c = np.cos(np.radians(theta))
    return 2 + np.sin(x) + 0.9 * c + 0.5 * (1.5 * c ** 2 - 0.5) + 0.3 * (2.5 * c ** 3 - 1.5 * c)


def _wave_groups(angles, ex=True):
    x = np.linspace(0, 5, 101)
    none = np.zeros(0)
    out = []
    for t in angles:
        th = t + 0.5 * x                                       # theta_c.m. moves with the energy, as at a fixed lab angle
        cur = (x, _wave(th, x), th)
        a, b = (cur, (none,) * 3) if ex else ((none,) * 3, cur)
        out.append(dict(ex_x=a[0], ex_y=a[1], ex_th=a[2], fit_x=b[0], fit_y=b[1], fit_th=b[2], theta_cm=float(th.mean())))
    return out


@pytest.mark.parametrize("ex", [True, False])
def test_smooth_grid_follows_the_curves_better_than_straight_lines(ex):
    E, Z, TH = pf.smooth_grid(_wave_groups(range(60, 171, 10), ex), 0, 5, n=51)
    ref = _wave(TH, np.tile(E, (len(Z), 1)))
    assert np.isfinite(Z).all()
    smooth = np.abs(Z / ref - 1).max()
    E, Z0, TH0 = pf.surface_grid(_wave_groups(range(60, 171, 10), ex), 0, 5, n=51)
    straight = max(np.abs(np.interp(TH[:, j], TH0[:, j], Z0[:, j]) / ref[:, j] - 1).max() for j in range(len(E)))
    assert smooth < straight / (20 if ex else 2) and smooth < (1e-3 if ex else 1e-2)


def test_smooth_grid_special_cases():
    # nearly equal angles count as one: their small difference is noise, which a spline would blow up
    g = _wave_groups([60, 90, 90.05, 120, 150])
    g[2]["ex_y"] = g[2]["ex_y"] * 1.02
    _, Z, _ = pf.smooth_grid(g, 0, 5, n=21)
    clean = pf.smooth_grid(_wave_groups([60, 90, 120, 150]), 0, 5, n=21)[1]
    assert np.abs(Z / clean - 1).max() < 0.03
    # two angles: a straight line; one: nothing
    _, Z, TH = pf.smooth_grid(_wave_groups([60, 90]), 0, 5, n=5)
    for j in range(5):
        np.testing.assert_allclose(Z[:, j], np.interp(TH[:, j], TH[[0, -1], j], Z[[0, -1], j]))
    assert np.isnan(pf.smooth_grid(_wave_groups([60]), 0, 5, n=5)[1]).all()
    # never below zero between positive values, where a cubic would swing
    g = _wave_groups([60, 80, 90, 100, 120])
    for q, v in zip(g, (1.0, 1e-3, 1e-3, 1.0, 40.0)):
        q["ex_y"] = np.full(101, v)
    assert (pf.smooth_grid(g, 0, 5, n=5)[1] > 0).all()
    # heat map: empty outside the angles covered, not stretched to the edge
    _, Z, TH = pf.smooth_grid(_wave_groups([60, 90, 120]), 0, 5, n=5, clip=False)
    assert np.isnan(Z[0, -1]) and np.isfinite(Z[0, 0]) and (TH[:, 0] == TH[:, -1]).all()


def _measured(theta, x):
    """an angle known only at these energies: a resonance of 0.05 at 2.5 on a flat cross section, as strong at every angle"""
    x = np.asarray(x, float)
    return dict(ex_x=np.zeros(0), ex_y=np.zeros(0), ex_th=np.zeros(0), fit_x=x, fit_y=1 + 9 / (1 + ((x - 2.5) / 0.025) ** 2), fit_th=np.full(len(x), float(theta)),
                theta_cm=float(theta))


FINE = np.arange(0, 5.001, 0.01)
DENSE = np.r_[np.arange(0, 2, 0.2), np.arange(2, 3, 0.01), np.arange(3, 5.001, 0.2)]       # as one measures: many points on the resonance, few beside it


def test_sparse_points_beside_a_resonance_are_no_gap():
    """(user, 2026-12-28: "clipping in some places of the run where it shouldn't") an angle at the edge was left out wherever its points were 4 times
    as far apart as usual, and the surface ended at the next angle"""
    groups = [_measured(60, DENSE), _measured(120, FINE), _measured(150, FINE)]
    for lo, hi in ((0, 5), (0.5, 1.5)):                       # and it does not depend on how far one has zoomed in
        _, Z, TH = pf.smooth_grid(groups, lo, hi)
        assert np.isfinite(Z).all() and np.allclose(TH.min(axis=0), 60)
        _, Z, _ = pf.surface_grid(groups, lo, hi)
        assert np.isfinite(Z).all()


def test_a_wide_gap_stays_empty():
    """more than a tenth of the range without a point: nothing is known there"""
    groups = [_measured(60, np.r_[np.arange(0, 1, 0.1), np.arange(1.8, 5.001, 0.1)]), _measured(120, FINE), _measured(150, FINE)]
    E, Z, TH = pf.smooth_grid(groups, 0, 5)
    gap = (E > 0.95) & (E < 1.75)
    assert np.allclose(TH.min(axis=0)[gap], 120) and np.allclose(TH.min(axis=0)[(E < 0.85) | (E > 1.85)], 60)


def test_an_angle_with_few_points_everywhere_has_no_gap_either():
    """8 points over the whole range, each more than a tenth of it from the next"""
    groups = [_measured(60, np.linspace(0, 5, 8)), _measured(120, FINE), _measured(150, FINE)]
    _, Z, TH = pf.smooth_grid(groups, 0, 5)
    assert np.isfinite(Z).all() and np.allclose(TH.min(axis=0), 60)


def test_an_angle_with_sparse_points_counts_where_no_other_is_near():
    """(16O) left out, the surface was stretched from 30 to 170 degrees and stood 40 times too high between them"""
    def flat(theta, x, y):
        g = _measured(theta, x)
        g["fit_y"] = np.full(len(x), float(y))
        return g
    groups = [flat(30, FINE, 34), flat(90, np.r_[0, 0.4, np.arange(0.5, 5.001, 0.05)], 0.3), flat(170, FINE, 0.2)]
    groups[0]["fit_y"] = 34 * np.exp(-FINE)                       # steep and curved, far away: it says nothing about 90 degrees
    E, Z, TH = pf.smooth_grid(groups, 0, 5)
    at = np.abs(TH[:, 0] - 90).argmin()
    assert np.abs(Z[at] / 0.3 - 1).max() < 0.25


def test_the_energy_grid_is_as_fine_as_the_points():
    """300 steps over a wide range went past the top of a narrow peak that had been measured at every angle"""
    x = np.arange(0, 8.001, 0.01)
    E, Z, _ = pf.smooth_grid([_measured(t, x) for t in (60, 90, 120)], 0, 8)
    assert Z.max() > 9.5 and len(E) == 801
    short = _measured(75, np.arange(2, 2.1, 0.001))                # a short scan with tiny steps does not set it
    assert len(pf.smooth_grid([_measured(t, x[::4]) for t in (60, 90, 120)] + [short], 0, 8)[0]) == pf.SURFACE_POINTS


@pytest.mark.parametrize("exit_, extrap, gap", [(1, False, False), (1, True, True), (2, False, True), (2, True, True)])
def test_a_gap_in_the_surface_is_said_only_if_one_can_see_it(p11b, exit_, extrap, gap):
    """p0: one energy of hundreds, at the very end, or with extrapolated curves one curve that starts 0.2 MeV before the others; a0: one angle alone
    from 19.8 MeV on"""
    lay = _channel("surface", exit=exit_)
    lay["panels"][0]["extrap"] = {"show": extrap}
    _, meta = _build(lay, p11b)
    assert any("the surface has a gap" in w for w in meta["warnings"]) == gap, meta["warnings"]


def test_a_gap_of_every_angle_at_the_same_energies():
    x = np.r_[np.arange(0, 1, 0.1), np.arange(3, 5.001, 0.1)]
    E, Z, _ = pf.smooth_grid([_measured(t, x) for t in (60, 90, 120)], 0, 5)
    gap = (E > 0.95) & (E < 2.95)
    assert np.isnan(Z[:, gap]).all() and np.isfinite(Z[:, (E < 0.85) | (E > 3.05)]).all()


@pytest.mark.parametrize("coarse", [90, 90.2, 100])
def test_an_angle_without_points_on_a_peak_does_not_cut_it(coarse):
    """beside angles that have them, also when it is nearly the same angle: a straight line over the peak is not what the fit does there"""
    groups = [_measured(60, FINE), _measured(90, FINE), _measured(coarse, np.r_[np.arange(0, 2.4, 0.1), np.arange(2.7, 5.001, 0.1)]), _measured(120, FINE)]
    groups.sort(key=lambda g: g["theta_cm"])
    E, Z, TH = pf.smooth_grid(groups, 0, 5, n=501)
    assert Z[:, 250].min() > 9.5 and Z[:, 250].max() < 10.5


def _keys(run, angle):
    return [render.segment_key(run, s["order"]) for s in run.segments()[0]
            if (s["entrance"], s["exit"]) == (1, 1) and round(s["angle"], 1) == angle]


@pytest.mark.parametrize("view", ["surface", "stacked", "heatmap", "slider"])
def test_data_sets_can_be_switched_off(p11b, view):
    """the points of a hidden set go; the curve of its angle goes with the last one; the surface keeps every angle"""
    _, groups = pf.channel_groups(p11b, 1, 1, "xs", "Ex")
    two = next(g["theta_lab"] for g in groups if len(g["data"]) >= 2)
    keys = _keys(p11b, two)
    n_pts = lambda fig: sum(len(t["x"]) for t in fig["data"] if "markers" in (t.get("mode") or "")) if view != "slider" else \
        sum(len(f["data"][0]["x"]) for f in fig["frames"])
    n_lines = lambda fig: len([t for t in fig["data"] if t["type"] == "scatter3d" and t["mode"] == "lines"]) if view != "slider" else len(fig["frames"])
    size = {k["file"]: next(s["n"] for s in p11b.segments()[0] if s["file"] == k["file"] and s["angle"] == k["angle"]) for k in keys}
    full, one, none = (_build(_channel(view, hidden=h), p11b)[0] for h in ([], keys[:1], keys))
    assert n_pts(full) - n_pts(one) == size[keys[0]["file"]]
    assert n_pts(full) - n_pts(none) == sum(len(d["x"]) for g in groups if g["theta_lab"] == two for d in g["data"])
    if view != "heatmap":
        assert n_lines(one) == n_lines(full) == n_lines(none) + 1
    if view in ("surface", "heatmap"):
        z = [json.dumps(next(t["z"] for t in f["data"] if t["type"] in ("surface", "heatmap"))) for f in (full, one, none)]
        assert z[0] == z[1] == z[2]


def test_all_data_sets_off_is_said(p11b):
    every = [render.segment_key(p11b, s["order"]) for s in p11b.segments()[0] if (s["entrance"], s["exit"]) == (1, 1)]
    for view in ("surface", "stacked", "slider", "heatmap"):
        fig, meta = _build(_channel(view, hidden=every), p11b)
        assert any("switched off" in w for w in meta["warnings"]) and meta["panels"][0]["view"] == view
        assert not [t for t in fig["data"] if "markers" in (t.get("mode") or "") and len(t["x"])]
    # a key that no longer exists, or is not a key, hides nothing
    fig, meta = _build(_channel("stacked", hidden=[{"file": "gone.dat", "exit": 1, "angle": 1.0}, "x", None]), p11b)
    assert not any("switched off" in w for w in meta["warnings"])


def test_curves_on_the_surface_can_be_left_out(p11b):
    fig, _ = _build(_channel("surface", curves=False), p11b)
    assert not [t for t in fig["data"] if t.get("mode") == "lines"] and [t for t in fig["data"] if t["type"] == "surface"]
    fig, _ = _build(_channel("surface", curves=False, angles=[170.8, 171.5]), p11b)          # one angle: no surface to show
    assert [t for t in fig["data"] if t.get("mode") == "lines"]


@pytest.mark.parametrize("view", ["surface", "stacked"])
def test_the_cross_section_title_is_the_axis_own(p11b, view):
    """so it follows the axis when the view is turned; its direction is set in the page (UPRIGHT_JS in the HTML)"""
    fig, meta = _build(_channel(view), p11b)
    L = fig["layout"]
    assert "σ" in L["scene"]["zaxis"]["title"]["text"] and "mb/sr" in L["scene"]["zaxis"]["title"]["text"]
    assert not [a for a in L.get("annotations", []) if a.get("textangle") == -90]
    assert L["scene"]["domain"]["x"][0] == meta["panels"][0]["domain"][0]                      # no strip beside the scene


def test_the_vertical_title_seen_from_above_needs_a_tall_panel(p11b):
    def build(rows, cam):
        lay = _channel("surface", camera=cam)
        lay["figure"].update(rows=rows, cols=1, width_in=6.5, height_in=9.5)
        fig, meta = _build(lay, p11b)
        return bool(fig["layout"]["scene"]["zaxis"]["title"]["text"]), any("too low" in w for w in meta["warnings"])
    assert build(1, "top") == (True, False) and build(2, "top") == (False, True) and build(2, "front") == (True, False)


def test_html_turns_the_title_upwards_only_where_there_is_a_3d_view(p11b):
    page = lambda view: pf.to_html(_channel(view), {"r1": p11b}.get)[0].decode()
    js = page("surface")
    assert js.count("labelAlign[2] = -2") == 1 and "getElementById('azplot-figure')" in js and "{plot_id}" not in js
    assert r"/^scene\d*$/" in js
    assert "labelAlign[2] = -2" not in page("heatmap")


@pytest.mark.parametrize("view, heat", [("surface", "fit"), ("stacked", "fit"), ("slider", "fit"), ("heatmap", "pull")])
def test_points_have_a_black_contour(p11b, view, heat):
    fig, _ = _build(_channel(view, heat=heat), p11b)
    pts = [t for t in fig["data"] if "markers" in (t.get("mode") or "")]
    assert pts and all(t["marker"]["line"]["color"] == "#000000" and t["marker"]["line"]["width"] >= 0.8 for t in pts)
    if view == "surface":                                                                     # and are not black themselves
        assert {t["marker"]["color"] for t in pts} == {pf._rgba(pf.style.CB_PALETTE[1])}


# ------------------------------------------------------------------ colour bar and panel label on or off
@pytest.mark.parametrize("view, extra", [("surface", {}), ("heatmap", {}), ("heatmap", {"contour": True}), ("heatmap", {"heat": "pull"})])
def test_colour_bar_can_be_left_out(p11b, view, extra):
    """without it no trace draws a scale, the plot takes its room, and the numbers stay the same"""
    figs = {on: _build(_channel(view, colorbar=on, **extra), p11b)[0] for on in (True, False)}
    scales = lambda f: [m for t in f["data"] for m in (t, t.get("marker") or {}) if isinstance(m, dict) and m.get("showscale")]
    assert len(scales(figs[True])) == 1 and scales(figs[True])[0]["colorbar"]
    assert not scales(figs[False]) and "colorbar" not in json.dumps(figs[False]["data"])
    ends = {}
    for on, f in figs.items():
        L = f["layout"]
        ends[on] = (L["scene"]["domain"]["x"] if view == "surface" else L["xaxis"]["domain"])[1]
    assert ends[False] == pytest.approx(_build(_channel(view, **extra), p11b)[1]["panels"][0]["domain"][1])
    assert ends[True] < ends[False] - 0.03
    vals = lambda f: json.dumps([(t.get("z"), (t.get("marker") or {}).get("color")) for t in f["data"]])
    assert vals(figs[True]) == vals(figs[False])


@pytest.mark.parametrize("view", ["2d", "surface", "stacked", "heatmap", "slider"])
def test_panel_label_can_be_hidden(p11b, view):
    n = {}
    for show in (None, True, False):
        lay = _channel(view)
        lay["panels"][0]["text"] = dict(s="my label", **({} if show is None else {"show": show}))
        fig, _ = _build(lay, p11b)
        n[show] = len([a for a in fig["layout"].get("annotations", []) if a["text"] == "my label"])
    assert n == {None: 1, True: 1, False: 0}               # shown unless switched off


def test_the_3d_box_follows_the_room_of_its_panel(p11b):
    """The box is as large as its panel allows; the camera does not change with the panel's shape"""
    def scene(cols, w, h, **ch):
        lay = _channel("surface", **ch)
        lay["figure"].update(rows=1, cols=cols, width_in=w, height_in=h)
        return _build(lay, p11b)[0]["layout"]["scene"]
    wide, two, three = scene(1, 11, 7.5), scene(2, 14, 6.5), scene(3, 14.5, 5)
    assert wide["aspectratio"]["y"] > 1
    assert wide["aspectratio"]["y"] > two["aspectratio"]["y"] > three["aspectratio"]["y"] >= 0.3
    for sc in (wide, two, three):               # the proportions stay
        r = sc["aspectratio"]
        assert (r["x"] / r["y"], r["z"] / r["y"]) == pytest.approx((1.6, 0.85))
    for a in ("xaxis", "yaxis", "zaxis"):       # as many numbers as fit
        assert wide[a]["nticks"] > three[a]["nticks"] >= 3
    assert scene(2, 14, 6.5, colorbar=False)["aspectratio"]["y"] > two["aspectratio"]["y"]      # its room is used
    assert wide["camera"] == two["camera"] == three["camera"]


def _drawn3d(axis):
    """The size in px at which plotly.js 3.1 draws the numbers of a 3D axis: it scales them by size/12, then draws them at that size"""
    return axis["tickfont"]["size"] ** 2 / 12


def _scene_px(fig, sid="scene"):
    """(width, height) in px of the rectangle of a 3D panel"""
    L, m = fig["layout"], fig["layout"]["margin"]
    d = L[sid]["domain"]
    return ((d["x"][1] - d["x"][0]) * (L["width"] - m["l"] - m["r"]), (d["y"][1] - d["y"][0]) * (L["height"] - m["t"] - m["b"]))


def _corners(fig, turn, sid="scene"):
    """The 8 corners of the 3D box in px from the middle of its rectangle (right, up), as plotly.js draws them (gl-plot3d: 45 degrees
    of view over the height, the box centred on 0 with the sides of aspectratio), with the camera turned about the vertical."""
    sc, (_, h) = fig["layout"][sid], _scene_px(fig, sid)
    vec = lambda k: np.array([sc["camera"].get(k, {}).get(a, 0.0) for a in "xyz"])
    eye, look = vec("eye"), vec("center")
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    eye = look + np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) @ (eye - look)
    ahead = (look - eye) / np.linalg.norm(look - eye)
    right = np.cross(ahead, [0, 0, 1])
    right /= np.linalg.norm(right)
    up = np.cross(right, ahead)
    half = np.array([sc["aspectratio"][a] for a in "xyz"]) / 2
    out = []
    for signs in np.ndindex(2, 2, 2):
        v = half * (2 * np.array(signs) - 1) - eye
        out.append([v @ right, v @ up] / (v @ ahead) * h / 2 / math.tan(math.radians(22.5)))
    return np.array(out)


@pytest.mark.parametrize("view", ["surface", "stacked"])
@pytest.mark.parametrize("title, bar, share", [("a title", True, 0.74), ("", True, 0.80), ("a title", False, 0.84), ("", False, 0.92)])
def test_the_rectangle_of_a_3d_panel_fills_the_figure(p11b, view, title, bar, share):
    """It was 45 % of a figure with one 3D panel: the margins kept room for the axis labels of 2D panels, the top axis included."""
    lay = _channel(view, colorbar=bar)
    lay["panels"][0]["title"] = title
    L = _build(lay, p11b)[0]
    w, h = _scene_px(L)
    if view == "stacked" and bar:
        share += 0.05                           # it has no colour bar
    assert w * h / (L["layout"]["width"] * L["layout"]["height"]) > share


@pytest.mark.parametrize("cols, w, h", [(1, 7.5, 5), (1, 10, 7), (1, 12.3, 6), (1, 6.3, 4.4), (1, 5, 8), (2, 14, 6.5), (3, 14.5, 5)])
def test_the_3d_box_is_large_and_not_cut_at_any_turn(p11b, cols, w, h):
    lay = _channel("surface")
    lay["panels"][0]["title"] = "a title"
    lay["figure"].update(cols=cols, width_in=w, height_in=h)
    fig, _ = _build(lay, p11b)
    W, H = _scene_px(fig)
    P = np.array([_corners(fig, t) for t in range(0, 360, 5)])
    room = min(W / 2 - np.abs(P[..., 0]).max(), H / 2 + P[..., 1].min())       # at the sides, and below: there the labels are
    assert room > 40 and H / 2 - P[..., 1].max() > 0
    # as large as it can be: the labels (18 and 42 px from the box, and their own height) are what stops it
    assert min(W / 2 - np.abs(P[..., 0]).max(), H / 2 + P[..., 1].min(), H / 2 - P[..., 1].max() + 60) < 95


def test_the_short_angle_axis_has_fewer_numbers(p11b):
    """Seen in a larger box: "100 110 120 ... 170" ran into each other"""
    sc = _build(_channel("surface"), p11b)[0]["layout"]["scene"]
    assert sc["yaxis"]["nticks"] < sc["xaxis"]["nticks"] and sc["yaxis"]["nticks"] <= 5


@pytest.mark.parametrize("name", sorted(pf.CAMERAS))
@pytest.mark.parametrize("cols, w, h", [(1, 7.5, 5), (1, 5, 8), (1, 12.3, 6), (3, 14.5, 5)])
def test_no_ready_view_cuts_the_3d_box(p11b, name, cols, w, h):
    lay = _channel("surface", camera=name)
    lay["figure"].update(cols=cols, width_in=w, height_in=h)
    fig, _ = _build(lay, p11b)
    (W, H), P = _scene_px(fig), _corners(fig, 0)
    assert W / 2 - np.abs(P[:, 0]).max() > 60 and H / 2 + P[:, 1].min() > 45 and H / 2 - P[:, 1].max() > 0


def test_the_3d_box_takes_most_of_a_usual_figure(p11b):
    """25 % x 28 % of the figure before"""
    lay = _channel("surface")
    lay["panels"][0]["title"] = "a title"
    fig, _ = _build(lay, p11b)
    size = np.ptp(_corners(fig, 0), axis=0) / [fig["layout"]["width"], fig["layout"]["height"]]
    assert size[0] > 0.5 and size[1] > 0.55


def test_2d_panels_keep_the_room_of_their_labels_beside_a_3d_panel(p11b):
    """Only a side of the figure with 3D panels alone gives up its margin"""
    flat, _ = _one(p11b)
    p2, p3 = flat["panels"][0], _channel("surface")["panels"][0]
    def margin(*panels):
        lay = {"runs": RUNS, "figure": {"rows": 1, "cols": 2, "width_in": 14}, "panels": [dict(p, col=c) for c, p in enumerate(panels)]}
        return _build(lay, p11b)[0]["layout"]["margin"]
    two, left, right, none = margin(p2, p2), margin(p2, p3), margin(p3, p2), margin(p3, p3)
    assert all(left[k] == two[k] for k in "ltb") and (right["t"], right["b"]) == (two["t"], two["b"])
    assert right["l"] < 12 < 60 < two["l"]
    assert max(none["l"], none["r"], none["t"], none["b"]) < 12


def test_grid_lines_on_the_surface(p11b):
    """on by default, at round energies and angles inside the surface; the surface is then solid"""
    surf = lambda **ch: next(t for t in _build(_channel("surface", **ch), p11b)[0]["data"] if t["type"] == "surface")
    for between in ("smooth", "linear"):
        s = surf(between=between)
        assert s["opacity"] == 1
        z = np.array(s["z"], float)
        on = np.isfinite(z)
        X = np.broadcast_to(np.array(s["x"], float), z.shape)[on]
        Y = np.array(s["y"], float)[on]
        for d, v in (("x", X), ("y", Y)):
            c = s["contours"][d]
            n = int((c["end"] - c["start"]) / c["size"]) + 1
            assert c["show"] and 5 <= n <= 13 and c["width"] >= 1
            assert v.min() < c["start"] <= v.min() + 1.01 * c["size"] and c["end"] < v.max()
            assert c["start"] / c["size"] == pytest.approx(round(c["start"] / c["size"]))
    lines = lambda s: {s["contours"][d]["color"] for d in "xy"}
    assert lines(surf()) == {pf._rgba("#ffffff")} and lines(surf(grid_color="#D55E00")) == {pf._rgba("#D55E00")}
    off = surf(grid=False)
    assert not any(off["contours"][d].get("show") for d in "xy") and off["opacity"] < 1
    assert json.dumps(off["z"]) == json.dumps(surf()["z"])                                     # only the look changes


def test_grid_line_steps():
    assert [pf._grid_lines(16.05, 20.66)[k] for k in ("start", "size")] == [16.5, 0.5]
    g = pf._grid_lines(60, 180)
    assert (g["start"], g["size"]) == (70, 10) and 170 < g["end"] < 170.1                        # not on the edges
    assert not pf._grid_lines(3, 3).get("show") and not pf._grid_lines(float("nan"), 1).get("show")


# ------------------------------------------------------------------ numbers and titles of the axes (figure.plotly.axes2d, axes3d)
PX = 96 / 72


def _axes(lay, p11b, kind, **A):
    q = copy.deepcopy(lay)
    q["figure"]["plotly"] = {kind: A}
    return _build(q, p11b)


def test_sizes_and_distances_of_2d_axes(p11b):
    lay, _ = _one(p11b)
    base, _ = _build(lay, p11b)
    fig, _ = _axes(lay, p11b, "axes2d", tick_size=9, title_size=21, tick_gap=6, title_gap=15)
    ax = [v for k, v in fig["layout"].items() if re.fullmatch(r"[xy]axis\d*", k)]
    assert len(ax) >= 3
    for a in ax:
        assert a["tickfont"]["size"] == pytest.approx(9 * PX) and a["ticklabelstandoff"] == round(6 * PX)
        if (a.get("title") or {}).get("text"):
            assert a["title"]["font"]["size"] == pytest.approx(21 * PX) and a["title"]["standoff"] == pytest.approx(15 * PX)
    # the room around the plot grows by the added distances: nothing is cut
    more = lambda f, side: f["layout"]["margin"][side]
    only, _ = _axes(lay, p11b, "axes2d", tick_gap=6, title_gap=15)
    for side in "ltb":
        assert more(only, side) - more(base, side) == pytest.approx((6 + 15 - 4) * PX)
    assert not [a for k, a in base["layout"].items() if "axis" in k and "ticklabelstandoff" in a]


def test_an_axis_title_cannot_have_a_negative_distance(p11b):
    fig, _ = _axes(_one(p11b)[0], p11b, "axes2d", tick_gap=-20, title_gap=-9)
    assert fig["layout"]["xaxis"]["title"]["standoff"] >= 0 and fig["layout"]["xaxis"]["ticklabelstandoff"] == round(-20 * PX)
    pf.go.Figure(fig)                      # valid for Plotly


@pytest.mark.parametrize("view", ["surface", "stacked"])
def test_sizes_distances_and_lengths_of_3d_axes(p11b, view):
    lay = _channel(view)
    lay["figure"].update(width_in=9, height_in=8)
    base, _ = _build(lay, p11b)
    assert "meta" not in base["layout"]
    fig, _ = _axes(lay, p11b, "axes3d", tick_size=9, title_size=11, tick_gap=6, title_gap=20, len_x=1.5, len_z=0.5)
    sc, b = fig["layout"]["scene"], base["layout"]["scene"]
    for k in ("xaxis", "yaxis", "zaxis"):
        assert _drawn3d(sc[k]) == pytest.approx(9 * PX) and sc[k]["title"]["font"]["size"] == pytest.approx(11 * PX)
    assert fig["layout"]["meta"]["az3d"] == pytest.approx({"tick": 6 * PX, "title": 20 * PX})
    r, r0 = sc["aspectratio"], b["aspectratio"]
    assert r["x"] / r["y"] == pytest.approx(1.5 * r0["x"] / r0["y"]) and r["z"] / r["y"] == pytest.approx(0.5 * r0["z"] / r0["y"])
    # 2D settings do not reach a 3D panel, and the other way round
    assert _axes(lay, p11b, "axes2d", tick_size=30)[0]["layout"]["scene"] == b
    one, _ = _one(p11b)
    assert _axes(one, p11b, "axes3d", tick_size=30, tick_gap=3)[0]["layout"] == _build(one, p11b)[0]["layout"]


def test_only_the_3d_distance_that_was_chosen_is_set(p11b):
    fig, _ = _axes(_channel("surface"), p11b, "axes3d", title_gap=0)
    assert fig["layout"]["meta"]["az3d"] == {"title": 0.0}
    js = pf.to_html(dict(_channel("surface"), figure=dict(rows=1, cols=1, plotly=dict(axes3d=dict(title_gap=0)))), {"r1": p11b}.get)[0].decode()
    assert "azGaps" in js and '"az3d":{"title":0.0}' in js.replace(" ", "")


def test_3d_axes_too_large_for_their_panel_say_so(p11b):
    warn = lambda **A: [w for w in _axes(_channel("surface"), p11b, "axes3d", **A)[1]["warnings"] if "too small for these sizes" in w]
    assert warn(title_size=80) and warn(title_gap=250) and not warn() and not warn(tick_size=11)


@pytest.mark.parametrize("bad", [None, "12", True, float("nan"), [3]])
def test_unreadable_axis_settings_are_the_usual_ones(p11b, bad):
    A = dict.fromkeys(("tick_size", "title_size", "tick_gap", "title_gap", "len_x"), bad)
    for lay, kind in ((_one(p11b)[0], "axes2d"), (_channel("surface"), "axes3d")):
        assert pf.to_json(_axes(lay, p11b, kind, **A)[0]) == pf.to_json(_build(lay, p11b)[0])


def test_matplotlib_ignores_the_plotly_axis_settings(p11b):
    lay, _ = _one(p11b)
    q = copy.deepcopy(lay)
    q["figure"]["plotly"] = {"axes2d": {"tick_size": 30, "title_gap": 40}}
    a, b = (render.render(copy.deepcopy(x), {"r1": p11b}.get, "png", dpi=50)[0] for x in (lay, q))
    assert a == b


# ------------------------------------------------------------------ the note, turning, text sizes of the Plotly view (2026-12-26)
@pytest.mark.parametrize("between", ["smooth", "linear"])
def test_the_note_on_the_surface_can_be_left_out(p11b, between):
    n = {}
    for note in (None, True, False):
        fig, meta = _build(_channel("surface", between=between, **({} if note is None else {"note": note})), p11b)
        n[note] = len([a for a in fig["layout"].get("annotations", []) if "interpolation" in a["text"]])
        assert not [w for w in meta["warnings"] if "no room for the caption" in w]
    assert n == {None: 1, True: 1, False: 0}


def test_a_note_that_is_off_is_not_missed_in_a_narrow_panel(p11b):
    said = {}
    for note in (True, False):
        lay = _channel("surface", note=note)
        lay["figure"].update(cols=8, width_in=6)
        said[note] = [w for w in _build(lay, p11b)[1]["warnings"] if "no room for the caption" in w]
    assert said[True] and not said[False]


SPIN = {"on": True, "seconds": 20, "direction": "right", "mode": "swing", "swing": 45}


@pytest.mark.parametrize("view", ["surface", "stacked"])
def test_the_figure_says_how_a_panel_turns(p11b, view):
    spin = lambda **C: _build(_channel(view, **C), p11b)[1]["panels"][0]["spin"]
    assert spin() is None and spin(spin=dict(SPIN, on=False)) is None
    assert spin(spin=SPIN) == {k: v for k, v in SPIN.items() if k != "on"}
    assert spin(spin={"on": True}) == {"seconds": 30, "direction": "left", "mode": "turn", "swing": 30}


@pytest.mark.parametrize("bad", [{"seconds": 0}, {"seconds": "fast"}, {"seconds": float("nan")}, {"direction": "</script>"}, {"mode": None}, {"swing": 400}, {"swing": True}])
def test_unusable_turning_settings_warn_and_are_the_usual_ones(p11b, bad):
    _, meta = _build(_channel("surface", spin=dict({"on": True}, **bad)), p11b)
    assert meta["panels"][0]["spin"] == {"seconds": 30, "direction": "left", "mode": "turn", "swing": 30}
    assert any("turning" in w and next(iter(bad)) in w for w in meta["warnings"])


def test_turning_does_not_change_the_figure(p11b):
    a, b = (_build(_channel("surface", spin=s), p11b)[0] for s in ({"on": False}, SPIN))
    assert pf.to_json(a) == pf.to_json(b)


def test_only_a_page_with_a_turning_panel_has_the_turning_script(p11b):
    page = lambda view, **C: pf.to_html(_channel(view, **C), {"r1": p11b}.get)[0].decode()
    on, off = page("surface", spin=SPIN), page("surface")
    assert on.count("function spinScenes(") == 1 and '"seconds": 20' in on and "export function" not in on and "{plot_id}" not in on
    assert "spinScenes" not in off and "spinScenes" not in page("heatmap", spin=SPIN)


def test_plotly_can_have_its_own_text_sizes(p11b):
    lay, _ = _one(p11b, title="t")
    lay["figure"]["legend"] = {"mode": "panel", "fontsize": 14}
    def sizes(**text):
        q = copy.deepcopy(lay)
        q["figure"]["plotly"] = {"text": text}
        L = _build(q, p11b)[0]["layout"]
        title = next(a for a in L["annotations"] if a["text"] == "t")
        return [v / PX for v in (title["font"]["size"] / 1.2, L["xaxis"]["tickfont"]["size"], L["xaxis"]["title"]["font"]["size"], L["legend"]["font"]["size"])]
    assert sizes() == pytest.approx([15, 12, 18, 14])                  # the sizes of the figure
    assert sizes(font_size=10, tick_size=9, label_size=11.5, legend_size=8) == pytest.approx([10, 9, 11.5, 8])
    assert sizes(tick_size=20) == pytest.approx([15, 20, 18, 14])      # only what was typed
    assert sizes(font_size="big", tick_size=float("nan"), label_size=0, legend_size=True) == pytest.approx([15, 12, 18, 14])


def test_the_3d_axes_follow_the_text_sizes_of_the_plotly_view(p11b):
    lay = _channel("surface")
    lay["figure"]["plotly"] = {"text": {"tick_size": 10, "label_size": 20}, "axes3d": {"title_size": 9}}
    ax = _build(lay, p11b)[0]["layout"]["scene"]["xaxis"]
    assert _drawn3d(ax) == pytest.approx(10 * PX) and ax["title"]["font"]["size"] == pytest.approx(9 * PX)      # "Axes" goes first


def test_the_text_sizes_of_the_plotly_view_stay_out_of_matplotlib(p11b):
    lay, _ = _one(p11b)
    q = copy.deepcopy(lay)
    q["figure"]["plotly"] = {"text": {"font_size": 30, "tick_size": 30, "label_size": 30, "legend_size": 30}}
    a, b = (render.render(copy.deepcopy(x), {"r1": p11b}.get, "png", dpi=50)[0] for x in (lay, q))
    assert a == b
    ranges = [[_build(x, p11b)[0]["layout"][k]["range"] for k in ("xaxis", "yaxis")] for x in (lay, q)]
    assert ranges[0] == ranges[1]                                      # and matplotlib's limits do not move


def test_the_usual_distances_of_3d_axes_shrink_with_small_numbers(p11b):
    """They are for numbers of 12 pt; at 6 pt they took most of a small panel"""
    def gaps(tick, **own):
        lay = _channel("surface")
        lay["figure"].update(tick_size=tick, plotly={"axes3d": own})
        fig = _build(lay, p11b)[0]
        return fig["layout"].get("meta", {}).get("az3d"), fig["layout"]["scene"]["aspectratio"]["x"]
    small, k = gaps(6)
    assert small == pytest.approx({"tick": 13.5 / 2 * PX, "title": 31.5 / 2 * PX}) and k > gaps(12)[1]
    assert gaps(12)[0] is None and gaps(20)[0] is None                       # the usual ones, which plotly.js has by itself
    assert gaps(6, title_gap=40)[0] == pytest.approx({"tick": 13.5 / 2 * PX, "title": 40 * PX})


@pytest.mark.parametrize("scale", [1.0, 0.4])
@pytest.mark.parametrize("size", [8, 12, 16])
def test_the_numbers_of_3d_axes_have_the_size_that_was_asked(p11b, size, scale):
    """Asked for 16 pt, plotly.js drew them at 28 pt, and in a preview shrunk to the window at other proportions than in the file"""
    lay = _channel("surface")
    lay["figure"].update(tick_size=size)
    fig = pf.build_plotly(lay, {"r1": p11b}.get, scale=scale)[0]
    assert [_drawn3d(fig["layout"]["scene"][k]) for k in ("xaxis", "yaxis", "zaxis")] == pytest.approx([size * PX * scale] * 3)


# ------------------------------------------------------------------ a 3D panel beside others (bug hunt of 2026-12-27)
def _made_views(tmp_path, *views, loc="best", **figure):
    """A figure of one row, with these views of a made-up run with five angles"""
    from . import made_run as M
    e, angles = np.linspace(0.4, 2.0, 12), (30, 60, 90, 120, 150)
    run = M.made_run(tmp_path, [(M.seg(f"{a}.dat", a), M.block(e, a, 0.1 + a / 1000 + e / 10, 0.3, 0.01)) for a in angles])
    panels = [dict(row=0, col=c, view=v, legend=dict(show=True, loc=loc), channel=dict(run="r", entrance=1, exit=1),
                   series=[dict(run="r", kind=k, segment=1, label=k) for k in ("data", "fit")] if v == "2d" else []) for c, v in enumerate(views)]
    return pf.build_plotly(dict(runs={"r": {}}, figure=dict(rows=1, cols=len(views), **figure), panels=panels), {"r": run}.get)


def test_a_3d_panel_uses_the_room_that_a_2d_panel_needs_for_its_labels(tmp_path):
    """96 px beside it stayed empty, and its axis titles were cut"""
    fig, meta = _made_views(tmp_path, "2d", "surface", "2d", width_in=12)
    left, right, last = (p["domain"] for p in meta["panels"])
    L = fig["layout"]
    pw = L["width"] - L["margin"]["l"] - L["margin"]["r"]
    assert 8 <= (right[0] - left[1]) * pw <= 30 and L["scene"]["domain"]["x"][0] == right[0]
    flat = [p["domain"] for p in _made_views(tmp_path / "flat", "2d", "2d", "2d", width_in=12)[1]["panels"]]
    assert (left, right[1], last) == (flat[0], flat[1][1], flat[2])                                     # the others stay where they were
    assert (last[0] - right[1]) * pw > 60                                                               # and keep the room for their labels


def test_a_3d_panel_that_is_too_narrow_says_so(tmp_path):
    narrow = _made_views(tmp_path, "2d", "2d", "surface")[1]["warnings"]
    assert [w for w in narrow if "panel (0,2)" in w and "too small" in w], narrow
    assert not any("too small" in w for w in _made_views(tmp_path / "one", "surface")[1]["warnings"])
    assert not any("too small" in w for w in _made_views(tmp_path / "wide", "2d", "surface", width_in=14)[1]["warnings"])


def test_the_caption_of_a_surface_is_not_under_its_legend(tmp_path):
    for views, loc, foot in ((("2d", "surface"), "best", True), (("surface",), "best", False), (("surface",), "upper left", True), (("2d", "surface"), "lower left", False)):
        fig, meta = _made_views(tmp_path / f"{len(views)}{loc}", *views, loc=loc, legend=dict(mode="panel"))
        L, dom = fig["layout"], meta["panels"][-1]["domain"]
        note = next(a for a in L["annotations"] if "R-matrix" in a["text"])
        assert (note["y"], note["yanchor"]) == ((dom[2], "bottom") if foot else (dom[3], "top"))
        if (views, foot) == (("surface",), False):                    # beside the legend: it ends before the legend starts
            pw = L["width"] - L["margin"]["l"] - L["margin"]["r"]
            widest = max(map(len, note["text"].split("<br>"))) * 0.55 * note["font"]["size"]
            assert widest <= 0.96 * (dom[1] - dom[0]) * pw - (50 + 0.55 * L["legend"]["font"]["size"] * len("fit at the measured angles"))
