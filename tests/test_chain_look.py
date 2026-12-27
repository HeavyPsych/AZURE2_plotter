"""What can be changed about the figures of the MCMC tab. Every setting is read back from the figure that was drawn."""
import functools
import json

import matplotlib.colors as mc
import numpy as np
import pytest
from matplotlib.text import Text

from azplot import chain_fig, chain_look
from tests.test_chain_fig import item, texts, two

PRIORS, WIGNER, FIT = {0: (5e4, 6e3)}, {0: 5.6e4}, {0: (5.1e4, 1e3)}
ALL = dict(prior=True, wigner=True, fit=True)


def items(view):
    if view in ("trace", "likelihood"):
        return [item(whole=True)], [0]
    if view == "posterior":
        return [item(priors=PRIORS, wigner=WIGNER, fit=FIT)], [0]
    if view == "compare":
        a = two()
        a[0].extra["fit"] = FIT
        return a + [item(seed=s, match={0: 0}) for s in (4, 5, 6, 7)], [0]
    return [item()], {"matrix": [], "pair": [0, 1], "corner": [0, 1, 2]}[view]


def at_zero():
    """Samples that reach zero: they get an upper limit in place of the interval."""
    i = item()
    i.x[...] = np.abs(np.random.default_rng(0).normal(size=i.x.shape))
    return [i], [0]


def png(view, opts, few=False):
    return _png(view, json.dumps(opts), few)


@functools.lru_cache(None)
def _png(view, opts, few):
    return chain_fig.draw(view, *(at_zero() if few else items(view)), {"width_in": 5, **ALL, **json.loads(opts)}, "png", 40)[0]


def fig(view, opts=None, extra=None):
    return chain_fig.build(view, *(extra or items(view)), {**ALL, **(opts or {})})


CHANGES = {"color": "#ff00ff", "lw": 4.3, "ls": ":", "alpha": 0.9, "show": False}
PARTS = [(k, v, what) for k, p in chain_look.PARTS.items() for v in p["views"] for what in ("color", "lw", "ls", "alpha", "show") if what in p]


# ------------------------------------------------------------------ the list
@pytest.mark.parametrize("key,view,what", PARTS)
def test_everything_in_the_panel_changes_the_figure(key, view, what):
    more = {"shape": "curve"} if what == "lw" and key in ("posterior", "compared") else {}
    switch = chain_look.PARTS[key].get("switch")
    changed = {switch: False} if what == "show" and switch else {"parts": {key: {what: CHANGES[what]}}}
    assert png(view, {**more, **changed}, key == "upper") != png(view, more, key == "upper")


def test_the_list_can_be_sent_to_the_page():
    d = json.loads(json.dumps(chain_look.for_page()))
    assert set(d["parts"]) == set(chain_look.PARTS) and all(mc.is_color_like(p["color"]) and p["color"].startswith("#") for p in d["parts"].values() if p.get("color"))
    assert [k for k, p in d["parts"].items() if "color" in p and p["color"] is None] == ["density"]
    assert [s["name"] for s in d["ready"]][0] == "Standard" and d["ready"][0]["look"] == {}


# ------------------------------------------------------------------ settings that come in
@pytest.mark.parametrize("bad", [None, 3, "x", [], {"median": 3}, {"median": {"color": "red"}}, {"median": {"color": "#12345"}}, {"median": {"color": ["#123456"]}},
                                 {"median": {"lw": "thick"}}, {"median": {"lw": float("nan")}}, {"median": {"lw": True}}, {"median": {"ls": "wavy"}}, {"median": {"ls": ["-"]}},
                                 {"median": {"alpha": 0.5}}, {"nothing": {"color": "#123456"}}, {"positive": {"show": False}}])
def test_parts_that_make_no_sense_are_left_out(bad):
    assert chain_look.options({"parts": bad})["parts"] == {}


def test_numbers_are_kept_within_their_limits():
    assert chain_look.options({"parts": {"median": {"lw": 1e6}}})["parts"] == {"median": {"lw": 20}}
    assert chain_look.options({"parts": {"band": {"alpha": -3}}})["parts"] == {"band": {"alpha": 0}}
    o = chain_look.options({"grid_lw": 99, "legend_cols": 99, "name_size": 1, "grid_color": "blue", "legend_place": "moon", "grid": "yes"})
    assert (o["grid_lw"], o["legend_cols"], o["name_size"], o["grid_color"], o["legend_place"], o["grid"]) == (10, 12, 4, chain_look.DEFAULT["grid_color"], "auto", True)


