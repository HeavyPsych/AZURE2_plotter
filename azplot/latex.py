"""LaTeX tables from an AZURE2 run.

The two level tables, of the partial widths and of the reduced widths and Wigner factors, have one block of columns per
level, rows grouped by pair, double rules under the header, a dashed line between the channels of a pair, and equal l
merged into one cell.
"""
from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import tempfile

from . import physics
from .tex import tex_source

# arydshln must come after makecell (which loads array) and longtable: the other way round LaTeX stops or hangs on the first table
PACKAGES = r"\usepackage{amsmath, multirow, hhline, makecell, booktabs, longtable, arydshln, graphicx}"
LONG = 40                # a table of data sets with more lines goes on over the pages
OUT = 28.0               # points (1 cm) that a table may stand out of the text before the user is told: the margin is 1.5 cm
WIDTH_UNITS = {"eV": 1e6, "keV": 1e3, "MeV": 1.0}


# ------------------------------------------------------------------ formatting
def fmt_num(v, sig=4, signed=False):
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "--"
    if v == 0:
        return "$0$"
    a = abs(v)
    if 1e-3 <= a < 1e5:
        digits = max(0, sig - 1 - int(math.floor(math.log10(a))))
        s = f"{v:.{digits}f}"
    else:
        e = int(math.floor(math.log10(a)))
        m = v / 10 ** e
        s = f"{m:.{sig - 1}f}\\times10^{{{e}}}"
    if signed and v > 0:
        s = "+" + s
    return f"${s}$"


def tex_escape(s):
    rep = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
           "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
    return "".join(rep.get(c, c) for c in str(s))


def _starred(v):
    """A number with a superscript asterisk, as one balanced math group ('--' stays plain)."""
    s = fmt_num(v)
    return s if s == "--" else f"${{{s.strip('$')}}}^{{\\ast}}$"


def _fixed(v, decimals, narrow=False):
    """A number with fixed decimals, as in the thesis tables. One that would round to zero, or is too long to read,
    is given with three significant figures instead (narrow: '<10^-4'); a missing one is '-'."""
    if v is None or not math.isfinite(v):
        return "-"
    if narrow and 0 < v and round(v, decimals) == 0:
        return f"${{<}}10^{{-{decimals}}}$"          # as wide as 0.0000: the thesis table just fits its page
    if v != 0 and (abs(v) >= 1e6 or round(abs(v), decimals) == 0):
        return fmt_num(v, 3)
    return f"${v:.{decimals}f}$"


def _jpi(state):
    twoj = int(round(2 * state["J"]))
    j = f"{twoj // 2}" if twoj % 2 == 0 else f"{twoj}/2"
    return f"$J^\\pi = {j}^{{{'+' if state['pi'] > 0 else '-'}}}$"


def _flag(text, v, threshold):
    """Bold + dagger when a Wigner factor exceeds the limit."""
    if threshold is None or v is None or not math.isfinite(v) or v <= threshold:
        return text
    return f"$\\mathbf{{{text.strip('$')}}}^{{\\dagger}}$"


# ------------------------------------------------------------------ generic level table
def _multirow(n, text):
    return text if n == 1 else f"\\multirow{{{n}}}{{*}}{{{text}}}"


def _channel_block(rows, nrows):
    """The cells of one level for one pair. rows: a list of cell texts per channel, l first. Channels take a row each and
    the last one is centred over the rows left; neighbours with the same l share its cell.
    Returns (nrows lists of texts, the set of (row, column) that have a dashed line under them)."""
    ncols, n = len(rows[0]), len(rows)
    out, dashed = [[""] * ncols for _ in range(nrows)], set()

    def put(first, last, col, text):       # channels first..last share the cell
        end = nrows - 1 if last == n - 1 else last
        out[first][col] = _multirow(end - first + 1, text)
        if end < nrows - 1:
            dashed.add((end, col))
    first = 0
    for k in range(n):
        for col in range(1, ncols):
            put(k, k, col, rows[k][col])
        if k == n - 1 or rows[k + 1][0] != rows[k][0]:
            put(first, k, 0, rows[k][0])
            first = k + 1
    return out, dashed


def _cdashlines(cols):
    """The dashed lines under a set of column numbers, neighbours joined."""
    runs = []
    for c in sorted(cols):
        if runs and c == runs[-1][1] + 1:
            runs[-1][1] = c
        else:
            runs.append([c, c])
    return "".join(f"\\cdashline{{{a}-{b}}}[1pt/1pt]" for a, b in runs)


