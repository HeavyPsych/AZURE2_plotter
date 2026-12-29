"""Spectrum tab: the level scheme figure, its CSV, the HTTP routes and the command-line rebuild."""
import copy
import csv
import glob
import io
import json
import os
import shutil

import numpy as np
import pytest
from fastapi.testclient import TestClient
from matplotlib import image as plt_image
from matplotlib.colors import to_rgb

import server
from azplot import export, scheme
from azplot.run import Run
from tests.conftest import P11B_DECK, P11B_RUN


def S(**k):
    return dict(type="scheme", run="r", **k)


def built(run, **k):
    with scheme._Style({}):
        return scheme.build(S(**k), lambda _: run)


def texts(fig):
    return [t.get_text() for t in fig.axes[0].texts if t.get_text()]


def rows(run, **k):
    data, _ = scheme.render(S(**k), lambda _: run, "csv")
    return list(csv.DictReader(io.StringIO(data.decode())))


HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N13 = os.path.join(HERE, "example", "13N", "output"), os.path.join(HERE, "example", "13N", "13N.azr")


@pytest.fixture()
def n13():
    """The example that comes with the app: bound state at 0, resonances at 2.37, 3.50 and 3.55 MeV, eight levels at 20 MeV"""
    return Run(*N13)


def moved(run, monkeypatch, **to):
    """The run with some of its levels changed: to = {energy as text with _: (new energy or None, new width or None)}"""
    levels = copy.deepcopy(run.levels())                # the app keeps what it read of a file: do not change it for the next test
    for lev in levels:
        for at, (E, width) in to.items():
            if abs(lev["E"] - float(at[1:].replace("_", "."))) < 0.01:
                lev.update({k: v for k, v in (("E", E), ("total_width", width)) if v is not None})
    monkeypatch.setattr(run, "levels", lambda *a, **k: levels)
    return run


@pytest.mark.parametrize("fmt,magic", [("pdf", b"%PDF"), ("svg", b"<?xml"), ("png", b"\x89PNG"), ("jpg", b"\xff\xd8\xff")])
def test_every_format_writes_its_own_file_type(p11b, fmt, magic):
    data, info = scheme.render(S(), lambda _: p11b, fmt, 60)
    assert data.startswith(magic) and len(data) > 5000 and info["warnings"] == []


def test_only_chosen_levels_and_channels_are_drawn(p11b):
    lv = p11b.levels()
    pick = [i for i, x in enumerate(lv) if x["E"] in (17.76, 18.39)]
    _, fig, info = built(p11b, levels=pick, channels=[1, 4])
    t = texts(fig)
    assert info["n_levels"] == 2 and {"17.76", "18.39"} <= set(t) and "19.20" not in t
    names = [x for x in t if r"\mathrm{B}" in x or r"\mathrm{Be}" in x or r"\mathrm{C}" in x]
    assert sorted(names) == sorted([p11b.pair_info(1)["tex"], p11b.pair_info(4)["tex"]])


def test_no_channels_means_no_lines_and_no_levels_is_said(p11b):
    _, fig, _ = built(p11b, channels=[])
    assert not any("+" in x and r"\mathrm" in x for x in texts(fig))
    assert built(p11b, levels=[])[2]["warnings"] == ["no level to draw: none is selected inside the energy range"]


def test_only_decaying_follows_the_channels(p11b):
    lv = p11b.levels()
    want = {i for i, x in enumerate(lv) if any(c["R"] == 5 and c["width"] for c in x["channels"])}
    levels, _, _ = scheme.select(scheme.normalize(S(channels=[5], only_decaying=True)), p11b)
    assert {x["index"] for x in levels} == want and 0 < len(want) < len(lv)


@pytest.mark.parametrize("arrangement", ["columns", "ladder"])
def test_arrows_reach_thresholds_and_respect_the_branching(p11b, arrangement):
    """17.76 MeV 0+: 2.22 keV to p0, 0.529 keV to a0, 3.72 keV to a1 of 6.47 keV (34, 8.2 and 57 %)."""
    i = next(x["index"] for x in p11b.levels() if x["E"] == 17.76)

    def tips(lowest):
        _, fig, _ = built(p11b, levels=[i], channels=[1, 2, 3], arrows=True, arrow_min=lowest, fit_to="all", arrangement=arrangement)
        return sorted(round(a.xy[1], 4) for a in fig.axes[0].texts
                      if a.arrow_patch is not None and a.get_text() == "" and a.xycoords == "data" and a.xy[1] < 17)
    T = {k: p11b.pair_info(k)["threshold"] for k in (1, 2, 3)}
    assert tips(1) == sorted(round(t, 4) for t in T.values())
    assert tips(10) == sorted(round(T[k], 4) for k in (1, 3))


