"""Parse an AZURE2 .azr deck (console format, as read by AZURE2-main).

Field orders follow the C++ readers:
  <levels>        include/NucLine.h  (31 fields, one line per channel)
  <segmentsData>  include/SegLine.h  (old and AZURE2-main formats, see _parse_seg_line)
  <segmentsTest>  include/ExtrapLine.h
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class Pair:
    key: int
    j1: float
    pi1: int
    j2: float
    pi2: int
    e2: float        # excitation energy of the heavy partner (MeV)
    m1: float        # amu (0 for a photon)
    m2: float
    z1: int
    z2: int
    sep_e: float     # separation energy of this pair (MeV)
    ptype: int       # 0 particle, 10 gamma, 20 beta
    radius: float    # channel radius (fm)
    ec: int = 0      # which multipoles of external capture end in this pair (gamma), 0 for none

    @property
    def is_gamma(self) -> bool:
        return self.ptype == 10

    @property
    def threshold(self) -> float:
        """Excitation energy of the compound nucleus at this pair's threshold."""
        return self.sep_e + self.e2


@dataclass
class ChannelLine:
    J: float
    pi: int
    E: float
    level_fix: int
    pair: int
    s: float
    l: int
    level_id: int
    active: int
    channel_fix: int
    value: float


@dataclass
class DataSegment:
    index: int           # 1-based position among ALL <segmentsData> lines
    active: bool
    entrance: int
    exit: int
    emin: float          # lab MeV
    emax: float
    amin: float          # lab deg
    amax: float
    isdiff: int          # 0 integrated, 1 differential, 2 phase shift, 3 total capture
    norm: float
    vary_norm: int
    norm_error: float
    raw_path: str
    path: str            # resolved against the deck directory
    eshift: float = 0.0          # MeV, added to the energies of the data
    eshift_free: bool = False    # varied by the fit, or with an error
    eshift_error: float = 0.0    # MeV
    vary_eshift: bool = False    # varied by the fit
    ratio: bool = False          # the values are ratios of two cross sections (an advanced segment)

    @property
    def angle(self) -> float:
        return round(0.5 * (self.amin + self.amax), 9)       # 67.865, not 67.86500000000001

    @property
    def angles(self) -> str:
        """For messages: 150°, or 10 to 170°. A narrow window, 66.5 to 68.5, is how decks say 67.5."""
        return f"{self.amin:g} to {self.amax:g}°" if self.amax - self.amin > 10 else f"{self.angle:g}°"


@dataclass
class TestSegment:
    index: int
    active: bool
    entrance: int
    exit: int
    emin: float
    emax: float
    estep: float
    amin: float
    amax: float
    astep: float
    isdiff: int          # 0 integrated, 1 differential, 3 angular distribution, 4 total capture
    ratio: bool = False


@dataclass
class Deck:
    path: str
    output_dir: str
    checks_dir: str
    pairs: dict = field(default_factory=dict)          # key -> Pair
    channels: list = field(default_factory=list)       # ChannelLine (active and inactive)
    data_segments: list = field(default_factory=list)  # DataSegment
    test_segments: list = field(default_factory=list)  # TestSegment

    @property
    def directory(self) -> str:
        return os.path.dirname(os.path.abspath(self.path))

    def active_data_segments(self):
        return [s for s in self.data_segments if s.active]

    def active_test_segments(self):
        return [s for s in self.test_segments if s.active]


def _section(lines, name):
    """Lines strictly between <name> and </name> (exact marker match, like the C++)."""
    out, inside = [], False
    for ln in lines:
        s = ln.rstrip("\n").rstrip("\r")
        if s == f"<{name}>":
            inside = True
            continue
        if s == f"</{name}>":
            return out
        if inside:
            out.append(s)
    return out if inside else []


def _strip_comment(s: str) -> str:
    # <config> lines 2-3 may carry a trailing "#..." comment (src/Config.cpp:45-64)
    if "#" in s:
        s = s[: s.rfind("#")]
    return s.strip()


def _resolve(base_dir: str, p: str) -> str:
    p = os.path.expanduser(p)
    if not os.path.isabs(p):
        p = os.path.join(base_dir, p)
    return os.path.normpath(p)


def _is_number(tok: str) -> bool:
    try:
        float(tok)
        return True
    except ValueError:
        return False


def _tokens(line: str):
    """Whitespace split where only double quotes group (as ReadPathToken does)."""
    out, cur, quoted, have = [], [], False, False
    for ch in line:
        if ch == '"':
            quoted = not quoted
            have = True
        elif ch.isspace() and not quoted:
            if have:
                out.append("".join(cur)); cur, have = [], False
        else:
            cur.append(ch); have = True
    if have:
        out.append("".join(cur))
    return out


def _rest_after(line: str, n: int) -> str:
    """The text of `line` after its first n tokens (tokens as in _tokens)."""
    i, L = 0, len(line)
    for _ in range(n):
        while i < L and line[i].isspace():
            i += 1
        quoted = False
        while i < L and (quoted or not line[i].isspace()):
            if line[i] == '"':
                quoted = not quoted
            i += 1
    return line[i:]


def _is_ratio(toks) -> bool:
    """The end of a segment line: isAdvanced operationType numComponents ... (SegLine.h, ExtrapLine.h). Operation 1 is a ratio, 0 a sum."""
    return toks[:2] == ["1", "1"]


