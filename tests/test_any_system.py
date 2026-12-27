"""What has to hold on Windows and macOS as well as on Linux. GitHub runs the whole suite on the three
(.github/workflows/tests.yml); without anybody's AZURE2 runs there, the made-up run below is what gets read and drawn."""
import ast
import base64
import glob
import json
import math
import multiprocessing
import os
import subprocess
import sys

import numpy as np
import pytest
from fastapi.testclient import TestClient

import server
from azplot import blocks, physics, run as run_module
from azplot.azr import parse_deck

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = sorted(glob.glob(os.path.join(HERE, "*.py")) + glob.glob(os.path.join(HERE, "azplot", "*.py")))


def _calls_without_encoding(path):
    """Lines that read or write text in whatever encoding the system prefers: cp1252 on many a Windows."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        name = n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) else ""
        kw = {k.arg: k.value for k in n.keywords}
        mode = kw.get("mode") or (n.args[1] if len(n.args) > 1 else None)
        is_open = isinstance(n.func, ast.Name) and name == "open" and "b" not in getattr(mode, "value", "")
        is_text = name in ("run", "Popen", "check_output") and ("text" in kw or "universal_newlines" in kw)
        if (is_open or is_text or name in ("read_text", "write_text")) and "encoding" not in kw:
            yield f"{os.path.basename(path)}:{n.lineno}"


def test_text_is_read_and_written_as_utf8():
    assert len(SOURCES) > 10
    assert [line for f in SOURCES for line in _calls_without_encoding(f)] == []


def test_the_page_gets_its_file_types_from_the_app_not_from_the_system():
    """Windows takes the types from its registry, where .js can be text/plain: the browser then refuses the script."""
    code = ("import mimetypes; mimetypes.init()\n"
            "for e in ('.js', '.css', '.svg', '.woff2'): mimetypes.add_type('text/plain', e)\n"
            "import server; print(*(mimetypes.guess_type('x' + e)[0] for e in ('.js', '.css', '.svg', '.woff2')))")
    r = subprocess.run([sys.executable, "-c", code], cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    assert r.stdout.split() == ["text/javascript", "text/css", "image/svg+xml", "font/woff2"], r.stderr


def test_wigner_factors_without_fork(monkeypatch):
    """Windows has no "fork"; it was asked for whenever Python runs without a main file (python -c, a notebook)."""
    real = multiprocessing.get_context

    def as_on_windows(method=None):
        if method == "fork":
            raise ValueError("cannot find context for 'fork'")
        return real(method)

    monkeypatch.setattr(multiprocessing, "get_context", as_on_windows)
    monkeypatch.delattr(sys.modules["__main__"], "__file__", raising=False)
    tasks = [(l, 1.0 + 0.1 * k, 1.0, 12.0, 6, 4.0, physics.AMU) for k in range(4) for l in (0, 1)]
    got = run_module._compute_observed(tasks)
    assert len(got) == 8 and got == [run_module._observed_one(t) for t in tasks] and None not in got


# ------------------------------------------------------------------ a whole run, made up
SEP = 1.9435
PAIRS = {1: "0.5 1 0 1 0 1.00783 12 1 6 {s} {s} 0 0 0 0 4.2 0 0 0".format(s=SEP),
         2: "0 1 1.5 -1 0 4.0026 9.01333 2 5 {s} 9.4960 0 0 0 0 5.1 0 0 0".format(s=SEP)}
ANGLES = (60, 120)


@pytest.fixture()
def made_up(tmp_path):
    """A deck with two channels and four levels, and its output, in folders whose names are not plain ASCII.
    Every point lies one error above the fit, so the chi-square of a data set is its number of points."""
    d = tmp_path / "São João, χ²" / "out put"
    d.mkdir(parents=True)
    levels = [(0.5, 1, 2.365), (1.5, -1, 3.502), (2.5, 1, 3.547), (1.5, 1, 6.886)]
    rows = [f"{J} {pi} {E} 1 1 {pair} 1 {2 * l} {n} 1 0 0.1 {PAIRS[pair]}"
            for n, (J, pi, E) in enumerate(levels, 1) for pair, l in ((1, 1), (2, 2))]
    segs = [f"1 1 1 0.4 2.0 {a} {a} 1 1.0 0 0 0.0 0.0 0 data/set{a}.dat" for a in ANGLES]
    config = ["true", "out put/   #Full Path to Output Directory", "checks/   #Full Path to Checks Directory", "none"]
    deck = d.parent / "fit.azr"
    deck.write_text("\n".join(["<config>", *config, "</config>", "<levels>", *rows, "</levels>", "<segmentsData>", *segs,
                               "</segmentsData>", "<segmentsTest>", "</segmentsTest>", ""]), encoding="utf-8")
    pair = parse_deck(str(deck)).pairs[1]
    out = []
    for a in ANGLES:
        ecm = np.linspace(0.4, 2.0, 12) * pair.m2 / (pair.m1 + pair.m2)
        for e, th in zip(ecm, blocks.theta_cm(a, ecm, pair, pair)):
            fit = 0.05 + 0.2 / (1 + ((e - 0.42) / 0.05) ** 2)
            out.append(" ".join(f"{x:.6e}" for x in (e, e + SEP, th, fit, e * fit, 1.1 * fit, 0.1 * fit, 1.1 * e * fit, 0.1 * e * fit)))
        out.append("")
    (d / "AZUREOut_aa=1_R=1.out").write_text("\n".join(out) + "\n", encoding="utf-8")          # AZURE2 ends each block with an empty line
    par = []
    for J, pi, E in levels:
        par.append(f"J = {J}{'+' if pi > 0 else '-'}  E_level = {E:.4f} MeV  ITERATIONS =     0")
        par += [f"  R =  {p}  l =   {l}  s =  0.5  {'G' if E > thr else 'C'}  =    31.500000 {'keV' if E > thr else 'fm^(-1/2)'}"
                "     g_int =     0.200000 MeV^(1/2)   g_ext =  (0.000000,0.000000) MeV^(1/2) "
                for p, l, thr in ((1, 1, SEP), (2, 2, 9.496))]
        par.append("")
    (d / "parameters.out").write_text("\n".join(par), encoding="utf-8")
    return str(d), str(deck)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    layouts = tmp_path / "layouts"
    layouts.mkdir()
    monkeypatch.setattr(server, "LAYOUTS", str(layouts))
    monkeypatch.setattr(server, "RUNS_FILE", str(tmp_path / "runs.json"))
    monkeypatch.setattr(run_module, "CACHE_DIR", str(tmp_path / "cache"))
    for home in ("HOME", "USERPROFILE"):                  # Linux and macOS, Windows
        monkeypatch.setenv(home, str(tmp_path))
    return TestClient(server.app)


def test_a_run_from_its_folder_to_figure_and_table(client, made_up, tmp_path):
    folder, deck = made_up
    assert client.get("/api/decks", params={"output_dir": folder}).json()["matches"] == [deck]
    r = client.post("/api/runs", json={"output_dir": folder, "deck": deck, "label": "χ² fit, α₀"})
    assert r.status_code == 200 and r.json()["problems"] == [], r.text
    run = client.get("/api/runs").json()[0]
    assert run["label"] == "χ² fit, α₀" and run["output_dir"] == folder

    res = client.get(f"/api/runs/{run['id']}/results").json()
    assert [s["n"] for s in res["segments"]] == [12, 12]
    assert res["summary"]["total_chi2"] == pytest.approx(24, rel=1e-4)
    levels = client.get(f"/api/runs/{run['id']}/levels").json()["levels"]
    assert [round(lv["E"], 3) for lv in levels] == [2.365, 3.502, 3.547, 6.886]

    layout = {"runs": {run["id"]: {k: run[k] for k in ("output_dir", "deck", "label")}},
              "panels": [{"row": 0, "col": 0, "title": "$^{12}$C(p,p) χ²",
                          "series": [{"run": run["id"], "kind": k, "segment": 1} for k in ("data", "fit")]}]}
    p = client.post("/api/preview", json={"layout": layout, "dpi": 60}).json()
    assert p["warnings"] == [] and base64.b64decode(p["image"]).startswith(b"\x89PNG")
    for fmt, head in (("pdf", b"%PDF"), ("svg", b"<?xml"), ("html", b"<")):
        assert client.post("/api/export", json={"layout": layout, "format": fmt, "name": "f"}).content.lstrip().startswith(head)
    view = client.post("/api/plotly", json={"layout": layout}).json()
    assert view["meta"]["warnings"] == [] and len(view["figure"]["data"]) >= 2
    tex = client.post("/api/latex", json={"run": run["id"], "table": "widths", "options": {}}).json()["tex"]
    assert "31.5" in tex

    # saved under ~, and back as the path in the run list, so that the page recognises the run
    assert client.put("/api/layouts/fig", json=layout).status_code == 200
    saved = json.loads((tmp_path / "layouts" / "fig.json").read_text(encoding="utf-8"))["runs"][run["id"]]
    assert saved["output_dir"] == "~/São João, χ²/out put" and saved["deck"] == "~/São João, χ²/fit.azr"
    back = client.get("/api/layouts/fig").json()["runs"][run["id"]]
    assert (back["output_dir"], back["deck"]) == (folder, deck)


def test_energy_shift_of_a_segment():
    """"shift error varied" before the file name, as AZURE2's SegLine reads them."""
    from azplot.azr import _parse_seg_line
    s = _parse_seg_line("1 1 1 0.4 2.0 60 60 1 1.0 0 5.0 0.01 0.02 1 data/a.dat", 1, ".")
    assert (s.eshift, s.eshift_error, s.eshift_free, s.raw_path) == (0.01, 0.02, True, "data/a.dat")
