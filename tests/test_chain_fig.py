"""The figures of the MCMC tab (azplot/chain_fig.py). The drawn figure is inspected, not only made."""
import numpy as np
import pytest

from azplot import chain_fig, chain_stats
from azplot.chain import Chain
from azplot.chain_names import Param

HEAD = {"pdf": b"%PDF", "svg": b"<?xml", "png": b"\x89PNG"}


def item(k=3, n=400, w=12, verdict="No problem found", prior=None, burn=100, whole=False, seed=0, signs="size", mean=5e4, **more):
    rng = np.random.default_rng(seed)
    x = mean * (1 + 0.1 * rng.normal(size=(n, w, k)))
    ll = -50 - 0.5 * rng.normal(size=(n, w)) ** 2
    prior = np.zeros((n, w)) if prior is None else prior * rng.random((n, w))
    c = Chain(x, np.arange(n) + 10, ll + prior, ll, prior, "azure2", "made up")
    p = [Param(i, "width", 1, i + 1, 10.0, 0.5, 1, 1, i, 0.5, f"width {i}", rf"$\Gamma_{{{i}}}$", "eV") for i in range(k)]
    return chain_fig.Item("chain A", c, p, chain_stats.select(c, p, 0 if whole else burn, signs), burn, verdict, dict(more, signs=signs))


def texts(fig):
    from matplotlib.text import Text
    return [t.get_text() for t in fig.findobj(Text)]


def test_a_trace_for_each_parameter_and_the_acceptance():
    fig, info = chain_fig.build("trace", [item(whole=True)], [0, 2], {"unit": "keV"})
    assert len(fig.axes) == 3 and info["warnings"] == []
    a = fig.axes[0]
    assert len(a.lines) >= 12 and "keV" in a.get_ylabel() and any(r"\Gamma_{0}" in t for t in texts(fig))
    assert a.lines[0].get_xdata()[0] == 10 and a.lines[0].get_ydata()[0] == pytest.approx(item(whole=True).x[0, 0, 0] / 1e3)
    shaded = [p for p in a.patches if p.get_width() == 100]
    assert len(shaded) == 1 and shaded[0].get_x() == 10
    assert len(fig.axes[2].patches) >= 12 and "accepted" in fig.axes[2].get_ylabel()


def test_long_traces_are_thinned_for_drawing_only():
    fig, _ = chain_fig.build("trace", [item(n=9000, w=4, whole=True)], [0], {})
    assert 1000 <= len(fig.axes[0].lines[0].get_xdata()) <= 2000


def test_likelihood_with_and_without_priors():
    fig, _ = chain_fig.build("likelihood", [item(whole=True)], [], {})
    assert len(fig.axes) == 2 and "The log prior is 0 everywhere: no priors were used." in texts(fig)
    fig, _ = chain_fig.build("likelihood", [item(prior=-3, whole=True)], [], {})
    assert len(fig.axes) == 6 and not any("no priors" in t for t in texts(fig))


def test_a_likelihood_of_minus_infinity_does_not_empty_the_figure():
    i = item(whole=True)
    i.chain.lp[3, 2] = i.chain.ll[3, 2] = -np.inf
    fig, info = chain_fig.build("likelihood", [i], [], {})
    assert np.isfinite(fig.axes[0].get_ylim()).all() and "1 sample" in info["warnings"][0]


def test_no_likelihood():
    i = item(whole=True)
    i.chain.lp = i.chain.ll = i.chain.prior = None
    with pytest.raises(ValueError, match="no likelihood"):
        chain_fig.build("likelihood", [i], [], {})


@pytest.mark.parametrize("verdict,mark,there", [("Do not use yet", True, True), ("Do not use yet", False, False), ("Use with care", True, False),
                                                ("No problem found", True, False), (None, True, False)])
@pytest.mark.parametrize("view", ["trace", "likelihood"])
def test_the_mark(view, verdict, mark, there):
    fig, _ = chain_fig.build(view, [item(whole=True, verdict=verdict)], [0], {"mark": mark})
    assert ("not converged" in texts(fig)) == there


@pytest.mark.parametrize("fmt", list(HEAD))
def test_formats(fmt):
    data, info = chain_fig.draw("trace", [item(whole=True)], [0], {}, fmt, 60)
    assert data.startswith(HEAD[fmt]) and info["width_px"] == 60 * chain_fig.DEFAULT["width_in"]


