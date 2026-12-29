"""Rebuild figures from saved layouts without the browser.

    python -m azplot.export layout.json [more.json | folder ...] [--formats pdf,png,svg,html]
                            [--dpi 300] [--both] [--legend] [--out DIR]

The files are those of the web app with its matplotlib view (figure_files makes both): pdf, png and svg are
matplotlib, html is the interactive Plotly page (plotly.js inlined, opens offline). The pdf, png and svg of the
Plotly view are drawn by the browser, so only the page can make them.
A settings file saved in the Spectrum tab works too; its formats are pdf, svg, png, jpg and csv.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

from . import plotly_fig, render, scheme
from .run import Run


def run_loader(layout):
    cache = {}

    def get(run_id):
        spec = (layout.get("runs") or {}).get(run_id)
        if not spec:
            return None
        if run_id not in cache:
            cache[run_id] = Run(spec["output_dir"], spec["deck"], spec.get("label"), spec.get("pair_labels"))
        return cache[run_id]
    return get


FORMATS = ("pdf", "png", "svg", "html")
BOTH = (("cross_section", "xs"), ("s_factor", "S"))      # with "both": the end of the file name, the quantity


def figure_files(layout, get, name="figure", formats=("pdf",), dpi=300, both=False, legend=False,
                 quantity_override=None, pictures=None):
    """Every file of a figure, as [(file name, bytes)], and the warnings: name[_cross_section|_s_factor].<format>, then
    with legend name_legend.<format> (a png when only html is asked for). The zip and the folder of the page and the
    command line all come from here. pictures: {(part, format): bytes}, the pdf, png and svg that the browser drew of
    the Plotly view; part is "", "cross_section", "s_factor" or "legend". Without it they are matplotlib's."""
    if not isinstance(formats, (list, tuple)) or not formats or any(f not in FORMATS for f in formats):
        raise ValueError(f"formats must be a list of {', '.join(FORMATS)}, not {formats!r}")
    formats = list(dict.fromkeys(formats))
    files, warnings = [], []
    for part, q in BOTH if both else (("", quantity_override),):
        stem = f"{name}_{part}" if part else name
        for fmt in formats:
            if fmt == "html":
                data, info = plotly_fig.to_html(layout, get, quantity_override=q, title=stem)
            elif pictures is None:
                data, info = render.render(layout, get, fmt=fmt, dpi=dpi, quantity_override=q)
            elif (part, fmt) in pictures:
                data, info = pictures[part, fmt], {"warnings": []}
            else:
                raise ValueError(f"the page sent no {fmt} of the figure {part}".rstrip())
            warnings += info["warnings"]
            files.append((f"{stem}.{fmt}", data))
    for fmt in ([f for f in formats if f != "html"] or ["png"]) if legend else ():
        data = render.render_legend(layout, get, fmt=fmt, dpi=dpi) if pictures is None else pictures.get(("legend", fmt))
        if data:
            files.append((f"{name}_legend.{fmt}", data))
        else:
            warnings.append("no series with a label, so there is no legend file")
    return files, sorted(set(warnings))


def _home_as_tilde(path):
    home = os.path.expanduser("~")
    return "~" + path[len(home):].replace(os.sep, "/") if path == home or path.startswith(home + os.sep) else path


def _tilde_as_home(path):
    return os.path.normpath(os.path.expanduser(path)) if path.startswith("~") else path


def _with_run_paths(layout, change):
    runs = {k: dict(r, **{f: change(r[f]) for f in ("output_dir", "deck") if isinstance(r.get(f), str)})
            if isinstance(r, dict) else r for k, r in (layout.get("runs") or {}).items()}
    return dict(layout, runs=runs)


def shareable(layout):
    """The layout, or the settings of a spectrum, as every file has it: ~ for the home folder, so that sharing it does not give away the user name"""
    return _with_run_paths(layout, _home_as_tilde)


def opened(layout):
    """The same for the page, which compares the folders with those of the run list: full paths"""
    return _with_run_paths(layout, _tilde_as_home)


def layout_file(layout, name):
    """The layout itself, from which this module rebuilds the figure: (file name, bytes)"""
    return f"{name}.layout.json", json.dumps(shareable(render.normalize(layout)), indent=1).encode("utf-8")


def export_layout(layout, out_dir, name, formats=("pdf",), dpi=300, both=False, legend=False, sidecar=True, pictures=None):
    """Write the figure(s), and with sidecar the layout itself (name.layout.json); returns the list of paths written."""
    get = run_loader(layout)
    if scheme.is_scheme(layout):
        files, warnings = [], []
        for fmt in formats:
            data, info = scheme.render(layout, get, fmt, dpi)
            warnings += info["warnings"]
            files.append((f"{name}.{fmt}", data))
        warnings = sorted(set(warnings))
    else:
        files, warnings = figure_files(layout, get, name, formats, dpi, both, legend, pictures=pictures)
        if sidecar:
            files.append(layout_file(layout, name))
    os.makedirs(out_dir, exist_ok=True)
    written = [os.path.join(out_dir, f) for f, _ in files]
    for path, (_, data) in zip(written, files):
        with open(path, "wb") as f:
            f.write(data)
    return written, warnings


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m azplot.export", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("layouts", nargs="+", help="layout .json files or folders of them")
    ap.add_argument("--formats", default="pdf", help="comma list of pdf,png,svg,html (default pdf)")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--both", action="store_true", help="write _cross_section and _s_factor versions")
    ap.add_argument("--legend", action="store_true", help="also write the legend alone, in each format (png for html)")
    ap.add_argument("--out", default=None, help="output folder (default: next to each layout)")
    a = ap.parse_args(argv)
    files, status = [], 0
    formats = [x.strip() for x in a.formats.split(",") if x.strip()]
    for p in a.layouts:
        if os.path.isdir(p):
            # the copy written next to an export (x.layout.json) counts when the layout itself (x.json) is not there
            here = sorted(f for f in glob.glob(os.path.join(p, "*.json"))
                          if not (f.endswith(".layout.json") and os.path.exists(f.removesuffix(".layout.json") + ".json")))
            if not here:
                print(f"FAILED {p}: no layout (.json) in this folder", file=sys.stderr)
                status = 1
            files += here
        else:
            files.append(p)
    for f in files:
        name = os.path.splitext(os.path.basename(f))[0].removesuffix(".layout")
        out_dir = a.out or os.path.dirname(os.path.abspath(f))
        copy_is_input = os.path.realpath(os.path.join(out_dir, f"{name}.layout.json")) == os.path.realpath(f)
        try:
            with open(f, encoding="utf-8") as fh:
                layout = json.load(fh)
            written, warnings = export_layout(layout, out_dir, name, formats, a.dpi, a.both, a.legend,
                                              sidecar=not copy_is_input)
        except Exception as e:  # report and continue with the other layouts
            print(f"FAILED {f}: {e}", file=sys.stderr)
            status = 1
            continue
        for w in warnings:
            print(f"warning ({name}): {w}", file=sys.stderr)
        for p in written:
            print(p)
    return status


if __name__ == "__main__":
    sys.exit(main())
