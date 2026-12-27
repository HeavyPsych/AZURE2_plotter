"""Renderer: formats, preview geometry, frames, resonance positions, residuals, CLI equality."""
import io
import json
import os

import numpy as np
import pytest
from PIL import Image

from azplot import render
from azplot.export import export_layout
from tests.conftest import P11B_DECK, P11B_RUN, local


def _layout(p11b, n=6, **panel_extra):
    segs, _ = p11b.segments()
    p0 = [s for s in segs if s["channel"] == "p0"][:n]
    panels = []
    for k, s in enumerate(p0):
        q = {"row": k // 3, "col": k % 3, "x_bottom": "Ex", "x_top": "Elab",
             "series": [{"run": "r1", "segment": s["order"], "kind": "data", "label": "Data"},
                        {"run": "r1", "segment": s["order"], "kind": "fit", "label": "Fit"}]}
        q.update(panel_extra)
        panels.append(q)
    rows = (len(panels) + 2) // 3
    return {"runs": {"r1": {"output_dir": P11B_RUN, "deck": P11B_DECK, "label": "grad fit"}},
            "figure": {"width_in": 14, "height_in": 4.75 * rows, "rows": rows, "cols": 3, "sharey": "all",
                       "legend": {"mode": "figure"}},
            "panels": panels}


def test_formats_and_preview_geometry(p11b):
    lay = _layout(p11b)
    get = {"r1": p11b}.get
    png, info = render.render(lay, get, "png", dpi=60, with_axes=True)
    im = Image.open(io.BytesIO(png))
    assert im.size == (int(14 * 60), int(9.5 * 60)) == (info["width_px"], info["height_px"])
    assert len(info["axes"]) == 6 and info["warnings"] == []
    for a in info["axes"]:
        x0, y0, x1, y1 = a["bbox"]
        assert 0 <= x0 < x1 <= im.size[0] and 0 <= y0 < y1 <= im.size[1]
    pdf, _ = render.render(lay, get, "pdf")
    svg, _ = render.render(lay, get, "svg")
    assert pdf[:5] == b"%PDF-" and b"<svg" in svg[:400]


def test_s_factor_override_uses_s_columns(p11b):
    lay = _layout(p11b, n=1)
    with render._Style(lay):
        fig, meta = render.build_figure(lay, {"r1": p11b}.get, quantity_override="S")
        ax = meta["axes"][0]["ax"]
        line = [l for l in ax.get_lines() if l.get_linestyle() == "-"][0]
        b, _ = p11b.block(lay["panels"][0]["series"][0]["segment"])
        np.testing.assert_allclose(np.sort(line.get_ydata()), np.sort(b[:, 4]))   # MeV b, factor 1
        assert "S-factor" in ax.get_ylabel()


def test_resonance_line_positions_in_lab_frame(p11b):
    lay = _layout(p11b, n=1, x_bottom="Elab", x_top=None, resonances={"show": True, "levels": "in_range"})
    with render._Style(lay):
        fig, meta = render.build_figure(lay, {"r1": p11b}.get)
        ax = meta["axes"][0]["ax"]
        kin = meta["axes"][0]["kin"]
        xs = sorted(l.get_xdata()[0] for l in ax.get_lines() if l.get_linestyle() == "--")
    x0, x1 = ax.get_xlim()
    expect = sorted((lev["E"] - 15.9572) * (1.00782 + 11.0093) / 11.0093 for lev in p11b.levels()
                    if x0 <= (lev["E"] - kin.threshold) * kin.lab_factor <= x1)
    assert len(xs) == len(expect) > 0
    np.testing.assert_allclose(xs, expect, rtol=1e-12)


def test_residual_pulls_sum_to_segment_chi2(p11b):
    lay = _layout(p11b, n=1, residual={"show": True, "kind": "pull"})
    lay["panels"][0]["series"][0]["errorbars"] = False
    with render._Style(lay):
        fig, meta = render.build_figure(lay, {"r1": p11b}.get)
        axr = [a["ax"] for a in meta["axes"] if a["role"] == "residual"][0]
        pulls = np.concatenate([l.get_ydata() for l in axr.get_lines() if l.get_marker() not in (None, "None", "")])
    seg = p11b.segments()[0][lay["panels"][0]["series"][0]["segment"] - 1]
    assert np.sum(pulls ** 2) == pytest.approx(seg["chi2"], rel=1e-9)


