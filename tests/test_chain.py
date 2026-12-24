"""Reading MCMC chains (azplot/chain.py)."""
import os
import sys

import numpy as np
import pytest

from azplot import chain
from azplot.chain import read_chain
from tests.made_chain import write_samples


def made(seed=0, shape=(30, 6, 3)):
    x = np.random.default_rng(seed).normal(size=shape)
    return x, -x[..., 0] ** 2


@pytest.fixture()
def f(tmp_path):
    return tmp_path / "samples.mcmc"


def test_reads_what_was_written(f):
    x, ll = made()
    write_samples(f, x, ll, prior=ll * 0 - 1)
    c = read_chain(str(f))
    assert c.kind == "azure2" and c.problems == [] and c.path == str(f)
    assert np.array_equal(c.x, x) and np.array_equal(c.ll, ll) and np.allclose(c.lp, ll - 1) and (c.prior == -1).all()
    assert list(c.steps) == list(range(30))


def test_a_chain_still_being_written(f):
    x, ll = made()
    write_samples(f, x, ll)
    f.write_bytes(f.read_bytes()[:-40])                    # in the middle of the last line
    c = read_chain(str(f))
    assert c.x.shape == (29, 6, 3) and np.array_equal(c.x, x[:29])
    assert c.problems == ["The last step is not complete yet: it is left out."]


def test_a_last_number_cut_short_is_not_read_as_a_number(f):
    x, ll = made()
    write_samples(f, x, ll)
    f.write_bytes(f.read_bytes()[:-5])                     # "...e" + the exponent and the end of the line are gone
    assert read_chain(str(f)).x.shape == (29, 6, 3)


def test_steps_that_start_again(f):
    a, la = made(1)
    b, lb = made(2, (20, 6, 3))
    write_samples(f, a, la)
    write_samples(f, b, lb, append=True)
    c = read_chain(str(f))
    assert np.array_equal(c.x, b) and len(c.problems) == 1 and "starts again" in c.problems[0] and "30 steps" in c.problems[0]


def test_a_resumed_run_is_one_chain(f):
    x, ll = made()
    write_samples(f, x[:10], ll[:10])
    write_samples(f, x[10:], ll[10:], first_step=10, append=True)
    c = read_chain(str(f))
    assert np.array_equal(c.x, x) and c.problems == []


def test_a_step_without_all_walkers(f):
    x, ll = made()
    write_samples(f, x, ll)
    lines = f.read_text(encoding="utf-8").splitlines(True)
    del lines[1 + 6 * 4 + 2]
    f.write_text("".join(lines), encoding="utf-8")
    c = read_chain(str(f))
    assert np.array_equal(c.x, np.delete(x, 4, 0)) and c.problems == ["1 step does not have all 6 walkers: it is left out."]


def test_minus_infinity_is_kept_and_reported(f):
    x, ll = made()
    ll[4, 2] = -np.inf
    write_samples(f, x, ll)
    c = read_chain(str(f))
    assert np.isneginf(c.lp[4, 2]) and c.problems == ["1 sample has no finite likelihood."]


def test_a_value_that_is_not_a_number(f):
    x, ll = made()
    x[3, 1, 2] = np.nan
    write_samples(f, x, ll)
    assert read_chain(str(f)).problems == ["1 sample has a parameter that is not a number."]


@pytest.mark.parametrize("text,what", [("", "has no samples"), ("hello world\n1 2\n", "not an AZURE2 chain"),
                                       ("step,walker,logprob,loglikelihood,logprior,param0\n", "has no samples")])
def test_not_a_chain(f, text, what):
    f.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=what):
        read_chain(str(f))


def test_brick_samples(tmp_path):
    x = np.random.default_rng(0).normal(size=(200, 8))
    np.savetxt(tmp_path / "posterior_samples.txt", x)
    c = read_chain(str(tmp_path / "posterior_samples.txt"))
    assert c.kind == "samples" and np.array_equal(c.x[:, 0], x) and c.lp is None and c.ll is None and c.prior is None