def test_range_and_out_of_range_report(p11b):
    info = built(p11b)[2]
    assert info["hidden_channels"] == [2, 3]                  # a0 and a1 open far below the levels
    info = built(p11b, fit_to="all")[2]
    assert info["hidden_channels"] == [] and info["ylim"][0] < 7.3666
    info = built(p11b, ylim=[17, 19])[2]
    assert info["ylim"] == [17, 19] and info["n_levels"] == sum(17 <= x["E"] <= 19 for x in p11b.levels())


def test_csv_holds_the_drawn_levels_with_their_widths(p11b):
    r = rows(p11b, channels=[1, 4], ylim=[17.5, 18])
    assert len(r) == 1 and r[0]["J"] == "0" and r[0]["parity"] == "+"
    assert float(r[0]["Gamma_p0_MeV"]) == pytest.approx(2.222209e-3)
    assert float(r[0]["Gamma_total_MeV"]) == pytest.approx(6.466868e-3)
    assert r[0]["Gamma_p(2.12)_MeV"] == ""                          # bound channel: an ANC, not a width of zero


def test_labels_do_not_overlap_in_the_ladder(p11b):
    s, fig, _ = built(p11b, arrangement="ladder", widths=True)
    ax = fig.axes[0]
    lo, hi = ax.get_ylim()
    pt = ax.get_window_extent().height / fig.dpi * 72 / (hi - lo)
    y = sorted((t.xy[1] - lo) * pt + t.get_position()[1] for t in ax.texts if t.get_text().endswith("eV)"))
    assert len(y) == 19 and min(b - a for a, b in zip(y, y[1:])) >= 1.2 * s["font_size"] - 1e-6
    assert y[0] > 0 and y[-1] < (hi - lo) * pt


def test_a_level_without_width_prints_none(li7):
    t = texts(built(li7, arrangement="ladder", widths=True)[1])
    assert not any("(0)" in x for x in t) and any(x.endswith("eV)") for x in t)


def inches(run, **k):
    return built(run, **k)[1].get_figwidth()


@pytest.mark.parametrize("arrangement", ["columns", "ladder"])
def test_width_typed_by_hand_is_kept(p11b, arrangement):
    for w in (3, 12):
        assert inches(p11b, width_in=w, arrangement=arrangement) == w


def test_width_follows_the_columns(p11b):
    """Each more J^pi adds the same width, and a column is as wide with 9 of them as with 2."""
    first = {}
    for x in p11b.levels():
        first.setdefault((x["J"], x["pi"]), x["index"])
    ids = list(first.values())
    w = [inches(p11b, levels=ids[:n], channels=[1], ylim=[15, 26]) for n in (2, 3, 4, len(ids))]
    step = w[1] - w[0]
    assert step > 0.5 and w[2] - w[1] == pytest.approx(step, abs=0.02)
    assert w[3] - w[2] == pytest.approx(step * (len(ids) - 4), abs=0.05)
    assert inches(p11b, widths=True) > inches(p11b) + 2                      # longer text, wider columns


def channel_texts(ax):
    """Names, energies and rows of the channels: the texts tied to the frame's side."""
    return [t for t in ax.texts if t.xycoords == ("axes fraction", "data") and t.get_text()]


def apart(boxes):
    return not any(a.overlaps(b) for n, a in enumerate(boxes) for b in boxes[:n])


