"""LaTeX as people type it -> the $...$ mathtext that matplotlib reads (and plotly_fig.tex_to_plotly after it).

mathtext needs dollar signs and does not know LaTeX's text commands. So \\(..\\), \\[..\\] and $$..$$ become $..$;
\\textbf, \\bm, \\ce and the like become what mathtext has; and TeX typed without dollar signs is found and wrapped,
upright, as LaTeX sets it outside mathematics. Everything else stays exactly as typed: names such as
p11B_run1.dat are not TeX.
"""
from __future__ import annotations

import re

from matplotlib.font_manager import FontProperties
from matplotlib.mathtext import MathTextParser

_PARSER = MathTextParser("path")

# LaTeX command -> mathtext command. The argument is text, so its spaces are kept.
_TEXT_CMDS = {"textbf": "mathbf", "textit": "mathit", "emph": "mathit", "textrm": "mathrm", "textsf": "mathsf",
              "texttt": "mathtt", "ce": "mathrm"}
_MATH_CMDS = {"bm": "boldsymbol", "tfrac": "frac"}
_SHORT = {"le": "leq", "ge": "geq"}           # LaTeX's short names that mathtext does not have
_SHORT_CMD = re.compile(r"\\(" + "|".join(_SHORT) + r")(?![A-Za-z])")
_CMD = re.compile(r"\\(" + "|".join([*_TEXT_CMDS, *_MATH_CMDS]) + r")(?![A-Za-z])\s*")

_MATH = re.compile(r"(?<!\\)\$\$(.+?)(?<!\\)\$\$|(?<!\\)\$(.*?)(?<!\\)\$|\\\((.+?)\\\)|\\\[(.+?)\\\]", re.S)
_DOLLAR = re.compile(r"(?<!\\)\$")

# What makes a word TeX: a command (\alpha), a script in braces, a raised number (10^6, ^11B), a raised sign after a
# number or one letter (2^+, 1/2^-), or one letter with one character below it (E_x, p_0). A script inside a longer name
# (run_a_1, a_b.dat) does not count.
_LETTER_SUB = r"(?<![A-Za-z0-9_])[A-Za-z]_[A-Za-z0-9](?![A-Za-z0-9_]|\.\w)"
_SIGN = r"(?<![A-Za-z0-9_])(?:[A-Za-z]|[\d/]+)\^[+-](?![A-Za-z0-9])"
_TEX_WORD = re.compile(r"\\[A-Za-z]+|[\^_]\{|\^[+-]?\d|" + _SIGN + "|" + _LETTER_SUB)
_ESCAPED = re.compile(r"\\([_%&#])")          # LaTeX's way to write the character itself
_RAISED = re.compile(r"\^([+-]?\d+)")


def is_valid(s):
    """True if mathtext can draw this text."""
    try:
        _PARSER.parse(s, 72, FontProperties())
        return True
    except ValueError:
        return False


def _closing(s, i):
    """Index of the brace that closes the one at s[i], or None."""
    depth = 0
    while i < len(s):
        if s[i] == "\\":
            i += 1
        elif s[i] in "{}":
            depth += 1 if s[i] == "{" else -1
            if not depth:
                return i
        i += 1
    return None


def _commands(s):
    """LaTeX commands that mathtext lacks, replaced by the ones it has."""
    s = _SHORT_CMD.sub(lambda m: "\\" + _SHORT[m.group(1)], s)
    out, at = [], 0
    for m in iter(lambda: _CMD.search(s, at), None):
        name, i = m.group(1), m.end()
        end = _closing(s, i) if s[i:i + 1] == "{" else None
        if end is None:                                       # no argument in braces: leave it, mathtext reports it
            out.append(s[at:i])
            at = i
            continue
        arg = _commands(s[i + 1:end])
        if name == "ce":
            arg = _RAISED.sub(r"^{\1}", arg)                  # in chemistry ^11B is the nuclide
        if name in _TEXT_CMDS:
            arg = re.sub(r"(?<!\\) ", r"\\ ", arg)
        out.append(f"{s[at:m.start()]}\\{_TEXT_CMDS.get(name) or _MATH_CMDS[name]}{{{arg}}}")
        at = end + 1
    return "".join(out) + s[at:]


def _upright(s):
    return "$\\mathrm{" + re.sub(r"(?<!\\) ", r"\\ ", _commands(_RAISED.sub(r"^{\1}", s))) + "}$"


def _words(s):
    """Text split at the spaces that are not inside braces; the spaces are kept as items of their own."""
    out, at, i = [], 0, 0
    while i < len(s):
        end = _closing(s, i) if s[i] == "{" else None
        if end is not None:
            i = end
        elif s[i].isspace():
            out += [s[at:i], s[i]]
            at = i + 1
        i += 1
    return out + [s[at:]]


def _plain(s):
    """The part of a text outside its dollar signs: words that are TeX become upright mathematics."""
    if not _TEX_WORD.search(s):
        return _ESCAPED.sub(r"\1", s)
    words = "".join(_upright(w) if _TEX_WORD.search(w) else _ESCAPED.sub(r"\1", w) for w in _words(s))
    if is_valid(words) or "\n" in s:
        return words
    head, body, tail = re.fullmatch(r"(\s*)(.*?)(\s*)", s, re.S).groups()
    whole = head + _upright(body) + tail                      # \left( and its \right) are in different words
    return whole if is_valid(whole) else words


def tex_source(s):
    """The text to give to mathtext. Without any TeX, or with a dollar sign that has no partner, it is `s` itself."""
    if not isinstance(s, str) or not ("$" in s or "\\" in s or "^" in s or "_" in s):
        return s
    out, at = [], 0
    for m in _MATH.finditer(s):
        out += [_plain(s[at:m.start()]), "$" + _commands(next(g for g in m.groups() if g is not None)) + "$"]
        at = m.end()
    rest = s[at:]
    if _DOLLAR.search(rest):
        return s
    return "".join(out) + _plain(rest)
