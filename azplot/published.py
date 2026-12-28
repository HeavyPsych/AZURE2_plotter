"""Published level energies and widths, typed or pasted by the user, beside the levels of a run. The app looks up no values itself.

One level per line: E_x, J^pi, and the total width if there is one. "16.1060(8)  2+  5.3(2) keV". E_x is in MeV and the width in keV
unless a unit follows. ? stands for a J^pi that is not known, (2+) for one that is not certain. What follows the width is a note, and #
starts a comment.
"""
from __future__ import annotations

import re
from decimal import Decimal

FAR = 0.5                   # MeV: a published level further away is another one
FAR_UNKNOWN = 0.2           # MeV: the same where the published J^pi is not known
SHIFT = {"MeV": 0, "keV": -3, "eV": -6}
NUM = r"\d+(?:\.\d*)?(?:[eE][+-]?\d+)?|\.\d+"
VALUE = re.compile(rf"\s*([<>~≈]?)\s*({NUM})(?:\s*\((\d+(?:\.\d+)?)\)|\s*±\s*({NUM}))?\s*(MeV|keV|eV)?(?![\w/+(.-])", re.I)
ERROR = re.compile(rf"\s*±?\s*({NUM})\s*(MeV|keV|eV)?(?![\w/+(.-])", re.I)
SPIN = re.compile(r"\s*(?:(\?)|([\[(]?)\s*(\d+)(/2)?\s*([\])]?)\s*([+-])\s*[\])]?)\s*(?:;\s*[\d/()]+)?(?=\s|$)")
UNITS = {"mev": "MeV", "kev": "keV", "ev": "eV"}


def _plain(line):
    for a, b in (("+/-", "±"), ("+-", "±"), ("−", "-"), ("–", "-"), ("⁻", "-"), ("⁺", "+"), ("\t", " "), (",", " ")):
        line = line.replace(a, b)
    return line.split("#", 1)[0].strip()


def _value(m, default):
    """(value, error, unit, sign before it) of a VALUE match, as Decimals in its own unit"""
    sign, v, last, err, unit = m.groups()
    v = Decimal(v)
    if last is not None:                                  # 31.7(8): in the last digits; 0.22(1.5) says it whole
        err = Decimal(last) if "." in last else Decimal(last).scaleb(v.as_tuple().exponent)
    return v, None if err is None else Decimal(err), UNITS[unit.lower()] if unit else default, sign or None


def _text(v, err):
    """31.7(8), with the error in the last digits of the value"""
    v = v.quantize(Decimal(1)) if v.as_tuple().exponent > 0 else v
    if err is None:
        return f"{v:f}"
    places = min(0, v.as_tuple().exponent, err.as_tuple().exponent)
    v, err = v.quantize(Decimal(1).scaleb(places)), err.quantize(Decimal(1).scaleb(places))
    return f"{v:f}({err.scaleb(-places):f})"


