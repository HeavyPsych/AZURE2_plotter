"""Published level energies and widths beside those of a run."""
import json
import shutil

import pytest
from fastapi.testclient import TestClient

import server
from azplot import latex, published

from .made_run import block, made_run, seg

TABLE = """# from a compilation
2.3649(6)  1/2+  31.7(8) keV
3.502 ± 0.002, 3/2-, 0.062 MeV   Smith 2001
3547(4) keV\t5/2+;1/2\t47000(7000) eV
6.36   (3/2+)  < 11
8.0    ?       1500 ± 200
9.0    1/2-
"""


def rows(text):
    got, bad = published.read(text)
    assert not bad, bad
    return got


# ---------------------------------------------------------------- reading what was typed or pasted
def test_the_numbers_of_every_line():
    a, b, c, d, e, f = rows(TABLE)
    assert (a["J"], a["pi"], a["E"], a["dE"], a["G"], a["dG"], a["unit"]) == (0.5, 1, 2.3649, pytest.approx(6e-4), pytest.approx(0.0317), pytest.approx(8e-4), "keV")
    assert (b["J"], b["pi"], b["E"], b["dE"], b["G"], b["dG"], b["note"]) == (1.5, -1, 3.502, pytest.approx(0.002), pytest.approx(0.062), None, "Smith 2001")
    assert (c["E"], c["dE"], c["J"], c["pi"], c["G"], c["dG"]) == (pytest.approx(3.547), pytest.approx(0.004), 2.5, 1, pytest.approx(0.047), pytest.approx(0.007))
    assert (d["J"], d["pi"], d["sure"], d["limit"], d["G"]) == (1.5, 1, False, "<", pytest.approx(0.011)) and a["sure"] and a["limit"] is None
    assert (e["J"], e["pi"], e["G"], e["dG"]) == (None, None, pytest.approx(1.5), pytest.approx(0.2)) and f["G"] is None


@pytest.mark.parametrize("line, G, dG", [("16.1060(8) 2+ 5.3(2) keV", 5.3e-3, 0.2e-3), ("15.11 1+ 43.6(13) eV", 43.6e-6, 1.3e-6), ("9.64 3- 46(3)", 0.046, 0.003), ("18.35 3- 0.22(1.5) keV", 0.22e-3, 1.5e-3),
                                         ("18.35 3⁻ 350 +/- 50 keV", 0.35, 0.05), ("18.35\t0.05\t3-\t350\t50", 0.35, 0.05), ("16.62 2− 280 28 keV", 0.28, 0.028), ("17.23,1-,1150", 1.15, None), ("17.76 0+ ~80 keV", 0.08, None),
                                         ("7.65 0+ 9.3e-3 keV", 9.3e-6, None), ("4.44 2+ -", None, None)])
def test_ways_to_write_a_width(line, G, dG):
    (r,) = rows(line)
    assert r["G"] == pytest.approx(G) if G else r["G"] is None
    assert r["dG"] == pytest.approx(dG) if dG else r["dG"] is None


@pytest.mark.parametrize("line, word", [("16.1 200 keV", "Jπ"), ("16.1 2 200 keV", "Jπ"), ("16106 2+ 5.3", "keV"), ("two 2+ 5", "energy"), ("2.36 1/3+ 5", "Jπ"), ("5.0 2+ wide", "width")])
def test_a_line_that_cannot_be_read_is_named(line, word):
    got, bad = published.read("2.0 1+ 3\n" + line)
    assert len(got) == 1 and len(bad) == 1 and bad[0].startswith("line 2") and word in bad[0], bad


# ---------------------------------------------------------------- beside the levels of a run
def lev(E, J, pi, width):
    return dict(E=E, J=J, pi=pi, total_width=width, index=int(E * 1000), channels=[])


def test_levels_stand_beside_the_published_ones():
    run = [lev(2.370, 0.5, 1, 0.034), lev(3.500, 1.5, -1, 0.060), lev(3.60, 2.5, 1, 0.047), lev(7.9, 0.5, -1, 1.0), lev(12.0, 0.5, -1, 1.0)]
    got = published.beside(rows(TABLE), run)
    at = {(r["run"] or {}).get("E"): r for r in got}
    a = at[2.370]
    assert a["pub"]["E"] == 2.3649 and a["dE"] == pytest.approx(5.1e-3) and a["pull_E"] == pytest.approx(8.5) and a["ratio"] == pytest.approx(0.034 / 0.0317) and a["pull_G"] == pytest.approx(2.3 / 0.8)
    assert at[3.500]["pull_G"] is None and at[3.500]["ratio"] == pytest.approx(60 / 62)
    assert at[7.9]["pub"]["E"] == 8.0 and at[12.0]["pub"] is None                      # an unknown J^pi goes with the nearest level left
    assert [r["pub"]["E"] for r in got if r["run"] is None] == [6.36, 9.0]
    E = [(r["run"] or r["pub"])["E"] for r in got]
    assert E == sorted(E)