def test_what_cannot_be_drawn():
    with pytest.raises(ValueError, match="choose at least one parameter"):
        chain_fig.build("trace", [item(whole=True)], [], {})
    with pytest.raises(ValueError, match="no parameter 7"):
        chain_fig.build("trace", [item(whole=True)], [7], {})
    with pytest.raises(ValueError, match="unknown view"):
        chain_fig.build("nothing", [item()], [0], {})
    with pytest.raises(ValueError, match="unknown format"):
        chain_fig.draw("trace", [item(whole=True)], [0], {}, "exe")
    with pytest.raises(ValueError, match="dpi"):
        chain_fig.draw("trace", [item(whole=True)], [0], {}, "png", 5000)


def test_settings_that_make_no_sense_become_the_defaults():
    o = chain_fig.options({"width_in": "wide", "bins": 1e9, "shape": "star", "mark": 0, "nothing": 1, "title": None})
    assert o["width_in"] == chain_fig.DEFAULT["width_in"] and o["bins"] <= 400 and o["shape"] == "hist" and o["mark"] is False
    assert "nothing" not in o and o["title"] == ""


@pytest.mark.parametrize("v,unit,out", [(5e4, "auto", (50, "keV")), (5e7, "auto", (50, "MeV")), (5, "auto", (5, "eV")), (5e4, "MeV", (.05, "MeV"))])
def test_units_of_a_width(v, unit, out):
    f, text = chain_fig.unit_of(Param(0, "width"), np.array([v]), unit)
    assert (pytest.approx(v * f), text) == out


# ------------------------------------------------------------------ posteriors
def post(chosen=(0,), opts=None, **more):
    i = item(**more)
    fig, info = chain_fig.build("posterior", [i], list(chosen), opts or {})
    return i, fig, info


def test_a_panel_for_each_parameter():
    i, fig, _ = post((0, 2), {"unit": "keV"})
    assert len(fig.axes) == 2 and r"\Gamma" in fig.axes[0].get_xlabel() and "(keV)" in fig.axes[0].get_xlabel() and any(r"\Gamma_{2}" in t for t in texts(fig))
    n, edges, _ = next(p for p in fig.axes[0].patches if p.get_label() == "posterior").get_data()
    assert (n * np.diff(edges)).sum() == pytest.approx(1, abs=0.01)


def test_median_and_interval_are_those_of_the_table():
    i, fig, _ = post((1,), {"unit": "eV", "interval": 0.95})
    r = chain_stats.summary(i.chain, i.params, i.burn, "size")[1]
    a = fig.axes[0]
    mid = next(ln for ln in a.lines if ln.get_label() == "median")
    assert mid.get_xdata()[0] == pytest.approx(r["median"])
    band = next(c for c in a.collections if c.get_label() == "95 %")
    x = band.get_paths()[0].vertices[:, 0]
    assert (x.min(), x.max()) == (pytest.approx(r["lo95"], rel=1e-3), pytest.approx(r["hi95"], rel=1e-3))


def test_smooth_curve():
    from arviz_stats.base import array_stats as A
    i, fig, _ = post((0,), {"shape": "curve", "unit": "eV"})
    ln = next(ln for ln in fig.axes[0].lines if ln.get_label() == "posterior")
    g, d, _ = A.kde(i.x[:, :, 0].ravel())
    assert np.allclose(np.interp(5e4, ln.get_xdata(), ln.get_ydata()), np.interp(5e4, g, d), rtol=0.02)


def test_a_folded_prior_and_no_size_below_zero():
    from scipy.stats import norm
    i, fig, _ = post((0,), {"shape": "curve", "unit": "eV", "prior": True}, mean=1.0, priors={0: (0.5, 1.0)}, signs="size")
    a = fig.axes[0]
    ln = next(ln for ln in a.lines if ln.get_label() == "prior")
    x, y = ln.get_xdata(), ln.get_ydata()
    assert x.min() >= 0 and np.allclose(y, norm.pdf(x, .5, 1) + norm.pdf(-x, .5, 1)) and a.get_xlim()[0] >= 0
    assert min(ln.get_xdata().min() for ln in a.lines if ln.get_label() == "posterior") >= 0
    _, fig, _ = post((0,), {"prior": True}, priors={})
    assert not [ln for ln in fig.axes[0].lines if ln.get_label() == "prior"]


