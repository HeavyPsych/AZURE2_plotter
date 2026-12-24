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
import urllib.parse
import uuid
import zipfile

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

import plotly

import codehash
import mcmc_api

# The Python code this process runs (server.py, azplot/*.py), hashed once, as it is loaded. The page is read
# from disk on every request but this code only at startup, so a server not restarted after an update serves a
# page that calls routes it lacks. /api/health reports this hash and the files' hash now; start.sh restarts the
# server when they differ, and the page says so.
CODE = codehash.code_hash()

from azplot import chain_fig, latex, outputs, physics, plotly_fig, render, scheme, style
from azplot.azr import find_decks_for_output
from azplot.export import export_layout
from azplot.run import Run, pair_levels

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state")
LAYOUTS = os.path.join(HERE, "layouts")
DIST = os.path.join(HERE, "web", "dist")
# plotly.js as bundled with the plotly Python package: offline, and the same version that wrote the JSON
PLOTLY_JS = os.path.join(os.path.dirname(plotly.__file__), "package_data", "plotly.min.js")
os.makedirs(STATE, exist_ok=True)
os.makedirs(LAYOUTS, exist_ok=True)
RUNS_FILE = os.path.join(STATE, "runs.json")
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


@app.exception_handler(Exception)
def _any_error(request: Request, exc: Exception):
    """Unexpected errors (missing deck, unreadable output) reach the page as a message, not a bare 500."""
    return SafeJSONResponse({"detail": f"{type(exc).__name__}: {exc}"}, status_code=500)

_lock = threading.Lock()
_run_cache = {}
_registry_lock = threading.Lock()        # held from reading the run list to writing it, or two changes at once lose one