def test_cli_matches_api_bytes(p11b, tmp_path):
    lay = _layout(p11b, n=3)
    paths, warnings = export_layout(lay, str(tmp_path), "fig", formats=("png",), dpi=72)
    api, _ = render.render(lay, {"r1": p11b}.get, "png", dpi=72)
    assert open(paths[0], "rb").read() == api
    # the sidecar layout rebuilds the same figure
    lay2 = json.load(open(os.path.join(tmp_path, "fig.layout.json"), encoding="utf-8"))
    again, _ = render.render(lay2, {"r1": p11b}.get, "png", dpi=72)
    assert again == api


def test_export_both_and_legend(p11b, tmp_path):
    lay = _layout(p11b, n=3)
    paths, _ = export_layout(lay, str(tmp_path), "g", formats=("pdf",), dpi=100, both=True, legend=True)
    names = sorted(os.path.basename(p) for p in paths)
    assert names == ["g.layout.json", "g_cross_section.pdf", "g_legend.pdf", "g_s_factor.pdf"]


def test_the_legend_is_a_file_in_every_ticked_format(p11b, tmp_path):
    lay = _layout(p11b, n=2)
    for formats, want in ((("pdf", "svg", "html"), {"pdf": b"%PDF", "svg": b"<?xml"}), (("html",), {"png": b"\x89PNG"})):
        out = tmp_path / formats[0]
        export_layout(lay, str(out), "g", formats=formats, dpi=60, legend=True)
        assert {p.suffix[1:]: p.read_bytes()[:len(want.get(p.suffix[1:], b""))] for p in out.glob("g_legend.*")} == want


def test_zip_folder_and_command_line_give_the_same_files(p11b, tmp_path):
    import zipfile
    from fastapi.testclient import TestClient
    import server
    from azplot import export
    lay = _layout(p11b, n=2)
    ask = {"layout": lay, "name": "g", "formats": ["pdf", "svg", "png", "html"], "dpi": 50, "both": True, "legend": True}
    c = TestClient(server.app, raise_server_exceptions=False)
    with zipfile.ZipFile(io.BytesIO(c.post("/api/export", json=ask).content)) as z:
        packed = {n: z.read(n) for n in z.namelist()}
    assert len(packed) == 2 * 4 + 3 + 1
    assert all(packed[f"g_cross_section.{f}"] != packed[f"g_s_factor.{f}"] for f in ask["formats"])
    assert c.post("/api/export/save", json={**ask, "folder": str(tmp_path / "saved")}).status_code == 200
    (tmp_path / "g.json").write_text(json.dumps(lay), encoding="utf-8")
    assert export.main([str(tmp_path / "g.json"), "--formats", "pdf,svg,png,html", "--dpi", "50", "--both", "--legend", "--out", str(tmp_path / "cli")]) == 0
    for folder in ("saved", "cli"):
        assert {p.name: p.read_bytes() for p in (tmp_path / folder).iterdir()} == packed, folder


def test_segment_key_survives_reordering(p11b):
    order = 40
    key = render.segment_key(p11b, order)
    s = {"segment": 1, "segment_key": key}
    assert render.resolve_segment(p11b, s) == order


def test_extrap_and_band_series(li7):
    from azplot.run import Run
    ex = li7.extrap_blocks()
    lay = {"runs": {"m": {}}, "figure": {"rows": 1, "cols": 1},
           "panels": [{"series": [{"run": "m", "kind": "extrap", "test": ex[0]["index"], "label": "extrap"}]}]}
    png, info = render.render(lay, {"m": li7}.get, "png", dpi=50)
    assert info["warnings"] == []
    folder, deck = local("band")
    if not os.path.exists(deck):
        pytest.skip("no project with a band on this computer")
    run = Run(folder, deck)
    lay = {"runs": {"b": {}}, "figure": {"rows": 1, "cols": 1},
           "panels": [{"series": [{"run": "b", "kind": "band", "segment": 1, "label": "band"},
                                  {"run": "b", "kind": "data", "segment": 1, "label": "data"}]}]}
    png, info = render.render(lay, {"b": run}.get, "png", dpi=50)
    assert info["warnings"] == [], info["warnings"]


