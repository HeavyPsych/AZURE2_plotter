"""Tables of the MCMC tab as CSV and LaTeX. Every one says whether its chain can be used."""
from __future__ import annotations

import csv
import io
import math

from .chain_fig import _UNIT_TEX, unit_of
from .chain_names import SYMBOLS, Param
from .latex import _in_table, fmt_num, tex_escape

VALUES = ("value", "error", "median", "mean", "sd", "lo68", "hi68", "lo95", "hi95", "upper95", "mcse")       # what has the unit of the parameter
ROWS = 24                                                                                # of one LaTeX table: what fits a page
HEADS = dict(label="parameter", unit="unit", sd="standard deviation", lo68="68 % from", hi68="68 % to", lo95="95 % from", hi95="95 % to",
             upper95="95 % upper limit", mcse="Monte Carlo error", rhat="R-hat", bulk="effective samples (bulk)", tail="effective samples (tail)",
             above_1="share above 1", kind="quantity", prior="sensitivity to the prior")
KINDS = dict(total="total width", branching="branching ratio", theta2="Wigner factor", theta2_sum="sum of the Wigner factors")
KIND_TEX = dict(total=r"\Gamma", branching=r"\Gamma_c/\Gamma", theta2=r"\tilde{\theta}^2", theta2_sum=r"\sum\tilde{\theta}^2")
_WORDS = {"Do not use yet": "The chain has not converged: these numbers are not final.",
          "Use with care": "The checks of the chain advise care with these numbers."}


def in_unit(rows, unit):
    """The rows with their widths, which are stored in eV, in this unit ("auto": the one that suits each)."""
    out = []
    for r in rows:
        width = r.get("unit") == "eV"
        f, u = unit_of(Param(0, "width"), abs(r.get("median", r.get("value")) or 0.0), unit) if width else (1.0, r.get("unit", ""))
        out.append({**r, "unit": u, **{k: r[k] * f for k in VALUES if r.get(k) is not None}})
    return out


def tex_interval(mid, lo, hi, digits=2):
    """$median^{+up}_{-down}$; the smaller of the two has `digits` figures and sets the decimals of all three."""
    if any(v is None or not math.isfinite(v) for v in (mid, lo, hi)):
        return "--"
    up, down = max(0.0, hi - mid), max(0.0, mid - lo)
    if not up and not down:
        return fmt_num(mid)
    e = 0
    if mid and not 1e-3 <= abs(mid) < 1e5:
        e = math.floor(math.log10(abs(mid)))
        mid, up, down = mid / 10 ** e, up / 10 ** e, down / 10 ** e
    places = digits - 1 - math.floor(math.log10(min(v for v in (up, down) if v)))
    show = lambda v: f"{round(v, places):.{max(0, places)}f}"
    text = f"{show(mid)}^{{+{show(up)}}}_{{-{show(down)}}}"
    return f"$({text})\\times10^{{{e}}}$" if e else f"${text}$"


def to_csv(rows, verdict, keys=None):
    """keys: the columns; by default those that any row has. The verdict is the last column of every row."""
    several = any(r.get("kind") in KINDS for r in rows)
    keys = keys or [k for k in (*(["kind"] if several else []), "label", "unit", "value", "median", "mean", "sd", "lo68", "hi68", "lo95", "hi95", "upper95", "above_1", "mcse", "rhat", "bulk", "tail", "prior")
                    if any(r.get(k) is not None for r in rows)]
    f = io.StringIO()
    w = csv.writer(f, lineterminator="\n")
    w.writerow([*(HEADS.get(k, k) for k in keys), "verdict"])
    for r in rows:
        w.writerow([*("" if r.get(k) is None else KINDS.get(r[k], r[k]) if k == "kind" else r[k] for k in keys), verdict or "not checked"])
    return f.getvalue()


def matrix_csv(m, params, units, covariance, verdict):
    """The matrix with the names in its first row and column; units: chain_fig.unit_of of each parameter."""
    names = [p.label + (f" ({u})" if covariance and u else "") for p, (_, u) in zip(params, units)]
    f = io.StringIO()
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["", *names])
    for i, row in enumerate(m):
        w.writerow([names[i], *("" if not math.isfinite(v) else float(v * (units[i][0] * units[j][0] if covariance else 1)) for j, v in enumerate(row))])
    w.writerow([verdict or "not checked"])
    return f.getvalue()


def _split(row):
    """(level, channel) of a name such as "10 MeV $1/2^{+}$, $p_0$, $l=1$"; a name that was typed has no level."""
    level, _, rest = row["tex"].partition(", ")
    return (level, rest) if rest and " MeV" in level else ("", row["tex"])


def to_latex(rows, verdict, caption, label):
    """Median with its 68 % interval, and the 95 % interval or the upper limit, under a line for each level."""
    parts = [rows[i:i + ROWS] for i in range(0, len(rows), ROWS)] or [[]]
    note = [f"{_WORDS[verdict]}"] if verdict in _WORDS else [] if verdict else ["The convergence of these samples was not checked."]
    out = []
    for n, part in enumerate(parts):
        body, level = [], None
        for r in part:
            head, rest = _split(r)
            if head != level and head:
                body.append(f"\\multicolumn{{4}}{{l}}{{{head}}} \\\\")
            level = head
            unit = _UNIT_TEX.get(r["unit"], r["unit"]) or "--"
            if r.get("upper95") is not None:
                first, second = f"$<{fmt_num(r['upper95'], 3).strip('$')}$", "95\\,\\% limit"
            else:
                first = tex_interval(r["median"], r["lo68"], r["hi68"])
                second = f"{fmt_num(r['lo95'], 3)} to {fmt_num(r['hi95'], 3)}" if r["lo95"] is not None else "--"
            symbol = {**SYMBOLS, **KIND_TEX}.get(r.get("kind"), "")
            body.append(f"\\quad {rest}{f' (${symbol}$)' if symbol else ''} & {first} & {second} & {unit} \\\\")
        tabular = ("\\begin{tabular}{l c c l}\n\\hline\\hline\nParameter & Median and 68\\,\\% & 95\\,\\% interval & Unit \\\\\n\\hline\n"
                   + "\n".join(body) + "\n\\hline\\hline\n\\end{tabular}\n")
        more = f" ({n + 1} of {len(parts)})" if len(parts) > 1 else ""
        out.append(_in_table(tabular, tex_escape(caption) + more, label + (f"-{n + 1}" if n else ""), note, False))
    return "\n".join(out)