# ------------------------------------------------------------------ run registry
def _load_registry():
    try:
        with open(RUNS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _save_registry(reg):
    tmp = RUNS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(reg, f, indent=1)
    os.replace(tmp, RUNS_FILE)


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


@app.get("/api/runs/{run_id}/segments")
def run_segments(run_id: str):
    spec, r = registry_run(run_id)
    segs, problems = r.segments()
    for s in segs:
        s["segment_key"] = render.segment_key(r, s["order"])
        seg = r.deck.active_data_segments()[s["order"] - 1]
        s["band"] = os.path.exists(outputs.output_file(r.output_dir, *outputs.segment_output_key(seg), "out") + ".band")
        s.pop("path", None)
    pairs = [r.pair_info(k) for k in sorted(r.deck.pairs)]
    return dict(segments=segs, problems=problems, extrap=r.extrap_blocks(), pairs=pairs, spec=spec)


@app.get("/api/runs/{run_id}/results")
def run_results(run_id: str):
    spec, r = registry_run(run_id)
    segs, problems = r.segments()
    chi = r.chi_file()
    if chi and len(chi["rows"]) == len(segs) and not problems:      # its rows are the segments of the deck that was run
        for s, c in zip(segs, chi["rows"]):
            s["chi2_file"] = c["chi2"] if c["chi2"] is not None else (c["chi2_per_n"] * s["n"] if s["n"] else None)
    for s in segs:
        s.pop("path", None)
    sm = r.summary()
    return dict(summary=sm, segments=segs, chi_file=None if chi is None else
                dict(format=chi["format"], total=chi["total"], stale=chi["stale"], mtime=chi["mtime"],
                     rows=len(chi["rows"])), status=r.status(), problems=sm["problems"])


@app.get("/api/runs/{run_id}/levels")
def run_levels(run_id: str, observed: int = 1):
    spec, r = registry_run(run_id)
    if r.levels() is None:
        return dict(levels=None, note="no parameters.out in this run")
    rows = r.wigner_rows(observed=bool(observed))
    pairs = {k: r.pair_info(k) for k in r.deck.pairs}
    return dict(levels=rows, problems=r.level_notes(), pairs={str(k): dict(short=v["short"], tex=v["tex"]) for k, v in pairs.items()})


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

    def key(s, segs):
        name = lambda t: (t["file"], t["entrance"], t["exit"], t["angle"], t["isdiff"])
        return (*name(s), [t["order"] for t in segs if name(t) == name(s)].index(s["order"]))
    ma, mb = {key(s, sa): s for s in sa}, {key(s, sb): s for s in sb}
    per_n = lambda s: s["chi2"] / s["n"] if s and s.get("chi2") is not None else None
    segs = []
    for k in [*ma, *(k for k in mb if k not in ma)]:         # those of run A, then those that only run B has
        s, t = ma.get(k), mb.get(k)
        segs.append(dict({f: (s or t)[f] for f in ("channel", "label", "angle", "isdiff", "source", "file")},
                         n_a=s["n"] if s else None, chi2n_a=per_n(s), n_b=t["n"] if t else None, chi2n_b=per_n(t)))
    same = lambda c, d: (c["R"], c["l"], c.get("mult"), c["s"]) == (d["R"], d["l"], d.get("mult"), d["s"])
    value = lambda c: None if c is None else c["width"] if c["width"] is not None else c["anc"]
    levels = []
    for x, y in pair_levels(ra.levels() or [], rb.levels() or []):
        ca, cb = x["channels"] if x else [], y["channels"] if y else []
        both = [(c, next((d for d in cb if same(c, d)), None)) for c in ca] + \
            [(None, d) for d in cb if not any(same(c, d) for c in ca)]
        # a width (MeV) and an ANC (fm^-1/2) of the same channel are different quantities: kind_b says so
        chans = [dict({k: (c or d).get(k) for k in ("R", "l", "mult", "s", "kind")}, kind_b=d["kind"] if d else None,
                      a=value(c), b=value(d)) for c, d in both]
        z = x or y
        levels.append(dict(J=z["J"], pi=z["pi"], E_a=x["E"] if x else None, E_b=y["E"] if y else None, channels=chans,
                           total_a=x["total_width"] if x else None, total_b=y["total_width"] if y else None))
    return dict(segments=segs, summary_a=ra.summary(), summary_b=rb.summary(), levels=levels,
                pairs={str(k): r.pair_info(k)["short"] for r in (rb, ra) for k in r.deck.pairs})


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


MIME = {"pdf": "application/pdf", "png": "image/png", "svg": "image/svg+xml", "html": "text/html"}


def _figure_bytes(layout, get, fmt, dpi, quantity_override, name):
    """One exported figure: html is the interactive Plotly page, the other formats are matplotlib."""
    if fmt == "html":
        return plotly_fig.to_html(layout, get, quantity_override, title=name)[0]
    if fmt not in MIME:
        raise ValueError(f"unknown format {fmt!r}")
    return render.render(layout, get, fmt, dpi=dpi, quantity_override=quantity_override)[0]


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


def _attachment(name):
    """Headers of a download. A header holds only Latin-1, so a name such as α0 also goes percent-encoded (RFC 6266)."""
    plain = re.sub(r"[^\w.-]+", "_", name, flags=re.ASCII)
    return {"Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{urllib.parse.quote(name, safe='')}"}


@app.post("/api/export")
def export(body: dict = Body(...)):
    try:                       # a malformed request is the caller's error (400), not a server error (500)
        layout = _layout_of(body)
        fmt = str(body.get("format", "pdf"))
        dpi = float(body.get("dpi", 300))
        name = re.sub(r"[^\w.-]+", "_", str(body.get("name") or "figure"))
        get = layout_getter(layout)
    except (KeyError, TypeError, ValueError) as e:
        _err(e)
    try:
        if body.get("both"):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                for suffix, q in (("cross_section", "xs"), ("s_factor", "S")):
                    data = _figure_bytes(layout, get, fmt, dpi, q, f"{name}_{suffix}")
                    z.writestr(f"{name}_{suffix}.{fmt}", data)
                z.writestr(f"{name}.layout.json", json.dumps(render.normalize(layout), indent=1))
            return Response(buf.getvalue(), media_type="application/zip",
                            headers=_attachment(f"{name}.zip"))
        data = _figure_bytes(layout, get, fmt, dpi, body.get("quantity_override"), name)
    except Exception as e:
        _err(e)
    return Response(data, media_type=MIME[fmt], headers=_attachment(f"{name}.{fmt}"))


@app.post("/api/export/save")
def export_save(body: dict = Body(...)):
    folder = os.path.abspath(os.path.expanduser(body.get("folder", "").strip()))
    if not body.get("folder"):
        raise HTTPException(400, "folder is required")
    name = re.sub(r"[^\w.-]+", "_", body.get("name") or "figure")
    try:
        written, warnings = export_layout(body["layout"], folder, name, body.get("formats") or ["pdf"],
                                          float(body.get("dpi", 300)), bool(body.get("both")),
                                          bool(body.get("legend")))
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
def scheme_normalize(body: dict = Body(...)):
    try:
        return scheme.normalize(body)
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
    pdf, log = latex.compile_pdf(body["tex"])
    if pdf is None:
        return JSONResponse(dict(error="pdflatex failed", log=log), status_code=422)
    return Response(pdf, media_type="application/pdf")


# ------------------------------------------------------------------ layouts
def _home_as_tilde(path):
    home = os.path.expanduser("~")
    return "~" + path[len(home):].replace(os.sep, "/") if path == home or path.startswith(home + os.sep) else path


def _tilde_as_home(path):
    return os.path.normpath(os.path.expanduser(path)) if path.startswith("~") else path


def _with_run_paths(layout, change):
    """The layout with its runs' folders and decks changed. Saved layouts say ~ for the home folder, so that sharing one
    does not give away the user name; the page compares paths with the run list, so it gets full ones."""
    runs = {k: dict(r, **{f: change(r[f]) for f in ("output_dir", "deck") if isinstance(r.get(f), str)})
            if isinstance(r, dict) else r for k, r in (layout.get("runs") or {}).items()}
    return dict(layout, runs=runs)


def _layout_path(name):
    safe = re.sub(r"[^\w.-]+", "_", name).removesuffix(".json").removesuffix(".layout")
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
    return _with_run_paths(layout, _tilde_as_home)


@app.put("/api/layouts/{name}")
def put_layout(name: str, layout: dict = Body(...)):
    p = _layout_path(name)
    try:
        text = json.dumps(_with_run_paths(render.normalize(layout), _home_as_tilde), indent=1)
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
def normalize_layout(layout: dict = Body(...)):
    return render.normalize(layout)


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