def _line(line):
    m = VALUE.match(line)
    if not m:
        raise ValueError("it does not start with an energy")
    E, dE, unit, _ = _value(m, "MeV")
    rest = line[m.end():]
    s = SPIN.match(rest)
    if not s and dE is None:                              # the error as a column of its own
        e = ERROR.match(rest)
        s = SPIN.match(rest, e.end()) if e else None
        dE = Decimal(e[1]) if s else None
    if not s or (s[4] and int(s[3]) % 2 == 0):
        raise ValueError("no Jπ after the energy. Write it as 2+ or 3/2-, or ? if it is not known")
    E, dE = E.scaleb(SHIFT[unit]), None if dE is None else dE.scaleb(SHIFT[unit])
    if E > 100:
        raise ValueError(f"E_x = {E:f} MeV? If it is in keV, write keV after it")
    out = dict(E=float(E), dE=None if dE is None else float(dE), E_text=_text(E, dE), J=None, pi=None, sure=False, G=None, dG=None, limit=None, unit="keV", G_text=None, note="")
    if s[3]:
        out.update(J=int(s[3]) / (2 if s[4] else 1), pi=1 if s[6] == "+" else -1, sure=not s[2])
    rest = rest[s.end():].strip()
    m = VALUE.match(rest)
    if m:
        G, dG, unit, sign = _value(m, "keV")
        after = rest[m.end():]
        e = ERROR.match(after) if dG is None else None
        if e and (e[2] or not m[5]):                      # "280 28 keV", and "350 50"; after a unit a number is a note
            dG, unit, after = Decimal(e[1]), UNITS[e[2].lower()] if e[2] else unit, after[e.end():]
        out.update(G=float(G.scaleb(SHIFT[unit])), dG=None if dG is None else float(dG.scaleb(SHIFT[unit])), limit=sign, unit=unit, G_text=_text(G, dG), _G=(G, dG), note=after.strip())
    elif rest and not re.match(r"-+(\s|$)", rest):
        raise ValueError(f"no width in '{rest[:30]}'. Write a number, or - for none")
    else:
        out["note"] = rest.lstrip("- ")
    return out


def read(text):
    """(rows, [what is wrong, by line])"""
    rows, bad = [], []
    for k, line in enumerate(str(text or "").splitlines(), 1):
        line = _plain(line)
        if line:
            try:
                rows.append(_line(line))
            except ValueError as e:
                bad.append(f"line {k}: {e}")
    return rows, bad


def in_unit(row, unit):
    """The width as it was published, with its digits, in another unit"""
    if row["G"] is None:
        return None
    k = SHIFT[row["unit"]] - SHIFT[unit]
    v, err = (x if x is None else x.scaleb(k) for x in row["_G"])
    while k and err and v.as_tuple().exponent < 0 and all(x == x.quantize(Decimal(1).scaleb(v.as_tuple().exponent + 1)) for x in (v, err)):
        v, err = (x.quantize(Decimal(1).scaleb(v.as_tuple().exponent + 1)) for x in (v, err))          # 47000(7000) eV: 47(7) keV, not 47.000(7000)
    return _text(v, err)


def beside(rows, levels, fixed=()):
    """[{run, pub, dE, pull_E, ratio, pull_G}] in order of energy: each published level with the level of the run that has its J^pi and
    lies nearest, None on the side without one. dE in MeV, pulls in published errors. fixed: indices of the levels whose energy the
    fit could not move."""
    near = []
    for i, p in enumerate(rows):
        for j, l in enumerate(levels):
            d, known = abs(p["E"] - l["E"]), p["J"] is not None
            if d <= (FAR if known else FAR_UNKNOWN) and (not known or (p["J"], p["pi"]) == (l["J"], l["pi"])):
                near.append((not known, d, i, j))
    of, taken = {}, {}
    for _, _, i, j in sorted(near):
        if i not in of and j not in taken:
            of[i], taken[j] = j, i
    out = []
    for i, p in enumerate(rows):
        l = levels[of[i]] if i in of else None
        q = dict(run=_level(l, fixed), pub=p, dE=None, pull_E=None, ratio=None, pull_G=None)
        if l:
            q["dE"] = l["E"] - p["E"]
            q["pull_E"] = q["dE"] / p["dE"] if p["dE"] else None
            if p["G"] and l["total_width"]:
                q["ratio"] = l["total_width"] / p["G"]
                q["pull_G"] = (l["total_width"] - p["G"]) / p["dG"] if p["dG"] and not p["limit"] else None
        out.append(q)
    out += [dict(run=_level(l, fixed), pub=None, dE=None, pull_E=None, ratio=None, pull_G=None) for j, l in enumerate(levels) if j not in taken]
    return sorted(out, key=lambda q: (q["run"] or q["pub"])["E"])


def _level(l, fixed):
    return l and dict(E=l["E"], J=l["J"], pi=l["pi"], G=l["total_width"], index=l["index"], fixed=l["index"] in fixed)
