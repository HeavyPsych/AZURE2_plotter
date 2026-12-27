"""Spectrum tab: the level scheme figure, its CSV, the HTTP routes and the command-line rebuild."""
import csv
import io
import json

import pytest
from fastapi.testclient import TestClient

import server
from azplot import export, scheme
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
                                 dict(frame="top"), dict(channel_size=0), dict(title_align=None)])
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
