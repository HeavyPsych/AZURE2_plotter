"""User text: the LaTeX forms people type, in both renderers, and text that must stay as typed."""
import glob
import json

import pytest

from azplot import plotly_fig as pf
from azplot import render
from azplot.tex import tex_source
from tests.conftest import P11B_DECK, P11B_RUN

SUP11 = "<sup>11</sup>"


@pytest.mark.parametrize("typed, html", [
    # without dollar signs
    (r"^{11}B(p,\alpha_0)^{8}Be", SUP11 + "B(p,α<sub>0</sub>)<sup>8</sup>Be"),
    ("^11B(p,p)", SUP11 + "B(p,p)"),
    (r"\alpha_0 channel", "α<sub>0</sub> channel"),
    ("S-factor in 10^6 MeV b", "S-factor in 10<sup>6</sup> MeV b"),
    ("10^-3 b", "10<sup>-3</sup> b"),
    ("E_x of p_0", "E<sub>x</sub> of p<sub>0</sub>"),
    (r"E_{c.m.} = 1.5 MeV", "E<sub>c.m.</sub> = 1.5 MeV"),
    (r"\frac{d\sigma}{d\Omega} at 150\degree", "dσ/dΩ at 150°"),
    (r"\left( \alpha + \beta \right)", "( α + β )"),
    (r"\textbf{Fit of 2024}, 3 levels", "<b>Fit of 2024</b>, 3 levels"),
    ("2^+", "2<sup>+</sup>"),
    ("1/2^- and 2^+_1", "1/2<sup>-</sup> and 2<sup>+</sup><sub>1</sub>"),
    (r"J^\pi=2^+", "J<sup>π</sup> = 2<sup>+</sup>"),
    (r"1 \le E \ge 2", "1  ≤  E  ≥  2"),
    (r"\texttt{abc}", "abc"),
    # other ways to mark mathematics
    (r"\(E_x\) in MeV", "<i>E</i><sub><i>x</i></sub> in MeV"),
    (r"$$E_x$$", "<i>E</i><sub><i>x</i></sub>"),
    (r"\ce{^11B(p,\gamma)^12C}", SUP11 + "B(p,γ)<sup>12</sup>C"),
    # LaTeX text commands inside the dollars
    (r"$\textbf{Fit A}$", "<b>Fit A</b>"),
    (r"$\bm{\sigma}$", "<b>σ</b>"),
    (r"$\theta_{\rm c.m.}$", "θ<sub>c.m.</sub>"),
    (r"$^{11}{\rm B} + p$", SUP11 + "B+<i>p</i>"),
    (r"$a \le b$", "<i>a</i> ≤ <i>b</i>"),
    # dollars in one place, TeX without them in another
    (r"$^{11}$B(p,\alpha_0)", SUP11 + "B(p,α<sub>0</sub>)"),
])
def test_latex_people_type(typed, html):
    w = []
    out = render._tex(typed, w, "title")
    assert "$" in out and w == [], (out, w)                   # mathtext reads it
    got = pf.tex_to_plotly(typed, w)
    assert got == html and w == []


@pytest.mark.parametrize("text", [
    "", "Data", "p11B_run1_gamma_only", "b1pg0e_no4152.dat", "a_b.dat", "7Li(3He,p0)9Be_author.dat 115°", "a & b < c",
    r"cost \$5", "$x", "50 % ^ up", r"$E_\mathrm{x}$ (MeV)", r"$\alpha$ and $\beta$", "two\nlines", None, "auto",
])
def test_other_text_stays_as_typed(text):
    assert tex_source(text) == text


def test_escaped_characters_are_the_characters():
    assert tex_source(r"E\_x at 50\%") == "E_x at 50%"
    assert pf.tex_to_plotly(r"p\_0 and \alpha\_0") == "p_0 and α_0"


def test_labels_of_the_runs_and_of_saved_layouts_stay_as_they_were(p11b):
    texts = [s["label"] for s in p11b.segments()[0]] + [s["source"] for s in p11b.segments()[0] if s.get("source")]

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str) and "/" not in v:
            texts.append(v)
    for f in glob.glob("layouts/*.json"):
        walk(json.load(open(f, encoding="utf-8"))["panels"])
    assert len(texts) > 50 and [t for t in texts if tex_source(t) != t] == []


def test_wrong_latex_is_shown_as_typed_with_a_warning():
    for typed in (r"\foo of ^{11}B", r"^{11B", r"$\foo$"):
        w = []
        out = render._tex(typed, w, "title")
        assert out == typed.replace("$", r"\$") and len(w) == 1 and "title" in w[0] and "not valid TeX" in w[0]
        w = []
        pf.tex_to_plotly(typed, w, "title")
        assert len(w) == 1 and "title" in w[0], typed


# ------------------------------------------------------------------ the title's switch
def _layout(title, **kw):
    ser = [{"run": "r1", "segment": 1, "kind": k} for k in ("data", "fit")]
    return {"runs": {"r1": {"output_dir": P11B_RUN, "deck": P11B_DECK, "label": "x"}},
            "figure": {"width_in": 5, "height_in": 4}, "panels": [dict(row=0, col=0, series=ser, title=title, **kw)]}


def _titles(lay, run):
    get = {"r1": run}.get
    with render._Style(lay):
        fig, meta = render.build_figure(json.loads(json.dumps(lay)), get)
        mpl = [a["ax"].get_title() for a in meta["axes"] if a["role"] == "main"]
    f, m = pf.build_plotly(json.loads(json.dumps(lay)), get)
    assert meta["warnings"] == m["warnings"] == []
    return mpl[0], [a["text"] for a in json.loads(pf.to_json(f))["layout"].get("annotations", [])]


@pytest.mark.parametrize("view", ["2d", "heatmap", "surface"])
def test_title_can_be_hidden_and_keeps_its_text(p11b, view):
    typed = r"^{11}B(p,\alpha_0)^{8}Be"
    want = SUP11 + "B(p,α<sub>0</sub>)<sup>8</sup>Be"
    kw = {} if view == "2d" else {"view": view}
    if view != "2d":
        kw["channel"] = {"run": "r1"}
    lay = _layout(typed, **kw)
    get = {"r1": p11b}.get

    def plotly(L):
        f, _ = pf.build_plotly(json.loads(json.dumps(L)), get)
        return json.loads(pf.to_json(f))
    assert want in [a["text"] for a in plotly(lay)["layout"]["annotations"]]
    hidden = _layout(typed, title_show=False, **kw)
    assert plotly(hidden) == plotly(_layout("", **kw))          # the room above the panel goes too
    assert render.render(hidden, get, "png", dpi=40)[0] == render.render(_layout("", **kw), get, "png", dpi=40)[0]
    assert render.normalize(hidden)["panels"][0]["title"] == typed
    if view == "2d":
        assert _titles(lay, p11b)[0] == tex_source(typed) and _titles(hidden, p11b) == ("", _titles(_layout(""), p11b)[1])
