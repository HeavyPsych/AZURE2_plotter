"""The norms of the data sets in Results, and the one-page report of a fit"""
import numpy as np
import pytest
from fastapi.testclient import TestClient

import server
from azplot import report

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
    assert r["chi2"] == pytest.approx(run.summary()["total_chi2"]) and r["n"] == 33 and [c["name"] for c in r["channels"]] == ["p0"]
    assert r["worst"][0]["label"].endswith("90°") or "90" in r["worst"][0]["label"]
    assert r["worst"][0]["share"] == pytest.approx(275 / r["chi2"], rel=1e-6) and sum(w["share"] for w in r["worst"]) <= 1 + 1e-9
    assert [n["now"] for n in r["norms"]] == [1.12, 1.21] and r["norms"][0]["pull"] == pytest.approx(2.4)
    assert r["folder"] == "output" and "/" not in r["deck"]


@pytest.mark.parametrize("kind, head", [("pdf", b"%PDF"), ("png", b"\x89PNG")])
def test_it_is_one_page(run, kind, head):
    data = report.page(run, "a fit", kind)
    assert data[:4] == head
    if kind == "pdf":
        assert data.count(b"/Type /Page\n") + data.count(b"/Type /Page ") == 1


def test_it_does_not_give_away_the_folders(run, tmp_path):
    texts = report.texts(run, "a fit")
    assert not any(str(tmp_path) in t or "/home" in t for t in texts) and any("a fit" in t for t in texts)


def test_fixed_norms_are_told_by_file(tmp_path):
    sets = [(seg("x.dat", angle=20.0 + k, norm=0.9), block(E, 20.0 + k, 0.1, 0.1, 0.01)) for k in range(5)] + [(seg("y.dat", angle=60.0, norm=1.3), block(E, 60.0, 0.1, 0.1, 0.01))]
    got = [(n["label"], n["now"], n["free"]) for n in report.collect(made_run(tmp_path, sets))["norms"]]
    assert len(got) == 2 and "60" in got[0][0] and got[0][1:] == (1.3, False) and got[1] == ("x.dat, 5 data sets", 0.9, False)


def test_a_long_run_still_fits_on_the_page(tmp_path):
    sets = [(seg(f"a_rather_long_file_name_{k}.dat", angle=20.0 + k, vary=1, norm=1.0, norm_error=5.0), block(E, 20.0 + k, 0.1, 0.1 + 0.001 * k, 0.01)) for k in range(90)]
    run = made_run(tmp_path, sets)
    fig = report.figure(run, "long " * 30)
    low = [t.get_window_extent().y0 for t in fig.findobj(lambda a: hasattr(a, "get_text")) if t.get_text().strip()]
    wide = [t.get_window_extent().x1 for t in fig.findobj(lambda a: hasattr(a, "get_text")) if t.get_text().strip()]
    assert min(low) > 0 and max(wide) < fig.bbox.width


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
