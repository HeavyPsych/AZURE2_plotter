"""Rebuild figures from saved layouts without the browser.

    python -m azplot.export layout.json [more.json | folder ...] [--formats pdf,png,svg,html]
                            [--dpi 300] [--both] [--legend] [--out DIR]

Uses the same renderers as the web app, so the files equal what the app exports: pdf, png and svg are
matplotlib, html is the interactive Plotly page (plotly.js inlined, opens offline).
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


def export_layout(layout, out_dir, name, formats=("pdf",), dpi=300, both=False, legend=False, sidecar=True):
    """Write the figure(s), and with sidecar the layout itself (name.layout.json); returns the list of paths written."""
    os.makedirs(out_dir, exist_ok=True)
    get = run_loader(layout)
    written, warnings = [], []
    if scheme.is_scheme(layout):
        for fmt in formats:
            data, info = scheme.render(layout, get, fmt, dpi)
            warnings += info["warnings"]
            written.append(os.path.join(out_dir, f"{name}.{fmt}"))
            with open(written[-1], "wb") as f:
                f.write(data)
        return written, sorted(set(warnings))
    variants = [("cross_section", "xs"), ("s_factor", "S")] if both else [(None, None)]
    for suffix, q in variants:
        stem = f"{name}_{suffix}" if suffix else name
        for fmt in formats:
            if fmt == "html":
                data, info = plotly_fig.to_html(layout, get, quantity_override=q, title=stem)
            else:
                data, info = render.render(layout, get, fmt=fmt, dpi=dpi, quantity_override=q)
            warnings += info["warnings"]
            path = os.path.join(out_dir, f"{stem}.{fmt}")
            with open(path, "wb") as f:
                f.write(data)
            written.append(path)
    if legend:
        data = render.render_legend(layout, get, fmt="png", dpi=dpi)
        if data:
            path = os.path.join(out_dir, f"{name}_legend.png")
            with open(path, "wb") as f:
                f.write(data)
            written.append(path)
    side = os.path.join(out_dir, f"{name}.layout.json")
    if sidecar:
        with open(side, "w", encoding="utf-8") as f:
            json.dump(render.normalize(layout), f, indent=1)
        written.append(side)
    return written, sorted(set(warnings))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m azplot.export", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("layouts", nargs="+", help="layout .json files or folders of them")
    ap.add_argument("--formats", default="pdf", help="comma list of pdf,png,svg,html (default pdf)")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--both", action="store_true", help="write _cross_section and _s_factor versions")
    ap.add_argument("--legend", action="store_true", help="also write a standalone legend PNG")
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