def _table_body(states, pair_tex, ncols, row_cells, one_dash):
    """The rows of all pairs. A pair that a level does not have gets one '-' over its columns, or one in each."""
    ns = len(states)
    parts = sorted({R for st in states for R in st["partitions"]})
    groups = []
    for R in parts:
        nrows = max(len(st["partitions"].get(R, [])) for st in states)
        lines = [[_multirow(nrows, pair_tex(R)) if k == 0 else ""] for k in range(nrows)]
        dashed = [set() for _ in range(nrows)]
        for i, st in enumerate(states):
            chs = st["partitions"].get(R, [])
            if chs:
                block, dash = _channel_block([row_cells(st, ch) for ch in chs], nrows)
                for k, col in dash:
                    dashed[k].add(2 + ncols * i + col)
            elif one_dash:
                block = [[f"\\multicolumn{{{ncols}}}{{c{'|' if i < ns - 1 else ''}}}{{-}}"]]
                block += [[""] * ncols] * (nrows - 1)
            else:
                block = [[_multirow(nrows, "-")] * ncols] + [[""] * ncols] * (nrows - 1)
            for k in range(nrows):
                lines[k] += block[k]
        text = ""
        for line, cols in zip(lines, dashed):
            text += " & ".join(line) + " \\\\\n" + (_cdashlines(cols) + "\n" if cols else "")
        groups.append(text)
    return "\\hline\n".join(groups)


def _in_table(tabular, caption, label, notes, rotate, small=False, height=0.95):
    """The tabular in its table environment; rotate: turned by 90 degrees over the height of the page."""
    head = "\\begin{table}[h!]\n\\centering\n"
    if rotate:
        head += f"\\rotatebox{{90}}{{%\n\\begin{{minipage}}{{{height}\\textheight}}\n\\centering\n"
    if small and rotate:
        head += "\\small\n"
    foot = "\\par\\vspace{2pt}{\\footnotesize " + " ".join(notes) + "}\n" if notes else ""
    foot += f"\\caption{{{caption}}}\n\\label{{{label}}}\n"
    if rotate:
        foot += "\\end{minipage}\n}\n"
    return head + "\\renewcommand{\\arraystretch}{1.5}\n" + tabular + foot + "\\end{table}\n"


def _states(run, level_indices=None, include_gamma=True, include_zero=False, wigner=False):
    levels = run.wigner_rows() if wigner else (run.levels() or [])
    states = []
    for lev in levels:
        if level_indices is not None and lev["index"] not in level_indices:
            continue
        parts = {}
        for ch in lev["channels"]:
            if ch["kind"] == "gamma" and not include_gamma:
                continue
            zero = (ch["width"] in (None, 0.0) or ch["width"] == 0) and ch["g_int"] == 0 and not ch.get("anc")
            if zero and not include_zero:
                continue
            parts.setdefault(ch["R"], []).append(ch)
        for chs in parts.values():
            chs.sort(key=lambda c: (c["l"] if c["l"] is not None else 99, c.get("mult") or "", c["s"]))
        if parts:
            states.append(dict(lev, partitions=parts))
    states.sort(key=lambda s: (s["E"], s["J"]))
    return states


def _split(states, e_split, per_table=None):
    """[(states, kind, part)]: kind is None, "physical" or "background" (from e_split up), part "" or "part 1/3"."""
    groups = [(states, None)] if e_split is None else [
        ([s for s in states if s["E"] < e_split], "physical"),
        ([s for s in states if s["E"] >= e_split], "background")]
    per_table = int(per_table) if per_table else None
    if per_table is not None and per_table < 1:
        raise ValueError("levels per table must be at least 1")
    out = []
    for sts, kind in groups:
        n = per_table or max(len(sts), 1)
        chunks = [sts[i:i + n] for i in range(0, len(sts), n)] or [[]]
        out += [(ch, kind, f"part {k + 1}/{len(chunks)}" if len(chunks) > 1 else "") for k, ch in enumerate(chunks)]
    return out


def _names(caption, label, default, kind, part):
    """Caption and label of one table. default: {kind: caption}, used when none was typed."""
    tag = ", ".join(t for t in ((kind if caption else None), part) if t)
    slug = _slug(", ".join(t for t in (kind, part) if t))
    name = caption or default.get(kind) or default[None]
    return name + (f" ({tag})" if tag else ""), label + (f":{slug}" if slug else "")


def _ls(ch):
    return [ch["mult"] if ch["kind"] == "gamma" else f"${ch['l']}$", f"{ch['s']:g}"]