def test_emcee_file(tmp_path):
    h5py = pytest.importorskip("h5py")
    x, lp = made()
    with h5py.File(tmp_path / "chain.h5", "w") as h:
        g = h.create_group("mcmc")
        g.attrs["iteration"] = 28                          # emcee makes room for more steps than it has done
        g["chain"], g["log_prob"] = x, lp
    c = read_chain(str(tmp_path / "chain.h5"))
    assert c.kind == "emcee" and np.array_equal(c.x, x[:28]) and np.array_equal(c.lp, lp[:28]) and c.ll is None and c.prior is None


def test_an_emcee_file_without_samples(tmp_path):
    h5py = pytest.importorskip("h5py")
    with h5py.File(tmp_path / "chain.h5", "w") as h:
        g = h.create_group("mcmc")
        g["chain"], g["log_prob"] = np.empty((0, 16, 8)), np.empty((0, 16))
    with pytest.raises(ValueError, match="has no samples"):
        read_chain(str(tmp_path / "chain.h5"))


def test_emcee_file_without_h5py(tmp_path, monkeypatch):
    (tmp_path / "chain.h5").write_bytes(b"\x89HDF\r\n\x1a\n" + b"0" * 64)
    monkeypatch.setitem(sys.modules, "h5py", None)
    with pytest.raises(ValueError, match="pip install h5py"):
        read_chain(str(tmp_path / "chain.h5"))


def test_progress_rises_to_one(f, monkeypatch):
    monkeypatch.setattr(chain, "BLOCK", 25)
    write_samples(f, *made())
    seen = []
    read_chain(str(f), seen.append)
    assert len(seen) > 4 and seen == sorted(seen) and seen[0] > 0 and seen[-1] == 1.0


# ------------------------------------------------------------------ the compact copy
@pytest.fixture()
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(chain, "CACHE_DIR", str(tmp_path / "cache"))
    return tmp_path / "cache"


def no_reading(*a, **k):
    raise AssertionError("the chain was read again")


def test_the_second_opening_uses_the_copy(f, cache, monkeypatch):
    x, ll = made()
    write_samples(f, x, ll)
    f.write_bytes(f.read_bytes()[:-40])
    a = chain.open_chain(str(f))
    monkeypatch.setattr(chain, "read_chain", no_reading)
    seen = []
    b = chain.open_chain(str(f), seen.append)
    assert np.array_equal(a.x, b.x) and np.array_equal(b.x, x[:29]) and np.array_equal(b.ll, ll[:29]) and seen == [1.0]
    assert (b.kind, b.path, b.problems) == (a.kind, a.path, a.problems) and b.problems
    assert list(b.steps) == list(range(29)) and isinstance(b.x, np.memmap)


def test_samples_without_likelihood_have_a_copy_too(tmp_path, cache, monkeypatch):
    np.savetxt(tmp_path / "s.txt", np.arange(12.).reshape(4, 3))
    chain.open_chain(str(tmp_path / "s.txt"))
    monkeypatch.setattr(chain, "read_chain", no_reading)
    b = chain.open_chain(str(tmp_path / "s.txt"))
    assert b.lp is None and b.ll is None and b.prior is None and b.x.shape == (4, 1, 3)


def test_a_new_run_written_over_the_old_file(f, cache):
    write_samples(f, *made(1))
    a = chain.open_chain(str(f))
    made_up = [chain.saved(a, "diagnosis", lambda: "old")]
    x, ll = made(2)
    write_samples(f, x, ll)
    os.utime(f, (1, 1))                                     # the same size, another time
    b = chain.open_chain(str(f))
    assert np.array_equal(b.x, x)
    assert made_up + [chain.saved(b, "diagnosis", lambda: "new")] == ["old", "new"]
    if sys.platform != "win32":                             # Windows does not delete a file in use, and a is still open
        assert len(list(cache.iterdir())) == 1
    del a, b
    os.utime(f, (2, 2))
    chain.open_chain(str(f))
    assert len(list(cache.iterdir())) == 1, "the copies of the older states are gone, on Windows too"


