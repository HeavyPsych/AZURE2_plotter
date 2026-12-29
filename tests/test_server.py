"""HTTP layer: strict JSON, error bodies, host check, layout endpoints."""
import base64
import io
import json
import math
import os
import zipfile
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

import server


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "LAYOUTS", str(tmp_path))
    monkeypatch.setattr(server, "RUNS_FILE", str(tmp_path / "runs.json"))
    return TestClient(server.app, raise_server_exceptions=False)


def _route(path, fn):
    """Register a test-only GET route ahead of the SPA catch-all (which would otherwise answer it)."""
    if not any(getattr(r, "path", None) == path for r in server.app.routes):
        server.app.get(path)(fn)
        server.app.router.routes.insert(0, server.app.router.routes.pop())


def test_non_finite_floats_become_null(client):
    _route("/api/_test_nan", lambda: {"a": math.nan, "b": [1.0, math.inf, -math.inf], "c": {"d": 2.5}})
    r = client.get("/api/_test_nan")
    assert r.status_code == 200
    assert json.loads(r.text) == {"a": None, "b": [1.0, None, None], "c": {"d": 2.5}}   # strict JSON parses


def test_unexpected_error_is_json_with_detail(client):
    def boom():
        raise ValueError("deck has no <levels>")
    _route("/api/_test_boom", boom)
    r = client.get("/api/_test_boom")
    assert r.status_code == 500
    assert r.json()["detail"] == "ValueError: deck has no <levels>"


def test_foreign_host_rejected(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/api/health", headers={"host": "127.0.0.1:8765"}).status_code == 200
    assert client.get("/api/health", headers={"host": "localhost:8765"}).status_code == 200


def test_health_reports_the_code_loaded_at_startup(client, monkeypatch):
    """"code" is the hash taken at import, "code_files" the files now: start.sh and the page compare them to
    notice a server older than its code (2026-12-17: an old process answered POST /api/plotly with 405)."""
    import codehash
    h = client.get("/api/health").json()
    assert set(h) >= {"ok", "pid", "build", "code", "code_files"}
    assert h["code"] == server.CODE and len(h["code"]) == 12
    assert h["code_files"] == codehash.code_hash()
    monkeypatch.setattr(server, "CODE", "0123456789ab")      # as if the files changed after startup
    h = client.get("/api/health").json()
    assert h["code"] == "0123456789ab" and h["code_files"] == codehash.code_hash()


def test_partial_layout_comes_back_normalised(client, tmp_path):
    (tmp_path / "hand.json").write_text(json.dumps({"panels": [{"row": 0, "col": 0}]}), encoding="utf-8")
    L = client.get("/api/layouts/hand").json()
    assert L["figure"]["rows"] >= 1 and "legend" in L["figure"]
    assert L["panels"][0]["series"] == [] and "quantity" in L["panels"][0]


def test_put_returns_sanitised_name(client, tmp_path):
    r = client.put("/api/layouts/my fig!", json={"panels": []})
    assert r.status_code == 200 and r.json()["name"] == "my_fig_"
    assert (tmp_path / "my_fig_.json").exists()
    assert client.get("/api/layouts/" + r.json()["name"]).status_code == 200


def test_per_table_validated(client):
    for bad, msg in (("x", "whole number"), (0, "at least 1")):
        r = client.post("/api/latex", json={"run": "none", "table": "widths", "options": {"per_table": bad}})
        assert r.status_code == 400 and msg in r.json()["detail"]


# the server gives out the page only if there was one when it started
needs_page = pytest.mark.skipif(not os.path.isdir(server.DIST), reason="the page is not built (python start.py builds it)")


def _dist(tmp_path, index):
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True)
    if index is not None:
        (d / "index.html").write_text(index, encoding="utf-8")
    return str(d)


@needs_page
@pytest.mark.parametrize("index", ["", None], ids=["empty", "missing"])
def test_broken_page_build_explains_itself(client, tmp_path, monkeypatch, index):
    # a crash right after a build left 0-byte dist files: the page was blank with no hint (2026-12-12)
    monkeypatch.setattr(server, "DIST", _dist(tmp_path, index))
    r = client.get("/")
    assert r.status_code == 503
    assert "start.sh restart" in r.text and "npm run build" in r.text
    assert client.get("/figure").status_code == 503          # client-side routes fall back to the page too


