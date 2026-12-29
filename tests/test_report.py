"""The norms of the data sets in Results, and the report of a fit"""
import os
import re

import numpy as np
import pytest
from fastapi.testclient import TestClient

import server
from azplot import physics, report
from azplot.run import Run

from .made_run import block, made_run, seg

E = np.linspace(1.0, 2.0, 11)


@pytest.fixture
def run(tmp_path):
    sets = [(seg("a.dat", angle=60.0), block(E, 60.0, 0.1, 0.101, 0.01)), (seg("b.dat", angle=90.0, vary=1, norm=1.0, norm_error=5.0), block(E, 90.0, 0.1, 0.15, 0.01)),
            (seg("c.dat", angle=120.0, vary=1, norm=1.1, norm_error=0.0), block(E, 120.0, 0.1, 0.1, 0.01))]
    chi = "Segment#,Chi-Squared,N,Norm,Norm-Chi-Squared\n1,0.11,11,1,0\n2,275,11,1.12,5.76\n3,0,11,1.21,0\nTotal-Chi-Squared: 280.87\n"
    return made_run(tmp_path, sets, chi=chi)


def test_the_norms_of_the_segments(run):
    a, b, c = run.with_chi_file(run.segments()[0])
    assert (a["norm_free"], a["norm_now"], a["norm_pull"]) == (False, 1.0, None)
    assert (b["norm_free"], b["norm_now"]) == (True, 1.12) and b["norm_pull"] == pytest.approx(2.4)
    assert c["norm_now"] == 1.21 and c["norm_pull"] is None               # free, and no error in the deck: no penalty holds it


def test_what_the_report_says(run):
    r = report.collect(run)
    assert r["chi2"] == pytest.approx(run.summary()["total_chi2"]) and r["n"] == 33 and [c["name"] for c in r["channels"]] == ["¹²C\u00a0+\u00a0p₀"]
    assert "90°" in r["worst"][0]["name"]
    assert r["worst"][0]["share"] == pytest.approx(275 / r["chi2"], rel=1e-6) and sum(w["share"] for w in r["worst"]) <= 1 + 1e-9
    assert [n["now"] for n in r["norms"]] == [1.12, 1.21] and r["norms"][0]["pull"] == pytest.approx(2.4)
    assert r["folder"] == "output" and "/" not in r["deck"]


@pytest.mark.parametrize("kind, head", [("pdf", b"%PDF"), ("png", b"\x89PNG")])
def test_the_file(run, kind, head):
    data = report.page(run, "a fit", kind)
    assert data[:4] == head
    if kind == "pdf":
        assert len(re.findall(rb"/Type /Page\b", data)) == len(report.figures(run, "a fit"))


def test_it_does_not_give_away_the_folders(run, tmp_path):
    texts = report.texts(run, "a fit")
    assert not any(str(tmp_path) in t or "/home" in t for t in texts) and any("a fit" in t for t in texts)


def test_fixed_norms_are_told_together(tmp_path):
    """Data sets of one file by the file, files of one paper and channel by the paper"""
    sets = [(seg("x.dat", angle=20.0 + k, norm=0.9), block(E, 20.0 + k, 0.1, 0.1, 0.01)) for k in range(5)] + [(seg("y.dat", angle=60.0, norm=1.3), block(E, 60.0, 0.1, 0.1, 0.01))]
    sets += [(seg(f"Smith1970_p0_{a}deg.dat", angle=a, norm=n), block(E, a, 0.1, 0.1, 0.01)) for a, n in ((70.0, 1.1), (80.0, 1.2))]
    got = {n["name"]: (n["sets"], n["low"], n["high"], n["free"]) for n in report.collect(made_run(tmp_path, sets))["norms"]}
    assert got == {"p₀ x.dat": (5, 0.9, 0.9, False), "p₀ y.dat": (1, 1.3, 1.3, False), "p₀ Smith (1970)": (2, 1.1, 1.2, False)}


def test_the_best_norm_of_a_data_set():
    """The lowest chi2 of n: sum of ((n d - f) / (n e))^2, as AZURE2 scales data and errors, against a search over n"""
    b = block(E, 60.0, 0.1 * np.sqrt(E), 0.08 * np.sqrt(E) * (1 + 0.02 * np.cos(9 * E)), 0.002)
    n, chi2 = report.best_scale(b)
    f, d, e = b[:, 3], b[:, 5], b[:, 6]
    of = lambda k: float(np.sum(((k * d - f) / (k * e)) ** 2))
    tries = np.linspace(1.0, 1.5, 5001)
    assert n == pytest.approx(tries[np.argmin([of(k) for k in tries])], abs=1e-4) and chi2 == pytest.approx(of(n), rel=1e-9) and chi2 < 0.05 * of(1.0)
    assert report.best_scale(block(E, 60.0, -0.1, 0.1, 0.01)) is None and report.best_scale(block(E[:2], 60.0, 0.1, 0.1, 0.01)) is None


def test_no_two_data_sets_have_one_name(tmp_path):
    sets = [(seg("Lee1980.dat", angle=a, isdiff=4), block(E, a, 0.1, 0.11, 0.01)) for a in (30.6, 39.2)]                        # their labels in the app are equal
    sets += [(seg("Lee1980.dat", angle=50.0, isdiff=4, energies=(lo, hi)), block(np.linspace(lo, hi, 5), 50.0, 0.1, 0.11, 0.01)) for lo, hi in ((1.0, 1.5), (1.6, 2.0))]
    names = [w["name"] for w in report.collect(made_run(tmp_path, sets))["worst"]]
    assert len(set(names)) == 4 and {"p₀ Lee (1980) 30.6° c.m.", "p₀ Lee (1980) 39.2° c.m."} < set(names) and sum("MeV" in n for n in names) == 2


