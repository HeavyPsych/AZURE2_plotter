"""A Run = one AZURE2 output directory + the deck that produced it."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import time

import numpy as np

from . import blocks, outputs, physics
from .azr import parse_deck

STALE_SLACK_S = 5.0
SOURCE_FILES = ("segments.json", "segments_used.json")

_INITIALS = r"(?:[^\W\d_]{1,2}\.[\s-]*)+"
_SURNAME = r"(?:(?:de|del|da|dos|di|la|le|van|von|der|den|ter)\s+)*[^\W\d_](?:[\w'’-]*\w)?"
_AUTHOR = re.compile(rf"\s*({_INITIALS})?\s*({_SURNAME})")
_YEAR = re.compile(r"\(((?:18|19|20)\d\d)[a-z]?\)")
_IN_NAME = re.compile(r"([A-Z][^\W\d_]+)((?:19|20)\d\d)(?!\d)")


def source_name(source, file):
    """Who measured a data set and when, in one way of writing: "M. Munch et al. (2020)". From its source, which begins with the authors
    ("M.Munch+(2020), ..."), or from a file name like Forsyth1965_a0_8deg.dat. None if authors or year are not known."""
    year = _YEAR.search(source or "")
    first = _AUTHOR.match(source or "")
    if not year or not first or first.end() > year.start():
        m = _IN_NAME.match(file or "")
        return f"{m[1]} ({m[2]})" if m else None
    name = lambda m: f"{re.sub(r'[ ]+', '', m[1] or '')} {m[2]}".strip()
    rest = source[first.end():year.start()]
    others = re.match(r"\s*(?:and|&)\s+", rest)
    second = others and _AUTHOR.match(rest, others.end())
    if re.match(r"\s*(?:\+|,?\s*et\.?\s*al\b)", rest) or (rest.lstrip().startswith(",") and re.search(rf"\b(?:and|&)\s+{_INITIALS}{_SURNAME}", rest)):
        return f"{name(first)} et al. ({year[1]})"
    return f"{name(first)} and {name(second)} ({year[1]})" if second else f"{name(first)} ({year[1]})"


class Run:
    def __init__(self, output_dir, deck_path, label=None, pair_labels=None, copy_of=None):
        """copy_of: the file that the deck is a copy of (azr.parse_deck)."""
        self.output_dir = os.path.normpath(os.path.abspath(os.path.expanduser(output_dir)))
        self.deck_path = os.path.abspath(os.path.expanduser(deck_path))
        self.label = label or os.path.basename(self.output_dir)
        self.pair_label_overrides = {int(k): v for k, v in (pair_labels or {}).items()}
        self.copy_of = copy_of
        self._deck_stamp = None
        self._deck = None
        self._maps = {}
        self._segments = None

    # ------------------------------------------------------------ deck
    @property
    def deck(self):
        st = os.stat(self.deck_path)
        stamp = (st.st_mtime_ns, st.st_size)
        if stamp != self._deck_stamp:
            self._deck = parse_deck(self.deck_path, self.copy_of)
            self._deck_stamp = stamp
        return self._deck

    def path(self, name):
        return os.path.join(self.output_dir, name)

    # ------------------------------------------------------------ labels
    def pair_info(self, key):
        """short: a0 for the ground state and a(3.03) for the state at 3.03 MeV. The place of a state among those of the deck says
        nothing: a deck that leaves one out would give the next one its name."""
        p = self.deck.pairs.get(key)
        if p is None:
            return dict(key=key, short=f"R{key}", old_short=f"R{key}", light=f"R{key}", tex=f"$R_{{{key}}}$", e2=0.0)
        same = [q.e2 for q in self.deck.pairs.values() if (q.m1, q.m2, q.z1, q.z2, q.ptype) == (p.m1, p.m2, p.z1, p.z2, p.ptype)]
        heavy, a = physics.nuclide_tex(p.z2, int(round(p.m2))), int(round(p.m1))
        light, light_tex = ("g", r"\gamma") if p.is_gamma else physics.LIGHT.get((p.z1, a)) or (f"Z{p.z1}A{a}", physics.nuclide_tex(p.z1, a))
        if p.e2 < GROUND:
            short, tex = f"{light}0", f"${heavy}+{light_tex}{'' if len(same) == 1 and key == 1 else '_{0}'}$"
        else:
            others = [e for e in set(same) if e != p.e2]
            E = next((t for t in (f"{p.e2:.{k}f}" for k in range(2, 6)) if float(t) and all(f"{e:.{len(t.split('.')[1])}f}" != t for e in others)), f"{p.e2:g}")
            short, tex = f"{light}({E})", f"${heavy}^{{*}}({E})+{light_tex}$"
        return dict(key=key, short=short, old_short=f"{light}{sorted(set(same)).index(p.e2)}", light=light,
                    tex=self.pair_label_overrides.get(key) or tex, m1=p.m1, m2=p.m2, z1=p.z1, z2=p.z2, e2=p.e2,
                    sep_e=p.sep_e, threshold=p.threshold, radius=p.radius, gamma=p.is_gamma)

    def _entrances(self):
        return {s.entrance for s in (*self.deck.active_data_segments(), *self.deck.active_test_segments())}

    def _entrance_name(self, key):
        return re.sub(r"0$", "", self.pair_info(key)["short"]) if self.deck.pairs.get(key) else f"R{key}"

    def channel_name(self, entrance, exit_):
        """p0, or p>p0 in a deck whose data start from more than one pair"""
        name = self.pair_info(exit_)["short"]
        return f"{self._entrance_name(entrance)}>{name}" if len(self._entrances()) > 1 else name

    def channel_tex(self, entrance, exit_):
        tex = self.pair_info(exit_)["tex"]
        return f"{tex} (from {self.pair_info(entrance)['tex']})" if len(self._entrances()) > 1 else tex

    def _channel_place(self, entrance, exit_):
        """For lists: by entrance, light particle and energy of the state, so p0, p(4.44), p(10.30)"""
        q = self.pair_info(exit_)
        return self._entrance_name(entrance), q["light"], q["e2"]

    def kinematics(self, entrance_key):
        p = self.deck.pairs[entrance_key]
        return physics.Kinematics(p.m1, p.m2, p.threshold)

    def _source_dirs(self):
        dirs = [self.deck.directory]
        if self.deck.data_segments:
            dirs.append(os.path.dirname(os.path.dirname(self.deck.data_segments[0].path)))
        return dirs

    def _sources(self):
        """Optional enrichment: segments.json next to the deck or above the data folder (p11B)."""
        for d in self._source_dirs():
          for name in SOURCE_FILES:
            f = os.path.join(d, name)
            if os.path.exists(f):
                try:
                    with open(f, encoding="utf-8") as fh:
                        doc = json.load(fh)
                    rows = doc.get("segments", []) if isinstance(doc, dict) else doc
                    found = {r["out"]: r for r in rows if isinstance(r, dict) and "out" in r}
                    if found:
                        return found
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    pass
        return {}

    # ------------------------------------------------------------ segments
    def _blocks_of(self, key, ext):
        """The blocks of one output file by segment: ({segment index: block or None}, problem or None), or None without
        the file. key: (entrance, exit) as in the file name; ext: "out", "extrap", or either with ".band"."""
        fname = outputs.output_file(self.output_dir, *key, ext)
        if not os.path.exists(fname):
            return None
        deck, st = self.deck, os.stat(fname)
        stamp = (self._deck_stamp, st.st_mtime_ns, st.st_size)
        hit = self._maps.get(fname)
        if hit and hit[0] == stamp:
            return hit[1]
        test = ext.startswith("extrap")
        if test:
            segs = [t for t in deck.active_test_segments() if t.isdiff != 3 and (t.entrance, t.exit) == key]
        else:
            segs = [s for s in deck.active_data_segments() if outputs.segment_output_key(s) == key]
        found = outputs.read_blocks(fname)
        at, state = blocks.match(deck, segs, found, test)
        problem, name, cut = None, os.path.basename(fname), None
        if outputs.unfinished(fname):
            cut = f"{name} ends in the middle: AZURE2 is still writing it, or was stopped. The last data set in it can lack points"
            if len(found) <= len(segs) and all(blocks.fits(deck, s, b, test) for s, b in zip(segs, found)):
                state, at = "ok", [j if j < len(found) else None for j in range(len(segs))]        # in deck order: only the last can be missing
                lost = [self._segment_name(s, test) for s in segs[len(found):]]
                cut += f"; missing: {_some(lost)}" if lost else ""
        if state == "kept":
            odd = [self._segment_name(s, test) for s, b in zip(segs, found) if not blocks.fits(deck, s, b, test)]
            problem = (f"{name}: the angle or the energies written for {_some(odd)} are not those of the deck "
                       "(deck changed since the run?)")
        elif state == "changed":
            lost = [self._segment_name(s, test) for s, j in zip(segs, at) if j is None]
            what = "test " if test else ""
            problem = (f"{name} has {len(found)} blocks but the deck has {len(segs)} active {what}segments for it"
                       if len(found) != len(segs) else f"{name} was written with other {what}segments switched on")
            problem += " (deck changed since the run?). The blocks were matched by angle and energy"
            problem += f"; not found for certain, so not shown: {_some(lost)}" if lost else ""
        problem = "; ".join(p for p in (cut, problem) if p) or None
        value = ({s.index: None if j is None else found[j] for s, j in zip(segs, at)}, problem)
        self._maps[fname] = (stamp, value)
        return value

    def _segment_name(self, s, test):
        where = f" {s.amin:g}°" if test and s.isdiff in (1, 5, 7, 8) else f" {s.angles}" if s.isdiff in (1, 4, 7, 8) else ""
        return f"{self.pair_info(s.exit)['short']} test segment {s.index}{where}" if test \
            else f"{os.path.basename(s.raw_path)}{where}"

    def problem(self, key, ext="out"):
        """What is wrong between the deck and one output file, or None."""
        found = self._blocks_of(key, ext)
        return found[1] if found else None

    def segments(self):
        """Active data segments mapped to their .out blocks (deck order), and what is wrong between deck and output."""
        stamp = self._stamp()
        if self._segments is None or self._segments[0] != stamp:
            self._segments = (stamp, *self._read_segments())
        return [dict(s) for s in self._segments[1]], list(self._segments[2])

    def _stamp(self):
        """Changes when anything segments() reads does."""
        deck, keys = self.deck, set()
        files = [os.path.join(d, n) for d in self._source_dirs() for n in SOURCE_FILES]
        for s in deck.active_data_segments():
            keys.add((*outputs.segment_output_key(s), "out"))
        for t in deck.active_test_segments():
            keys.add((t.entrance, t.exit, "extrap"))
        files += [outputs.output_file(self.output_dir, *k) for k in sorted(keys)]
        out = [self._deck_stamp, repr(self.pair_label_overrides)]
        for f in files:
            try:
                st = os.stat(f)
                out.append((f, st.st_mtime_ns, st.st_size))
            except OSError:
                out.append((f, None))
        return out

    def _read_segments(self):
        src = self._sources()
        out, problems = [], []
        active = self.deck.active_data_segments()
        places = [(self.channel_name(*k), *k) for k in sorted({(s.entrance, s.exit) for s in active}, key=lambda k: (*self._channel_place(*k), k))]
        for gidx, s in enumerate(active, start=1):
            key = outputs.segment_output_key(s)
            found = self._blocks_of(key, "out")
            block = found[0][s.index] if found else None
            said = f"missing {os.path.basename(outputs.output_file(self.output_dir, *key, 'out'))}" if not found else found[1]
            if said and said not in problems:
                problems.append(said)
            base = os.path.basename(s.raw_path)
            meta = src.get(base, {})
            name, source, dist = self.channel_name(s.entrance, s.exit), meta.get("source", "").strip().rstrip(","), is_distribution(block)
            rest = f" {source.split(',')[0] if source else base}"
            old = f"{self.pair_info(s.exit)['old_short']}{rest}" + (f" {s.angle:g}°" if s.isdiff == 1 else "")
            # old_label: the text that the app gave until 2026-12-27; saved figures have it
            seg = dict(index=s.index, order=gidx, entrance=s.entrance, exit=s.exit, channel=name, place=places.index((name, s.entrance, s.exit)),
                       channel_tex=self.channel_tex(s.entrance, s.exit), isdiff=s.isdiff, ratio=s.ratio, angle=s.angle, file=base, path=s.path,
                       source=source, who=source_name(source, base), label=name + rest + (f" {s.angle:g}°" if s.isdiff == 1 else ""), old_label=old, stem=name + rest,
                       dist=dist, theta_range=[float(block[:, 2].min()), float(block[:, 2].max())] if dist else None, elab=None,
                       emin_lab=s.emin, emax_lab=s.emax,
                       n=None if block is None else int(block.shape[0]),
                       ncol=None if block is None else int(block.shape[1]))
            if block is not None and block.shape[1] >= 9:
                seg["chi2"] = float(chi2_of_block(block))
                kin = self.kinematics(s.entrance)
                elab = block[:, 0] * kin.lab_factor
                seg["elab_range"] = [float(elab.min()), float(elab.max())]
                if dist:                                     # the middle of its angles says nothing, its energy does
                    seg.update(elab=float(elab.mean()), label=f"{seg['stem']} {elab.mean():.2f} MeV")
            out.append(seg)
        _legend_names(out)
        for key in sorted({(t.entrance, t.exit) for t in self.deck.active_test_segments() if t.isdiff != 3}):
            said = self.problem(key, "extrap")
            if said:
                problems.append(said)
        return out, problems

    def block(self, order, kind="out"):
        """Numeric block for the segment with global active order `order` (1-based)."""
        s = self.deck.active_data_segments()[order - 1]
        found = self._blocks_of(outputs.segment_output_key(s), kind)
        return (found[0][s.index] if found else None), s

    def extrap_blocks(self):
        """Active test segments mapped to .extrap blocks (angular-distribution ones excluded)."""
        res = []
        for t in self.deck.active_test_segments():
            found = self._blocks_of((t.entrance, t.exit), "extrap") if t.isdiff != 3 else None
            b = found[0][t.index] if found else None
            if b is None:
                continue
            fname = outputs.output_file(self.output_dir, t.entrance, t.exit, "extrap")
            name = self.channel_name(t.entrance, t.exit)
            ang = ""
            if t.isdiff in (1, 5, 7, 8):             # differential; 1 is at lab angles, the others at c.m. angles
                span = f"{t.amin:g}" + (f"-{t.amax:g}" if t.amax > t.amin else "")
                ang = f" {span}°" + ("" if t.isdiff == 1 else " c.m.")
            dist = is_distribution(b)
            res.append(dict(index=t.index, entrance=t.entrance, exit=t.exit, channel=name, dist=dist, elab=t.emin if dist else None,
                            isdiff=t.isdiff, ratio=t.ratio, angle=t.amin, astep=t.astep, n=int(b.shape[0]),
                            label=f"{name} extrap{ang} ({f'{t.emin:g}' if dist else f'{t.emin:g}-{t.emax:g}'} MeV lab)",
                            mtime=os.path.getmtime(fname),
                            band=os.path.exists(fname + ".band")))
        return res

    def extrap_block(self, test_index, kind="extrap"):
        t = next((x for x in self.deck.active_test_segments() if x.index == test_index and x.isdiff != 3), None)
        if t is None:
            return None, None
        found = self._blocks_of((t.entrance, t.exit), "extrap.band" if kind == "band" else "extrap")
        return (found[0][t.index] if found else None), t

    def band_block(self, order):
        return self.block(order, "out.band")[0]

    # ------------------------------------------------------------ results
    def chi_file(self):
        f = self.path("chiSquared.out")
        if not os.path.exists(f):
            return None
        chi = outputs.read_chi(f)
        outs = [self.path(n) for n in os.listdir(self.output_dir) if n.startswith("AZUREOut_") and n.endswith(".out")]
        newest = max((os.path.getmtime(p) for p in outs), default=0)
        stale = os.path.getmtime(f) + STALE_SLACK_S < newest
        return dict(chi, stale=stale, mtime=os.path.getmtime(f))

    def levels(self):
        f = self.path("parameters.out")
        if not os.path.exists(f):
            return None
        return [lev for lev in outputs.read_parameters(f) if math.isfinite(lev["E"])]

    def unreadable_levels(self):
        """Levels of parameters.out without a usable energy (nan). levels() leaves them out; the others keep their index."""
        f = self.path("parameters.out")
        return [lev for lev in outputs.read_parameters(f) if not math.isfinite(lev["E"])] if os.path.exists(f) else []

    def level_notes(self):
        """What parameters.out has that is not a number."""
        name = lambda lev: "level" if not lev["pi"] else f"{lev['J']:g}{'+' if lev['pi'] > 0 else '-'}"
        out = []
        lost = self.unreadable_levels()
        if lost:
            out.append(f"parameters.out has no usable energy for {_some([f'{name(v)} (number {v['index'] + 1})' for v in lost])}, "
                       "so not shown")
        odd = [f"{name(v)} at {v['E']:.3f} MeV" for v in self.levels() or [] if not math.isfinite(v["total_width"])]
        if odd:
            out.append(f"parameters.out has a width that is not a number for {_some(odd)}")
        return out

    def status(self):
        lock = os.path.isdir(self.path(".run_azure2.lock"))
        log = self.path("run.log")
        info = dict(running=False, finished=None, mode=None, last_call=None, last_chi2=None)
        if os.path.exists(log):
            rl = outputs.read_runlog(log)
            age = time.time() - os.path.getmtime(log)
            info.update(finished=rl["finished"], mode=rl["mode"],
                        last_call=rl["calls"][-1] if rl["calls"] else None,
                        last_chi2=rl["chi2"][-1] if rl["chi2"] else None,
                        analytic_gradient=rl["analytic_gradient"], lab_output=rl["lab_output"],
                        warnings=rl["warnings"])
            info["running"] = lock or (not rl["finished"] and age < 120)
        else:
            info["running"] = lock
        files = [self.path(n) for n in os.listdir(self.output_dir)] if os.path.isdir(self.output_dir) else []
        info["updated"] = max((os.path.getmtime(p) for p in files), default=None)
        return info

    def progress(self):
        log = self.path("run.log")
        if not os.path.exists(log):
            return dict(calls=[], chi2=[], finished=None)
        rl = outputs.read_runlog(log)
        return dict(calls=rl["calls"], chi2=rl["chi2"], finished=rl["finished"], mode=rl["mode"],
                    total_chi2=rl["total_chi2"])

    def wigner_rows(self, mass_unit=physics.AMU, observed=True):
        """Per level and channel: Wigner factors (formal, and observed if requested).
        Cached in memory and on disk by the content of parameters.out and the deck's pairs."""
        levels = self.levels() or []
        key = _wigner_key(self, mass_unit, observed)
        hit = _WIGNER_CACHE.get(key)
        if hit is None:
            hit = _wigner_disk_get(key)
        if hit is not None:
            _WIGNER_CACHE[key] = hit
            return copy.deepcopy(hit)
        out, tasks = [], {}
        for lev in levels:
            rows = []
            for ch in lev["channels"]:
                row = dict(ch)
                p = self.deck.pairs.get(ch["R"])
                row.update(theta2=None, theta2_obs=None, gW2=None, GammaW_obs=None, E_channel=None)
                if p is not None and not p.is_gamma and p.m1 > 0 and p.radius > 0:
                    gW2 = physics.wigner_limit(p.m1, p.m2, p.radius, mass_unit)
                    row["gW2"] = gW2
                    row["theta2"] = ch["g_int"] ** 2 / gW2
                    Ec = lev["E"] - p.threshold
                    row["E_channel"] = Ec
                    if observed and ch["kind"] == "particle" and Ec > 0 and ch["l"] is not None:
                        t = (ch["l"], round(Ec, 12), p.m1, p.m2, p.z1 * p.z2, p.radius, mass_unit)
                        tasks.setdefault(t, []).append(row)
                rows.append(row)
            out.append(dict(lev, channels=rows))
        for t, ow in zip(tasks, _compute_observed(list(tasks))):
            for row in tasks[t]:
                if ow and ow["GammaW_obs"] > 0:
                    row["GammaW_obs"] = ow["GammaW_obs"]
                    row["theta2_obs"] = row["width"] / ow["GammaW_obs"]
        _WIGNER_CACHE[key] = out
        _wigner_disk_put(key, out)
        return copy.deepcopy(out)

    def summary(self):
        segs, problems = self.segments()
        chans = {}
        for s in segs:
            if s.get("chi2") is None:
                continue
            c = chans.setdefault(s["channel"], dict(channel=s["channel"], tex=s["channel_tex"], place=s["place"], pair=(s["entrance"], s["exit"]), chi2=0.0, n=0))
            c["chi2"] += s["chi2"]; c["n"] += s["n"]
        total = sum(c["chi2"] for c in chans.values()); n = sum(c["n"] for c in chans.values())
        odd = [s["label"] for s in segs if s.get("chi2") is not None and not math.isfinite(s["chi2"])]
        if odd:
            problems = problems + [f"χ² is not a number (nan in the output) for {_some(odd)}"]
        return dict(channels=sorted(chans.values(), key=lambda c: c["place"]), total_chi2=total, n=n,
                    problems=problems + self.level_notes())