@pytest.mark.parametrize("opts", [dict(texts=3), dict(texts={"median": 3}), dict(texts={"moon": "x"}), dict(axes=[1]), dict(axes={"0": 3}), dict(axes={"0": {"range": 5}}),
                                  dict(axes={"0": {"range": [None, None]}}), dict(axes={"0": {"range": ["a", 1]}}), dict(axes={"0": {"range": [float("inf"), 1]}}), dict(axes={"0": {"label": None}})])
def test_texts_and_axes_that_make_no_sense_are_left_out(opts):
    o = chain_look.options(opts)
    assert o["texts"] == {} and o["axes"] == {}


# ------------------------------------------------------------------ text sizes
def test_the_sizes_of_the_names_and_of_the_title():
    f, _ = fig("posterior", {"title": "All", "name_size": 9, "title_size": 25})
    assert f._suptitle.get_fontsize() == 25 and f.axes[0].get_title(loc="left") and f.axes[0]._left_title.get_fontsize() == 9
    f, _ = fig("posterior", {"title": "All"})
    assert f._suptitle.get_fontsize() == 18 and f.axes[0]._left_title.get_fontsize() == 12
    f, _ = fig("pair", {"name_size": 9})
    assert f.axes[0].xaxis.label.get_fontsize() == 9


# ------------------------------------------------------------------ grid, legend, small texts
@pytest.mark.parametrize("view", ["trace", "likelihood", "posterior", "compare", "pair", "corner"])
def test_grid(view):
    f, _ = fig(view, {"grid": True, "grid_color": "#ff0000", "grid_style": "--", "grid_lw": 2.5})
    line = f.axes[0].xaxis.get_gridlines()[0]
    assert line.get_visible() and mc.to_hex(line.get_color()) == "#ff0000" and line.get_linestyle() == "--" and line.get_linewidth() == 2.5
    assert png(view, {"grid": True, "grid_color": "#ff0000"}) != png(view, {})


def legend(f):
    from matplotlib.legend import Legend
    return f.findobj(Legend)


@pytest.mark.parametrize("view", ["likelihood", "posterior", "compare"])
def test_legend(view):
    assert len(legend(fig(view)[0])) == 1 and not legend(fig(view, {"legend": False})[0])
    pics = {p: png(view, {"legend_place": p}) for p in ("below", "above", "right", "inside")}
    assert len(set(pics.values())) == 4
    assert legend(fig(view, {"legend_frame": "on"})[0])[0].get_frame_on() and not legend(fig(view, {"legend_frame": "off"})[0])[0].get_frame_on()
    assert legend(fig(view, {"legend_cols": 1})[0])[0]._ncols == 1


def test_hidden_things_leave_the_legend_too():
    f, _ = fig("posterior", {"parts": {"median": {"show": False}, "interval": {"show": False}}, "fit": False})
    assert [t.get_text() for t in legend(f)[0].get_texts()] == ["posterior", "prior", "Wigner limit"]


def test_small_texts():
    assert any("Accepted moves" in t for t in texts(fig("trace")[0])) and not any("Accepted moves" in t for t in texts(fig("trace", {"notes": False})[0]))
    assert any("rank" in t for t in texts(fig("pair")[0])) and not any("rank" in t for t in texts(fig("pair", {"notes": False})[0]))
    assert fig("posterior")[0].axes[0].get_title(loc="left") and not fig("posterior", {"names": False})[0].axes[0].get_title(loc="left")


@pytest.mark.parametrize("view", list(chain_fig.VIEWS))
@pytest.mark.parametrize("shape", ["hist", "curve"])
def test_with_everything_hidden_there_is_still_a_figure(view, shape):
    hidden = {k: {"show": False} for k, p in chain_look.PARTS.items() if "show" in p}
    assert png(view, {**dict.fromkeys(ALL, False), "parts": hidden, "legend": False, "names": False, "notes": False, "shape": shape}).startswith(b"\x89PNG")


# ------------------------------------------------------------------ own texts
def test_own_legend_entries():
    f, info = fig("posterior", {"texts": {"median": r"$\tilde{x}$", "posterior": "samples"}})
    got = [t.get_text() for t in legend(f)[0].get_texts()]
    assert r"$\tilde{x}$" in got and "samples" in got and "posterior" not in got and info["warnings"] == []


def test_two_entries_with_the_same_text_are_both_there():
    f, _ = fig("posterior", {"texts": {"median": "line", "prior": "line"}})
    assert [t.get_text() for t in legend(f)[0].get_texts()].count("line") == 2