@pytest.mark.parametrize("arrangement", ["columns", "ladder"])
@pytest.mark.parametrize("pos", ["outside", "row", "stacked", "inside"])
def test_channel_labels_stand_where_asked(p11b, pos, arrangement):
    _, fig, info = built(p11b, channel_pos=pos, arrangement=arrangement, fit_to="all")
    ax = fig.axes[0]
    frame, whole = ax.get_window_extent(), fig.bbox
    found = {t.get_text(): t.get_window_extent() for t in channel_texts(ax)}
    lines = {round(line.get_ydata()[0], 6): ax.get_yaxis_transform().transform((line.get_xdata()[1], 0))[0]
             for line in ax.lines if line.get_linestyle() == "--"}
    assert info["warnings"] == [] and len(lines) == 5
    for k in (1, 2, 3, 4, 5):
        p = p11b.pair_info(k)
        T, E = p["threshold"], f"{p['threshold']:.2f}"
        y, end = ax.transData.transform((0, T))[1], lines[round(T, 6)]
        if pos in ("outside", "inside"):
            name, energy = found[p["tex"]], found[E]
            assert 0 <= name.y0 - y < 6 and energy.x0 > max(end, frame.x1)
            if pos == "outside":
                assert frame.x1 < name.x0 and name.x1 < end < energy.x0
            else:
                assert frame.x0 < name.x0 and name.x1 < frame.x1 and end == pytest.approx(frame.x1)
        else:
            box = found[p["tex"] + ("  " if pos == "row" else "\n") + E]
            assert box.x0 > frame.x1 and end == pytest.approx(frame.x1)
    boxes = list(found.values())
    assert apart(boxes) and all(whole.x0 <= b.x0 and b.x1 <= whole.x1 and whole.y0 <= b.y0 and b.y1 <= whole.y1 for b in boxes)


@pytest.mark.parametrize("pos", ["outside", "inside"])
def test_names_overlap_neither_each_other_nor_a_level(p11b, pos):
    """Every pair, on a range where several thresholds are a few points apart."""
    _, fig, _ = built(p11b, channels=list(p11b.deck.pairs), ylim=[-30, 60], channel_pos=pos)
    ax = fig.axes[0]
    tex = {p11b.pair_info(k)["tex"] for k in p11b.deck.pairs}
    b = [t.get_window_extent() for t in ax.texts if t.get_text() in tex]
    assert len(b) == len(p11b.deck.pairs) and apart(b)
    bars = max(ax.transData.transform((max(line.get_xdata()), 0))[0] for line in ax.lines if line.get_linestyle() == "-")
    assert min(x.x0 for x in b) > bars and max(x.x1 for x in b) < fig.bbox.x1


def test_channel_labels_off_take_no_room(p11b):
    base = dict(channel_names="none", threshold_energy=False)
    assert inches(p11b, **base) == pytest.approx(inches(p11b, thresholds=False), abs=0.01)
    assert inches(p11b, **base) < inches(p11b, channel_names="none") < inches(p11b)


def test_channel_label_size_and_colour(p11b):
    t = channel_texts(built(p11b, channels=[1])[1].axes[0])
    assert {x.get_fontsize() for x in t} == {13} and {x.get_color() for x in t} == {"#000000"}
    t = channel_texts(built(p11b, channels=[1], channel_size=20, channel_tint=True, channel_opts={"1": {"color": "#123456"}})[1].axes[0])
    assert len(t) == 2 and {x.get_fontsize() for x in t} == {20} and {x.get_color() for x in t} == {"#123456"}


@pytest.mark.parametrize("given,drawn", [(None, "left right bottom"), (["top"], "top"), ([], ""), (["bottom", "left"], "left bottom"),
                                         (True, "left right top bottom"), (False, "left")])       # true, false: older files
def test_each_side_of_the_frame(p11b, given, drawn):
    ax = built(p11b, **({} if given is None else {"frame": given}))[1].axes[0]
    assert {k for k in scheme.SIDES if ax.spines[k].get_visible()} == set(drawn.split())


@pytest.mark.parametrize("title_pos", ["bottom", "top"])
@pytest.mark.parametrize("jpi_pos", ["bottom", "top"])
def test_nucleus_and_jpi_above_or_below(p11b, title_pos, jpi_pos):
    _, fig, _ = built(p11b, title_pos=title_pos, jpi_pos=jpi_pos, title_size=30)
    ax = fig.axes[0]
    frame = ax.get_window_extent()
    name = ax.title if title_pos == "top" else ax.xaxis.label
    assert r"\mathrm{C}" in name.get_text() and name.get_fontsize() == 30
    assert not (ax.xaxis.label if title_pos == "top" else ax.title).get_text()
    heads = [t.get_window_extent() for t in ax.texts if t.xycoords == ("data", "axes fraction")]
    box = name.get_window_extent()
    assert len(heads) == 9 and apart(heads + [box])
    for b, pos in [(box, title_pos)] + [(h, jpi_pos) for h in heads]:
        assert (b.y0 >= frame.y1 and b.y1 <= fig.bbox.y1) if pos == "top" else (b.y1 <= frame.y0 and b.y0 >= fig.bbox.y0)


