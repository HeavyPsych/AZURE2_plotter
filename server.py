"""AZURE2 Plotter: local web server.

    python -m uvicorn server:app --host 127.0.0.1 --port 8765      (or ./start.sh)

Listens on localhost only: it reads any local path typed into the page.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import mimetypes
import os
import re
import threading
import time
import urllib.parse
import uuid
import zipfile

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

import matplotlib
import plotly

import codehash
import mcmc_api

# The Python code this process runs (server.py, azplot/*.py), hashed once, as it is loaded. The page is read
# from disk on every request but this code only at startup, so a server not restarted after an update serves a
# page that calls routes it lacks. /api/health reports this hash and the files' hash now; start.sh restarts the
# server when they differ, and the page says so.
CODE = codehash.code_hash()

from azplot import angular, chain_fig, chain_look, chain_stats, latex, markers, names, outputs, physics, plotly_fig, published, render, report, scheme, style
from azplot.azr import find_decks_for_output
from azplot.export import BOTH, export_layout, figure_files, layout_file, opened, shareable
from azplot.run import Run, pair_levels

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state")
LAYOUTS = os.path.join(HERE, "layouts")
DIST = os.path.join(HERE, "web", "dist")
EXAMPLE = os.path.join(HERE, "example", "13N")      # a run for those who have none of their own (its README.md says what it is)
# plotly.js as bundled with the plotly Python package: offline, and the same version that wrote the JSON
PLOTLY_JS = os.path.join(os.path.dirname(plotly.__file__), "package_data", "plotly.min.js")
os.makedirs(STATE, exist_ok=True)
os.makedirs(LAYOUTS, exist_ok=True)
RUNS_FILE = os.path.join(STATE, "runs.json")
PUBLISHED_FILE = os.path.join(STATE, "published.json")
# Windows keeps the types of files in its registry, where .js can be text/plain: a browser refuses such a script
for _ext, _type in {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".woff2": "font/woff2"}.items():
    mimetypes.add_type(_type, _ext)

def _finite(x):
    """NaN and inf (a diverged fit, 'nan' in an output file) become null: strict JSON has no NaN."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _finite(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_finite(v) for v in x]
    return x