@pytest.mark.parametrize("opts", [{"title": r"$\nothing$"}, {"texts": {"median": r"$\frac{1$"}}, {"axes": {"0": {"label": r"$\nothing$"}}}])
def test_broken_latex_is_shown_as_it_was_typed(opts):
    data, info = chain_fig.draw("posterior", *items("posterior"), opts)
    assert data.startswith(b"\x89PNG") and len(info["warnings"]) == 1 and "not valid TeX" in info["warnings"][0]


# ------------------------------------------------------------------ axes
@pytest.mark.parametrize("view,way", [("trace", "y"), ("posterior", "x"), ("compare", "x"), ("pair", "x"), ("corner", "x")])
def test_limits_and_title_of_a_parameter(view, way):
    """Limits come in the unit of the samples (eV) and are drawn in the unit shown."""
    for unit, k in (("keV", 1e-3), ("MeV", 1e-6)):
        f, info = fig(view, {"unit": unit, "axes": {"0": {"range": [4.4e4, 5.4e4], "label": "width of it"}}})
        ax = f.axes[0] if view != "corner" else next(a for a in f.axes if a.get_xlabel().startswith("1:"))
        assert (ax.get_ylim() if way == "y" else ax.get_xlim()) == pytest.approx((4.4e4 * k, 5.4e4 * k))
        assert "width of it" in (ax.get_ylabel() if way == "y" else ax.get_xlabel())
        a = next(a for a in info["axes"] if a["key"] == "0")
        assert a["unit"] == unit and a["factor"] == pytest.approx(k) and a["lo"] < a["hi"] and r"\Gamma" in a["text"] and a["name"] == "width 0"


def test_the_automatic_limits_are_told_even_with_own_ones():
    auto = next(a for a in fig("posterior")[1]["axes"] if a["key"] == "0")
    own = next(a for a in fig("posterior", {"axes": {"0": {"range": [1, 9e9]}}})[1]["axes"] if a["key"] == "0")
    assert (auto["lo"], auto["hi"]) == (own["lo"], own["hi"])


def test_one_end_only():
    f, _ = fig("posterior", {"axes": {"0": {"range": [None, 5e4]}}})
    g, _ = fig("posterior")
    assert f.axes[0].get_xlim()[1] == pytest.approx(50) and f.axes[0].get_xlim()[0] == pytest.approx(g.axes[0].get_xlim()[0])


def test_limits_the_wrong_way_round_are_not_used():
    f, info = fig("posterior", {"axes": {"0": {"range": [6e4, 5e4]}}})
    assert f.axes[0].get_xlim() == fig("posterior")[0].axes[0].get_xlim()
    assert len(info["warnings"]) == 1 and "width 0" in info["warnings"][0] and "not used" in info["warnings"][0]
    f, info = fig("posterior", {"axes": {"0": {"range": [None, 1.0]}}})              # below where the axis starts by itself
    assert len(info["warnings"]) == 1 and f.axes[0].get_xlim()[0] < f.axes[0].get_xlim()[1]


@pytest.mark.parametrize("view", ["trace", "posterior", "compare", "pair", "corner"])
def test_limits_without_any_sample(view):
    data, info = chain_fig.draw(view, *items(view), {"axes": {"0": {"range": [9e6, 9.1e6]}}})
    assert data.startswith(b"\x89PNG") and any("no sample" in w for w in info["warnings"])


def test_the_bins_follow_the_limits():
    """Zoomed in, a histogram keeps its number of bars and its height is still the share of all samples."""
    f, _ = fig("posterior", {"unit": "eV", "bins": 40, "axes": {"0": {"range": [4.8e4, 5.2e4]}}, "prior": False, "wigner": False, "fit": False})
    from matplotlib.patches import StepPatch
    values, edges, _ = f.axes[0].findobj(StepPatch)[0].get_data()
    assert len(values) == 40 and edges[0] == pytest.approx(4.8e4) and edges[-1] == pytest.approx(5.2e4)
    x = items("posterior")[0][0].x[:, :, 0]
    assert (values * np.diff(edges)).sum() == pytest.approx(((x >= 4.8e4) & (x <= 5.2e4)).mean(), rel=0.01)