def test_what_there_is_to_check(tmp_path):
    err = np.full(11, 0.01)
    err[4] = 0.0001                                # another norm would help this set too, but it is the error of one point that is odd
    sets = [(seg("one_point.dat", angle=60.0), block(E, 60.0, 0.1, 0.11, err)), (seg("scale.dat", angle=90.0), block(E, 90.0, 0.1, 0.05, 0.001)), (seg("good.dat", angle=120.0), block(E, 120.0, 0.1, 0.101, 0.01))]
    r = report.collect(made_run(tmp_path, sets))
    said = r["notes"]
    assert [s["name"] for s in r["worst"] if s.get("off")] == [s["name"] for s in r["worst"] if "scale.dat" in s["name"]]          # bold in the table
    one, scale = next(n for n in said if "one point" in n), next(n for n in said if "another norm" in n)
    assert "one_point.dat" in one and f"{E[4] + 1.9435:.2f}" in one and "scale.dat" not in one
    assert "scale.dat" in scale and "× 2.00" in scale and "one_point.dat" not in scale and not any("good.dat" in n for n in said)
    assert all(n.endswith(".") and not n.endswith("..") for n in said)


HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "example", "13N")


@pytest.fixture(scope="module")
def example():
    return Run(os.path.join(HERE, "output"), os.path.join(HERE, "13N.azr"), label="13N")


def test_the_levels(example):
    r = report.collect(example)
    rows = {(l["J"], l["pi"], round(l["E"], 2)): l for l in r["level_list"]}
    want = next(l for l in example.wigner_rows() if (l["J"], l["pi"]) == (0.5, 1) and abs(l["E"] - 2.37) < 0.01)
    got = rows[(0.5, 1, 2.37)]
    assert got["width"] == want["total_width"] and got["ratio"] == max(c["theta2_obs"] for c in want["channels"] if c["theta2_obs"] is not None) and got["channel"].startswith("p₀")
    assert rows[(0.5, -1, 0.0)]["anc"][1] == "p₀" and [l["E"] for l in r["level_list"]] == sorted(l["E"] for l in r["level_list"])
    assert rows[(0.5, 1, 2.37)]["near"] and not rows[(0.5, 1, 20.0)]["near"]
    said = report.texts(example, "13N")
    assert sum("7/2⁻" in t for t in said) == 1 and any(t.startswith("Without any width") for t in said)          # not a row of the table


def _pages(run, title):
    """[(size of the page, [(text, box)])], in px. A number with a raised part is drawn in pieces: the pieces are not compared with each other"""
    out = []
    for f in report.figures(run, title):
        out.append((f.bbox, [(t.get_text(), t.get_window_extent()) for t in f.texts if t.get_text().strip()]))
    return out


def _check_pages(run, title):
    for page, texts in _pages(run, title):
        for s, b in texts:
            assert b.x0 >= 0.08 * page.width and b.x1 <= 0.925 * page.width and b.y0 >= 0 and b.y1 <= page.height, s
        for k, (s, a) in enumerate(texts):
            for q, b in texts[k + 1:]:
                w, h = min(a.x1, b.x1) - max(a.x0, b.x0), min(a.y1, b.y1) - max(a.y0, b.y0)
                assert w < 2 or h < 0.45 * min(a.height, b.height), (s, q)


def test_nothing_runs_over_the_edge_or_into_the_next_text(example, tmp_path):
    _check_pages(example, "13N")
    sets = [(seg(f"a_rather_long_file_name_{k}.dat", angle=20.0 + k, vary=k % 2, norm=1.0 + k / 90, norm_error=5.0 * (k % 2)), block(E, 20.0 + k, 0.1, 0.1 + 0.001 * k, 0.01)) for k in range(90)]
    run = made_run(tmp_path, sets)
    _check_pages(run, "long " * 30)
    assert len(report.figures(run, "x")) <= 6


def test_every_letter_is_in_the_font(example, recwarn):
    report.page(example, "13N ⁴⁺ₓ")
    assert not [str(w.message) for w in recwarn if "lyph" in str(w.message)]
    assert report.jpi(0.5, 1) == "1/2⁺" and report.jpi(3, -1) == "3⁻" and report._num(4.01e-4, 3) == "4.01 × 10⁻⁴" and physics.jpi_tex(3, -1)


def test_the_page_can_fetch_it(run, monkeypatch):
    monkeypatch.setattr(server, "registry_run", lambda i: (dict(label="My fit: 1"), run))
    r = TestClient(server.app).get("/api/runs/r/report?format=pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and "My_fit" in r.headers["content-disposition"]
    assert TestClient(server.app).get("/api/runs/r/report?format=exe").status_code == 400


def test_a_run_without_any_result_is_said(tmp_path, monkeypatch):
    run = made_run(tmp_path, [(seg("a.dat"), None)])
    monkeypatch.setattr(server, "registry_run", lambda i: (dict(label="x"), run))
    r = TestClient(server.app).get("/api/runs/r/report?format=pdf")
    assert r.status_code == 400 and "no output" in r.json()["detail"]