def test_a_prior_with_signs_is_not_folded():
    from scipy.stats import norm
    _, fig, _ = post((0,), {"unit": "eV", "prior": True}, mean=1.0, priors={0: (0.5, 1.0)}, signs="stored")
    ln = next(ln for ln in fig.axes[0].lines if ln.get_label() == "prior")
    assert np.allclose(ln.get_ydata(), norm.pdf(ln.get_xdata(), .5, 1))


def test_wigner_limit_and_upper_limit():
    _, fig, info = post((0, 1), {"unit": "keV", "wigner": True}, wigner={0: 60e3, 1: 1e9})
    ln = [[ln for ln in a.lines if ln.get_label() == "Wigner limit"] for a in fig.axes]
    assert ln[0][0].get_xdata()[0] == pytest.approx(60) and not ln[1], "far away it would squeeze the posterior"
    assert info["warnings"] == [f"Not drawn, because it is far above the posterior: the Wigner limit of {item().params[1].label}."]
    i = item(mean=1.0)
    i.x[...] = np.abs(np.random.default_rng(0).normal(size=i.x.shape))
    fig, _ = chain_fig.build("posterior", [i], [0], {"unit": "eV"})
    assert any(ln.get_label() == "95 % upper limit" for ln in fig.axes[0].lines) and not any(ln.get_label() == "median" for ln in fig.axes[0].lines)


def test_too_many_parameters_for_a_figure():
    with pytest.raises(ValueError, match="choose at most 24 parameters for one figure"):
        chain_fig.build("posterior", [item(k=25, n=30, w=4, burn=0)], list(range(25)), {})


def test_a_parameter_that_never_changes():
    i = item()
    i.x[..., 0] = 5.0
    for shape in ("hist", "curve"):
        fig, info = chain_fig.build("posterior", [i], [0], {"shape": shape})
        assert len(fig.axes) == 1 and "never changes" in info["warnings"][0]


@pytest.mark.parametrize("title", ["", "A title"])
@pytest.mark.parametrize("view,chosen", [("posterior", [0, 1, 2]), ("trace", [0]), ("likelihood", [])])
def test_the_mark_covers_no_text(view, chosen, title):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    i = item(verdict="Do not use yet", whole=view == "trace")
    for p in i.params:
        p.tex = "19.29 MeV $2^{+}$, " + r"$\alpha_0$, $\ell=1$, $s=2$ and a name that fills the panel"
    fig, _ = chain_fig.build(view, [i], chosen, {"title": title and "A title that is as long as the figure is wide, from side to side", "width_in": 6})
    FigureCanvasAgg(fig).draw()
    box = {t: t.get_window_extent() for t in fig.findobj(lambda a: hasattr(a, "get_text")) if t.get_text() and t.get_visible()}
    mark = next(b for t, b in box.items() if t.get_text() == "not converged")
    assert not [t.get_text() for t, b in box.items() if t.get_text() != "not converged" and b.overlaps(mark)]


# ------------------------------------------------------------------ correlations
def tied(k=4, n=1500, w=20, **more):
    """Parameters 0 and 2 go against each other; 1 and 3 are free."""
    i = item(k=k, n=n, w=w, burn=0, **more)
    i.x[..., 2] = 1e5 - i.x[..., 0] + 0.1 * (i.x[..., 2] - 5e4)
    return i


def test_matrix_and_the_place_of_its_cells():
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    i = tied()
    _, info = chain_fig.draw("matrix", [i], [], {"order": "file"}, "png", 100)
    c = info["cells"]
    assert [(q["a"], q["b"]) for q in c] == [(a, b) for a in range(4) for b in range(4)]
    assert all(c[4 * r + s]["x"] + c[4 * r + s]["w"] == pytest.approx(c[4 * r + s + 1]["x"]) for r in range(4) for s in range(3))
    assert all(c[4 * r + s]["y"] + c[4 * r + s]["h"] == pytest.approx(c[4 * r + s + 4]["y"]) for r in range(3) for s in range(4))
    png = chain_fig.draw("matrix", [i], [], {"order": "file"}, "png", 100)[0]
    import io as _io
    import matplotlib.image as mi
    img = mi.imread(_io.BytesIO(png))
    at = lambda q: img[int(q["y"] + 0.15 * q["h"]), int(q["x"] + 0.5 * q["w"]), :3]
    strong, none = c[4 * 2 + 0], c[4 * 1 + 3]
    assert at(strong)[2] > at(strong)[0] + 0.3, "r close to -1 is blue"
    assert at(none).min() > 0.9, "r close to 0 is white"
    assert info["width_px"] == img.shape[1] and info["height_px"] == img.shape[0]