def _pair_label(text):
    """A pair label as typed in the Runs tab, for LaTeX: "^{11}B+p_0" needs dollar signs, "a & b" an escape."""
    out = tex_source(text)
    return out if "$" in out or "\\" in out else tex_escape(out)


def _pair_tex_fn(run, overrides=None):
    overrides = {int(k): v for k, v in (overrides or {}).items()}
    return lambda R: _pair_label(overrides.get(R) or run.pair_info(R)["tex"])


# ------------------------------------------------------------------ table 1: partial widths
def widths_table(run, level_indices=None, unit="keV", signed=True, include_gamma=True, include_zero=False,
                 e_split=None, rotate=True, caption=None, label="tab:widths", pair_labels=None, per_table=None,
                 notes=False):
    f = WIDTH_UNITS[unit]
    decimals = {"eV": 2, "keV": 2, "MeV": 5}[unit]
    pair_tex = _pair_tex_fn(run, pair_labels)

    def cells(st, ch):
        if ch["kind"] == "bound":
            return _ls(ch) + [_starred(ch["anc"])]
        g = None if ch["width"] is None else ch["width"] * f * (-1 if signed and ch["g_int"] < 0 else 1)
        # gamma widths are often far below 0.01 keV: significant figures say more than decimals
        return _ls(ch) + [fmt_num(g) if ch["kind"] == "gamma" else _fixed(g, decimals)]
    out = []
    for states, kind, part in _split(_states(run, level_indices, include_gamma, include_zero), e_split, per_table):
        cap, lab = _names(caption, label, {None: "Level Parameters and Partial Widths"}, kind, part)
        if not states:
            out.append(f"% (no levels selected for: {cap})\n")
            continue
        ns = len(states)
        dashes, double = "|".join(["---"] * ns), "=" * (3 * ns)
        L = ["\\begin{tabular}{c||" + "|".join(["ccc"] * ns) + "}\n",
             "\\hhline{-|" + dashes + "}\n\\addlinespace",
             "\\multirow{2}{*}{Partition}"]
        for i, st in enumerate(states):
            L.append(f" & \\multicolumn{{3}}{{c{'|' if i < ns - 1 else ''}}}"
                     f"{{\\makecell[c]{{$E_\\mathrm{{x}} = {st['E']:.2f}$~MeV,\\\\{_jpi(st)}}}}}")
        L.append(" \\\\\n\\hhline{~|" + double + "}\n")
        L.append(f" & $\\ell$ & $s$ & $\\Gamma_c$ ({unit})" * ns + " \\\\\n")
        L.append("\\hhline{=::" + double + "}\n")
        L.append(_table_body(states, pair_tex, 3, cells, one_dash=False))
        L.append("\\hhline{=::" + double + "}\n")
        # the level's total width (all particle and gamma channels), even when some rows are hidden
        L.append(f"$\\Gamma_\\mathrm{{tot}}$ ({unit})")
        for i, st in enumerate(states):
            L.append(f" & \\multicolumn{{3}}{{c{'|' if i < ns - 1 else ''}}}{{{_fixed(st['total_width'] * f, decimals)}}}")
        L.append(" \\\\\n\\hhline{-||" + dashes + "}\n\\end{tabular}\n")
        foot = []
        if any(c["kind"] == "bound" for st in states for chs in st["partitions"].values() for c in chs):
            foot.append(r"$^{\ast}$ bound channel: ANC $C$ (fm$^{-1/2}$), not included in $\Gamma_\mathrm{tot}$.")
        if signed and notes:
            foot.append(r"Widths carry the sign of the reduced-width amplitude $\gamma_c$.")
        out.append(_in_table("".join(L), cap, lab, foot, rotate, height=0.9))
    return _wrap(out)


# ------------------------------------------------------------------ table 2: Wigner factors
UPRIGHT_LEVELS = 3      # background levels that fit side by side on an upright page


