"""Readers for the files AZURE2 writes into its output directory.

AZUREOut_aa=<entr>_R=<exit>.out    9 columns per point (src/EData.cpp:1415-1426):
    E_cm  E_x  theta_cm  sigma_fit  S_fit  sigma_data  err  S_data  S_err
    (cross sections in b or b/sr, c.m.; data columns already multiplied by the segment norm)
AZUREOut_*.extrap                  first 5 of those columns
AZUREOut_*.out.band / .extrap.band E_cm E_x theta sigma dsigma S dS (src/EData.cpp:1291-1301)
Segments are separated by blank lines, in deck order.
"""
from __future__ import annotations

import math
import os
import re
import threading

import numpy as np

_cache = {}
_cache_lock = threading.Lock()


def _stamp(path):
    st = os.stat(path)
    return (st.st_mtime_ns, st.st_size)


def cached(kind, path, loader):
    """Cache a parsed file by (kind, path, mtime, size)."""
    stamp = _stamp(path)
    key = (kind, path)
    with _cache_lock:
        hit = _cache.get(key)
        if hit and hit[0] == stamp:
            return hit[1]
    value = loader(path)
    with _cache_lock:
        _cache[key] = (stamp, value)
    return value


# ---------------------------------------------------------------- numeric blocks
def _read_blocks(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    # AZURE2 ends every line, and every block with an empty line. A file that ends otherwise was read while AZURE2 writes it, or the
    # fit was stopped, or the disk was full: the start of a line can look like a complete number, so it is left out.
    whole = not text.strip() or "\n" in text[len(text.rstrip(" \r\n")):].replace("\n", "", 1)
    if not text.endswith("\n"):
        text = text[:text.rfind("\n") + 1]
    blocks, cur = [], []
    for ln in [*text.split("\n"), ""]:
        s = ln.split()
        if s:
            cur.append([_number(x) for x in s])
        elif cur:
            blocks.append(cur); cur = []
    out = []
    for b in blocks:
        width = min(len(r) for r in b)
        out.append(np.array([r[:width] for r in b], dtype=float))
    return out, not whole


def read_blocks(path):
    """List of 2-D arrays, one per blank-line-separated block, without a last line that is not complete."""
    return cached("blocks", path, _read_blocks)[0]


def unfinished(path):
    """Whether the file ends before AZURE2 was through with it: the last block can lack points, and blocks after it can be missing."""
    return cached("blocks", path, _read_blocks)[1]


def segment_output_key(seg):
    """(entrance, exit) naming the AZUREOut file a data segment is written to. AZURE2's
    EData::WriteOutputFiles sends a total-capture segment (isDiff 3) to AZUREOut_aa=<aa>_TOTAL_CAPTURE
    whatever its exit key; every other segment goes to AZUREOut_aa=<aa>_R=<exit>."""
    return seg.entrance, (-1 if seg.isdiff == 3 else seg.exit)


def test_output_key(t):
    """The same for a test segment, which numbers total capture 4"""
    return t.entrance, (-1 if t.isdiff == 4 else t.exit)


def output_file(output_dir, entrance, exit_key, ext="out"):
    name = f"AZUREOut_aa={entrance}_TOTAL_CAPTURE" if exit_key == -1 else f"AZUREOut_aa={entrance}_R={exit_key}"
    return os.path.join(output_dir, f"{name}.{ext}")


# ---------------------------------------------------------------- chiSquared.out
def _read_chi(path):
    """Both formats:
    AZURE2-main CSV:  "k,chi2,N,norm,normchi2" + "Total-Chi-Squared: ..."
    older builds:     "Segment #k Chi-Squared/N: x" + "Total Chi-Squared: x"
    Returns dict(format, rows=[{key, chi2|None, chi2_per_n|None, n|None, norm, norm_chi2}], total). key: the number of the segment
    among all lines of <segmentsData>, also those that are off. A line that is cut off, in a file that is being written, is left out."""
    rows, total, fmt = [], None, None
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            s = ln.strip()
            if s.startswith("Segment #"):
                fmt = "old"
                m = re.match(r"Segment #\s*(\d+)\s+Chi-Squared/N:\s*(\S+)", s)
                if m and math.isfinite(_number(m.group(2))):
                    rows.append(dict(key=int(m.group(1)), chi2=None, chi2_per_n=float(m.group(2)), n=None, norm=None, norm_chi2=None))
            elif s[:1].isdigit() and "," in s:
                fmt = "new"
                p = [_number(v) for v in s.split(",")]
                if len(p) < 3 or not ln.endswith("\n") or not math.isfinite(p[0]) or not math.isfinite(p[2]):
                    continue
                rows.append(dict(key=int(p[0]), chi2=p[1], n=int(p[2]), chi2_per_n=p[1] / max(int(p[2]), 1),
                                 norm=p[3] if len(p) > 3 else None, norm_chi2=p[4] if len(p) > 4 else None))
            elif s.startswith("Total-Chi-Squared:") or s.startswith("Total Chi-Squared:"):
                try:
                    total = float(s.split(":")[1].split()[0])
                except (IndexError, ValueError):
                    pass
    return dict(format=fmt, rows=rows, total=total)


def read_chi(path):
    return cached("chi", path, _read_chi)


# ---------------------------------------------------------------- parameters.out
_LEVEL_RE = re.compile(r"J\s*=\s*([\d.]+)\s*([+-])\s+E_level\s*=\s*(\S+)\s*MeV")
_ANY_LEVEL_RE = re.compile(r"\bJ\s*=.*E_level")
_ROW_RE = re.compile(
    r"R\s*=\s*(\d+)\s+(l|L)\s*=\s*(\S+)\s+s\s*=\s*([-\d.]+)\s+(G|C)\s*=\s*([-+\w.]+)\s*(\S+)\s+"
    r"g_int\s*=\s*([-+\w.]+)")
def _number(text):
    """A number of AZURE2's, nan when it cannot be read ("nan", "-nan", "****")."""
    try:
        return float(text)
    except ValueError:
        return float("nan")


_UNIT_MEV = {"meV": 1e-9, "eV": 1e-6, "keV": 1e-3, "MeV": 1.0}


def _read_parameters(path):
    """Levels from parameters.out. Three row kinds (all three, unlike the old regex):
       R = 1  l = 2  s = 2.0  G = 23.7 keV         particle, unbound  -> width
       R = 4  l = 1  s = 1.0  C = 1.91 fm^(-1/2)   particle, bound    -> ANC
       R = 7  L = E2 s = 2.0  G = 16.5 meV         gamma              -> width
    Widths are returned in MeV. A level whose energy is nan is kept, with its channels: without it they would be given
    to the level before."""
    levels, cur = [], None
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            m = _LEVEL_RE.search(ln)
            if m:
                cur = dict(index=len(levels), J=float(m.group(1)), pi=1 if m.group(2) == "+" else -1,
                           E=_number(m.group(3)), channels=[])
                levels.append(cur)
                continue
            if _ANY_LEVEL_RE.search(ln):          # a level line that cannot be read ends the level before it
                cur = dict(index=len(levels), J=float("nan"), pi=0, E=float("nan"), channels=[])
                levels.append(cur)
                continue
            m = _ROW_RE.search(ln)
            if m and cur is not None:
                is_gamma = m.group(2) == "L"
                kind = "gamma" if is_gamma else ("bound" if m.group(5) == "C" else "particle")
                val = _number(m.group(6))
                unit = m.group(7)
                ch = dict(R=int(m.group(1)), kind=kind, s=float(m.group(4)), g_int=_number(m.group(8)),
                          l=None if is_gamma else int(m.group(3)), mult=m.group(3) if is_gamma else None)
                if kind == "bound":
                    ch.update(anc=val, width=None)
                else:
                    ch.update(anc=None, width=val * _UNIT_MEV.get(unit, float("nan")))
                cur["channels"].append(ch)
    for lev in levels:
        lev["total_width"] = sum(c["width"] for c in lev["channels"] if c["width"] is not None)      # nan with one that is
    return levels


def read_parameters(path):
    return cached("params", path, _read_parameters)


def _cut_parameters(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    levels = read_parameters(path)
    last = [ln for ln in text.splitlines() if ln.strip()][-1:] or [""]
    # every row of a channel ends with g_ext; a level without any channel is one whose rows are not there yet
    return bool(levels) and (not text.endswith("\n") or bool(re.search(r"\bR\s*=", last[0]) and "g_ext" not in last[0] and "g_ext" in text)
                             or bool(_ANY_LEVEL_RE.search(last[0])))


def cut_parameters(path):
    """Whether parameters.out ends in the middle: AZURE2 is still writing it, or was stopped, and the last levels are missing."""
    return cached("cut params", path, _cut_parameters)


# ---------------------------------------------------------------- run.log
_ITER_RE = re.compile(r"Iteration:\s*(\d+)\s+Chi-Squared:\s*([-+\w.]+)")


def _read_runlog(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    calls, chi = [], []
    for m in _ITER_RE.finditer(text):
        try:
            c = float(m.group(2))
        except ValueError:
            continue
        calls.append(int(m.group(1))); chi.append(c)
    mode = None
    if "fitting of segments" in text:
        mode = "fit"
    elif "calculation of segments from data" in text:
        mode = "calc_data"
    elif "calculation of segments without data" in text or "without data" in text:
        mode = "calc_nodata"
    warnings = sorted(set(l.strip() for l in text.splitlines() if "WARNING" in l))
    total = None
    m = re.findall(r"Total Chi-Squared:\s*(\S+)", text)
    if m:
        try:
            total = float(m[-1])
        except ValueError:
            pass
    return dict(calls=calls, chi2=chi, finished="Thanks for using AZURE2" in text, mode=mode,
                warnings=warnings, total_chi2=total,
                analytic_gradient="Using analytic gradient" in text,
                lab_output="Using alternate output format" in text)


def read_runlog(path):
    return cached("runlog", path, _read_runlog)


# ---------------------------------------------------------------- param.sav / param.fit / param.par
def read_paramfile(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            t = ln.split()
            if len(t) >= 3:
                try:
                    out.append((t[0], float(t[1]), float(t[2])))
                except ValueError:
                    continue
    return out
