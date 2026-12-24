"""HTTP layer: strict JSON, error bodies, host check, layout endpoints."""
import json
import math
import os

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