def wigner_table(run, level_indices=None, include_gamma=False, include_zero=False, e_split=None, rotate=True,
                 caption=None, label="tab:wigner", pair_labels=None, flag_threshold=1.0, per_table=None, notes=False):
    """With e_split, the levels from there up get a table of their own: no observed factor, and upright if it fits."""
    pair_tex = _pair_tex_fn(run, pair_labels)
    titles = {None: "Level Width Amplitudes", "physical": "Physical Resonance Level Width Amplitudes",
              "background": "Background Level Width Amplitudes"}
    out = []
    for states, kind, part in _split(_states(run, level_indices, include_gamma, include_zero, wigner=True), e_split,
                                     per_table):
        cap, lab = _names(caption, label, titles, kind, part)
        if not states:
            out.append(f"% (no levels selected for: {cap})\n")
            continue
        factors = ["theta2"] if kind == "background" else ["theta2", "theta2_obs"]
        ncols, ns = 3 + len(factors), len(states)

        def cells(st, ch):
            if ch["kind"] == "gamma":
                return _ls(ch) + ["-"] * (ncols - 2)
            return _ls(ch) + [_fixed(ch["g_int"] ** 2, 4, narrow=True)] + [
                _flag(_fixed(ch.get(t), 4, narrow=True), ch.get(t), flag_threshold) for t in factors]
        channels = [c for st in states for chs in st["partitions"].values() for c in chs]
        double = "=" * (ncols * ns)
        L = ["\\begin{tabular}{c||" + "|".join(["c" * ncols] * ns) + "}\n\\hline\n", "\\multirow{2}{*}{Proj.}"]
        for i, st in enumerate(states):
            L.append(f" & \\multicolumn{{{ncols}}}{{c{'|' if i < ns - 1 else ''}}}{{\\begin{{tabular}}[c]{{@{{}}c@{{}}}}"
                     f"$E_\\mathrm{{x}}={st['E']:.2f}$ MeV\\\\ {_jpi(st)}\\end{{tabular}}}}")
        L.append(" \\\\\n\\hhline{~|" + double + "}\n")
        L.append((" & $\\ell$ & $s$ & $\\gamma_c^2$ (MeV) & $\\theta_c^2$"
                  + (" & $\\tilde{\\theta}_c^2$" if ncols == 5 else "")) * ns + " \\\\\n")
        L.append("\\hhline{=::" + double + "}\n")
        L.append(_table_body(states, pair_tex, ncols, cells, one_dash=True))
        L.append("\\hhline{=::" + double + "}\n$\\sum\\theta^2$")
        marked_sum = False
        for i, st in enumerate(states):
            sums = []
            for t in factors:
                vals = [c[t] for chs in st["partitions"].values() for c in chs if c.get(t) is not None]
                total = sum(vals) if vals else None
                marked_sum |= flag_threshold is not None and (total or 0) > flag_threshold
                sums.append(_flag(_fixed(total, 4, narrow=True), total, flag_threshold))
            sums[-1] = f"\\multicolumn{{1}}{{c{'|' if i < ns - 1 else ''}}}{{{sums[-1]}}}"
            L.append(" & \\multicolumn{3}{c}{} & " + " & ".join(sums))
        L.append(" \\\\\n\\hline\n\\end{tabular}\n")
        foot = []
        if notes:
            foot.append(r"$\theta_c^2=\gamma_c^2/\gamma_W^2$, $\gamma_W^2=3\hbar^2/(2\mu a_c^2)$" + (
                r"; $\tilde{\theta}_c^2=\Gamma_c/\Gamma_{W,\mathrm{obs}}$, "
                r"$\Gamma_{W,\mathrm{obs}}=2P_\ell\gamma_W^2/(1+\gamma_W^2\,dS_\ell/dE)$." if ncols == 5 else "."))
        # the limit holds for one channel: a sum over channels is only compared with the number
        marked = flag_threshold is not None and any((c.get(t) or 0) > flag_threshold for c in channels for t in factors)
        if marked or marked_sum:
            limit = "exceeds the Wigner limit" if flag_threshold == 1 else f"above {flag_threshold:g} of the Wigner limit"
            in_sum = f"sum over the channels above {flag_threshold:g}"
            text = f"{limit}; in the last row, {in_sum}" if marked and marked_sum else limit if marked else in_sum
            foot.append(f"$^{{\\dagger}}$ {text}.")
        out.append(_in_table("".join(L), cap, lab, foot,
                             rotate and not (kind == "background" and ns <= UPRIGHT_LEVELS), small=True))
    return _wrap(out)