def test_pdf_and_svg_are_deterministic(p11b):
    lay = _layout(p11b, n=2)
    get = {"r1": p11b}.get
    for fmt in ("pdf", "svg"):
        a, _ = render.render(lay, get, fmt)
        b, _ = render.render(lay, get, fmt)
        assert a == b, fmt
    out = [render.render_legend(lay, get, "pdf") for _ in range(2)]
    a, b = [o[0] if isinstance(o, tuple) else o for o in out]
    assert a[:5] == b"%PDF-" and a == b


def test_s_override_ignores_cross_section_ylim(p11b):
    lay = _layout(p11b, n=1, ylim=[0.0, 50.0])          # sigma limits, in mb/sr
    with render._Style(lay):
        _, m_xs = render.build_figure(lay, {"r1": p11b}.get)
        _, m_s = render.build_figure(lay, {"r1": p11b}.get, quantity_override="S")
    assert tuple(m_xs["axes"][0]["ax"].get_ylim()) == (0.0, 50.0)
    lo, hi = m_s["axes"][0]["ax"].get_ylim()
    b, _ = p11b.block(lay["panels"][0]["series"][0]["segment"])
    assert (lo, hi) != (0.0, 50.0) and hi >= b[:, 4].max()   # autoscaled to the S-factor values


def test_stale_segment_key_warns_and_draws_nothing(p11b):
    lay = _layout(p11b, n=1)
    key = render.segment_key(p11b, 1)
    for s in lay["panels"][0]["series"]:
        s["segment_key"] = dict(key, file="not_in_this_deck.dat")
    with render._Style(lay):
        _, meta = render.build_figure(lay, {"r1": p11b}.get)
    ax = meta["axes"][0]["ax"]
    assert not ax.lines and not ax.collections
    assert any("not_in_this_deck.dat" in w and "not an active segment" in w for w in meta["warnings"])


def test_resonance_list_mode_respects_x_range(p11b):
    import warnings as W
    all_levels = [lev["index"] for lev in p11b.levels()]
    lay = _layout(p11b, n=1, x_bottom="Ex", x_top=None, xlim=[16.5, 17.5],
                  resonances={"show": True, "levels": all_levels, "labels": True})
    lay["figure"]["layout"] = "constrained"
    with W.catch_warnings():
        W.simplefilter("error")                       # a collapsed constrained layout warns
        with render._Style(lay):
            fig, meta = render.build_figure(lay, {"r1": p11b}.get)
            fig.canvas.draw()
    ax = meta["axes"][0]["ax"]
    xs = [l.get_xdata()[0] for l in ax.get_lines() if l.get_linestyle() == "--"]
    assert xs and all(16.5 <= x <= 17.5 for x in xs)
    assert all(16.5 <= t.get_position()[0] <= 17.5 for t in ax.texts if t.get_text())


def test_pulls_keep_points_where_fit_is_zero(p11b):
    class ZeroFit:
        def __getattr__(self, n):
            return getattr(p11b, n)

        def block(self, order, kind="out"):
            b, s = p11b.block(order, kind)
            b = b.copy()
            b[0, 3] = 0.0
            return b, s

    lay = _layout(p11b, n=1, residual={"show": True, "kind": "pull"})
    lay["panels"][0]["series"][0]["errorbars"] = False
    run = ZeroFit()
    with render._Style(lay):
        _, meta = render.build_figure(lay, {"r1": run}.get)
        axr = [a["ax"] for a in meta["axes"] if a["role"] == "residual"][0]
        pulls = np.concatenate([l.get_ydata() for l in axr.get_lines() if l.get_marker() not in (None, "None", "")])
    b, _ = run.block(lay["panels"][0]["series"][0]["segment"])
    assert len(pulls) == int((b[:, 6] > 0).sum())
    assert np.sum(pulls ** 2) == pytest.approx(np.sum(((b[:, 5] - b[:, 3]) / b[:, 6]) ** 2), rel=1e-12)