def test_the_order_of_the_matrix():
    i = tied()
    _, info = chain_fig.draw("matrix", [i], [], {"order": "strongest"})
    assert {q["a"] for q in info["cells"][:8]} == {0, 2} and info["cells"][0]["a"] == info["cells"][0]["b"]
    _, info = chain_fig.draw("matrix", [i], [3, 0], {"order": "file"})
    assert [(q["a"], q["b"]) for q in info["cells"]] == [(3, 3), (3, 0), (0, 3), (0, 0)], "only those chosen"


def test_the_covariance_has_numbers_with_units():
    i = tied(k=3)
    fig, info = chain_fig.build("matrix", [i], [], {"how": "covariance", "order": "file", "unit": "keV"})
    m = chain_stats.matrix(i.x, "covariance") * 1e-6
    from azplot.latex import fmt_num
    assert fmt_num(m[0, 0], 3).strip("$") in " ".join(texts(fig)) and "keV" in " ".join(texts(fig))
    many = tied(k=14)
    _, info = chain_fig.build("matrix", [many], [], {"how": "covariance"})
    assert any("CSV" in w for w in info["warnings"])


def test_a_parameter_without_correlation():
    i = tied()
    i.x[..., 1] = 7.0
    _, info = chain_fig.build("matrix", [i], [], {})
    assert info["warnings"] == ["width 1 never changes in these samples, so it has no correlation."]


def test_contours_of_a_pair_hold_their_share():
    from matplotlib.path import Path
    i = tied(n=3000)
    fig, info = chain_fig.build("pair", [i], [0, 2], {"unit": "eV"})
    ax = fig.axes[0]
    pts = np.column_stack([i.x[..., 0].ravel(), i.x[..., 2].ravel()])
    cs_ = next(c for c in ax.collections if type(c).__name__.endswith("ContourSet") and not c.filled)
    held = []
    for path in cs_.get_paths():
        inside = np.zeros(len(pts), bool)
        for poly in path.to_polygons(closed_only=False):
            inside ^= Path(poly).contains_points(pts)
        held.append(inside.mean())
    assert sorted(held) == [pytest.approx(0.68, abs=0.01), pytest.approx(0.95, abs=0.01)]
    r = chain_stats.matrix(i.x[:, :, [0, 2]], "correlation")[0, 1]
    assert any(f"{r:.2f}".replace("-", "−") in t.replace("-", "−") for t in texts(fig))
    for wrong in ([0], [0, 1, 2]):
        with pytest.raises(ValueError, match="choose two parameters"):
            chain_fig.build("pair", [i], wrong, {})


def test_a_pair_with_a_parameter_that_never_changes():
    i = tied()
    i.x[..., 1] = 7.0
    _, info = chain_fig.build("pair", [i], [0, 1], {})
    assert "never changes" in info["warnings"][0]
    chain_fig.build("corner", [i], [0, 1, 2], {})


def test_corner():
    i = item(k=9, n=200, w=20, burn=0)
    fig, info = chain_fig.build("corner", [i], [0, 1, 2], {})
    assert len(fig.axes) == 6
    with pytest.raises(ValueError, match="choose at most 8 parameters for a corner plot"):
        chain_fig.build("corner", [i], list(range(9)), {})


@pytest.mark.parametrize("width", [5, 9])
@pytest.mark.parametrize("view,chosen,opts", [("matrix", [], {}), ("matrix", [], {"how": "covariance"}), ("matrix", [0, 1], {}), ("pair", [0, 1], {}), ("corner", [0, 1, 2], {}),
                                              ("corner", [0, 1], {}), ("posterior", [0, 1, 2], {}), ("trace", [0], {})])
