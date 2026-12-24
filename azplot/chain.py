"""Read the samples of an MCMC run: AZURE2's samples.mcmc, a plain table of samples (BRICK), or an emcee file.

Reading half a gigabyte of text takes about 25 s, so what was read is kept as a compact copy in the app's cache folder,
together with what was calculated from it. The copy belongs to one state of the file (its path, size and time), and holds the
param.mcmc that was beside the samples when they were read: AZURE2 writes that file anew every ten steps."""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import re
import shutil
import time
from dataclasses import dataclass, field

import numpy as np

from . import outputs

HEADER = ["step", "walker", "logprob", "loglikelihood", "logprior"]
BLOCK = 20000        # lines read at once: a chain can have half a million
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "azure2_plotter", "mcmc")
ARRAYS = ("x", "steps", "lp", "ll", "prior")
COPY = 2             # of the way a copy is written: one of another version is made again


@dataclass
class Chain:
    x: np.ndarray                  # (steps, walkers, parameters)
    steps: np.ndarray              # (steps,) the step numbers of the file
    lp: np.ndarray | None          # (steps, walkers) log probability = ll + prior
    ll: np.ndarray | None          # log likelihood = -chi2 / 2
    prior: np.ndarray | None       # log prior
    kind: str                      # "azure2", "samples" (a table: no steps, no walkers, no likelihood) or "emcee"
    path: str
    problems: list = field(default_factory=list)
    # set by open_chain:
    param: list | None = None      # [(name, value, error)] of the param.mcmc beside the samples, as it was when they were read
    key: str = ""                  # file_key of the samples that were read: the name of their copy
    written: float = 0.0           # when that state of the file was written (s)
    left_out: int = 0              # walkers that are not here (chain_stats.usable)


def _count(n, one, many):
    return f"{n} {one if n == 1 else many}"


def _table(lines):
    return np.loadtxt(lines, delimiter=",", ndmin=2)


def _read_rows(path, progress):
    """(rows, whether the last line was cut off) of a samples.mcmc."""
    size, done, parts, cut = os.path.getsize(path), 0, [], False
    with open(path, encoding="utf-8", newline="") as f:
        head = f.readline()
        ncol, done = head.count(",") + 1, len(head)
        while True:
            lines = list(itertools.islice(f, BLOCK))
            if not lines:
                break
            done += sum(map(len, lines))
            # AZURE2 may be writing this line now: without its end, its last number can be cut short and still read as one
            if not lines[-1].endswith("\n") or lines[-1].count(",") != ncol - 1:
                cut = True
                lines.pop()
            if lines:
                parts.append(_table(lines))
            if progress:
                progress(min(1.0, done / size))
    if progress:
        progress(1.0)
    if not parts:
        raise ValueError(f"{path} has no samples yet")
    return np.concatenate(parts), cut


def _read_azure2(path, progress):
    a, cut = _read_rows(path, progress)
    problems, step = [], a[:, 0]
    back = np.flatnonzero(np.diff(step) < 0)
    if len(back):                              # another run was added to the same file
        old = a[: back[-1] + 1]
        problems.append(f"The numbering of the steps starts again in the file: {_count(len(np.unique(old[:, 0])), 'step', 'steps')} "
                        "of an earlier run are left out.")
        a = a[back[-1] + 1:]
    nw = int(a[:, 1].max()) + 1
    order = np.lexsort((a[:, 1], a[:, 0]))
    if (np.diff(order) != 1).any():
        a = a[order]
    number, first, count = np.unique(a[:, 0], return_index=True, return_counts=True)
    whole = count == nw
    if cut or not whole[-1]:
        problems.append("The last step is not complete yet: it is left out.")
    lost = int((~whole[:-1]).sum())
    if lost:
        problems.append(f"{_count(lost, 'step does', 'steps do')} not have all {nw} walkers: {'it is' if lost == 1 else 'they are'} left out.")
    if not whole.any():
        raise ValueError(f"{path} has no samples yet")
    if not whole.all():
        a = a[np.repeat(whole, count)]
        number = number[whole]
    a = a.reshape(len(number), nw, -1)
    lp, ll, prior, x = a[:, :, 2].copy(), a[:, :, 3].copy(), a[:, :, 4].copy(), a[:, :, 5:].copy()
    return Chain(x, number.astype(int), lp, ll, prior, "azure2", path, problems)


def _read_emcee(path):
    try:
        import h5py
    except ImportError:
        raise ValueError("This is an emcee file: install h5py to open it (pip install h5py)") from None
    with h5py.File(path, "r") as h:
        g = h.get("mcmc")
        if g is None or "chain" not in g:
            raise ValueError(f"{path} is not an emcee file with a chain in it")
        n = int(g.attrs.get("iteration", len(g["chain"])))
        x, lp = np.array(g["chain"][:n], float), np.array(g["log_prob"][:n], float)
    if not len(x):
        raise ValueError(f"{path} has no samples yet")
    return Chain(x, np.arange(len(x)), lp, None, None, "emcee", path)


def _read_table(path):
    try:
        a = np.loadtxt(path, ndmin=2, encoding="utf-8")
    except (ValueError, UnicodeDecodeError):
        raise ValueError(f"{path} is not an AZURE2 chain (samples.mcmc), nor a table of numbers") from None
    if not a.size:
        raise ValueError(f"{path} has no samples")
    return Chain(a[:, None, :], np.arange(len(a)), None, None, None, "samples", path)