def test_observable_from_isdiff():
    assert render.observable(1) == "xs_diff" and render.observable(4) == "xs_diff"
    assert render.observable(0) == "xs_int" and render.observable(3) == "xs_int"
    assert render.observable(2) == "phase" and render.observable(7) == "ay" and render.observable(8) == "ay_xs"
    assert render.observable(5, test=True) == "xs_diff" and render.observable(4, test=True) == "xs_int"
    P = {"quantity": "xs", "y_unit": None}
    assert render._auto_ylabel(P, "ay") == "$A_y$"
    assert "sr" in render._auto_ylabel(P, "ay_xs") and "A_y" in render._auto_ylabel(P, "ay_xs")


def test_cli_batch_continues_after_bad_layout(p11b, tmp_path):
    from azplot.export import main
    (tmp_path / "a_bad.json").write_text("{ not json", encoding="utf-8")
    (tmp_path / "b_good.json").write_text(json.dumps(_layout(p11b, n=1)), encoding="utf-8")
    status = main([str(tmp_path), "--formats", "png", "--dpi", "40"])
    assert status == 1                                   # the failure is reported
    assert (tmp_path / "b_good.png").exists()            # and the good layout still exported


def test_panel_label_default_matches_original_look(p11b):
    """New defaults (shape square, white fill at 0.8, no border, pad None) draw the label exactly as the
    original code did: bbox=dict(facecolor='white', alpha=0.8, edgecolor='none')."""
    lay = _layout(p11b, n=1)
    lay["panels"][0]["text"] = {"s": r"$150^\circ$", "box": True}     # an old-style layout
    get = {"r1": p11b}.get
    new, _ = render.render(lay, get, "png", dpi=60)
    orig = render.label_bbox
    try:
        render.label_bbox = lambda T, fs, w, where: dict(facecolor="white", alpha=0.8, edgecolor="none")
        old, _ = render.render(lay, get, "png", dpi=60)
    finally:
        render.label_bbox = orig
    assert new == old
    lay["panels"][0]["text"] = {"s": "x", "box": False}
    assert render.normalize(lay)["panels"][0]["text"]["shape"] == "none"
    assert "box" not in render.normalize(lay)["panels"][0]["text"]


@pytest.mark.parametrize("shape", ["none", "square", "round", "round4", "circle", "ellipse", "sawtooth",
                                   "roundtooth", "larrow", "rarrow", "darrow"])
def test_panel_label_shapes(p11b, shape):
    lay = _layout(p11b, n=1)
    lay["panels"][0]["text"] = {"s": r"$150^\circ$", "shape": shape, "lw": 1.5, "edgecolor": "#0072B2",
                                "facecolor": "#fff6d5", "alpha": 0.5, "color": "#D55E00", "pad": 0.4}
    with render._Style(lay):
        _, meta = render.build_figure(lay, {"r1": p11b}.get)
    t = [x for x in meta["axes"][0]["ax"].texts if x.get_text() == r"$150^\circ$"][0]
    assert t.get_color() == "#D55E00"
    box = t.get_bbox_patch()
    if shape == "none":
        assert box is None
        return
    assert type(box.get_boxstyle()).__name__.lower() == shape.lower()
    assert box.get_boxstyle().pad == pytest.approx(0.4)
    assert box.get_linewidth() == pytest.approx(1.5)
    np.testing.assert_allclose(box.get_edgecolor(), (0.0, 0x72 / 255, 0xB2 / 255, 1.0))   # border fully opaque
    np.testing.assert_allclose(box.get_facecolor(), (1.0, 0xF6 / 255, 0xD5 / 255, 0.5))   # opacity on the fill only
    assert meta["warnings"] == []