GROUND = 0.001               # MeV: a state below this is the ground state
SAME_LEVEL = 0.5             # MeV: two levels of the same J^pi further apart than this are different levels


def pair_levels(la, lb, most=SAME_LEVEL):
    """[(level of run A, level of run B)]: the same J^pi, the closest energies first; None on the side that has no such
    level. In order of energy."""
    near = sorted((abs(x["E"] - y["E"]), i, j) for i, x in enumerate(la) for j, y in enumerate(lb)
                  if (x["J"], x["pi"]) == (y["J"], y["pi"]) and abs(x["E"] - y["E"]) <= most)
    a, b = {}, {}
    for _, i, j in near:
        if i not in a and j not in b:
            a[i], b[j] = j, i
    out = [(x, lb[a[i]] if i in a else None) for i, x in enumerate(la)] + [(None, y) for j, y in enumerate(lb) if j not in b]
    return sorted(out, key=lambda p: (p[0] or p[1])["E"])


ONE_ENERGY = 0.001           # MeV: an angular distribution has all its points at one energy


def _legend_names(segs):
    """legend: the name of a data set in a figure. That of an angular distribution has its authors and its energy, or the data file where two
    of one year have the same energy; the others have their label."""
    name = lambda g: (f"{g['channel']} {g['who']}" if g["who"] else g["stem"], f"{g['elab']:.2f}")
    names = [name(g) for g in segs if g["elab"] is not None]
    for g in segs:
        g["legend"] = g["label"]
        if g["elab"] is not None:
            who, energy = name(g)
            who = who if names.count((who, energy)) == 1 else f"{g['channel']} {g['file']}"
            g["legend"] = f"{who}, $E_\\mathrm{{lab}} = {energy}$ MeV"