# ------------------------------------------------------------------ table 3: data sets
def datasets_table(run, caption="Data sets included in the fit", label="tab:datasets", sort="channel",
                   channels=None):
    segs, _ = run.segments()
    rows = [s for s in segs if s.get("chi2") is not None and (channels is None or s["channel"] in channels)]
    if not rows:
        return _wrap([f"% (no data sets selected for: {caption})\n"])
    key = {"channel": lambda s: (s["place"], s["source"], s["dist"], s["elab_range"][0] if s["dist"] else s["angle"]),
           "chi2": lambda s: (s["place"], -s["chi2"] / s["n"]),
           "deck": lambda s: s["order"]}[sort]
    rows.sort(key=key)
    long = len(rows) > LONG
    head = ("\\hline\nChannel & Source & $\\theta_\\mathrm{lab}$ ($^\\circ$) & $E_\\mathrm{lab}$ (MeV) & $N$ & "
            "$\\chi^2/N$ \\\\\n\\hline\\hline\n")
    if long:                 # a longtable takes no \multirow over the end of a page: the channel stands on its first line
        L = ["{\\small\n\\renewcommand{\\arraystretch}{1.2}\n\\begin{longtable}{llcccc}\n", head, "\\endhead\n",
             "\\hline\n\\multicolumn{6}{r}{\\footnotesize continued on the next page}\n\\endfoot\n",
             f"\\hline\n\\caption{{{caption}}}\n\\label{{{label}}}\n\\endlastfoot\n"]
    else:
        L = ["\\begin{table}[h!]\n\\centering\n\\small\n\\renewcommand{\\arraystretch}{1.2}\n\\begin{tabular}{llcccc}\n", head]
    groups = []
    for s in rows:
        if not groups or groups[-1][0] != s["channel"]:
            groups.append((s["channel"], []))
        groups[-1][1].append(s)
    for gi, (ch, ss) in enumerate(groups):
        for k, s in enumerate(ss):
            name = _pair_label(ss[0]["channel_tex"])
            chcell = (f"\\multirow{{{len(ss)}}}{{*}}{{{name}}}" if len(ss) > 1 and not long else name) if k == 0 else ""
            src = tex_escape(s["source"] or s["file"])
            ang = "{:.4g} to {:.4g} (c.m.)".format(*s["theta_range"]) if s["dist"] else s["angle_text"].replace("° c.m.", " (c.m.)").rstrip("°") if s["isdiff"] == 1 else \
                f"{s['angle']:g} (c.m.)" if s["isdiff"] in (4, 7, 8) else "--"
            e = list(dict.fromkeys(f"{v:.3f}" for v in s.get("elab_range", [s["emin_lab"], s["emax_lab"]])))         # one energy: once
            L.append(f"{chcell} & {src} & {ang} & {'--'.join(e)} & {s['n']} & "
                     f"{fmt_num(s['chi2'] / s['n'], 3)} \\\\\n")
        tot = sum(s["chi2"] for s in ss); n = sum(s["n"] for s in ss)
        L.append(f"\\cdashline{{2-6}}[1pt/1pt]\n & \\multicolumn{{3}}{{r}}{{total}} & {n} & {fmt_num(tot / n, 3)} \\\\\n")
        if gi < len(groups) - 1:
            L.append("\\hline\n")
    tot = sum(s["chi2"] for s in rows); n = sum(s["n"] for s in rows)
    L.append(f"\\hline\\hline\n\\multicolumn{{4}}{{r}}{{all data}} & {n} & {fmt_num(tot / max(n, 1), 3)} \\\\\n")
    L.append("\\end{longtable}\n}\n" if long else
             f"\\hline\n\\end{{tabular}}\n\\caption{{{caption}}}\n\\label{{{label}}}\n\\end{{table}}\n")
    return _wrap(["".join(L)])


def published_table(run, rows, unit="keV", caption="Level energies and total widths beside published values", label="tab:published", source="", level_indices=None):
    """rows: published.read(). The published numbers keep the digits and errors they were typed with.
    level_indices: only these levels of the run."""
    from . import published
    f, digits = WIDTH_UNITS[unit], 4
    L = ["\\begin{table}[h!]\n\\centering\n\\small\n\\renewcommand{\\arraystretch}{1.2}\n\\begin{tabular}{ccccc}\n\\hline\n",
         f" & \\multicolumn{{2}}{{c}}{{$E_x$ (MeV)}} & \\multicolumn{{2}}{{c}}{{$\\Gamma$ ({unit})}} \\\\\n",
         "$J^\\pi$ & This work & Published & This work & Published \\\\\n\\hline\\hline\n"]
    for q in published.beside(rows, [v for v in run.levels() or [] if level_indices is None or v["index"] in level_indices], run.fixed_levels()):
        a, p = q["run"], q["pub"]
        known = a or (p if p["J"] is not None else None)
        J = physics.jpi_tex(known["J"], known["pi"]) if known else "?"
        width = "--" if not p or p["G"] is None else ({None: "", "<": "$<$", ">": "$>$"}.get(p["limit"], "$\\approx$") + published.in_unit(p, unit))
        L.append(f"{J if a or not known or p['sure'] else '(' + J + ')'} & {format(a['E'], '.3f') if a else '--'} & {p['E_text'] if p else '--'} & "
                 f"{fmt_num(a['G'] * f, digits) if a and a['G'] else '--'} & {width} \\\\\n")
    note = f". Published values: {tex_escape(source)}" if source else ""
    L.append(f"\\hline\n\\end{{tabular}}\n\\caption{{{caption}{note}}}\n\\label{{{label}}}\n\\end{{table}}\n")
    return _wrap(["".join(L)])