def _parse_seg_line(line: str, index: int, base_dir: str) -> DataSegment:
    """Both formats:
    old:         act entr exit minE maxE minA maxA isDiff [phJ phL] norm vary normErr PATH
    AZURE2-main: ... normErr [eShift [eShiftErr varyShift]] PATH [isAdvanced ...]
    The path may be double-quoted when it contains spaces.
    """
    toks = _tokens(line)
    i = 0
    act = int(float(toks[i])); i += 1
    entr = int(toks[i]); i += 1
    ex = int(toks[i]); i += 1
    emin, emax, amin, amax = (float(t) for t in toks[i:i + 4]); i += 4
    isdiff = int(float(toks[i])); i += 1
    if isdiff == 2:
        i += 2
    norm = float(toks[i]); vary = int(float(toks[i + 1])); nerr = float(toks[i + 2]); i += 3
    k, shift, rest = 0, [], []
    while i < len(toks) and k < 3 and _is_number(toks[i]):
        shift.append(float(toks[i])); i += 1; k += 1
    if i >= len(toks):
        raise ValueError(f"segment line {index}: no data file path found")
    if k == 0:
        # old format (no energy-shift fields): AZURE2's SegLine takes the whole trimmed rest of the
        # line as the path, quotes stripped, so an unquoted path may contain spaces
        raw = _rest_after(line, i).strip()
        if len(raw) >= 2 and raw[0] == raw[-1] == '"':
            raw = raw[1:-1]
    else:
        raw, rest = toks[i], toks[i + 1:]
    return DataSegment(index, act == 1, entr, ex, emin, emax, amin, amax, isdiff,
                       norm, vary, nerr, raw, _resolve(base_dir, raw), shift[0] if shift else 0.0, any(shift[1:]),
                       shift[1] if len(shift) > 1 else 0.0, len(shift) > 2 and int(shift[2]) != 0, _is_ratio(rest))


def parse_deck(path: str, copy_of: str | None = None) -> Deck:
    """copy_of: the file that `path` is a copy of. The paths in the deck are relative to the folder of that one."""
    with open(os.path.expanduser(path), encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    path = os.path.abspath(os.path.expanduser(copy_of or path))
    base = os.path.dirname(path)

    cfg = [l for l in _section(lines, "config") if l.strip()]
    if len(cfg) < 3:
        raise ValueError(f"{path}: <config> section missing or short")
    deck = Deck(path=path,
                output_dir=_resolve(base, _strip_comment(cfg[1])),
                checks_dir=_resolve(base, _strip_comment(cfg[2])))

    for ln in _section(lines, "levels"):
        t = ln.split()
        if len(t) < 31:
            continue
        ch = ChannelLine(J=float(t[0]), pi=int(float(t[1])), E=float(t[2]), level_fix=int(float(t[3])),
                         pair=int(t[5]), s=float(t[6]) / 2.0, l=int(float(t[7])) // 2,
                         level_id=int(float(t[8])), active=int(float(t[9])), channel_fix=int(float(t[10])),
                         value=float(t[11]))
        deck.channels.append(ch)
        key = ch.pair
        if key not in deck.pairs:
            deck.pairs[key] = Pair(key=key, j1=float(t[12]), pi1=int(float(t[13])), j2=float(t[14]),
                                   pi2=int(float(t[15])), e2=float(t[16]), m1=float(t[17]), m2=float(t[18]),
                                   z1=int(float(t[19])), z2=int(float(t[20])), sep_e=float(t[22]),
                                   ptype=int(float(t[26])), radius=float(t[27]))
        if ch.active and not deck.pairs[key].ec:
            deck.pairs[key].ec = int(float(t[30]))

    for n, ln in enumerate([l for l in _section(lines, "segmentsData") if l.strip()], start=1):
        deck.data_segments.append(_parse_seg_line(ln, n, base))

    for n, ln in enumerate([l for l in _section(lines, "segmentsTest") if l.strip()], start=1):
        t = ln.split()
        deck.test_segments.append(TestSegment(
            index=n, active=int(float(t[0])) == 1, entrance=int(t[1]), exit=int(t[2]),
            emin=float(t[3]), emax=float(t[4]), estep=float(t[5]), amin=float(t[6]),
            amax=float(t[7]), astep=float(t[8]), isdiff=int(float(t[9])),
            ratio=_is_ratio(t[10 + {2: 2, 3: 1}.get(int(float(t[9])), 0):])))         # J and l of a phase shift, the order of a distribution
    return deck


def find_decks_for_output(output_dir: str, search_dirs=None, max_files=400):
    """Decks whose <config> output directory resolves to output_dir."""
    output_dir = os.path.normpath(os.path.abspath(os.path.expanduser(output_dir)))
    if search_dirs is None:
        parent = os.path.dirname(output_dir)
        search_dirs = [parent, os.path.dirname(parent)]
    found, seen = [], 0
    for d in search_dirs:
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            if not name.endswith(".azr"):
                continue
            seen += 1
            if seen > max_files:
                break
            p = os.path.join(d, name)
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    cfg = [l for l in _section(f.read().splitlines(), "config") if l.strip()]
                if len(cfg) >= 2 and os.path.normpath(_resolve(d, _strip_comment(cfg[1]))) == output_dir:
                    found.append(p)
            except OSError:
                continue
    return found
