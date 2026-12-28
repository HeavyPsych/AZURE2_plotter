"""Which levels a panel marks, and how each of them looks. matplotlib and every Plotly view draw what marks() says, so they cannot differ."""
import math

from . import physics
from .run import find_levels, level_name

# The colour of a J^pi is the same in every panel, figure and run, whatever else is shown. Levels of natural parity (0+ 1- 2+ 3- 4+, the only
# ones that alpha + 12C can make) have the five colours that people who see fewer colours tell apart too; no ten colours are.
# J 1/2 has the colours of J 0, J 3/2 those of J 1, and so on. J 9 begins again.
NATURAL = ("#D55E00", "#0072B2", "#009E73", "#CC79A7", "#E69F00", "#3B3BC4", "#00A6A6", "#5A3E1B", "#A8B400")
UNNATURAL = ("#7B3FB5", "#56B4E9", "#8C2D04", "#E0218A", "#5B6B00", "#5D7A99", "#A07855", "#FF7F7F", "#3E5C4A")
PARITY = {"+": "#D55E00", "-": "#0072B2"}


def jpi_key(J, pi):
    """'3/2-'"""
    n = int(round(2 * J))
    return (f"{n}/2" if n % 2 else f"{n // 2}") + ("+" if pi > 0 else "-")


def jpi_color(J, pi):
    n = int(J + 1e-6)
    return (NATURAL if (n % 2 == 0) == (pi > 0) else UNNATURAL)[n % len(NATURAL)]


def same_levels(R, levels, warnings, where):
    """The settings with the numbers that the chosen levels, and those with settings of their own, have now (scheme.same_levels does it for the scheme)"""
    listed, own = R["levels"] if isinstance(R["levels"], list) else [], {int(i): o for i, o in (R.get("level_opts") or {}).items() if o}
    keys = {i: k for i, k in (R.get("level_keys") or {}).items() if int(i) in listed or int(i) in own}
    to = find_levels(keys, levels)
    lost = [level_name(k) for i, k in keys.items() if to.get(int(i)) is None and int(i) in listed]
    if lost:
        warnings.append(f"{where}: no longer in this run, so without a marker: {', '.join(lost)}")
    now = lambda i: to.get(i, i)
    return dict(R, levels=[now(i) for i in listed if now(i) is not None] if isinstance(R["levels"], list) else R["levels"],
                level_opts={now(i): o for i, o in own.items() if now(i) is not None})


def _wanted(R, lev, exits):
    """Whether a level passes "only these J^pi", "not wider than" (keV) and "only levels that decay into the channel of the panel" """
    if R["jpi"] is not None and jpi_key(lev["J"], lev["pi"]) not in R["jpi"]:
        return False
    if R["max_width"] is not None and lev.get("total_width", 0) * 1e3 > R["max_width"]:           # a width that is nan stays
        return False
    return exits is None or any(c["R"] in exits and c["kind"] != "bound" and c.get("width") for c in lev["channels"])


def label(R, lev):
    """TeX of the label: J^pi, E_x and the width, as chosen. A level without a width has none in its label."""
    parts = set(str(R["label"]).split("+"))
    out = [physics.jpi_tex(lev["J"], lev["pi"])] if "jpi" in parts else []
    if "E" in parts:
        out.append(f"{lev['E']:.{min(6, max(0, int(R['label_decimals'])))}f}")
    w = lev.get("total_width", 0)
    if "G" in parts and w > 0 and math.isfinite(w):
        out.append(f"({physics.width_text(w)})" if out else physics.width_text(w))
    return " ".join(out)


def marks(R, levels, kin, frame, span, warnings, where, exits=None):
    """The markers inside span, in order of energy. x: place on the axis; half: Γ/2 there; key: what the colour stands for; group: the TeX of its
    entry in the legend or None; text: TeX or ""; dx, dy: pt that the label is moved. exits: the pairs of render.marker_exits"""
    R = same_levels(R, levels, warnings, where)
    x0, x1 = sorted(span)
    here = sorted(((float(x), lev) for lev in levels for x in [kin.from_ecm(frame, lev["E"] - kin.threshold)] if x0 <= x <= x1), key=lambda q: q[0])
    if isinstance(R["levels"], list):          # what is ticked is shown
        shown = [q for q in here if q[1]["index"] in R["levels"]]
    else:
        shown = [q for q in here if _wanted(R, q[1], exits)]
        if here and not shown:
            warnings.append(f"{where}: none of the {len(here)} levels in the range passes the choice of resonance markers")
    by, out = R["color_by"], []
    for x, lev in shown:
        own = R["level_opts"].get(lev["index"]) or {}
        jpi, sign = jpi_key(lev["J"], lev["pi"]), "+" if lev["pi"] > 0 else "-"
        key, color, name = {"jpi": (jpi, jpi_color(lev["J"], lev["pi"]), physics.jpi_tex(lev["J"], lev["pi"])),
                            "parity": (sign, PARITY[sign], rf"$\pi={sign}$")}.get(by, (None, R["color"], None))
        color = own.get("color") or (R["colors"].get(key) if key else None) or color
        w = lev.get("total_width", 0)
        half = w * kin.width_scale(frame) / 2 if w > 0 and math.isfinite(w) else 0.0
        out.append(dict(x=x, level=lev, half=half, key=key, color=color, ls=own.get("ls") or R["ls"], lw=own["lw"] if own.get("lw") is not None else R["lw"],
                        group=name if R["in_legend"] and not own.get("color") else None,
                        text="" if own.get("no_label") else own.get("label") or label(R, lev), own_text=bool(own.get("label")),
                        label_color=R["label_color"] or color, dx=float(own.get("dx") or 0), dy=float(own.get("dy") or 0)))
    return out


def by_spin(m):
    """The order of a legend: 0+ 0- 1+ ..., or + before -"""
    return (m["level"]["J"] if len(m["key"] or "") > 1 else 0, (m["key"] or "+")[-1] == "-")


def legend_entries(found):
    """The first mark of each colour that has a name, by spin and parity"""
    first = {}
    for m in found:
        if m["group"]:
            first.setdefault(m["key"], m)
    return sorted(first.values(), key=by_spin)


def tiers(at, least):
    """How many steps away from the edge each label goes, so that none stands on another. at: their places in order, least: their distance"""
    out, last = [], {}
    for f in at:
        t = 0
        while t in last and f - last[t] < least:
            t += 1
        last[t] = f
        out.append(t)
    return out
