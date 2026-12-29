"""Channel names in LaTeX style where there is no LaTeX: as HTML on the page (Results), as raised and lowered characters in the report."""
from __future__ import annotations

import html as _html
import re

from .plotly_fig import tex_to_plotly

THIN, FIRM = "\u2009", "\u00a0"                    # beside a + between two names: on the page, and in the report, whose font has no thin space
UP = dict(zip("+−-/0123456789", "⁺⁻⁻ᐟ⁰¹²³⁴⁵⁶⁷⁸⁹")) | {"*": "*"}      # the star is a raised character as it is
DOWN = dict(zip("0123456789", "₀₁₂₃₄₅₆₇₈₉"))
RAISED_AT, LOWERED_AT = 0xE000, 0xE800             # other characters: moved here, where Unicode has none, for report._runs to draw them


def _pieces(tex):
    """[(text, 1 raised, -1 lowered or 0, the tag as it is or "")]"""
    out, level = [], []
    for q in re.split(r"(</?(?:i|b|sub|sup)>)", tex_to_plotly(tex) or ""):
        if re.fullmatch(r"<(sub|sup)>", q):
            level.append(1 if q == "<sup>" else -1)
        elif re.fullmatch(r"</(sub|sup)>", q) and level:
            level.pop()
        out.append((q, level[-1] if level else 0, q if re.fullmatch(r"</?(?:i|b|sub|sup)>", q) else ""))
    return out


def _spaced(text, by):
    return re.sub(r"(?<!\s)\+(?!\s)", f"{by}+{by}", text)


def html(tex):
    """With <sup>, <sub>, <i> and <b>, and nothing else: the rest is escaped"""
    return "".join(q if tag or up or "$" not in str(tex) else _spaced(q, THIN) for q, up, tag in _pieces(tex))


def plain(tex):
    """One line of characters"""
    out = []
    for q, up, tag in _pieces(tex):
        if tag:
            continue
        q = _html.unescape(q)
        if up:
            known, at = (UP, RAISED_AT) if up > 0 else (DOWN, LOWERED_AT)
            out.append("".join(known.get(c) or (chr(at + ord(c)) if ord(c) < 0x800 else c) for c in q))
        else:
            out.append(_spaced(q, FIRM) if "$" in str(tex) else q)
    return "".join(out)