def test_nucleus_alignment(p11b):
    x = []
    for align in ("left", "center", "right"):
        ax = built(p11b, title_align=align)[1].axes[0]
        b, f = ax.xaxis.label.get_window_extent(), ax.get_window_extent()
        x.append(((b.x0 - f.x0) / f.width, (b.x1 - f.x0) / f.width))
    assert x[0][0] == pytest.approx(0, abs=0.01) and sum(x[1]) / 2 == pytest.approx(0.5, abs=0.01) and x[2][1] == pytest.approx(1, abs=0.01)


@pytest.mark.parametrize("arrangement", ["columns", "ladder"])
def test_too_narrow_a_width_is_said(p11b, arrangement):
    assert any("too narrow" in w for w in built(p11b, width_in=2.5, arrangement=arrangement)[2]["warnings"])
    assert built(p11b, width_in=9, arrangement=arrangement)[2]["warnings"] == []


def test_spread():
    assert scheme.spread([1, 5, 9], 2, 0, 10) == [1, 5, 9]
    out = scheme.spread([5, 5, 5], 2, 0, 10)
    assert sorted(out) == [3, 5, 7]
    out = scheme.spread([9.9, 9.8, 0], 2, 0, 10)
    assert out == [10, 8, 0]


def test_bad_tex_is_drawn_as_text(p11b):
    data, info = scheme.render(S(title=r"$\nosuch$"), lambda _: p11b, "pdf")
    assert data.startswith(b"%PDF") and "not valid TeX" in info["warnings"][0]


@pytest.mark.parametrize("bad", [dict(shade="x"), dict(font_size=None), dict(width_in=1e6), dict(ylim=[5, 5]), dict(bar_color="zz"),
                                 dict(level_opts=3), dict(decimals="2"), dict(channel_pos="x"), dict(title_pos="left"), dict(frame=["up"]),
                                 dict(frame="top"), dict(channel_size=0), dict(title_align=None), dict(shade_wide="x")])
def test_bad_settings_are_refused(bad):
    with pytest.raises(ValueError):
        scheme.normalize(S(**bad))


@pytest.fixture()
def client(tmp_path, monkeypatch, p11b):
    monkeypatch.setattr(server, "RUNS_FILE", str(tmp_path / "runs.json"))
    (tmp_path / "runs.json").write_text(json.dumps([dict(id="r", label="fit", output_dir=P11B_RUN, deck=P11B_DECK, pair_labels={})]), encoding="utf-8")
    return TestClient(server.app, raise_server_exceptions=False)


def test_routes(client):
    r = client.post("/api/scheme", json={"scheme": S(width_in=7.5), "dpi": 50}).json()
    assert r["width_px"] == 375 and r["n_levels"] == 19 and r["image"]
    r = client.post("/api/scheme/export", json={"scheme": S(), "format": "svg", "name": "my spectrum/é"})
    assert r.headers["content-type"] == "image/svg+xml" and "filename*=UTF-8''my_spectrum_%C3%A9.svg" in r.headers["content-disposition"]
    for body in ({}, {"scheme": 3}, {"scheme": S(shade="x")}, {"scheme": dict(type="scheme", run="gone")}):
        assert client.post("/api/scheme", json=body).status_code == 400
    assert client.post("/api/scheme/export", json={"scheme": S(), "format": "exe"}).status_code == 400
    assert client.post("/api/scheme/normalize", json={"type": "scheme"}).json()["arrangement"] == "columns"
    assert client.post("/api/scheme/normalize", json={"panels": []}).status_code == 400


def test_command_line_rebuilds_the_page_download(client, tmp_path):
    f = S(arrows=True, runs={"r": dict(output_dir=P11B_RUN, deck=P11B_DECK)})
    (tmp_path / "x.json").write_text(json.dumps(f), encoding="utf-8")
    assert export.main([str(tmp_path / "x.json"), "--formats", "pdf,csv", "--out", str(tmp_path / "o")]) == 0
    page = client.post("/api/scheme/export", json={"scheme": f, "format": "pdf"}).content
    assert (tmp_path / "o" / "x.pdf").read_bytes() == page and (tmp_path / "o" / "x.csv").stat().st_size > 100


# ---------------------------------------------------------------- background levels
def at(run, E):
    return {lev["index"] for lev in run.levels() if abs(lev["E"] - E) < 1e-6}