def is_distribution(b):
    """Whether this block of an output file is an angular distribution: one energy, and more than one angle."""
    return b is not None and b.ndim == 2 and len(b) > 1 and b.shape[1] > 2 and bool(np.ptp(b[:, 0]) <= ONE_ENERGY and np.ptp(b[:, 2]) > 0.01)


def _some(names, most=6):
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def chi2_of_block(b):
    """The chi-square of a data set, summed as AZURE2 does: only an error of exactly 0 leaves a point out. Files of A_y can give
    the error the sign of the value."""
    fit, data, err = b[:, 3], b[:, 5], b[:, 6]
    ok = err != 0
    return float(np.sum(((fit[ok] - data[ok]) / err[ok]) ** 2))


# ---------------------------------------------------------------- observed-Wigner cache
_WIGNER_CACHE = {}
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "azure2_plotter")


def _wigner_key(run, mass_unit, observed):
    h = hashlib.sha1()
    f = run.path("parameters.out")
    if os.path.exists(f):
        with open(f, "rb") as fh:
            h.update(fh.read())
    for k in sorted(run.deck.pairs):
        p = run.deck.pairs[k]
        h.update(repr((k, p.m1, p.m2, p.z1, p.z2, p.e2, p.sep_e, p.radius, p.ptype)).encode())
    h.update(repr((mass_unit, observed, 2)).encode())
    return h.hexdigest()