def test_a_known_spin_is_matched_before_an_unknown_one():
    got = published.beside(rows("5.00 ? 10\n5.05 2+ 10"), [lev(5.0, 2, 1, 0.01)])
    assert next(r for r in got if r["run"])["pub"]["E"] == 5.05


def test_two_published_levels_do_not_take_one_level():
    got = published.beside(rows("5.00 2+ 10\n5.10 2+ 20"), [lev(5.09, 2, 1, 0.01), lev(5.3, 2, 1, 0.02)])
    assert {r["pub"]["E"]: r["run"]["E"] for r in got} == {5.10: 5.09, 5.00: 5.3}


# ---------------------------------------------------------------- the server keeps the tables
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "PUBLISHED_FILE", str(tmp_path / "published.json"))
    run = made_run(tmp_path / "run", [(seg("a.dat"), block([1.0, 2.0], 90.0, 0.1, 0.1, 0.01))])
    monkeypatch.setattr(run, "levels", lambda: [lev(2.370, 0.5, 1, 0.034)])
    monkeypatch.setattr(server, "registry_run", lambda i: ({}, run))
    return TestClient(server.app)


def test_tables_are_kept_renamed_and_deleted(client):
    assert client.get("/api/published").json() == dict(tables=[])
    assert client.put("/api/published", json=dict(name=" 13N ", text=TABLE)).status_code == 200
    (t,) = client.get("/api/published").json()["tables"]
    assert t["name"] == "13N" and t["text"] == TABLE
    assert client.put("/api/published", json=dict(name="13N", text="x")).status_code == 409           # another table is not overwritten unasked
    assert client.put("/api/published", json=dict(name="N-13", text="2 1+ 3", old="13N")).status_code == 200
    assert [t["name"] for t in client.get("/api/published").json()["tables"]] == ["N-13"]
    assert client.put("/api/published", json=dict(name="  ", text="")).status_code == 400
    assert client.request("DELETE", "/api/published", params=dict(name="N-13")).status_code == 200 and client.get("/api/published").json() == dict(tables=[])


def test_a_damaged_file_of_tables_is_kept(client, tmp_path):
    (tmp_path / "published.json").write_text('[{"name": "13N", "te')
    assert client.get("/api/published").json() == dict(tables=[])
    assert client.put("/api/published", json=dict(name="a", text="")).status_code == 200
    assert any(p.name.startswith("published.json.damaged") for p in tmp_path.iterdir())


def test_the_comparison_for_the_page(client):
    r = client.post("/api/runs/r/published", json=dict(text=TABLE + "nonsense\n")).json()
    assert r["rows"][0]["run"]["E"] == 2.370 and r["rows"][0]["pub"]["E_text"] == "2.3649(6)" and len(r["bad"]) == 1 and r["fixed"] is False
    json.dumps(r, allow_nan=False)


def test_the_latex_table(client):
    r = client.post("/api/latex", json=dict(run="r", table="published", options=dict(text=TABLE, unit="keV"))).json()
    t = r["tex"]
    assert "$1/2^{+}$ & 2.370 & 2.3649(6) & $34.00$ & 31.7(8)" in t and "($3/2^{+}$) & -- & 6.36 & -- & $<$11" in t and "? & -- & 8.0 & -- & 1500(200)" in t and " 47(7) " in t
    less = client.post("/api/latex", json=dict(run="r", table="published", options=dict(text=TABLE, unit="keV", levels=[]))).json()["tex"]
    assert "2.370" not in less and "2.3649(6)" in less
    assert client.post("/api/latex", json=dict(run="r", table="published", options=dict(text="2.0 nonsense"))).status_code == 400


@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
def test_the_latex_table_compiles(client):
    t = client.post("/api/latex", json=dict(run="r", table="published", options=dict(text=TABLE, unit="keV"))).json()["tex"]
    pdf, log = latex.compile_pdf(t)
    assert pdf and pdf[:4] == b"%PDF", log[-600:]


def test_the_error_keeps_its_place_in_another_unit():
    (r,) = rows("15.11 1+ 43.6(13) eV")
    assert published.in_unit(r, "keV") == "0.0436(13)" and published.in_unit(r, "eV") == "43.6(13)"
    (r,) = rows("16.6 2- 0.30(5) MeV")
    assert published.in_unit(r, "keV") == "300(50)"