def test_background_levels_are_far_above_the_data(n13):
    """The data end at 4.29 MeV. The bound state lies far from them too, but below: it is a real one."""
    assert n13.background_levels() == at(n13, 20.0) and len(at(n13, 20.0)) == 8


def test_three_levels_at_one_energy_are_background_wherever_they_are(n13, monkeypatch):
    run = moved(n13, monkeypatch, _20=(3.0, None))                    # inside the data
    assert run.background_levels() == at(run, 3.0) and len(at(run, 3.0)) == 8
    two = [lev for lev in run.levels() if lev["E"] != 3.0 or lev["index"] in sorted(at(run, 3.0))[:2]]
    monkeypatch.setattr(run, "levels", lambda *a, **k: two)           # two can be one level tried with two spins
    assert run.background_levels() == set()


def test_background_levels_of_a_real_project(li7):
    assert li7.background_levels() == at(li7, 21.1) and len(at(li7, 21.1)) == 10


def test_background_levels_without_any_data(tmp_path):
    shutil.copytree(os.path.dirname(N13[0]), tmp_path / "x")
    for f in glob.glob(str(tmp_path / "x" / "output" / "AZUREOut_*")):
        os.remove(f)
    run = Run(str(tmp_path / "x" / "output"), str(tmp_path / "x" / "13N.azr"))
    assert run.background_levels() == at(run, 20.0)


def test_background_levels_can_be_left_out(n13):
    _, _, info = built(n13)
    assert info["n_levels"] == 12 and info["ylim"][1] > 20 and set(info["background"]) == at(n13, 20.0)
    _, _, info = built(n13, no_background=True)
    assert info["n_levels"] == 4 and info["ylim"][1] < 4 and set(info["background"]) == at(n13, 20.0)
    assert [round(float(r["Ex_MeV"]), 2) for r in rows(n13, no_background=True)] == [0.0, 2.37, 3.5, 3.55] and len(rows(n13)) == 12


# ---------------------------------------------------------------- very wide levels
def ink(fig, x, E, clear=1.0):
    """How opaque the shading is at a place of the picture"""
    ax = fig.axes[0]
    for q in ax.collections:
        b = q.get_datalim(ax.transData)
        if b.x0 < x < b.x1 and b.y0 < E < b.y1:
            clear *= 1 - q.get_facecolor()[0][3]
    for q in ax.images:
        (x0, x1, y0, y1), a = q.get_extent(), q.get_array()
        if x0 < x < x1 and y0 < E < y1:
            clear *= 1 - a[int((E - y0) / (y1 - y0) * len(a)), 0, 3]
    return 1 - clear


def test_a_very_wide_level_fades_instead_of_filling_its_column(n13, monkeypatch):
    """1/2+ at 2.37 MeV, made 50 MeV wide in a picture of 4 MeV"""
    run = moved(n13, monkeypatch, _2_37=(2.0, 50.0))
    pick = dict(levels=sorted(at(run, 2.0)), ylim=[0, 4])
    _, fig, _ = built(run, **pick)
    down = [ink(fig, 0, 2.0 - d) for d in (0.01, 0.3, 0.6, 0.9, 1.05, 1.9)]
    assert down[0] == pytest.approx(0.15, abs=0.002) and down == sorted(down, reverse=True) and down[1] > down[2] > down[3] > 0 == down[4] == down[5]
    assert [ink(fig, 0, 2.0 + d) for d in (0.3, 1.05)] == pytest.approx([down[1], 0])
    _, fig, _ = built(run, shade_wide="full", **pick)
    assert ink(fig, 0, 0.1) == ink(fig, 0, 3.9) == pytest.approx(0.15)