class SafeJSONResponse(JSONResponse):
    def render(self, content):
        return json.dumps(_finite(content), ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


app = FastAPI(title="AZURE2 Plotter", default_response_class=SafeJSONResponse)
# only answer requests addressed to this machine by name (blocks DNS-rebinding pages)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


class OwnPagesOnly:
    """A website that is open in the same browser can send requests here too. Its answer stays hidden from it, but the request would be carried
    out: so what can change something is refused unless it comes from a page of this computer, or from a program, which names no origin."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] not in ("GET", "HEAD", "OPTIONS"):
            origin = dict(scope["headers"]).get(b"origin")
            if origin is not None and urllib.parse.urlsplit(origin.decode("latin-1")).hostname not in ("127.0.0.1", "localhost"):
                return await SafeJSONResponse({"detail": "This request came from another website."}, status_code=403)(scope, receive, send)
        return await self.app(scope, receive, send)


app.add_middleware(OwnPagesOnly)


@app.exception_handler(Exception)
def _any_error(request: Request, exc: Exception):
    """Unexpected errors (missing deck, unreadable output) reach the page as a message, not a bare 500."""
    return SafeJSONResponse({"detail": f"{type(exc).__name__}: {exc}"}, status_code=500)

_lock = threading.Lock()
_run_cache = {}
_registry_lock = threading.Lock()        # held from reading the run list to writing it, or two changes at once lose one


# ------------------------------------------------------------------ run registry
_notes = []                              # what the user has to know about the app's own files, until the server stops


def _load_registry():
    """The run list. A damaged one (a power cut while it was written) is put aside and said: the next run that is added would replace it."""
    try:
        with open(RUNS_FILE, encoding="utf-8") as f:
            reg = json.load(f)
        if isinstance(reg, list) and all(isinstance(s, dict) and s.get("id") for s in reg):
            return reg
    except ValueError:
        pass
    except OSError:
        return []
    aside = f"{RUNS_FILE}.damaged-{time.strftime('%Y%m%d-%H%M%S')}"
    try:
        os.replace(RUNS_FILE, aside)
        _notes.append(f"The list of runs (state/{os.path.basename(RUNS_FILE)}) was damaged and could not be read, so it starts empty. The damaged file is "
                      f"kept as {os.path.basename(aside)}. Your runs themselves are not touched: add their folders again.")
    except OSError:
        pass
    return []


def _save_json(path, what):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(what, f, indent=1)
        f.flush()
        os.fsync(f.fileno())             # on the disk before it takes the place of the old file
    os.replace(tmp, path)


def _save_registry(reg):
    _save_json(RUNS_FILE, reg)


@app.get("/api/notes")
def notes():
    return dict(notes=_notes)


def run_from_spec(spec):
    """Cached Run for a spec {output_dir, deck, label, pair_labels}."""
    if not spec:
        return None
    key = json.dumps([spec.get("output_dir"), spec.get("deck"), spec.get("label"),
                      spec.get("pair_labels") or {}], sort_keys=True)
    with _lock:
        r = _run_cache.get(key)
        if r is None:
            r = Run(spec["output_dir"], spec["deck"], spec.get("label"), spec.get("pair_labels"))
            _run_cache[key] = r
        return r


def registry_run(run_id):
    spec = next((s for s in _load_registry() if s["id"] == run_id), None)
    if spec is None:
        raise HTTPException(404, f"no run '{run_id}'")
    return spec, run_from_spec(spec)


def layout_getter(layout):
    runs = layout.get("runs") or {}
    reg = {s["id"]: s for s in _load_registry()}

    def get(run_id):
        spec = runs.get(run_id) or reg.get(run_id)
        if spec and not spec.get("output_dir") and run_id in reg:
            spec = reg[run_id]
        return run_from_spec(spec) if spec and spec.get("output_dir") else None
    return get


def _err(e):
    raise HTTPException(400, f"{type(e).__name__}: {e}")


def _layout_of(body):
    """The request's layout; KeyError or ValueError (both answered 400) when missing or not an object."""
    layout = body["layout"]
    if not isinstance(layout, dict):
        raise ValueError("layout must be a JSON object")
    return layout


# ------------------------------------------------------------------ meta
@app.get("/api/meta")
def meta():
    return dict(palette=style.CB_PALETTE, palette2=style.PALETTE_2, markers=style.SCATTER_SHAPES,
                linestyles=style.LINESTYLES, frames=list(physics.FRAMES),
                defaults=dict(figure=render.DEFAULT_FIGURE, panel=render.DEFAULT_PANEL,
                              series=render.DEFAULT_SERIES, scheme=scheme.DEFAULT, mcmc=chain_fig.DEFAULT),
                mcmc_look=chain_look.for_page(), marks=dict(natural=markers.NATURAL, unnatural=markers.UNNATURAL, parity=markers.PARITY),
                xs_units=list(render.XS_UNITS), s_units=list(render.S_UNITS),
                width_units=list(latex.WIDTH_UNITS), plotly_version=plotly.__version__,
                views=render.VIEWS,
                presets=[dict(name="Single (7.5 x 5 in)", width_in=7.5, height_in=5.0, rows=1, cols=1),
                         dict(name="Grid 2x3 (14 x 9.5 in)", width_in=14.0, height_in=9.5, rows=2, cols=3,
                              sharey="all", supylabel="auto"),
                         dict(name="Column 6x1 (4.5 x 12 in)", width_in=4.5, height_in=12.0, rows=6, cols=1,
                              sharex="all", sharey="all", supylabel="auto"),
                         dict(name="Wide (10 x 6 in)", width_in=10.0, height_in=6.0, rows=1, cols=1),
                         dict(name="Small multiples 4 cols", width_in=12.8, height_in=9.6, rows=4, cols=4)])


# ------------------------------------------------------------------ runs
@app.get("/api/runs")
def list_runs():
    out = []
    for spec in _load_registry():
        item = dict(spec)
        try:
            r = run_from_spec(spec)
            st = r.status()
            sm = r.summary()
            item.update(status=st, total_chi2=sm["total_chi2"], n=sm["n"], problems=sm["problems"],
                        n_segments=len(r.deck.active_data_segments()), ok=True)
        except Exception as e:
            item.update(ok=False, error=f"{type(e).__name__}: {e}")
        out.append(item)
    return out


@app.get("/api/decks")
def decks(output_dir: str):
    od = os.path.expanduser(output_dir)
    if not os.path.isdir(od):
        raise HTTPException(400, f"not a folder: {output_dir}")
    matches = find_decks_for_output(od)
    others = []
    for d in {os.path.dirname(os.path.abspath(od)), os.path.abspath(od)}:
        others += [os.path.join(d, n) for n in sorted(os.listdir(d))
                   if (n.endswith(".azr") or ".azr." in n) and os.path.join(d, n) not in matches]
    return dict(matches=matches, others=sorted(set(others)))


@app.post("/api/runs")
def add_run(body: dict = Body(...)):
    od, deck = body.get("output_dir", "").strip(), body.get("deck", "").strip()
    if not od or not deck:
        raise HTTPException(400, "output_dir and deck are required")
    od, deck = os.path.abspath(os.path.expanduser(od)), os.path.abspath(os.path.expanduser(deck))
    if not os.path.isdir(od):
        raise HTTPException(400, f"not a folder: {od}")
    if not os.path.isfile(deck):
        raise HTTPException(400, f"no such deck: {deck}")
    try:
        r = Run(od, deck, body.get("label"))
        segs, problems = r.segments()
    except Exception as e:
        _err(e)
    spec = dict(id=uuid.uuid4().hex[:8], label=body.get("label") or os.path.basename(od),
                output_dir=od, deck=deck, pair_labels={})
    with _registry_lock:
        _save_registry(_load_registry() + [spec])
    return dict(spec, problems=problems, n_segments=len(segs))


@app.post("/api/example")
def add_example():
    """The run that comes with the app. If it is in the list, that one."""
    od = os.path.join(EXAMPLE, "output")
    for s in _load_registry():
        if os.path.normcase(s["output_dir"]) == os.path.normcase(od):
            return s
    return add_run(dict(output_dir=od, deck=os.path.join(EXAMPLE, "13N.azr"), label="13N example"))


@app.patch("/api/runs/{run_id}")
def edit_run(run_id: str, body: dict = Body(...)):
    with _registry_lock:
        reg = _load_registry()
        for s in reg:
            if s["id"] == run_id:
                if "label" in body:
                    s["label"] = body["label"]
                if "pair_labels" in body:
                    s["pair_labels"] = {str(k): v for k, v in (body["pair_labels"] or {}).items() if v}
                _save_registry(reg)
                return s
    raise HTTPException(404, run_id)


@app.delete("/api/runs/{run_id}")
def delete_run(run_id: str):
    with _registry_lock:
        _save_registry([s for s in _load_registry() if s["id"] != run_id])
    return dict(ok=True)


def _for_page(d, tex="tex"):
    """The names of a channel as the page writes them: html the full one, short_html the short one (azplot/names.py)"""
    d.update({to: names.html(d[k]) for to, k in (("html", tex), ("short_html", "short_tex")) if d.get(k)})
    return d


@app.get("/api/runs/{run_id}/segments")
def run_segments(run_id: str):
    spec, r = registry_run(run_id)
    segs, problems = r.segments()
    for s in segs:
        s["segment_key"] = render.segment_key(r, s["order"])
        _for_page(s, "channel_tex")
        seg = r.deck.active_data_segments()[s["order"] - 1]
        s["band"] = os.path.exists(outputs.output_file(r.output_dir, *outputs.segment_output_key(seg), "out") + ".band")
        s.pop("path", None)
    pairs = [_for_page(r.pair_info(k)) for k in sorted(r.deck.pairs)]
    return dict(segments=segs, problems=problems, extrap=r.extrap_blocks(), angular=angular.offered(r), pairs=pairs, spec=spec)


@app.post("/api/same-data")
def same_data(body: dict = Body(...)):
    """sets: [{run, segment, segment_key}], others: [run id, ...], runs: those of the layout. For each other run, the data set that is
    the same one as each of `sets`, or null (render.same_set). A run or a set that is gone has none."""
    try:
        sets, others, runs = body["sets"], body["others"], body.get("runs") or {}
        if not all(isinstance(x, list) for x in (sets, others)) or not all(isinstance(x, dict) for x in (runs, *sets)):
            raise ValueError("sets and others must be lists, and each set an object")
        get, seen = layout_getter(dict(runs=runs)), {}

        def find(i):                             # each run once: its folder may be on a slow disk
            if i not in seen:
                r = get(i)
                seen[i] = (r, r.segments()[0]) if r else None
            return seen[i]
        orders = [find(q.get("run")) and render.resolve_segment(find(q["run"])[0], q, find(q["run"])[1]) for q in sets]
        return dict(found={i: [render.same_set(find(q["run"])[0], n, find(i)[0], find(q["run"])[1], find(i)[1]) if n and find(i) else None
                               for q, n in zip(sets, orders)] for i in others})
    except Exception as e:
        _err(e)


@app.get("/api/runs/{run_id}/results")
def run_results(run_id: str):
    spec, r = registry_run(run_id)
    chi, segs = r.chi_file(), r.with_chi_file(r.segments()[0])
    for s in segs:
        s.pop("path", None)
        _for_page(s, "channel_tex")
    sm = r.summary()
    for c in sm["channels"]:
        _for_page(c)
    return dict(summary=sm, segments=segs, chi_file=None if chi is None else
                dict(format=chi["format"], total=chi["total"], stale=chi["stale"], mtime=chi["mtime"],
                     rows=len(chi["rows"])), status=r.status(), problems=sm["problems"], left_out=r.left_out())


@app.get("/api/runs/{run_id}/levels")
def run_levels(run_id: str, observed: int = 1):
    spec, r = registry_run(run_id)
    if r.levels() is None:
        return dict(levels=None, note="no parameters.out in this run")
    rows = r.wigner_rows(observed=bool(observed))
    pairs = {k: r.pair_info(k) for k in r.deck.pairs}
    return dict(levels=rows, problems=r.level_notes(), pairs={str(k): _for_page({f: v[f] for f in ("short", "tex", "short_tex")}) for k, v in pairs.items()})


# ------------------------------------------------------------------ published levels, typed by the user (azplot/published.py)
def _published():
    try:
        with open(PUBLISHED_FILE, encoding="utf-8") as f:
            got = json.load(f)
        return [t for t in got if isinstance(t, dict) and isinstance(t.get("name"), str)] if isinstance(got, list) else []
    except FileNotFoundError:
        return []
    except ValueError:                      # damaged: kept beside it, and a new one begins
        os.replace(PUBLISHED_FILE, f"{PUBLISHED_FILE}.damaged-{time.strftime('%Y%m%d-%H%M%S')}")
        return []


@app.get("/api/published")
def published_tables():
    with _registry_lock:
        return dict(tables=_published())


@app.put("/api/published")
def save_published(body: dict = Body(...)):
    """{name, text, source, old}: old is the name of the table that was opened, which this one replaces"""
    t = {k: str(body.get(k) or "") for k in ("name", "text", "source")}
    t["name"], old = t["name"].strip()[:80], body.get("old")
    if not t["name"]:
        raise HTTPException(400, "Type a name for the table")
    with _registry_lock:
        tables = _published()
        if t["name"] != old and any(x["name"] == t["name"] for x in tables):
            raise HTTPException(409, f"There is another table {t['name']}")
        k = next((i for i, x in enumerate(tables) if x["name"] == old), len(tables))
        _save_json(PUBLISHED_FILE, [*tables[:k], t, *tables[k + 1:]])
    return dict(ok=True, name=t["name"])


@app.delete("/api/published")
def delete_published(name: str):
    with _registry_lock:
        _save_json(PUBLISHED_FILE, [t for t in _published() if t["name"] != name])
    return dict(ok=True)


@app.post("/api/runs/{run_id}/published")
def compare_published(run_id: str, body: dict = Body(...)):
    """The levels of a run beside those of a table, which need not be saved. unit: that of the widths in G_text"""
    _, r = registry_run(run_id)
    rows, bad = published.read(body.get("text"))
    unit = body.get("unit") if body.get("unit") in published.SHIFT else "keV"
    fixed = r.fixed_levels()
    out = published.beside(rows, r.levels() or [], fixed)
    for q in out:
        if q["pub"]:
            q["pub"] = {**{k: v for k, v in q["pub"].items() if k != "_G"}, "G_text": published.in_unit(q["pub"], unit)}
    return dict(rows=out, bad=bad, levels=len(r.levels() or []), fixed=bool(fixed) and len(fixed) == len(r.levels() or []))


@app.get("/api/runs/{run_id}/report")
def run_report(run_id: str, format: str = "pdf"):
    """The fit on a few pages (azplot/report.py); as PNG its first one"""
    if format not in ("pdf", "png"):
        raise HTTPException(400, "The report is a PDF or a PNG")
    spec, r = registry_run(run_id)
    if not any(s.get("chi2") is not None for s in r.segments()[0]):
        raise HTTPException(400, "This run has no output with data yet, so there is nothing to report. Run AZURE2 with data first.")
    name = re.sub(r"[^\w.-]+", "_", spec.get("label") or "fit").strip("_") or "fit"
    return Response(report.page(r, spec.get("label") or "", format), media_type=MIME[format], headers=_attachment(f"{name}_report.{format}"))


@app.get("/api/runs/{run_id}/progress")
def run_progress(run_id: str):
    spec, r = registry_run(run_id)
    pr = r.progress()
    calls, chi = pr["calls"], pr["chi2"]
    if len(calls) > 2000:   # thin for the browser, keep the last point
        step = len(calls) // 2000 + 1
        idx = list(range(0, len(calls), step))
        if idx[-1] != len(calls) - 1:
            idx.append(len(calls) - 1)
        calls, chi = [calls[i] for i in idx], [chi[i] for i in idx]
    return dict(pr, calls=calls, chi2=chi, status=r.status())


@app.get("/api/compare")
def compare(a: str, b: str):
    _, ra = registry_run(a)
    _, rb = registry_run(b)
    sa, _ = ra.segments()
    sb, _ = rb.segments()
    pairs = chain_stats.same_pairs(ra, rb)            # each deck numbers its pairs, and names a state by its own energy of it
    of_b = lambda k: pairs.get(k, ("only in A", k)) if k in ra.deck.pairs else k
    as_is = lambda k: k

    def key(s, segs, to):
        name = lambda t: (t["file"], to(t["entrance"]), to(t["exit"]), t["angle"], t["isdiff"])
        return (*name(s), [t["order"] for t in segs if name(t) == name(s)].index(s["order"]))
    ma, mb = {key(s, sa, of_b): s for s in sa}, {key(s, sb, as_is): s for s in sb}
    summary_a, summary_b, joined = ra.summary(), rb.summary(), {}
    for side, S, to in (("a", summary_a, of_b), ("b", summary_b, as_is)):
        for ch in S["channels"]:
            joined.setdefault(tuple(to(k) for k in ch.pop("pair")), {})[side] = ch
    order = lambda q: ((q.get("a") or q["b"])["place"], "a" not in q)
    both_names = lambda q, get: " / ".join(dict.fromkeys(get(q[k]) for k in "ab" if k in q))
    channels = [dict(name=both_names(q, lambda c: c["channel"]), html=both_names(q, lambda c: names.html(c["tex"])),
                     **{k: dict(chi2=q[k]["chi2"], n=q[k]["n"]) if k in q else None for k in "ab"}) for q in sorted(joined.values(), key=order)]
    places = {k: i for i, (k, _) in enumerate(sorted(joined.items(), key=lambda t: order(t[1])))}
    per_n = lambda s: s["chi2"] / s["n"] if s and s.get("chi2") is not None else None
    segs = []
    for k in [*ma, *(k for k in mb if k not in ma)]:         # those of run A, then those that only run B has
        s, t = ma.get(k), mb.get(k)
        segs.append(dict({f: _for_page(s or t, "channel_tex")[f] for f in ("channel", "html", "short_html", "label", "angle", "isdiff", "dist", "theta_range", "source", "file")},
                         place=places.get(k[1:3]), n_a=s["n"] if s else None, chi2n_a=per_n(s), n_b=t["n"] if t else None, chi2n_b=per_n(t)))
    same = lambda c, d: (of_b(c["R"]), c["l"], c.get("mult"), c["s"]) == (d["R"], d["l"], d.get("mult"), d["s"])
    value = lambda c: None if c is None else c["width"] if c["width"] is not None else c["anc"]
    levels = []
    for x, y in pair_levels(ra.levels() or [], rb.levels() or []):
        ca, cb = x["channels"] if x else [], y["channels"] if y else []
        both = [(c, next((d for d in cb if same(c, d)), None)) for c in ca] + \
            [(None, d) for d in cb if not any(same(c, d) for c in ca)]
        # a width (MeV) and an ANC (fm^-1/2) of the same channel are different quantities: kind_b says so
        name = lambda c, d: (ra if c else rb).pair_info((c or d)["R"])
        chans = [dict({k: (c or d).get(k) for k in ("R", "l", "mult", "s", "kind")}, kind_b=d["kind"] if d else None,
                      pair=name(c, d)["short"], html=names.html(name(c, d)["tex"]), a=value(c), b=value(d)) for c, d in both]
        z = x or y
        levels.append(dict(J=z["J"], pi=z["pi"], E_a=x["E"] if x else None, E_b=y["E"] if y else None, channels=chans,
                           total_a=x["total_width"] if x else None, total_b=y["total_width"] if y else None))
    return dict(segments=segs, channels=channels, summary_a=summary_a, summary_b=summary_b, levels=levels)


# ------------------------------------------------------------------ figures
_preview_seq = {}   # page id -> newest preview sequence number seen from that page


@app.post("/api/preview")
def preview(body: dict = Body(...)):
    """PNG + axes geometry. A queued request is dropped if the same page has sent a newer one meanwhile."""
    try:                       # a malformed request is the caller's error (400), not a server error (500)
        seq = int(body.get("seq", 0))
        dpi = float(body.get("dpi", 100))
        layout = _layout_of(body)
    except (KeyError, TypeError, ValueError) as e:
        _err(e)
    client = str(body.get("client", ""))
    if client:
        if client not in _preview_seq and len(_preview_seq) > 100:
            _preview_seq.pop(next(iter(_preview_seq)))
        _preview_seq[client] = max(_preview_seq.get(client, 0), seq)
    with render.RENDER_LOCK:   # wait our turn behind any render in progress
        pass
    if client and seq < _preview_seq.get(client, 0):
        return JSONResponse(dict(superseded=True), status_code=200)
    try:
        png, info = render.render(layout, layout_getter(layout), "png", dpi=dpi,
                                  quantity_override=body.get("quantity_override"), with_axes=True)
    except Exception as e:
        _err(e)
    return dict(info, image=base64.b64encode(png).decode(), dpi=dpi, seq=seq)


MIME = {"pdf": "application/pdf", "png": "image/png", "svg": "image/svg+xml", "html": "text/html", "zip": "application/zip"}


_plotly_seq = {}   # page id -> newest Plotly sequence number seen from that page


@app.post("/api/plotly")
def plotly_preview(body: dict = Body(...)):
    """Plotly figure JSON + per-panel geometry for the page; superseded requests are dropped as for /api/preview."""
    try:                       # a malformed request is the caller's error (400), not a server error (500)
        seq = int(body.get("seq", 0))
        scale = min(4.0, max(0.2, float(body.get("scale") or 1.0)))
        layout = _layout_of(body)
    except (KeyError, TypeError, ValueError) as e:
        _err(e)
    client = str(body.get("client", ""))
    if client:
        if client not in _plotly_seq and len(_plotly_seq) > 100:
            _plotly_seq.pop(next(iter(_plotly_seq)))
        _plotly_seq[client] = max(_plotly_seq.get(client, 0), seq)
    with render.RENDER_LOCK:   # wait our turn behind any render in progress
        pass
    if client and seq < _plotly_seq.get(client, 0):
        return JSONResponse(dict(superseded=True), status_code=200)
    try:
        fig, meta = plotly_fig.build_plotly(layout, layout_getter(layout), body.get("quantity_override"), scale)
        text = '{"figure":' + plotly_fig.to_json(fig) + ',"meta":' + json.dumps(meta, allow_nan=False) + \
            ',"seq":' + str(seq) + "}"
    except Exception as e:
        _err(e)
    return Response(text, media_type="application/json")


@app.get("/api/plotly.min.js")
def plotly_js():
    if not os.path.isfile(PLOTLY_JS):
        raise HTTPException(404, "plotly.min.js not found in the plotly Python package")
    return FileResponse(PLOTLY_JS, media_type="application/javascript",
                        headers={"Cache-Control": "public, max-age=604800"})


# the letters of the PDF of the Plotly view (web/src/plotlyFiles.js): STIX as in the figure, DejaVu Sans for what it lacks
PDF_FONTS = ("STIXGeneral.ttf", "STIXGeneralItalic.ttf", "STIXGeneralBol.ttf", "STIXGeneralBolIta.ttf", "DejaVuSans.ttf")


@app.get("/api/fonts/{name}")
def font(name: str):
    if name not in PDF_FONTS:
        raise HTTPException(404, f"no font {name!r} here")
    return FileResponse(os.path.join(matplotlib.get_data_path(), "fonts", "ttf", name), media_type="font/ttf",
                        headers={"Cache-Control": "public, max-age=604800"})


def _attachment(name):
    """Headers of a download. A header holds only Latin-1, so a name such as α0 also goes percent-encoded (RFC 6266)."""
    plain = re.sub(r"[^\w.-]+", "_", name, flags=re.ASCII)
    return {"Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{urllib.parse.quote(name, safe='')}"}


STARTS = {"pdf": b"%PDF-", "png": b"\x89PNG\r\n\x1a\n", "svg": b"<svg"}


def _pictures(items):
    """The pictures of the Plotly view that the page drew, as figure_files takes them. None without any: matplotlib draws.
    Part and format come from fixed lists, so the page cannot name a file, and the data must begin as its format does."""
    if items is None:
        return None
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        raise ValueError("pictures must be a list of {part, format, data}")
    out = {}
    for i in items:
        part, fmt = i.get("part"), i.get("format")
        if part not in ("", "legend", *(p for p, _ in BOTH)) or fmt not in STARTS:
            raise ValueError(f"unknown picture {part!r}, {fmt!r}")
        data = base64.b64decode(str(i.get("data") or ""), validate=True)
        if not data.startswith(STARTS[fmt]):
            raise ValueError(f"the page sent a {fmt} that is not one")
        out[part, fmt] = data
    return out


def _export_request(body):
    """What /api/export and /api/export/save have in common: file name, formats, dpi, both, legend, pictures"""
    return dict(name=re.sub(r"[^\w.-]+", "_", str(body.get("name") or "figure")),
                formats=body["formats"] if "formats" in body else [body.get("format", "pdf")], dpi=float(body.get("dpi", 300)),
                both=bool(body.get("both")), legend=bool(body.get("legend")), pictures=_pictures(body.get("pictures")))


@app.post("/api/export")
def export(body: dict = Body(...)):
    """The files asked for: one alone as it is, more in one zip with the layout. Warnings go in the header X-Warnings."""
    try:                       # a malformed request is the caller's error (400), not a server error (500)
        layout, ask = _layout_of(body), _export_request(body)
        files, warnings = figure_files(layout, layout_getter(layout), quantity_override=body.get("quantity_override"), **ask)
        if len(files) == 1:
            (name, data), = files
        else:
            name, buf = f"{ask['name']}.zip", io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                for f in (*files, layout_file(layout, ask["name"])):
                    z.writestr(*f)
            data = buf.getvalue()
    except Exception as e:
        _err(e)
    return Response(data, media_type=MIME[name.rsplit(".", 1)[1]], headers={**_attachment(name), **_warnings_header(warnings)})


def _warnings_header(warnings):
    """A header holds only Latin-1, and not much"""
    return {"X-Warnings": urllib.parse.quote(json.dumps([w[:300] for w in warnings[:10]]))} if warnings else {}


@app.post("/api/export/save")
def export_save(body: dict = Body(...)):
    folder = os.path.abspath(os.path.expanduser(body.get("folder", "").strip()))
    if not body.get("folder"):
        raise HTTPException(400, "folder is required")
    try:
        written, warnings = export_layout(_layout_of(body), folder, **_export_request(body))
    except Exception as e:
        _err(e)
    return dict(written=written, warnings=warnings)


@app.post("/api/legend")
def legend(body: dict = Body(...)):
    layout = body["layout"]
    fmt = body.get("format", "png")
    data = render.render_legend(layout, layout_getter(layout), fmt=fmt, dpi=float(body.get("dpi", 300)),
                                ncol=body.get("ncol"), fontsize=body.get("fontsize"))
    if data is None:
        raise HTTPException(400, "no labelled series to put in a legend")
    name = re.sub(r"[^\w.-]+", "_", body.get("name") or "figure")
    return Response(data, media_type=MIME[fmt], headers=_attachment(f"{name}_legend.{fmt}"))


# ------------------------------------------------------------------ spectrum (level scheme of the compound nucleus)
def _scheme_figure(body, fmt, dpi):
    try:
        s = scheme.normalize(body.get("scheme"))
        return scheme.render(s, layout_getter(s), fmt, float(body.get("dpi") or dpi))
    except Exception as e:
        _err(e)


@app.post("/api/scheme")
def scheme_preview(body: dict = Body(...)):
    png, info = _scheme_figure(body, "png", 100)
    return dict(info, image=base64.b64encode(png).decode())


@app.post("/api/scheme/normalize")
def scheme_normalize(body: dict = Body(...), share: int = 0):
    """As normalize_layout"""
    try:
        return (shareable if share else opened)(scheme.normalize(body))
    except Exception as e:
        _err(e)


@app.post("/api/scheme/export")
def scheme_export(body: dict = Body(...)):
    fmt = str(body.get("format", "pdf"))
    data, _ = _scheme_figure(body, fmt, 300)
    name = re.sub(r"[^\w.-]+", "_", str(body.get("name") or "spectrum"))
    return Response(data, media_type=scheme.FORMATS[fmt], headers=_attachment(f"{name}.{fmt}"))


# ------------------------------------------------------------------ LaTeX
@app.post("/api/latex")
def make_latex(body: dict = Body(...)):
    o = dict(body.get("options") or {})
    if o.get("per_table") not in (None, ""):
        try:
            o["per_table"] = int(o["per_table"])
        except (TypeError, ValueError):
            raise HTTPException(400, "levels per table must be a whole number")
        if o["per_table"] < 1:
            raise HTTPException(400, "levels per table must be at least 1")
    else:
        o["per_table"] = None
    spec, r = registry_run(body["run"])
    pl = spec.get("pair_labels") or {}
    levels = o.get("levels")
    try:
        if body["table"] == "widths":
            tex = latex.widths_table(r, levels, o.get("unit", "keV"), o.get("signed", True),
                                     o.get("include_gamma", True), o.get("include_zero", False),
                                     o.get("e_split"), o.get("rotate", True),
                                     o.get("caption"), o.get("label") or "tab:widths", pl, o.get("per_table"),
                                     bool(o.get("notes")))
        elif body["table"] == "wigner":
            flag = o.get("flag_threshold", 1.0)          # None: nothing is marked
            tex = latex.wigner_table(r, levels, o.get("include_gamma", False), o.get("include_zero", False),
                                     o.get("e_split"), o.get("rotate", True),
                                     o.get("caption"), o.get("label") or "tab:wigner", pl,
                                     None if flag is None else float(flag), o.get("per_table"),
                                     bool(o.get("notes")))
        elif body["table"] == "datasets":
            tex = latex.datasets_table(r, o.get("caption") or "Data sets included in the fit",
                                       o.get("label") or "tab:datasets", o.get("sort", "channel"),
                                       o.get("channels"))
        elif body["table"] == "published":
            rows, bad = published.read(o.get("text"))
            if bad or not rows:
                raise HTTPException(400, "The published table cannot be read: " + "; ".join(bad) if bad else "The published table has no levels")
            tex = latex.published_table(r, rows, o.get("unit", "keV"), o.get("caption") or "Level energies and total widths beside published values",
                                        o.get("label") or "tab:published", o.get("source") or "", levels)
        else:
            raise HTTPException(400, f"unknown table {body['table']}")
        problems = r.summary()["problems"]
    except HTTPException:
        raise
    except Exception as e:
        _err(e)
    # a table outlives the page it was made on, so what is missing from it is written in the file too
    return dict(tex="".join(f"% Check: {p}\n" for p in problems) + tex, problems=problems)


@app.post("/api/latex/pdf")
def latex_pdf(body: dict = Body(...)):
    notes = []
    pdf, log = latex.compile_pdf(body["tex"], notes=notes)
    if pdf is None:
        return JSONResponse(dict(error="The table is empty" if log.startswith("There is nothing") else "pdflatex failed", log=log), status_code=422)
    return Response(pdf, media_type="application/pdf", headers=_warnings_header(notes))


# ------------------------------------------------------------------ layouts
def _layout_path(name):
    safe = re.sub(r"[^\w.-]+", "_", name.strip()).removesuffix(".json").removesuffix(".layout")
    if not re.search(r"[^\W_]", safe):
        raise HTTPException(400, "Type a name for the figure: at least one letter or digit.")
    return os.path.join(LAYOUTS, safe + ".json")


@app.get("/api/layouts")
def list_layouts():
    items = []
    for n in sorted(os.listdir(LAYOUTS)):
        if n.endswith(".json") and not n.endswith(".layout.json"):     # those are written next to an export
            p = os.path.join(LAYOUTS, n)
            items.append(dict(name=n[:-5], mtime=os.path.getmtime(p)))
    return items


@app.get("/api/layouts/{name}")
def get_layout(name: str):
    p = _layout_path(name)
    if not os.path.exists(p):
        raise HTTPException(404, name)
    with open(p, encoding="utf-8") as f:
        layout = render.normalize(json.load(f))   # hand-written layouts may leave fields out
    return opened(layout)


@app.put("/api/layouts")                 # the name as a parameter: one with a slash cannot be part of the address
@app.put("/api/layouts/{name}")
def put_layout(name: str, layout: dict = Body(...), replace: int = 1):
    p = _layout_path(name)
    if not replace and os.path.exists(p):
        raise HTTPException(409, f"There is a saved figure named {os.path.basename(p)[:-5]} already.")
    try:
        text = json.dumps(shareable(render.normalize(layout)), indent=1)
    except Exception as e:
        _err(e)
    tmp = f"{p}.{os.urandom(4).hex()}.tmp"          # the saved layout stays as it is until the new one is complete
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return dict(ok=True, path=p, name=os.path.basename(p)[:-5])


@app.delete("/api/layouts/{name}")
def delete_layout(name: str):
    p = _layout_path(name)
    if os.path.exists(p):
        os.remove(p)
    return dict(ok=True)


@app.post("/api/normalize")
def normalize_layout(layout: dict = Body(...), share: int = 0):
    """Every field filled in. share: as a file to download, otherwise as the page needs a file that it opens"""
    return (shareable if share else opened)(render.normalize(layout))


# ------------------------------------------------------------------ MCMC
# the names are looked up at each call, so that a test can put its own in their place
app.include_router(mcmc_api.make_router(lambda i: registry_run(i), lambda: _load_registry(), _attachment))


def _build_id():
    """Identifies the page build being served: Vite renames the bundle when its content changes,
    so the bytes of dist/index.html change exactly when the page does."""
    try:
        with open(os.path.join(DIST, "index.html"), "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()[:12]
    except OSError:
        return None


@app.get("/api/health")
def health():
    # code: the Python code this process loaded at startup; code_files: the same files on disk now; folder: which copy
    # of the app this is, for start.py
    return dict(ok=True, pid=os.getpid(), folder=HERE, build=_build_id(), code=CODE, code_files=codehash.code_hash())


# ------------------------------------------------------------------ static front end
if os.path.isdir(DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(DIST, "assets")), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = os.path.join(DIST, path)
        if path and os.path.isfile(f) and os.path.commonpath([os.path.abspath(f), DIST]) == DIST:
            return FileResponse(f)
        index = os.path.join(DIST, "index.html")
        if not os.path.isfile(index) or os.path.getsize(index) == 0:
            # a crash or forced power-off right after a build can leave dist files empty: say so, not a blank page
            return HTMLResponse(
                "<h3>AZURE2 Plotter: the page build is empty or missing</h3>"
                "<p>web/dist/index.html is empty or missing, for example after a crash during a build. "
                "Rebuild it with <code>./start.sh restart</code> or <code>python start.py</code>, or <code>cd web &amp;&amp; npm run build</code>, "
                "then reload this page.</p>", status_code=503, headers={"Cache-Control": "no-cache"})
        # no-cache: a reload always asks for the current page (the hashed /assets files may be cached)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
else:
    @app.get("/")
    def no_frontend():
        return HTMLResponse("<h3>AZURE2 Plotter API is running.</h3><p>Build the page: "
                            "<code>cd web && npm install && npm run build</code></p>")