def kind_of(path):
    """"azure2", "emcee" or "samples", from the first bytes; ValueError if it is no file of samples."""
    with open(path, "rb") as f:
        head = f.read(4000)
    if not head.strip():
        raise ValueError(f"{path} has no samples")
    if head.startswith(b"\x89HDF"):
        return "emcee"
    first = next(ln for ln in head.decode("utf-8", "replace").splitlines() if ln.strip())
    if first.strip().split(",")[:5] == HEADER:
        return "azure2"
    try:
        [float(v) for v in first.split("#")[0].split()]
    except ValueError:
        raise ValueError(f"{path} is not an AZURE2 chain (samples.mcmc), nor a table of numbers") from None
    return "samples"


def read_chain(path, progress=None):
    """The chain in a file, whatever program wrote it. progress: called with the part read, from 0 to 1."""
    path = os.path.abspath(os.path.expanduser(path))
    kind = kind_of(path)
    c = _read_azure2(path, progress) if kind == "azure2" else _read_emcee(path) if kind == "emcee" else _read_table(path)
    if c.lp is not None:
        n = int((~np.isfinite(c.lp)).sum())
        if n:
            c.problems.append(f"{_count(n, 'sample has', 'samples have')} no finite likelihood.")
    n = int((~np.isfinite(c.x)).any(-1).sum())
    if n:
        c.problems.append(f"{_count(n, 'sample has', 'samples have')} a parameter that is not a number.")
    if progress:
        progress(1.0)
    return c


# ------------------------------------------------------------------ the compact copy
def _full(path):
    return os.path.abspath(os.path.expanduser(path))


def _sha(*what):
    return hashlib.sha1("\0".join(map(str, what)).encode()).hexdigest()[:12]


def file_key(path):
    """Names one state of one file: <path>-<size and time>. A run written over an old one has another key."""
    st = os.stat(_full(path))
    return f"{_sha(_full(path))}-{_sha(st.st_size, st.st_mtime_ns)}"


def _copies(path):
    """The folders in the cache that hold a copy of this file, of its earlier states too."""
    try:
        return [os.path.join(CACHE_DIR, d) for d in os.listdir(CACHE_DIR) if d.startswith(_sha(_full(path)) + "-")]
    except OSError:
        return []


def _load_copy(folder):
    try:
        with open(os.path.join(folder, "info.json"), encoding="utf-8") as f:
            info = json.load(f)
        a = {n: np.load(os.path.join(folder, n + ".npy"), mmap_mode="r" if n == "x" else None) for n in info["arrays"]}
        c = Chain(**{n: a.get(n) for n in ARRAYS}, kind=info["kind"], path=info["path"], problems=info["problems"], key=os.path.basename(folder),
                  param=None if info["param"] is None else [tuple(p) for p in info["param"]], written=info["written"])
        ok = info["copy"] == COPY and c.x.ndim == 3 and c.steps.shape == c.x.shape[:1] and all(v is None or v.shape == c.x.shape[:2] for v in (c.lp, c.ll, c.prior))
        return c if ok else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, EOFError):
        return None


def _write_copy(folder, c):
    tmp = f"{folder}.{os.getpid()}.{os.urandom(3).hex()}.tmp"
    try:
        os.makedirs(tmp)
        have = [n for n in ARRAYS if getattr(c, n) is not None]
        for n in have:
            np.save(os.path.join(tmp, n + ".npy"), getattr(c, n))
        with open(os.path.join(tmp, "info.json"), "w", encoding="utf-8") as f:
            json.dump(dict(copy=COPY, arrays=have, kind=c.kind, path=c.path, problems=c.problems, param=c.param, written=c.written), f)
        shutil.rmtree(folder, ignore_errors=True)
        os.replace(tmp, folder)
    except OSError:                            # no room, or no place to write: the chain works without its copy
        shutil.rmtree(tmp, ignore_errors=True)


def _read_param(path):
    """What param.mcmc holds, or None without one. It is read until two readings agree: AZURE2 may be writing it."""
    last = None
    for _ in range(10):
        try:
            rows = outputs.read_paramfile(path)
        except OSError:
            return None
        if rows and rows == last:
            break
        last = rows
        time.sleep(0.01)
    return last


def open_chain(path, progress=None):
    """read_chain, or the compact copy if this state of the file was read before."""
    path = _full(path)
    key, written = file_key(path), os.stat(path).st_mtime
    folder = os.path.join(CACHE_DIR, key)
    c = _load_copy(folder)
    if c is None:
        param = _read_param(os.path.join(os.path.dirname(path), "param.mcmc"))       # first, so that its state is among the samples
        c = read_chain(path, progress)
        c.param, c.key, c.written = param if c.kind == "azure2" else None, key, written
        _write_copy(folder, c)
        c = _load_copy(folder) or c
        for old in _copies(path):              # Windows keeps a file that is still in use: it goes the next time
            if old != folder:
                shutil.rmtree(old, ignore_errors=True)
    elif progress:
        progress(1.0)
    return c


def _size(folder):
    total = 0
    for d, _, files in os.walk(folder):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(d, f))
            except OSError:                    # renamed or deleted since the folder was listed
                pass
    return total


def copy_size(path):
    return sum(map(_size, _copies(path)))


def drop_copy(path):
    """Delete the copies of this chain and what was calculated from it; the bytes freed. The chain itself stays."""
    before = copy_size(path)
    for d in _copies(path):
        shutil.rmtree(d, ignore_errors=True)
    return before - copy_size(path)


def saved(c, name, make):
    """make(), kept beside the copy of the chain c under this name: it is worked out once for each state of the file. Nothing is kept
    when that copy is gone, as when a new run was written over the file and read."""
    f = os.path.join(CACHE_DIR, c.key or "none", re.sub(r"[^\w.-]+", "_", name) + ".json")
    try:
        with open(f, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        pass
    value = make()
    if os.path.isdir(os.path.dirname(f)):
        tmp = f"{f}.{os.urandom(3).hex()}.tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(value, fh)
            os.replace(tmp, f)
        except OSError:
            pass
    return value