def _wigner_disk_get(key):
    f = os.path.join(CACHE_DIR, f"wigner_{key}.json")
    try:
        with open(f, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _wigner_disk_put(key, value):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        tmp = os.path.join(CACHE_DIR, f".wigner_{key}.{os.getpid()}.{os.urandom(4).hex()}.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(value, fh)
        os.replace(tmp, os.path.join(CACHE_DIR, f"wigner_{key}.json"))
    except OSError:
        pass


def _observed_one(t):
    l, E, m1, m2, zz, a, unit = t
    try:
        return physics.observed_wigner(l, E, m1, m2, zz, a, unit)
    except Exception:
        return None


def _compute_observed(tasks):
    """Coulomb evaluations are ~0.07 s each; spread many channels over processes."""
    if len(tasks) <= 6:
        return [_observed_one(t) for t in tasks]
    import concurrent.futures as cf
    import multiprocessing as mp
    import sys
    workers = max(1, min(8, (os.cpu_count() or 2)))
    main_file = getattr(sys.modules.get("__main__"), "__file__", None)
    try:
        # "fork" is not on every system (Windows): then one after the other, below
        ctx = mp.get_context("spawn" if main_file and os.path.exists(main_file) else "fork")
        with cf.ProcessPoolExecutor(max_workers=workers, mp_context=ctx) as ex:
            return list(ex.map(_observed_one, tasks, chunksize=max(1, len(tasks) // (4 * workers))))
    except Exception:
        return [_observed_one(t) for t in tasks]