def test_steps_and_the_vertical_axis_of_the_likelihood():
    f, info = fig("likelihood", {"axes": {"step": {"range": [100, 300], "label": "iteration"}, "ll": {"range": [-55, -49]}}})
    ax, side = f.axes[:2]
    assert ax.get_xlim() == (100, 300) and ax.get_ylim() == (-55, -49) and side.get_ylim() == (-55, -49) and ax.get_xlabel() == "iteration"
    assert [a["key"] for a in info["axes"]] == ["step", "ll", "spread"]
    f, _ = fig("trace", {"axes": {"step": {"range": [100, 300]}}})
    assert f.axes[0].get_xlim() == (100, 300)


def test_the_title_of_the_colour_bar():
    f, info = fig("matrix", {"axes": {"bar": {"label": "how alike"}}})
    assert "how alike" in [a.get_ylabel() for a in f.axes] and [a["key"] for a in info["axes"]] == ["bar"]


# ------------------------------------------------------------------ colours that depend on others
def test_numbers_can_be_read_on_every_colour():
    for dark, light in (("#000000", "#ffffff"), ("#ffff00", "#000080")):
        f, _ = fig("matrix", {"parts": {"positive": {"color": dark}, "negative": {"color": light}, "zero": {"color": "#808080"}}}, ([item(k=4)], []))
        cells = [t for t in f.axes[0].texts if t.get_text() == "1.00"]
        assert cells and all((mc.to_hex(t.get_color()) == "#ffffff") == (dark == "#000000") for t in cells)


def test_the_colours_of_the_chains():
    o = chain_fig.options({"parts": {"chain2": {"color": "#123456"}}})
    assert chain_fig.chain_colors(o) == [chain_fig.COLORS[0], "#123456", *chain_fig.COLORS[2:]]


# ------------------------------------------------------------------ styles
def test_ready_styles_are_made_of_known_settings():
    for s in chain_look.for_page()["ready"]:
        assert chain_look.look_of(s["look"]) == s["look"], s["name"]
        for view in chain_fig.VIEWS:
            assert png(view, s["look"]).startswith(b"\x89PNG")


def test_a_style_is_the_look_only():
    got = chain_look.look_of({"parts": {"median": {"color": "#112233"}, "x": 1}, "grid": True, "label_size": 20, "title": "T", "width_in": 5, "texts": {"median": "a"},
                              "axes": {"0": {"label": "b"}}, "mark": False, "unit": "keV", "how": "rank", "prior": True, "tick_size": None})
    assert got == {"parts": {"median": {"color": "#112233"}}, "grid": True, "label_size": 20, "prior": True}


def test_greyscale_is_grey():
    grey = next(s["look"] for s in chain_look.for_page()["ready"] if s["name"].startswith("Grey"))
    from matplotlib.image import imread
    import io
    for view in chain_fig.VIEWS:
        a = imread(io.BytesIO(png(view, {**grey, "mark": False})))[..., :3]
        assert np.ptp(a, axis=2).max() < 0.02, view


def test_two_chains_with_the_same_name_are_both_in_the_legend():
    f, _ = fig("compare", {"fit": False}, ([item(), item(seed=3, match={0: 0})], [0]))
    assert [t.get_text() for t in legend(f)[0].get_texts()] == ["chain A", "chain A"]


@pytest.mark.parametrize("view", ["likelihood", "posterior", "compare"])
@pytest.mark.parametrize("place", ["above", "right", "below"])
@pytest.mark.parametrize("title", ["", "A title"])
def test_the_legend_covers_nothing(view, place, title):
    """Nor do the title and the mark "not converged", wherever the legend is."""
    its, chosen = items(view)
    its[0].verdict = "Do not use yet"
    o = {"legend_place": place, "title": title, "legend_frame": "on"}
    with chain_fig._look(chain_fig.options(o)):
        f, _ = chain_fig._build(view, its, chosen, chain_fig.options({**ALL, **o}))
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        c = FigureCanvasAgg(f)
        c.draw()
        r = c.get_renderer()
        box = {"legend": legend(f)[0].get_window_extent(r), **{f"axes {k}": a.get_tightbbox(r) for k, a in enumerate(f.axes)},
               **{t.get_text(): t.get_window_extent(r) for t in [f._suptitle, *f.texts] if t is not None and t.get_text()}}
    w, h = f.bbox.size
    assert all(b.x0 >= -1 and b.y0 >= -1 and b.x1 <= w + 1 and b.y1 <= h + 1 for b in box.values())
    keys = list(box)
    over = [(a, b) for i, a in enumerate(keys) for b in keys[i + 1:] if box[a].x0 < box[b].x1 - 1 and box[b].x0 < box[a].x1 - 1 and box[a].y0 < box[b].y1 - 1 and box[b].y0 < box[a].y1 - 1]
    assert not over