def test_the_shading_that_fades_keeps_its_colour(n13, monkeypatch):
    """Drawn in many faint layers it went from blue to lilac, since each of them was rounded to whole steps of a colour"""
    run = moved(n13, monkeypatch, _2_37=(2.0, 50.0))
    data, _ = scheme.render(S(levels=sorted(at(run, 2.0)), channels=[], ylim=[0, 4], energy=False, frame=[], title="", jpi_pos="bottom"), lambda _: run, "png", 100)
    full = np.asarray(to_rgb("#0072B2"))
    picture = plt_image.imread(io.BytesIO(data))[..., :3]
    missing = 1 - picture[:, picture.shape[1] // 2 + 12]                  # what the shading takes from the white, down the middle of the column
    missing = missing[(missing.max(axis=1) > 0.05) & (missing.max(axis=1) < 0.16)]
    assert len(missing) > 50 and np.abs(missing / missing.max(axis=1, keepdims=True) - (1 - full) / (1 - full).max()).max() < 0.08      # one step of 255


def test_a_level_that_fits_keeps_its_plain_shading(n13, monkeypatch):
    run = moved(n13, monkeypatch, _2_37=(2.0, 1.9))
    pick = dict(levels=sorted(at(run, 2.0)), ylim=[0, 4])
    for how in ("fade", "full"):
        _, fig, _ = built(run, shade_wide=how, **pick)
        assert len(fig.axes[0].collections) == 1 and not fig.axes[0].images and ink(fig, 0, 2.9) == pytest.approx(0.15) and ink(fig, 0, 2.99) == 0


# ---------------------------------------------------------------- channels outside the range
@pytest.mark.parametrize("arrangement", ["columns", "ladder"])
@pytest.mark.parametrize("pos", ["outside", "row", "stacked", "inside"])
def test_a_channel_outside_the_range_stands_at_the_edge(n13, pos, arrangement):
    """p + 12C at 1.94 MeV and the capture at 0, from a picture that begins above both, and from one that ends below the first"""
    names = {k: n13.pair_info(k)["tex"] for k in n13.deck.pairs}
    p, g = (next(k for k in names if n13.pair_info(k)["short"] == s) for s in ("p0", "g0"))
    for ylim, below, above in (([2.2, 4], [p, g], []), ([-0.5, 1.5], [], [p])):
        _, fig, info = built(n13, channels=[p, g], ylim=ylim, channel_pos=pos, arrangement=arrangement)
        fig.canvas.draw()
        ax, box = fig.axes[0], fig.axes[0].get_window_extent()
        found = {t.get_text(): t.get_window_extent() for t in ax.texts if t.get_text()}
        for k in below + above:
            text = f"{names[k]}  {n13.pair_info(k)['threshold']:.2f}"
            b = found[text]
            assert b.x0 > box.x1 and b.x1 <= fig.bbox.x1 and b.y0 >= 0 and b.y1 <= fig.bbox.y1
            assert b.y1 <= box.y0 + 1 if k in below else b.y0 >= box.y1 - 1
        if len(below) == 2:                                             # the nearer one nearer to the edge
            hi, lo = (found[f"{names[k]}  {n13.pair_info(k)['threshold']:.2f}"] for k in below)
            assert hi.y0 >= lo.y1 - 3
        pointers = [a for a in ax.texts if a.arrow_patch is not None and a.xycoords == "axes fraction"]
        assert len(pointers) == len(below + above) and all((a.xyann[1] > a.xy[1]) if below else (a.xyann[1] < a.xy[1]) for a in pointers)
        assert info["hidden_channels"] and info["warnings"] == []


def test_the_edge_can_be_left_empty(n13):
    p = next(k for k in n13.deck.pairs if n13.pair_info(k)["short"] == "p0")
    base = dict(channels=[p], ylim=[2.2, 4])
    assert any("1.94" in t for t in texts(built(n13, **base)[1]))
    for off in (dict(off_range=False), dict(thresholds=False), dict(channel_names="none", threshold_energy=False)):
        _, fig, _ = built(n13, **base, **off)
        assert not any("1.94" in t or r"\mathrm{C}" in t for t in texts(fig)) and not any(a.xycoords == "axes fraction" for a in fig.axes[0].texts if a.arrow_patch is not None)


def test_a_figure_too_low_for_the_names_at_its_edge_says_so(n13):
    """Two rows of 40 pt in a figure two inches high: they may not take all of it"""
    _, fig, info = built(n13, channels=list(n13.deck.pairs), ylim=[2.2, 4], height_in=2, channel_size=40)
    assert fig.axes[0].get_window_extent().height > 5 and any("too low" in w for w in info["warnings"])


# ---------------------------------------------------------------- files from before these settings
def test_a_file_from_before_keeps_its_picture():
    old = scheme.normalize(S(version=1))
    assert (old["shade_wide"], old["off_range"], old["no_background"]) == ("full", False, False)
    assert scheme.normalize(old) == old
    new = scheme.normalize(S(version=scheme.DEFAULT["version"]))
    assert (new["shade_wide"], new["off_range"], new["no_background"]) == ("fade", True, False)
    assert scheme.normalize(S(version=1, shade_wide="fade", off_range=True))["off_range"] is True