def test_invalid_tex_in_user_text_does_not_break_the_figure(p11b):
    lay = _layout(p11b, n=1, title=r"$x^{2$", ylabel=r"$\sigmaa$")
    lay["panels"][0]["text"] = {"s": r"$\thetaa = 150^\circ$"}
    lay["panels"][0]["series"][0]["label"] = r"Data $\alphaa$"
    png, info = render.render(lay, {"r1": p11b}.get, "png", dpi=40)
    assert png[:4] == b"\x89PNG"
    w = " | ".join(info["warnings"])
    for what in ("title", "y label", "label '$\\\\thetaa", "legend label"):
        assert what in w, what
    assert "Unknown symbol" in w
    # valid TeX is untouched and gives no warning
    ok = _layout(p11b, n=1, title=r"$\theta = 150^\circ$")
    assert render.render(ok, {"r1": p11b}.get, "png", dpi=40)[1]["warnings"] == []


def test_fits_only_hides_data_and_residuals_and_keeps_fit_colours(p11b):
    lay = _layout(p11b, n=2, residual={"show": True, "kind": "pull"})

    def draw(show):
        L = json.loads(json.dumps(lay))
        L["figure"]["show_data"] = show
        with render._Style(L):
            fig, meta = render.build_figure(L, {"r1": p11b}.get)
            mains = [a["ax"] for a in meta["axes"] if a["role"] == "main"]
            fits = [[ln.get_color() for ln in ax.get_lines() if ln.get_linestyle() not in ("None", "", " ")] for ax in mains]
            out = dict(fits=fits, errorbars=sum(len(ax.containers) for ax in mains),
                       roles=sorted({a["role"] for a in meta["axes"]}), labels=[l for _, l in meta["legend_items"]])
            fig.clear()
        return out

    shown, hidden = draw(True), draw(False)
    assert shown["errorbars"] > 0 and "residual" in shown["roles"] and "Data" in shown["labels"]
    assert hidden["errorbars"] == 0 and hidden["roles"] == ["main"] and hidden["labels"] == ["Fit"]
    assert hidden["fits"] == shown["fits"] and all(hidden["fits"])


def test_hiding_the_data_keeps_the_residual_strips_in_saved_layouts(p11b, tmp_path):
    """Show data points off hides residual strips in the drawing only: the layout written next to an export
    (and by the page's export) keeps residual.show, so ticking the box again brings the strips back"""
    lay = _layout(p11b, n=1, residual={"show": True, "kind": "pull"})
    lay["figure"]["show_data"] = False
    before = json.loads(json.dumps(lay))
    export_layout(lay, str(tmp_path), "g", formats=("png",), dpi=40, both=True)
    saved = json.load(open(tmp_path / "g.layout.json", encoding="utf-8"))
    assert saved["figure"]["show_data"] is False
    assert saved["panels"][0]["residual"]["show"] is True
    assert render.normalize(before)["panels"][0]["residual"]["show"] is True
    assert lay == before                                   # the caller's layout is not changed


def test_fits_only_warns_for_a_panel_with_only_data(p11b):
    lay = _layout(p11b, n=1)
    lay["panels"][0]["series"] = lay["panels"][0]["series"][:1]
    lay["figure"]["show_data"] = False
    _, info = render.render(lay, {"r1": p11b}.get)
    assert any("only data" in w for w in info["warnings"])


def test_panel_label_can_be_hidden_and_keeps_its_text(p11b):
    for show in (True, False):
        lay = render.normalize(_layout(p11b, n=1))
        assert lay["panels"][0]["text"]["show"] is True                    # older layouts: shown
        lay["panels"][0]["text"].update(s="my label", show=show)
        fig, meta = render.build_figure(lay, {"r1": p11b}.get)
        found = [t for ax in fig.axes for t in ax.texts if t.get_text() == "my label"]
        assert len(found) == (1 if show else 0)
        assert render.normalize(lay)["panels"][0]["text"]["s"] == "my label"