def test_no_text_is_cut_off(view, chosen, opts, width):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    i = item(k=9, n=200, w=20, burn=0)
    for p in i.params:
        p.label, p.tex = "19.29 MeV 2+, a0, ℓ = 1, s = 2", r"19.29 MeV $2^{+}$, $\alpha_0$, $\ell=1$, $s=2$"
    fig, _ = chain_fig.build(view, [i], chosen, {**opts, "width_in": width})
    FigureCanvasAgg(fig).draw()
    w, h, r = fig.bbox.width, fig.bbox.height, fig.canvas.get_renderer()
    boxes = [(a.get_ylabel() or a.get_title(loc="left"), a.get_tightbbox(r)) for a in fig.axes]           # with the names of its ticks, but only those drawn
    boxes += [(t.get_text(), t.get_window_extent(r)) for a in fig.axes for t in a.texts] + [("legend", g.get_window_extent(r)) for g in fig.legends]
    assert not [(t, b.bounds) for t, b in boxes if b.x0 < -1 or b.y0 < -1 or b.x1 > w + 1 or b.y1 > h + 1]


# ------------------------------------------------------------------ comparisons
def two(**more):
    a = item(verdict="Do not use yet", seed=1)
    b = item(k=2, seed=2, mean=5.2e4)
    b.label, b.extra["match"] = "chain B", {0: 1}
    return [a, b]


def test_two_chains_on_top_of_each_other():
    from azplot.style import CB_PALETTE
    fig, info = chain_fig.build("compare", two(), [0, 2], {"unit": "keV"})
    assert len(fig.axes) == 2
    first, second = [[p.get_label() for p in a.patches] for a in fig.axes]
    assert first == ["chain A (not converged)", "chain B"] and second == ["chain A (not converged)"], "width 2 is not in chain B"
    said = [t.get_text() for t in fig.legends[0].get_texts()]
    assert said == ["chain A (not converged)", "chain B"] and "not converged" not in texts(fig), "the legend says which chain"
    n, edges, _ = fig.axes[0].patches[1].get_data()
    assert (n * np.diff(edges)).sum() == pytest.approx(1, abs=0.01)
    colours = [p.get_facecolor()[:3] for p in fig.axes[0].patches]
    assert colours[0] != colours[1]
    fig, _ = chain_fig.build("compare", two(), [0], {"shape": "curve", "mark": False})
    assert [t.get_text() for t in fig.legends[0].get_texts()] == ["chain A", "chain B"]


def test_compare_draws_the_fit_and_takes_six_chains():
    a, b = two()
    a.extra["fit"] = {0: (5.1e4, 1e3)}
    fig, _ = chain_fig.build("compare", [a, b], [0], {"unit": "keV", "fit": True})
    ln = next(ln for ln in fig.axes[0].lines if ln.get_label() == "normal fit")
    assert ln.get_xdata()[0] == pytest.approx(51)
    with pytest.raises(ValueError, match="at most 6 chains"):
        chain_fig.build("compare", [a] * 7, [0], {})


def test_the_fit_in_a_posterior():
    _, fig, info = post((0, 1, 2), {"unit": "keV", "fit": True}, fit={0: (5.1e4, 1e3), 1: (5.1e4, 9e4), 2: (9e6, None)})
    ln = [[ln for ln in a.lines if ln.get_label() == "normal fit"] for a in fig.axes]
    assert ln[0][0].get_xdata()[0] == pytest.approx(51) and ln[1] and not ln[2]
    band = [[c for c in a.patches if c.get_label() == "error of the fit"] for a in fig.axes]
    assert (band[0][0].get_x(), band[0][0].get_width()) == (pytest.approx(50), pytest.approx(2)) and not band[1], "an error larger than the value means nothing"
    assert info["warnings"] == [f"Not drawn, because it is far from the posterior: the fit's value of {item().params[2].label}."]
    _, fig, _ = post((0,), {"unit": "keV"}, fit={0: (5.1e4, 1e3)})
    assert not [ln for ln in fig.axes[0].lines if ln.get_label() == "normal fit"]


def test_the_letters_are_as_large_as_those_of_the_spectrum():
    """The two tabs open with the same sizes for the numbers and for the titles of the axes."""
    from azplot import scheme
    assert {k: chain_fig.DEFAULT[k] for k in ("tick_size", "label_size")} == {k: scheme.DEFAULT[k] for k in ("tick_size", "label_size")}