def test_a_result_belongs_to_the_samples_it_was_made_from(f, cache):
    """The old chain is still in memory when a new run is written over its file."""
    write_samples(f, *made(1))
    old = chain.open_chain(str(f))
    write_samples(f, *made(2))
    os.utime(f, (1, 1))
    assert chain.saved(old, "diagnosis", lambda: "old") == "old"
    new = chain.open_chain(str(f))
    assert old.key != new.key and chain.saved(new, "diagnosis", lambda: "new") == "new"
    assert chain.saved(old, "diagnosis", lambda: "again") == "again", "the copy of the old samples is gone, so nothing is kept for them"
    assert chain.saved(new, "diagnosis", lambda: "no") == "new"


def test_the_parameter_file_is_kept_with_the_samples(f, cache):
    """AZURE2 writes param.mcmc anew every ten steps, so it is read together with the samples."""
    write_samples(f, *made(1))
    beside = f.parent / "param.mcmc"
    beside.write_text("  energy_1   1.5000000e+01   0.0000000e+00\n", encoding="utf-8")
    assert chain.open_chain(str(f)).param == [("energy_1", 15.0, 0.0)]
    beside.write_text("  energy_1   1.6000000e+01   0.0000000e+00\n", encoding="utf-8")
    assert chain.open_chain(str(f)).param == [("energy_1", 15.0, 0.0)], "the copy"
    os.utime(f, (1, 1))
    c = chain.open_chain(str(f))
    assert c.param == [("energy_1", 16.0, 0.0)] and c.written == 1
    beside.unlink()
    os.utime(f, (2, 2))
    assert chain.open_chain(str(f)).param is None


@pytest.mark.parametrize("name", ["x.npy", "info.json", "steps.npy"])
def test_a_damaged_copy_is_made_again(f, cache, name):
    x, ll = made()
    write_samples(f, x, ll)
    del_me = chain.open_chain(str(f))
    del del_me
    part = next(cache.rglob(name))
    part.write_bytes(part.read_bytes()[: part.stat().st_size // 2])
    assert np.array_equal(chain.open_chain(str(f)).x, x)


def test_delete_the_copy(f, cache):
    x, ll = made()
    write_samples(f, x, ll)
    before = f.read_bytes()
    chain.open_chain(str(f))
    size = chain.copy_size(str(f))
    assert size > x.nbytes and chain.drop_copy(str(f)) == size
    assert chain.copy_size(str(f)) == 0 and chain.drop_copy(str(f)) == 0 and f.read_bytes() == before
    assert list(cache.iterdir()) == []


def test_saved_results(f, cache):
    write_samples(f, *made())
    c = chain.open_chain(str(f))
    calls = []
    make = lambda: calls.append(1) or {"rhat": [1.0, float("nan")], "n": len(calls)}
    a, b = chain.saved(c, "diagnosis size 10", make), chain.saved(c, "diagnosis size 10", make)
    assert a["n"] == b["n"] == 1 and np.isnan(b["rhat"][1])
    assert chain.saved(c, "diagnosis size 20", make)["n"] == 2


def test_without_a_place_for_the_copy(f, tmp_path, monkeypatch):
    (tmp_path / "file").write_text("", encoding="utf-8")
    monkeypatch.setattr(chain, "CACHE_DIR", str(tmp_path / "file" / "cache"))       # a folder inside a file: cannot be made
    x, ll = made()
    write_samples(f, x, ll)
    c = chain.open_chain(str(f))
    assert np.array_equal(c.x, x)
    assert chain.saved(c, "a", lambda: 1) == 1 and chain.copy_size(str(f)) == 0 and chain.drop_copy(str(f)) == 0


def test_the_size_while_the_copy_is_being_written(f, cache, monkeypatch):
    """The page asks for the list of chains while the reader renames the folder of the copy."""
    write_samples(f, *made())
    chain.open_chain(str(f))
    size, real = chain.copy_size(str(f)), os.walk
    monkeypatch.setattr(chain.os, "walk", lambda d: [(d, [], [*files, "gone.npy"]) for d, _, files in real(d)])
    assert chain.copy_size(str(f)) == size