@needs_page
def test_good_page_build_is_served(client, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DIST", _dist(tmp_path, '<!doctype html><script src="/assets/x.js"></script>'))
    r = client.get("/")
    assert r.status_code == 200 and "/assets/x.js" in r.text
    assert r.headers["cache-control"] == "no-cache"


def test_malformed_preview_and_export_requests_are_400(client):
    """a request the server cannot read is the caller's error (400), not a server error (500)"""
    for url, body in [("/api/preview", {"layout": {}, "dpi": "abc"}), ("/api/preview", {"layout": {}, "seq": "x"}),
                      ("/api/preview", {"dpi": 100}), ("/api/preview", {"layout": "nope"}),
                      ("/api/export", {"layout": {}, "dpi": "abc"}), ("/api/export", {"dpi": 100}),
                      ("/api/export", {"layout": [1, 2]})]:
        assert client.post(url, json=body).status_code == 400, (url, body)


def test_saved_layouts_do_not_name_the_home_folder(client, tmp_path, monkeypatch):
    """layouts/ is in git: a saved figure says ~, and the page still gets the full path it compares with the run list."""
    home = str(tmp_path / "someone")
    for var in ("HOME", "USERPROFILE"):                  # Linux and macOS, Windows
        monkeypatch.setenv(var, home)
    runs = {"a": {"output_dir": os.path.join(home, "fits", "out"), "deck": os.path.join(home, "fits", "x.azr"), "label": "A"},
            "b": {"output_dir": os.path.join(home + "2", "out"), "deck": os.path.join(home + "2", "y.azr"), "label": "B"}}
    assert client.put("/api/layouts/fig", json={"runs": runs, "panels": []}).status_code == 200
    saved = json.loads((tmp_path / "fig.json").read_text(encoding="utf-8"))["runs"]
    assert saved["a"]["output_dir"] == "~/fits/out" and saved["a"]["deck"] == "~/fits/x.azr"
    assert saved["b"] == runs["b"]                       # another user's folder is not ours to shorten
    assert client.get("/api/layouts/fig").json()["runs"] == runs


def test_no_file_that_leaves_the_app_names_the_home_folder(client, tmp_path, monkeypatch):
    """2026-12-29: saved figures said ~, but the layout in the zip, a downloaded one and the settings of a spectrum had the full paths"""
    home = str(tmp_path / "someone")
    for var in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(var, home)
    runs = {"a": {"output_dir": os.path.join(home, "fits", "out"), "deck": os.path.join(home, "fits", "x.azr"), "label": "A"}}
    short = {"a": {"output_dir": "~/fits/out", "deck": "~/fits/x.azr", "label": "A"}}
    layout, spectrum = {"runs": runs, "panels": []}, {"type": "scheme", "run": "a", "runs": runs}
    with zipfile.ZipFile(io.BytesIO(client.post("/api/export", json={"layout": layout, "formats": ["pdf", "svg"], "dpi": 50, "name": "g"}).content)) as z:
        assert json.loads(z.read("g.layout.json"))["runs"] == short
    client.post("/api/export/save", json={"layout": layout, "formats": ["pdf"], "name": "g", "folder": str(tmp_path / "out")})
    assert json.loads((tmp_path / "out" / "g.layout.json").read_text(encoding="utf-8"))["runs"] == short
    for route, what in (("/api/normalize", layout), ("/api/scheme/normalize", spectrum)):
        file = client.post(route + "?share=1", json=what).json()                             # Download, Save settings
        assert file["runs"] == short, route
        assert client.post(route, json=file).json()["runs"] == runs, "opened again, the page gets the paths it compares with the run list"


def test_one_zip_holds_both_figures_in_every_ticked_format(client):
    r = client.post("/api/export", json={"layout": {}, "both": True, "formats": ["pdf", "svg", "png"], "dpi": 50, "name": "g"})
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip" and 'filename="g.zip"' in r.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert sorted(z.namelist()) == sorted(["g.layout.json", *(f"g_{q}.{f}" for q in ("cross_section", "s_factor") for f in ("pdf", "svg", "png"))])
        assert all(b"<svg" in z.read(f"g_{q}.svg")[:1000] for q in ("cross_section", "s_factor"))
        assert z.read("g_s_factor.pdf")[:4] == b"%PDF" and z.read("g_s_factor.png")[1:4] == b"PNG"


def test_the_zip_with_one_format_and_with_a_wrong_one(client):
    ask = lambda **k: client.post("/api/export", json={"layout": {}, "both": True, "dpi": 50, "name": "g", **k})
    with zipfile.ZipFile(io.BytesIO(ask(format="svg").content)) as z:                    # as before
        assert sorted(z.namelist()) == ["g.layout.json", "g_cross_section.svg", "g_s_factor.svg"]
    for wrong in (["pdf", "doc"], ["jpg"], "pdf", [1]):
        assert ask(formats=wrong).status_code == 400


def test_a_single_file_comes_as_it_is(client):
    ask = lambda **k: client.post("/api/export", json={"layout": {}, "dpi": 50, "name": "g", **k})
    for formats, kind, head in ((["svg"], "image/svg+xml", b"<?xml"), (["pdf", "pdf"], "application/pdf", b"%PDF")):
        r = ask(formats=formats)
        assert r.status_code == 200 and r.headers["content-type"].startswith(kind) and r.content.startswith(head)
        assert f'filename="g.{formats[0]}"' in r.headers["content-disposition"]
    assert ask(formats=[]).status_code == 400
    r = ask(formats=["pdf"], legend=True)                # nothing to put in a legend: the figure alone, and the page is told
    assert r.content[:4] == b"%PDF" and "legend" in json.loads(unquote(r.headers["x-warnings"]))[0]


PDF, PNG, SVG = b"%PDF-1.3 drawn", b"\x89PNG\r\n\x1a\n drawn", "<svg>dσ/dΩ</svg>".encode()


def _pictures(*items):
    return [{"part": part, "format": fmt, "data": base64.b64encode(data).decode()} for part, fmt, data in items]


def test_the_pictures_of_the_plotly_view_are_packed_as_they_are(client, tmp_path):
    both = [(q, f, d + q.encode()) for q in ("cross_section", "s_factor") for f, d in (("pdf", PDF), ("svg", SVG))]
    body = {"layout": {}, "name": "g", "formats": ["pdf", "svg", "html"], "both": True, "legend": True,
            "pictures": _pictures(*both, ("legend", "pdf", PDF), ("legend", "svg", SVG))}
    want = {**{f"g_{q}.{f}": d for q, f, d in both}, "g_legend.pdf": PDF, "g_legend.svg": SVG}
    with zipfile.ZipFile(io.BytesIO(client.post("/api/export", json=body).content)) as z:
        assert {n: z.read(n) for n in want} == want
        pages = ["g_cross_section.html", "g_s_factor.html"]                               # the server writes these
        assert sorted(z.namelist()) == sorted([*want, *pages, "g.layout.json"]) and all(b"plotly.js" in z.read(n) for n in pages)
        packed = {n: z.read(n) for n in z.namelist()}
    r = client.post("/api/export/save", json={**body, "folder": str(tmp_path / "out")})
    assert r.status_code == 200 and {p.name: p.read_bytes() for p in (tmp_path / "out").iterdir()} == packed


def test_pictures_that_are_not_what_they_say_are_refused(client, tmp_path):
    good = _pictures(("", "pdf", PDF))
    for bad in (good + _pictures(("../x", "pdf", PDF)), good + _pictures(("", "exe", PDF)), _pictures(("", "pdf", PNG)), _pictures(("", "pdf", b"")),
                [{**good[0], "data": good[0]["data"] + "%%%"}], [{"part": "", "format": "pdf"}], ["x"], "x", [], _pictures(("", "png", PNG))):
        for url in ("/api/export", "/api/export/save"):
            r = client.post(url, json={"layout": {}, "name": "g", "formats": ["pdf"], "pictures": bad, "folder": str(tmp_path / "out")})
            assert r.status_code == 400, (url, bad)
    assert not (tmp_path / "out").exists()               # refused before anything is written
    assert client.post("/api/export", json={"layout": {}, "formats": ["pdf"], "pictures": good}).content == PDF


def test_the_fonts_of_the_pdf(client):
    for name in ("STIXGeneral", "STIXGeneralItalic", "STIXGeneralBol", "STIXGeneralBolIta", "DejaVuSans"):
        r = client.get(f"/api/fonts/{name}.ttf")
        assert r.status_code == 200 and r.content[:4] == b"\0\1\0\0" and r.headers["content-type"] == "font/ttf"
    assert client.get("/api/fonts/cmr10.ttf").status_code == 404


def test_the_example_is_added_once(client):
    """A second click opens the one that is there, also under the name that it got"""
    first = client.post("/api/example").json()
    assert first["label"] == "13N example" and first["problems"] == [] and first["n_segments"] == 16
    client.patch(f"/api/runs/{first['id']}", json={"label": "to play with"})
    assert client.post("/api/example").json()["id"] == first["id"]
    runs = client.get("/api/runs").json()
    assert [(r["label"], r["ok"]) for r in runs] == [("to play with", True)]
    client.delete(f"/api/runs/{first['id']}")
    assert client.post("/api/example").json()["label"] == "13N example"


def test_a_number_that_is_none_is_null_wherever_it_stands():
    """2026-12-29: a second _finite further down took the place of the first, and it did not look into tuples"""
    nan, inf = float("nan"), float("inf")
    assert json.loads(server.SafeJSONResponse({"a": (1.0, nan), "b": [{"c": (inf,)}]}).body) == {"a": [1.0, None], "b": [{"c": [None]}]}


@pytest.mark.parametrize("origin, code", [(None, 200), ("http://127.0.0.1:8765", 200), ("http://localhost:5173", 200), ("https://example.org", 403),
                                          ("http://127.0.0.1.example.org", 403), ("null", 403)])
def test_another_website_cannot_change_anything(tmp_path, monkeypatch, origin, code):
    """A page that is open in the same browser can send requests here. Those with JSON the browser stops, but not one without a body."""
    monkeypatch.setattr(server, "RUNS_FILE", str(tmp_path / "runs.json"))
    api = TestClient(server.app, raise_server_exceptions=False)
    assert api.post("/api/example", headers={"Origin": origin} if origin else {}).status_code == code
    assert len(api.get("/api/runs", headers={"Origin": origin} if origin else {}).json()) == (code == 200)