def _slug(tag):
    return re.sub(r"-+", "-", "".join(c if c.isalnum() else "-" for c in tag)).strip("-")


def _wrap(blocks):
    head = ("% Generated by azure2_plotter\n% Required in the preamble:\n% " + PACKAGES + "\n\n")
    return head + "\n".join(blocks)


# ------------------------------------------------------------------ compile
def _stands_out(doc, log):
    """What to tell the user about tables that are larger than the page, from what LaTeX wrote."""
    lines, wide, high = doc.split("\n"), {}, [float(v) for v in re.findall(r"Float too large for page by ([\d.]+)pt", log)]
    for v, a, b in re.findall(r"Overfull \\hbox \(([\d.]+)pt too wide\) in paragraph at lines (\d+)--(\d+)", log):
        # a turned table is a box: around it, too wide means that the table has too many lines, and inside it too many columns
        turned = any("\\rotatebox" in ln for ln in lines[int(a) - 1:int(b)])
        wide.setdefault(turned, []).append(float(v))
    cm = lambda v: f"{max(v) / 28.4528:.1f} cm"
    out = []
    if "Source &" in doc and max(wide.get(False, [0])) > OUT:          # the table of data sets
        out.append(f"A table is {cm(wide.pop(False))} wider than the page. Shorten the names of the data sets in its text.")
    if max(wide.get(False, [0])) > OUT:
        out.append(f"A table is {cm(wide[False])} wider than the page. Set a smaller number under Levels per table.")
    if max(wide.get(True, [0])) > OUT:
        out.append(f"A table has too many lines for a page in landscape, by {cm(wide[True])}. Switch Landscape off and set a smaller number "
                   "under Levels per table, or leave out the γ or zero-width channels.")
    if max(high, default=0) > OUT:
        out.append(f"A table has too many lines for the page, by {cm(high)}. Leave out the γ or zero-width channels.")
    return out


def compile_pdf(tex_body, timeout=60, notes=None):
    """Compile in a minimal document. Returns (pdf_bytes or None, log_tail). notes: a list that gets what the user should know about
    the pages, such as a table that stands out of them."""
    if not any(ln.strip() and not ln.lstrip().startswith("%") for ln in tex_body.split("\n")):
        return None, "There is nothing to draw: the table has no rows. " + " ".join(ln.strip("% ") for ln in tex_body.split("\n")).strip()
    exe = shutil.which("pdflatex")
    if not exe:
        return None, "pdflatex not found"
    doc = ("\\documentclass[10pt]{article}\n\\usepackage[T1]{fontenc}\n\\usepackage[utf8]{inputenc}\n"
           "\\usepackage[a4paper,margin=1.5cm]{geometry}\n" + PACKAGES + "\n\\begin{document}\n"
           + tex_body + "\n\\end{document}\n")
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "t.tex"), "w", encoding="utf-8") as f:
            f.write(doc)
        try:
            # the .tex can come from the page: no shell escape, and TeX may only open files in its temp dir
            env = dict(os.environ, openin_any="p", openout_any="p", max_print_line="1000")
            for _ in range(4):       # a longtable learns the widths of its columns from the run before
                p = subprocess.run([exe, "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error", "t.tex"],
                                   cwd=d, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, env=env)
                if "{longtable}" not in tex_body or "Rerun" not in (p.stdout or "") or p.returncode:
                    break
        except subprocess.TimeoutExpired:
            return None, "pdflatex timed out"
        pdf = os.path.join(d, "t.pdf")
        log = (p.stdout or "")[-3000:]
        if p.returncode != 0 or not os.path.exists(pdf):
            return None, log
        if notes is not None:
            notes += _stands_out(doc, p.stdout or "")
        with open(pdf, "rb") as fh:
            return fh.read(), log
