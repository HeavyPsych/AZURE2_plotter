"""The routes of the MCMC tab (mcmc_api.py)."""
import base64
import json
import os
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

import mcmc_api
import server
from azplot import chain, chain_fig, chain_stats
from azplot import run as run_module
from tests.made_chain import gauss_chain, write_run, write_samples, saved_late

LEVELS = [(0.5, 1, 10.365, 1, [(1, 0.5, 1, 0, 5.0), (2, 0.5, 2, 0, 0.0)]),
          (1.5, -1, 12.5, 1, [(1, 0.5, 2, 0, 0.0), (2, 1.5, 2, 0, -3.0), (2, 0.5, 1, 0, 2.0)])]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "LAYOUTS", str(tmp_path))
    monkeypatch.setattr(server, "RUNS_FILE", str(tmp_path / "runs.json"))
    monkeypatch.setattr(run_module, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(chain, "CACHE_DIR", str(tmp_path / "cache" / "mcmc"))
    monkeypatch.setattr(mcmc_api, "STATE_FILE", str(tmp_path / "mcmc.json"))
    monkeypatch.setattr(mcmc_api, "_open", {})
    return TestClient(server.app, raise_server_exceptions=False)


@pytest.fixture()
def run(client, tmp_path):
    """A run in the list whose folder holds a chain."""
    x, ll = gauss_chain(np.random.default_rng(1), [2e4, -3e4, 4e4], np.diag([1e6, 4e6, 1e6]), 12, 600)
    out, deck = write_run(tmp_path / "a", x, ll, LEVELS)
    r = client.post("/api/runs", json={"output_dir": out, "deck": deck, "label": "model A"})
    assert r.status_code == 200, r.text
    return dict(id="run-" + client.get("/api/runs").json()[0]["id"], out=out, deck=deck, x=x, ll=ll, file=os.path.join(out, "samples.mcmc"))


def opened(client, cid):
    assert client.post(f"/api/mcmc/chains/{cid}/open").status_code == 200
    for _ in range(200):
        c = next(c for c in client.get("/api/mcmc/chains").json() if c["id"] == cid)
        if c["state"] in ("ready", "error"):
            return c
        time.sleep(0.02)
    raise AssertionError("never ready")


def test_the_chain_of_a_run_appears_by_itself(client, run):
    c = client.get("/api/mcmc/chains").json()
    assert [(i["id"], i["label"], i["state"], i["path"], i["deck"]) for i in c] == [(run["id"], "model A", "closed", run["file"], run["deck"])]
    assert c[0]["size"] == os.path.getsize(run["file"]) and c[0]["copy_size"] == 0
    c = opened(client, run["id"])
    assert c["state"] == "ready" and c["done"] == 1 and c["copy_size"] > 0 and c["error"] is None
    i = client.get(f"/api/mcmc/chains/{run['id']}/info").json()
    assert (i["id"], i["n_steps"], i["n_walkers"], i["n_params"], i["kind"]) == (run["id"], 600, 12, 3, "azure2")
    assert i["params"][0]["label"] == "10.365 MeV 1/2+, p0, ℓ = 1, s = 0.5" and i["notes"] == [] and i["problems"] == []
    assert 60 <= i["suggested_burn"] <= 300 and i["best"]["chi2"] == pytest.approx(-2 * run["ll"].max())


def test_info_of_a_chain_that_is_not_open(client, run):
    r = client.get(f"/api/mcmc/chains/{run['id']}/info")
    assert r.status_code == 409 and "not open" in r.json()["detail"]
    assert client.get("/api/mcmc/chains/run-nothing/info").status_code == 404


def test_diagnose_once(client, run, monkeypatch):
    opened(client, run["id"])
    ask = lambda **b: client.post(f"/api/mcmc/chains/{run['id']}/diagnose", json=b)
    d = ask(burn=100, signs="size").json()
    assert (d["id"], d["burn"], d["signs"]) == (run["id"], 100, "size") and d["verdict"] in chain_stats.VERDICTS.values() and len(d["rhat"]) == 3
    monkeypatch.setattr(chain_stats, "statistics", None)              # a second time would fail
    assert ask(burn=100, signs="size").json() == d
    assert ask(burn=200, signs="size").status_code != 200
    monkeypatch.undo()


@pytest.mark.parametrize("burn", [-1, 600, 595, "x", None])
def test_a_burn_that_makes_no_sense(client, run, burn):
    opened(client, run["id"])
    r = client.post(f"/api/mcmc/chains/{run['id']}/diagnose", json={"burn": burn, "signs": "size"})
    assert r.status_code == 400 and "steps to leave out" in r.json()["detail"]


def test_what_is_not_a_number_arrives_as_nothing(client, run):
    x = run["x"].copy()
    x[..., 1] = -3e4
    write_samples(run["file"], x, run["ll"])
    opened(client, run["id"])
    r = client.post(f"/api/mcmc/chains/{run['id']}/diagnose", json={"burn": 0, "signs": "size"})
    assert r.status_code == 200 and r.json()["rhat"][1] is None and r.json()["verdict"] == "Do not use yet"


def test_add_a_file(client, tmp_path):
    f = tmp_path / "brick" / "posterior_samples.txt"
    f.parent.mkdir()
    np.savetxt(f, np.random.default_rng(0).normal(5e4, 1e3, size=(200, 2)))
    add = lambda **b: client.post("/api/mcmc/chains", json=b)
    c = add(path=str(f), label="April").json()
    assert c["id"].startswith("file-") and c["label"] == "April" and add(path=str(f)).json()["id"] == c["id"]
    again = TestClient(server.app)                                    # it is in the file, not only in memory
    assert [i["id"] for i in again.get("/api/mcmc/chains").json()] == [c["id"]]
    assert opened(client, c["id"])["state"] == "ready"
    d = client.post(f"/api/mcmc/chains/{c['id']}/diagnose", json={"burn": 0, "signs": "size"}).json()
    assert d["verdict"] is None and "cannot be checked" in d["checks"][0]["text"]
    assert client.delete(f"/api/mcmc/chains/{c['id']}").status_code == 200
    assert client.get("/api/mcmc/chains").json() == [] and f.exists()


def test_add_the_folder_of_a_chain(client, run, tmp_path):
    x, ll = run["x"], run["ll"]
    out, _ = write_run(tmp_path / "other", x, ll, LEVELS)
    c = client.post("/api/mcmc/chains", json={"path": out}).json()
    assert c["path"] == os.path.join(out, "samples.mcmc") and c["label"] == "output"
    assert client.post("/api/mcmc/chains", json={"path": run["out"]}).json()["id"] == run["id"], "it is there already, as a run's"


@pytest.mark.parametrize("make,what", [(None, "does not exist"), ("hello\n", "not an AZURE2 chain"), ("", "no samples"), ("folder", "no samples.mcmc")])
def test_add_what_is_not_a_chain(client, tmp_path, make, what):
    f = tmp_path / "thing"
    if make == "folder":
        f.mkdir()
    elif make is not None:
        f.write_text(make, encoding="utf-8")
    r = client.post("/api/mcmc/chains", json={"path": str(f)})
    assert r.status_code == 400 and what in r.json()["detail"]
    assert client.post("/api/mcmc/chains", json={"path": " "}).status_code == 400


def test_the_chain_of_a_run_cannot_be_taken_off_the_list(client, run):
    r = client.delete(f"/api/mcmc/chains/{run['id']}")
    assert r.status_code == 400 and "Runs tab" in r.json()["detail"]


def test_delete_the_copy(client, run):
    opened(client, run["id"])
    before = open(run["file"], "rb").read()
    r = client.delete(f"/api/mcmc/chains/{run['id']}/copy").json()
    c = client.get("/api/mcmc/chains").json()[0]
    assert r["freed"] > 0 and c["copy_size"] == 0 and c["state"] == "closed" and open(run["file"], "rb").read() == before


def test_typed_names(client, run):
    opened(client, run["id"])
    client.patch(f"/api/mcmc/chains/{run['id']}", json={"names": {"1": "my width"}})
    p = client.get(f"/api/mcmc/chains/{run['id']}/info").json()["params"]
    assert p[1]["label"] == "my width" and p[0]["label"].startswith("10.365")
    client.patch(f"/api/mcmc/chains/{run['id']}", json={"names": {"1": ""}})
    assert client.get(f"/api/mcmc/chains/{run['id']}/info").json()["params"][1]["label"].startswith("12.5 MeV 3/2-")


def edit_deck(deck, a, b):
    """Saved two seconds later than it was, or than now: Windows can give files that are written one after the other the same time."""
    text = open(deck, encoding="utf-8").read()
    assert a in text
    when = max(os.path.getmtime(deck), time.time()) + 2
    open(deck, "w", encoding="utf-8").write(text.replace(a, b))
    os.utime(deck, (when, when))


def test_names_stay_after_the_deck_is_edited(client, run):
    opened(client, run["id"])
    info = lambda: client.get(f"/api/mcmc/chains/{run['id']}/info").json()
    first = info()["params"]
    edit_deck(run["deck"], " 12.5 1 ", " 12.9 1 ")
    later = info()
    assert later["params"] == first and len(later["notes"]) == 1 and "kept from" in later["notes"][0]
    os.remove(run["deck"])
    assert info()["params"] == first, "nor when it is gone"
    write_run(os.path.dirname(run["out"]), run["x"], run["ll"], [LEVELS[0], (1.5, -1, 12.9, 1, LEVELS[1][4])])
    os.utime(run["file"], (2, 2))
    # another run over the old one, whose level is elsewhere: the names that were kept are not its names
    edit_deck(run["deck"], " 12.9 1 ", " 12.5 1 ")
    moved = [LEVELS[0], (1.5, -1, 13.0, 1, LEVELS[1][4])]
    write_run(os.path.dirname(run["out"]), run["x"], run["ll"], moved)
    edit_deck(run["deck"], " 13.0 1 ", " 12.5 1 ")
    os.utime(run["file"], (1, 1))
    opened(client, run["id"])
    assert info()["params"][1]["label"] == "13 MeV, channel 2"


def info_of(client, cid):
    return client.get(f"/api/mcmc/chains/{cid}/info").json()


def lines_of(deck, start):
    return [ln for ln in open(deck, encoding="utf-8").read().splitlines() if ln.startswith(start)]


def exchange(deck, start, i, j):
    """Two channels of a level in the other order: as many levels and channels as before."""
    rows = lines_of(deck, start)
    new = list(rows)
    new[i], new[j] = rows[j], rows[i]
    edit_deck(deck, "\n".join(rows), "\n".join(new))


def test_what_follows_from_the_deck_stays_after_it_is_edited(client, run):
    """Channels exchanged, a fixed width changed: the names, Wigner factors and totals are those of the deck as it was."""
    opened(client, run["id"])
    table = lambda: [(r["kind"], r["label"], r["median"]) for r in ask_table(client, run["id"], "derived").json()["rows"]]
    first, before = info_of(client, run["id"])["params"], table()
    exchange(run["deck"], "1.5 -1", 1, 2)
    later = info_of(client, run["id"])
    assert later["params"] == first and table() == before and len(later["notes"]) == 1 and "kept from model.azr" in later["notes"][0]
    mcmc_api._open.clear()                                     # the server starts again
    opened(client, run["id"])
    assert info_of(client, run["id"])["params"] == first and table() == before
    exchange(run["deck"], "1.5 -1", 1, 2)                      # and back
    assert info_of(client, run["id"])["notes"] == []


def test_a_fixed_width_and_a_deck_that_no_longer_fits(client, tmp_path):
    levels = [(0.5, 1, 10.365, 1, [(1, 0.5, 1, 0, 5.0), (2, 0.5, 2, 0, 9.0), (2, 1.5, 0, 1, 7.0)])]
    x, ll = gauss_chain(np.random.default_rng(1), [2e3, 40.0], np.diag([1e4, 4.0]), 12, 100)
    out, deck = write_run(tmp_path / "f", x, ll, levels)
    client.post("/api/runs", json={"output_dir": out, "deck": deck, "label": "F"})
    cid = client.get("/api/mcmc/chains").json()[0]["id"]
    opened(client, cid)
    first = info_of(client, cid)["params"]
    edit_deck(deck, " 10.365 1 ", " 10.4 1 ")
    assert first[1]["l"] == 2 and info_of(client, cid)["params"] == first


def test_a_deck_of_amplitudes_that_was_saved_after_the_run(client, tmp_path):
    """Nothing in a chain of amplitudes shows whether the channels of the deck are still the same."""
    x, ll = gauss_chain(np.random.default_rng(1), [0.2, -0.3, 0.4], 1e-4 * np.eye(3), 12, 100)
    out, deck = write_run(tmp_path / "f", x, ll, LEVELS, reduced=True)
    client.post("/api/runs", json={"output_dir": out, "deck": deck, "label": "F"})
    cid = client.get("/api/mcmc/chains").json()[0]["id"]
    opened(client, cid)
    saved_late(deck, out + "/samples.mcmc")
    i = info_of(client, cid)
    assert i["params"][1]["l"] == 2 and len(i["notes"]) == 1 and "saved after this chain" in i["notes"][0] and "cannot show" in i["notes"][0]
    os.utime(deck, (1, 1))
    assert info_of(client, cid)["notes"] == []
    exchange(deck, "1.5 -1", 1, 2)                             # it was seen as it was before the run: that one counts
    i = info_of(client, cid)
    assert i["params"][1]["l"] == 2 and "kept from" in i["notes"][0]
    os.utime(deck, (2, 2))                                     # edited while the chain was still running: the date proves nothing
    assert info_of(client, cid)["params"] == i["params"]


def test_a_new_run_of_another_model_in_the_same_folder(client, run):
    """Neither the names that were typed nor the deck that was kept belong to it."""
    opened(client, run["id"])
    client.patch(f"/api/mcmc/chains/{run['id']}", json={"names": {"0": "width of p0"}})
    assert info_of(client, run["id"])["params"][0]["label"] == "width of p0"
    folder = os.path.dirname(run["out"])
    x, ll = gauss_chain(np.random.default_rng(4), [-3e4, 4e4, 2e4], np.diag([1e6, 4e6, 1e6]), 12, 320)
    write_run(folder, x, ll, LEVELS[::-1])                     # the levels in the other order
    assert info_of(client, run["id"])["params"][0]["label"] == "width of p0", "the old chain is still shown"
    opened(client, run["id"])
    i = info_of(client, run["id"])
    assert i["params"][0]["label"].startswith("12.5 MeV 3/2-, a0") and "typed" in i["notes"][-1]
    client.patch(f"/api/mcmc/chains/{run['id']}", json={"names": {"1": "new"}})
    assert [p["label"] == "new" for p in info_of(client, run["id"])["params"]] == [False, True, False] and info_of(client, run["id"])["notes"] == []
    write_run(folder, x + 50, ll, LEVELS[::-1])                # the same model again: the typed name stays
    opened(client, run["id"])
    assert info_of(client, run["id"])["params"][1]["label"] == "new"


def test_a_chain_that_goes_on_while_it_is_shown(client, run):
    """AZURE2 writes param.mcmc anew every ten steps. What is shown was read together with its own."""
    opened(client, run["id"])
    first = info_of(client, run["id"])["params"]
    write_samples(run["file"], run["x"][:100], run["ll"][:100], first_step=600, append=True)
    f = os.path.join(run["out"], "param.mcmc")
    rows = [ln.split() for ln in open(f, encoding="utf-8")]
    open(f, "w", encoding="utf-8").write("".join(f"{n} {-float(v)} {e}\n" for n, v, e in rows))
    assert info_of(client, run["id"])["params"] == first


def test_results_of_an_old_chain_are_not_given_to_the_new_one(client, run):
    """One file twice in the list: one still holds the old samples when the other has read the new run."""
    f = client.post("/api/runs", json={"output_dir": run["out"], "deck": run["deck"], "label": "again"})
    assert f.status_code == 200
    ids = [c["id"] for c in client.get("/api/mcmc/chains").json()]
    if len(ids) < 2:                                           # the same folder is one run: the file is added by hand
        mcmc_api._change_state(lambda s: s["files"].append(dict(id="file-x", path=run["file"], label="again")))
        ids = [run["id"], "file-x"]
        client.patch("/api/mcmc/chains/file-x", json={"deck": run["deck"]})
    ask = lambda i: client.post(f"/api/mcmc/chains/{i}/diagnose", json=dict(burn=100, signs="size")).json()
    for i in ids[:2]:
        opened(client, i)
    old = ask(ids[1])
    stuck = np.abs(3e4 + 2e3 * np.arange(12)[None, :, None] + 10 * np.random.default_rng(5).normal(size=(600, 12, 3))) * [1, -1, 1]
    write_run(os.path.dirname(run["out"]), stuck, run["ll"], LEVELS)
    opened(client, ids[0])
    ask(ids[1])
    client.post(f"/api/mcmc/chains/{ids[1]}/diagnose", json=dict(burn=200, signs="size"))
    new = client.post(f"/api/mcmc/chains/{ids[0]}/diagnose", json=dict(burn=200, signs="size")).json()
    assert max(old["rhat"]) < 1.2 and min(new["rhat"]) > 1.5


def test_another_deck_is_another_stamp(client, run, tmp_path):
    """The page asks again for everything when the stamp changes: the Wigner factors depend on the radius in the deck."""
    opened(client, run["id"])
    stamp = lambda: client.get("/api/mcmc/chains").json()[0]["stamp"]
    one = lambda: [r["median"] for r in ask_table(client, run["id"], "derived").json()["rows"] if r["kind"] == "theta2"]
    a, before = stamp(), one()
    other = tmp_path / "radius.azr"
    other.write_text(open(run["deck"], encoding="utf-8").read().replace("<segmentsTest>", "<segmentsTest>\n0 1 1 0.4 2.0 0.1 0 0 1 0"), encoding="utf-8")
    client.patch(f"/api/mcmc/chains/{run['id']}", json={"deck": str(other)})
    b = stamp()
    assert a != b and one() == before
    edit_deck(str(other), "0 1 1 0.4 2.0", "0 1 1 0.4 2.05")
    assert stamp() not in (a, b)


def test_walkers_without_a_likelihood_are_left_out(client, tmp_path):
    x, ll = gauss_chain(np.random.default_rng(1), [2e4, -3e4, 4e4], np.diag([1e6, 4e6, 1e6]), 12, 600)
    x[:, 3], ll[:, 3] = [9e5, -9e5, 9e5], -np.inf
    out, deck = write_run(tmp_path / "f", x, ll, LEVELS)
    client.post("/api/runs", json={"output_dir": out, "deck": deck, "label": "F"})
    cid = client.get("/api/mcmc/chains").json()[0]["id"]
    opened(client, cid)
    d = client.post(f"/api/mcmc/chains/{cid}/diagnose", json=dict(burn=100, signs="size")).json()
    assert max(d["rhat"]) < 1.3 and any("1 of 12 walkers" in c["text"] and "left out" in c["text"] for c in d["checks"])
    rows = ask_table(client, cid).json()["rows"]
    assert rows[0]["sd"] < 3 and rows[0]["mean"] == pytest.approx(20, abs=2)
    s = client.post("/api/mcmc/compare", json=dict(chains=[dict(id=cid, burn=100)])).json()["scores"][0]
    assert s["dic"] is not None and s["dic"] < 100
    for view in ("trace", "likelihood", "posterior", "matrix"):
        assert ask_figure(client, cid, view=view).status_code == 200, view


def test_choose_another_deck(client, run, tmp_path):
    right = tmp_path / "right.azr"
    right.write_text(open(run["deck"], encoding="utf-8").read(), encoding="utf-8")
    os.utime(right, (1, 1))
    edit_deck(run["deck"], " 12.5 1 ", " 12.9 1 ")
    opened(client, run["id"])
    info = lambda: client.get(f"/api/mcmc/chains/{run['id']}/info").json()
    assert info()["params"][1]["label"] == "12.5 MeV, channel 2"
    c = client.patch(f"/api/mcmc/chains/{run['id']}", json={"deck": str(right)}).json()
    assert c["deck"] == str(right) and info()["params"][1]["label"] == "12.5 MeV 3/2-, a0, ℓ = 2, s = 1.5" and info()["notes"] == []
    saved_late(right, run["file"])
    assert info()["notes"] == [], "it was seen before that date, and is the same"
    broken = tmp_path / "broken.azr"
    broken.write_text("<config>\n", encoding="utf-8")
    client.patch(f"/api/mcmc/chains/{run['id']}", json={"deck": str(broken)})
    assert info()["params"][1]["label"] == "12.5 MeV, channel 2" and "cannot be read" in info()["notes"][0]
    assert client.patch(f"/api/mcmc/chains/{run['id']}", json={"deck": str(tmp_path / "none.azr")}).status_code == 400
    assert client.patch(f"/api/mcmc/chains/{run['id']}", json={"deck": ""}).json()["deck"] == run["deck"]


def test_a_chain_that_cannot_be_read(client, run):
    with open(run["file"], "a", encoding="utf-8") as f:
        f.write("".join("1,2,3,x" + "," * 4 + "\n" for _ in range(3)))
    c = opened(client, run["id"])
    assert c["state"] == "error" and c["error"]


def test_a_chain_that_grew(client, run):
    opened(client, run["id"])
    write_samples(run["file"], run["x"][:50], run["ll"][:50], first_step=600, append=True)
    c = client.get("/api/mcmc/chains").json()[0]
    assert c["state"] == "ready" and c["changed"] is True
    assert client.get(f"/api/mcmc/chains/{run['id']}/info").json()["n_steps"] == 600, "what is shown stays until it is read again"
    assert opened(client, run["id"])["changed"] is False
    assert client.get(f"/api/mcmc/chains/{run['id']}/info").json()["n_steps"] == 650


def test_a_damaged_list(client, run):
    with open(mcmc_api.STATE_FILE, "w", encoding="utf-8") as f:
        f.write('{"files": 3')
    assert len(client.get("/api/mcmc/chains").json()) == 1
    client.patch(f"/api/mcmc/chains/{run['id']}", json={"label": "new"})
    assert json.load(open(mcmc_api.STATE_FILE, encoding="utf-8"))["chains"][run["id"]]["label"] == "new"


# ------------------------------------------------------------------ figures
def ask_figure(client, cid, where="figure", **more):
    body = dict(view="trace", chains=[dict(id=cid, burn=100, signs="size")], params=[0], opts={})
    return client.post(f"/api/mcmc/{where}", json={**body, **more})


def test_a_damaged_list_is_kept_when_a_new_one_is_written(client, run):
    with open(mcmc_api.STATE_FILE, "w") as f:
        f.write('{"files": [{"id": "file-1", "pa')
    assert client.patch(f"/api/mcmc/chains/{run['id']}", json={"label": "B"}).status_code == 200
    folder = os.path.dirname(mcmc_api.STATE_FILE)
    kept = [n for n in os.listdir(folder) if n.startswith("mcmc.json.damaged")]
    assert len(kept) == 1 and "file-1" in open(os.path.join(folder, kept[0])).read()
    client.patch(f"/api/mcmc/chains/{run['id']}", json={"label": "C"})
    assert len([n for n in os.listdir(folder) if "damaged" in n]) == 1, "the new list is a good one"


def test_a_figure(client, run):
    opened(client, run["id"])
    r = ask_figure(client, run["id"])
    assert r.status_code == 200, r.text
    d = r.json()
    assert base64.b64decode(d["image"]).startswith(b"\x89PNG") and d["width_px"] == 990 and d["warnings"] == []
    assert ask_figure(client, run["id"], view="likelihood", params=[]).status_code == 200


def test_the_mark_agrees_with_the_verdict(client, run, monkeypatch):
    opened(client, run["id"])
    seen = []
    real = chain_fig.draw
    monkeypatch.setattr(chain_fig, "draw", lambda v, items, *a, **k: (seen.append(items[0].verdict), real(v, items, *a, **k))[1])
    ask_figure(client, run["id"])
    said = client.post(f"/api/mcmc/chains/{run['id']}/diagnose", json={"burn": 100, "signs": "size"}).json()["verdict"]
    ask_figure(client, run["id"])
    assert seen == [said, said]
    ask_figure(client, run["id"], opts={"mark": False})
    assert seen[-1] is None, "nothing is worked out that is not drawn"


def test_a_chain_that_is_surely_bad_does_not_wait_for_the_whole_diagnosis(client, tmp_path, monkeypatch):
    x, ll = gauss_chain(np.random.default_rng(1), 3e4 * np.ones(3), 1e6 * np.eye(3), 3, 600)
    out, _ = write_run(tmp_path / "few", x, ll, LEVELS)
    cid = client.post("/api/mcmc/chains", json={"path": out}).json()["id"]
    opened(client, cid)
    monkeypatch.setattr(chain_stats, "statistics", None)
    assert ask_figure(client, cid).status_code == 200


@pytest.mark.parametrize("change,code,what", [
    (dict(params=[]), 400, "choose at least one parameter"), (dict(params=[9]), 400, "no parameter 9"), (dict(view="x"), 400, "unknown view"),
    (dict(chains=[]), 400, "choose a chain"), (dict(chains=[{"id": "run-no", "burn": 0}]), 404, "no chain"), (dict(chains="x"), 400, "choose a chain"),
    (dict(params="x"), 400, "params"), (dict(opts=[1]), 400, "opts")])
def test_a_figure_that_cannot_be_drawn(client, run, change, code, what):
    opened(client, run["id"])
    r = ask_figure(client, run["id"], **change)
    assert r.status_code == code and what in r.json()["detail"], r.text


@pytest.mark.parametrize("fmt,head", [("pdf", b"%PDF"), ("svg", b"<?xml"), ("png", b"\x89PNG")])
def test_a_figure_as_a_file(client, run, fmt, head):
    opened(client, run["id"])
    r = ask_figure(client, run["id"], "export", format=fmt, dpi=80, name="Γ of α0")
    assert r.content.startswith(head) and "%CE%93%20of%20%CE%B10." + fmt in r.headers["content-disposition"]
    assert ask_figure(client, run["id"], "export", format="exe").status_code == 400


def test_the_page_gets_the_settings_of_a_figure(client):
    assert client.get("/api/meta").json()["defaults"]["mcmc"] == chain_fig.DEFAULT


# ------------------------------------------------------------------ tables
def ask_table(client, cid, kind="summary", **more):
    return client.post("/api/mcmc/table", json={**dict(kind=kind, chains=[dict(id=cid, burn=100, signs="size")], opts={}), **more})


def test_table_of_the_posteriors(client, run):
    opened(client, run["id"])
    d = ask_table(client, run["id"]).json()
    r = d["rows"][0]
    assert d["id"] == run["id"] and d["verdict"] in chain_stats.VERDICTS.values() and len(d["rows"]) == 3
    assert r["unit"] == "keV" and r["median"] == pytest.approx(20, abs=2) and r["lo95"] < r["lo68"] < r["median"] < r["hi68"] < r["hi95"] and r["rhat"] > 0
    assert ask_table(client, run["id"], opts={"unit": "eV"}).json()["rows"][0]["median"] == pytest.approx(1000 * r["median"])
    assert "values" not in r


def test_table_of_what_follows(client, run):
    opened(client, run["id"])
    d = ask_table(client, run["id"], "derived").json()
    assert {r["kind"] for r in d["rows"]} == {"total", "branching", "theta2", "theta2_sum"} and d["notes"] == []
    t = next(r for r in d["rows"] if r["kind"] == "total")
    assert t["unit"] == "keV" and t["median"] == pytest.approx(20, abs=2)
    assert all(0 <= r["above_1"] <= 1 for r in d["rows"] if r["kind"].startswith("theta2"))


def test_table_of_the_best_sample(client, run):
    opened(client, run["id"])
    text = ask_table(client, run["id"], "best", format="csv").text.splitlines()
    assert text[0] == "parameter,unit,value,verdict" and len(text) == 4 and text[1].split(",")[-1] in chain_stats.VERDICTS.values()


def test_the_best_sample_is_that_of_the_whole_chain(client, tmp_path):
    """Also when its walker is left out of the posteriors: the page and the file say the same."""
    x, ll = gauss_chain(np.random.default_rng(1), [2e4, -3e4, 4e4], np.diag([1e6, 4e6, 1e6]), 12, 300)
    x[50, 3], ll[50, 3], ll[200, 3] = [2.5e4, -3e4, 4e4], 1.0, -np.inf
    out, deck = write_run(tmp_path / "f", x, ll, LEVELS)
    client.post("/api/runs", json={"output_dir": out, "deck": deck, "label": "F"})
    cid = client.get("/api/mcmc/chains").json()[0]["id"]
    opened(client, cid)
    rows = client.post("/api/mcmc/table", json=dict(kind="best", chains=[dict(id=cid, burn=100)], opts=dict(unit="eV"))).json()["rows"]
    assert info_of(client, cid)["best"]["walker"] == 3 and rows[0]["value"] == pytest.approx(2.5e4)


@pytest.mark.parametrize("fmt,what", [("csv", "verdict"), ("tex", r"\begin{table}")])
@pytest.mark.parametrize("kind", ["summary", "derived"])
def test_a_table_as_a_file(client, run, fmt, what, kind):
    opened(client, run["id"])
    r = ask_table(client, run["id"], kind, format=fmt, name="widths of 7Li")
    assert r.status_code == 200 and what in r.text and f"widths%20of%207Li.{fmt}" in r.headers["content-disposition"]


def test_a_table_that_cannot_be_made(client, run):
    opened(client, run["id"])
    assert ask_table(client, run["id"], "x").status_code == 400 and ask_table(client, run["id"], format="exe").status_code == 400
    assert ask_table(client, run["id"], chains=[]).status_code == 400


def test_info_says_which_priors_were_used(client, run):
    opened(client, run["id"])
    p = client.get(f"/api/mcmc/chains/{run['id']}/info").json()["priors"]
    assert p["state"] == "none" and "No priors were used" in p["text"]


def test_posteriors_with_what_is_drawn_beside_them(client, run, monkeypatch):
    opened(client, run["id"])
    seen, real = [], chain_fig.draw
    monkeypatch.setattr(chain_fig, "draw", lambda v, items, *a, **k: (seen.append(items[0].extra), real(v, items, *a, **k))[1])
    assert ask_figure(client, run["id"], view="posterior", params=[0, 1]).status_code == 200 and seen[-1] == {"signs": "size"}
    assert ask_figure(client, run["id"], view="posterior", opts={"wigner": True, "prior": True}).status_code == 200
    assert set(seen[-1]["wigner"]) == {0, 1, 2} and seen[-1]["priors"] == {}


def test_matrix_as_csv_and_its_strongest_pairs(client, run):
    import csv
    opened(client, run["id"])
    d = ask_table(client, run["id"], "matrix").json()
    assert len(d["rows"]) == 3 and all(0 <= r["a"] < r["b"] < 3 and abs(r["r"]) <= 1 and abs(r["rank"]) <= 1 for r in d["rows"]) and d["verdict"]
    assert abs(d["rows"][0]["r"]) == max(abs(r["r"]) for r in d["rows"]) and d["rows"][0]["label_a"]
    for how in ("correlation", "rank", "covariance"):
        t = list(csv.reader(ask_table(client, run["id"], "matrix", format="csv", opts={"how": how, "unit": "keV"}).text.splitlines()))
        names = [r[0] for r in t[1:4]]
        assert t[0][1:4] == names and len(set(names)) == 3 and all(("(keV)" in n) == (how == "covariance") for n in names)
        m = np.array([[float(v) for v in r[1:4]] for r in t[1:4]])
        assert np.allclose(m, m.T) and (how == "covariance" or np.allclose(np.diag(m), 1)) and t[-1][0] in chain_stats.VERDICTS.values()
    assert ask_table(client, run["id"], "matrix", format="tex").status_code == 400


# ------------------------------------------------------------------ comparisons
@pytest.fixture()
def second(client, run, tmp_path):
    """Another chain of the same model, a little higher."""
    x, ll = gauss_chain(np.random.default_rng(2), [2.5e4, -3e4, 4e4], np.diag([1e6, 4e6, 1e6]), 12, 500)
    out, deck = write_run(tmp_path / "b", x, ll, LEVELS)
    assert client.post("/api/runs", json={"output_dir": out, "deck": deck, "label": "model B"}).status_code == 200
    cid = next("run-" + r["id"] for r in client.get("/api/runs").json() if r["label"] == "model B")
    opened(client, run["id"])
    opened(client, cid)
    return cid


def ask_compare(client, *ids, **more):
    return client.post("/api/mcmc/compare", json={**dict(chains=[dict(id=i, burn=100) for i in ids], fit=None, opts={}), **more})


def test_compare_two_chains(client, run, second):
    r = ask_compare(client, run["id"], second)
    assert r.status_code == 200, r.text
    d = r.json()
    assert [c["label"] for c in d["chains"]] == ["model A", "model B"] and all(c["verdict"] in chain_stats.VERDICTS.values() for c in d["chains"])
    assert len(d["shared"]) == 3 and d["shared"][0]["unit"] == "keV" and d["fit"] is None
    a, b = d["shared"][0]["values"]
    assert a["median"] == pytest.approx(20, abs=1) and b["median"] == pytest.approx(25, abs=1) and a["shift"] is None
    assert b["shift"] == pytest.approx(5, abs=1.5) and b["rhat"] > 1.05 and abs(d["shared"][1]["values"][1]["shift"]) < 1


def test_scores_are_compared_only_for_the_same_data(client, run, second, monkeypatch):
    d = ask_compare(client, run["id"], second).json()
    assert len(d["scores"]) == 2 and d["scores"][0]["k"] == 3 and d["scores"][0]["chi2"] == pytest.approx(-2 * run["ll"].max()) and not d["same_data"]
    assert all("delta" not in s for s in d["scores"]) and "These runs were not fitted to the same data, so their scores cannot be compared." in d["notes"]
    monkeypatch.setattr(chain_stats, "same_data", lambda a, b: True)
    d = ask_compare(client, run["id"], second).json()
    low = min(s["aic"] for s in d["scores"])
    assert d["same_data"] and [s["delta"]["aic"] for s in d["scores"]] == [pytest.approx(s["aic"] - low) for s in d["scores"]] and d["notes"] == []


def test_a_chain_beside_the_normal_fit(client, run, monkeypatch):
    opened(client, run["id"])
    d = ask_compare(client, run["id"], fit=run["id"][4:]).json()
    assert d["fit"]["label"] == "model A" and d["fit"]["rows"] == [] and d["fit"]["notes"] == ["This run has no result of a normal fit."]
    monkeypatch.setattr(chain_stats, "fit_values", lambda *a, **k: {1: dict(value=-3.1e4, error=500.0, note="")})
    r = ask_compare(client, run["id"], fit=run["id"][4:]).json()["fit"]["rows"]
    assert len(r) == 1 and (r[0]["index"], r[0]["unit"], r[0]["value"], r[0]["error"]) == (1, "keV", pytest.approx(31), pytest.approx(0.5))
    x = np.abs(run["x"][100:, :, 1])
    assert r[0]["place"] == pytest.approx((x < 3.1e4).mean(), abs=1e-6) and r[0]["median"] == pytest.approx(np.median(x) / 1e3, rel=1e-4)


def test_chains_without_a_deck(client, tmp_path):
    """They match by the numbers of their channels, and only if all levels and channels agree."""
    x, ll = gauss_chain(np.random.default_rng(2), [2e4, -3e4, 4e4], np.diag([1e6, 4e6, 1e6]), 12, 300)
    more = [(*LEVELS[0][:4], [*LEVELS[0][4], (1, 0.5, 3, 0, 0.0)]), LEVELS[1]]          # another channel, which is not used
    ids = []
    for name, levels in (("a", LEVELS), ("b", LEVELS), ("c", more)):
        out, _ = write_run(tmp_path / name, x, ll, levels)
        ids.append(client.post("/api/mcmc/chains", json={"path": out, "label": name}).json()["id"])
        opened(client, ids[-1])
    d = ask_compare(client, *ids[:2]).json()
    assert len(d["shared"]) == 3 and any("only by the number" in n for n in d["notes"])
    d = ask_compare(client, ids[0], ids[2]).json()
    assert d["shared"] == [] and not any("only by the number" in n for n in d["notes"])


def test_what_cannot_be_compared(client, run, second):
    assert ask_compare(client).status_code == 400
    r = ask_compare(client, *[run["id"]] * 7)
    assert r.status_code == 400 and "at most 6 chains" in r.json()["detail"]
    assert ask_compare(client, run["id"], run["id"]).status_code == 400, "a chain with itself"
    assert ask_compare(client, run["id"], fit="nothing").status_code == 404


def test_the_suggested_cut_can_be_asked_for(client, run, second):
    d = client.post("/api/mcmc/compare", json=dict(chains=[dict(id=run["id"], burn="suggested")])).json()
    assert d["chains"][0]["burn"] == client.get(f"/api/mcmc/chains/{run['id']}/info").json()["suggested_burn"]


def test_figure_of_two_chains(client, run, second, monkeypatch):
    seen, real = [], chain_fig.draw
    monkeypatch.setattr(chain_fig, "draw", lambda v, items, *a, **k: (seen.append(items), real(v, items, *a, **k))[1])
    body = dict(view="compare", chains=[dict(id=i, burn=100) for i in (run["id"], second)], params=[0, 2], opts={})
    r = client.post("/api/mcmc/figure", json=body)
    assert r.status_code == 200 and seen[-1][1].extra["match"] == {0: 0, 1: 1, 2: 2}
    body["chains"] *= 4
    assert client.post("/api/mcmc/figure", json=body).status_code == 400


@pytest.mark.parametrize("signs,at", [("size", 3e4), ("stored", -3e4), ("aligned", None)])
def test_the_fit_beside_a_posterior(client, run, monkeypatch, signs, at):
    opened(client, run["id"])
    seen, real = [], chain_fig.draw
    monkeypatch.setattr(chain_fig, "draw", lambda v, items, *a, **k: (seen.append(items[0].extra), real(v, items, *a, **k))[1])
    monkeypatch.setattr(chain_stats, "fit_values", lambda *a, **k: {1: dict(value=-3e4, error=500.0, note=""), 0: dict(value=2e4, error=None, note="")})
    spec = [dict(id=run["id"], burn=100, signs=signs)]
    assert ask_figure(client, run["id"], view="posterior", chains=spec, opts={"fit": True}, params=[0, 1]).status_code == 200
    value, error = seen[-1]["fit"][1]
    best = run["x"].reshape(-1, 3)[run["ll"].argmax()]
    assert value == (at if at else pytest.approx(np.sign(best[1]) * 3e4)) and error == 500.0


def test_a_chain_without_the_output_of_a_calculation(client, run, second, tmp_path):
    """Its deck names a data set, but its folder holds the samples alone: nobody has counted the points."""
    out, deck = write_run(tmp_path / "c", run["x"], run["ll"], LEVELS, norms=[(False, 1.0, 5.0)])
    cid = client.post("/api/mcmc/chains", json={"path": out, "label": "alone"}).json()["id"]
    assert client.patch(f"/api/mcmc/chains/{cid}", json={"deck": deck}).status_code == 200
    opened(client, cid)
    r = ask_compare(client, run["id"], cid)
    assert r.status_code == 200, r.text
    d = r.json()
    assert len(d["shared"]) == 3 and d["scores"][1]["n"] is None and d["scores"][1]["bic"] is None
    assert not d["same_data"] and d["notes"] == ["It is not known whether these chains used the same data, because the output of a calculation with "
                                                 "the data is missing for alone. Their scores are not compared."]


def test_data_that_the_last_calculation_did_not_use_are_named(client, run, monkeypatch):
    opened(client, run["id"])
    assert client.get(f"/api/mcmc/chains/{run['id']}/info").json()["notes"] == []
    monkeypatch.setattr(chain_stats, "left_over_note", lambda r: "no output for n0")
    assert client.get(f"/api/mcmc/chains/{run['id']}/info").json()["notes"] == ["no output for n0"]


# ------------------------------------------------------------------ the second review
def added(client, out, deck, label):
    """A run in the list, with its chain open."""
    assert client.post("/api/runs", json={"output_dir": out, "deck": deck, "label": label}).status_code == 200
    cid = next("run-" + r["id"] for r in client.get("/api/runs").json() if r["label"] == label)
    assert opened(client, cid)["state"] == "ready"
    return cid


def of_amplitudes(steps=100, **more):
    return gauss_chain(np.random.default_rng(1), [0.2, -0.3, 0.4], 1e-4 * np.eye(3), 12, steps, **more)


def test_a_deck_that_was_seen_too_late_stays_in_doubt(client, tmp_path):
    """It was edited before the app saw it. A later edit must not turn the copy of it into the right one."""
    out, deck = write_run(tmp_path / "f", *of_amplitudes(), LEVELS, reduced=True)
    exchange(deck, "1.5 -1", 1, 2)
    cid = added(client, out, deck, "F")
    first = info_of(client, cid)
    assert len(first["notes"]) == 1 and "saved after this chain" in first["notes"][0] and "cannot show" in first["notes"][0]
    edit_deck(deck, " 10.365 1 ", " 10.9 1 ")
    later = info_of(client, cid)
    assert later["params"] == first["params"] and len(later["notes"]) == 1
    assert "kept from model.azr" in later["notes"][0] and "saved after this chain" in later["notes"][0] and "cannot show" in later["notes"][0]
    os.remove(deck)
    gone = info_of(client, cid)
    assert gone["params"] == first["params"] and "cannot show" in gone["notes"][0] and "not there" in gone["notes"][0] and "edited" not in gone["notes"][0]


def test_every_deck_has_a_copy_of_its_own(client, tmp_path):
    """The note says: save the edited deck under another name and choose it. After that the first one must still be known."""
    out, deck = write_run(tmp_path / "f", *of_amplitudes(), LEVELS, reduced=True)
    cid = added(client, out, deck, "F")
    first = info_of(client, cid)
    exchange(deck, "1.5 -1", 1, 2)
    other = str(tmp_path / "f" / "other.azr")
    open(other, "w", encoding="utf-8").write(open(deck, encoding="utf-8").read())
    client.patch(f"/api/mcmc/chains/{cid}", json={"deck": other})
    i = info_of(client, cid)
    assert i["params"][1]["l"] == 1 and "saved after this chain" in i["notes"][0]
    client.patch(f"/api/mcmc/chains/{cid}", json={"deck": deck})
    i = info_of(client, cid)
    assert i["params"] == first["params"] and "kept from model.azr" in i["notes"][0]


def test_a_deck_saved_again_with_the_same_model(client, tmp_path):
    """AZURE2's window saves the deck at every start, with the number of steps and the last run in it."""
    out, deck = write_run(tmp_path / "f", *of_amplitudes(), LEVELS, reduced=True, mcmc=dict(priors=[("a", 1, 2, 3, False)] * 3))
    cid = added(client, out, deck, "F")
    first = info_of(client, cid)
    assert first["notes"] == []
    edit_deck(deck, "nsteps 100", "nsteps 900")
    edit_deck(deck, "</mcmc>", "</mcmc>\n<lastRun>\n10089\n</lastRun>")
    assert info_of(client, cid) == first
    edit_deck(deck, "a 1 2 3 0", "a 1 2 3 1")
    assert "kept from" in info_of(client, cid)["notes"][0], "a prior belongs to the model"


def test_typed_names_stay_while_an_energy_is_sampled(client, tmp_path):
    levels = [(0.5, 1, 10.365, 0, [(1, 0.5, 1, 0, 5e3), (2, 0.5, 2, 1, 2.0)]), LEVELS[1]]
    x, ll = gauss_chain(np.random.default_rng(1), [10.365, 5e3, -3e4, 4e4], np.diag([4e-4, 1e4, 1e4, 1e4]), 12, 140)
    out, _ = write_run(tmp_path / "f", x[:100], ll[:100], levels)
    cid = client.post("/api/mcmc/chains", json={"path": out, "label": "F"}).json()["id"]
    opened(client, cid)
    assert info_of(client, cid)["params"][0]["label"] == "param0"
    client.patch(f"/api/mcmc/chains/{cid}", json={"names": {"0": "E1", "1": "Gp"}})
    write_run(tmp_path / "f", x, ll, levels)                    # it goes on, and the energy in param.mcmc is another
    opened(client, cid)
    names = lambda: [p["label"] for p in info_of(client, cid)["params"]]
    assert names() == ["E1", "Gp", "param2", "param3"] and not any("typed belong" in n for n in info_of(client, cid)["notes"])
    client.patch(f"/api/mcmc/chains/{cid}", json={"names": {"2": "Ga"}})
    assert names() == ["E1", "Gp", "Ga", "param3"]


def test_the_note_on_a_late_deck_names_what_was_not_checked(client, tmp_path):
    levels = [(0.5, 1, 10.365, 1, [(1, 0.5, 0, 0, 5e3), (3, 0.5, 1, 0, 0.5)])]
    x, ll = gauss_chain(np.random.default_rng(1), [5e3, 0.5], np.diag([1e4, 1e-4]), 12, 100)
    out, deck = write_run(tmp_path / "f", x, ll, levels)
    saved_late(deck, out + "/samples.mcmc")
    note, = info_of(client, added(client, out, deck, "F"))["notes"]
    assert "cannot be checked" in note and "gamma" in note
    out, deck = write_run(tmp_path / "g", x[..., :1], ll, [(0.5, 1, 10.365, 1, [(1, 0.5, 0, 0, 5e3)])])
    saved_late(deck, out + "/samples.mcmc")
    note, = info_of(client, added(client, out, deck, "G"))["notes"]
    assert "cannot be checked" in note and "gamma" not in note
    out, deck = write_run(tmp_path / "h", x[..., 1:], ll, [(0.5, 1, 10.365, 1, [(1, 0.5, 0, 1, 5e3), (3, 0.5, 1, 0, 0.5)])])
    saved_late(deck, out + "/samples.mcmc")
    note, = info_of(client, added(client, out, deck, "H"))["notes"]
    assert "do give the widths" not in note and "check the pairs" in note


def test_norms_of_two_chains_match_by_their_data(client, tmp_path):
    x, ll = gauss_chain(np.random.default_rng(1), [0.2, -0.3, 0.4, 1.02, 0.95], np.diag([1e-4] * 5), 12, 100)
    norms = [(1, 1.0, 5.0), (1, 1.0, 5.0)]
    a = added(client, *write_run(tmp_path / "a", x, ll, LEVELS, reduced=True, norms=norms), "A")
    out, deck = write_run(tmp_path / "b", x[..., [0, 1, 2, 4, 3]], ll, LEVELS, reduced=True, norms=norms)
    old = os.stat(deck).st_mtime_ns
    text = open(deck, encoding="utf-8").read()
    open(deck, "w", encoding="utf-8").write(text.replace("set1.dat", "x").replace("set2.dat", "set1.dat").replace("data/x", "data/set2.dat"))
    os.utime(deck, ns=(old, old))
    b = added(client, out, deck, "B")
    pairs = lambda: [[v and v["index"] for v in s["values"]] for s in client.post("/api/mcmc/compare", json=dict(chains=[dict(id=i, burn=0) for i in (a, b)])).json()["shared"]]
    assert pairs() == [[0, 0], [1, 1], [2, 2], [3, 4], [4, 3]]
    client.patch(f"/api/mcmc/chains/{a}", json={"names": {"0": "my p0"}})
    assert pairs() == [[0, 0], [1, 1], [2, 2], [3, 4], [4, 3]]


def test_a_norm_that_the_likelihood_does_not_use_is_no_parameter(client, tmp_path):
    """In a chain of widths AZURE2 samples the norms, but works out chi2 without them."""
    x, ll = gauss_chain(np.random.default_rng(1), [2e4, -3e4, 4e4, 1.0], np.diag([1e6, 1e6, 1e6, 1e-3]), 12, 100)
    a = added(client, *write_run(tmp_path / "a", x, ll, LEVELS, norms=[(1, 1.0, 5.0)]), "A")
    b = added(client, *write_run(tmp_path / "b", x * [1e-5, 1e-5, 1e-5, 1], ll, LEVELS, norms=[(1, 1.0, 5.0)], reduced=True), "B")
    s = client.post("/api/mcmc/compare", json=dict(chains=[dict(id=i, burn=0) for i in (a, b)])).json()["scores"]
    assert [v["k"] for v in s] == [3, 4] and s[0]["aic"] == pytest.approx(s[0]["chi2"] + 6)


def test_the_saved_cut_of_a_chain_that_is_shorter_now(client, run, second):
    """The page keeps a cut for each chain. For the others in a comparison there is no field to correct it."""
    ask = lambda **more: client.post("/api/mcmc/compare", json=dict(chains=[dict(id=run["id"], burn=100), dict(id=second, burn=4000, **more)]))
    assert ask().status_code == 400
    r = ask(clip=True)
    assert r.status_code == 200 and r.json()["chains"][1]["burn"] == 500 - chain_stats.FEWEST


def test_the_fit_of_a_run_whose_deck_is_gone(client, run, second, tmp_path):
    from azplot.run import Run
    from tests.test_chain_stats import write_fit
    levels = [(*LEVELS[0][:4], [LEVELS[0][4][0], (2, 0.5, 2, 0, 0.0)]), LEVELS[1]]
    write_fit(Run(str(tmp_path / "b" / "output"), str(tmp_path / "b" / "model.azr")), levels, [[0.1, 0.0], [0.0, -0.2, 0.3]])
    assert len(ask_compare(client, run["id"], fit=second[4:]).json()["fit"]["rows"]) == 3 and info_of(client, second)["notes"] == []
    os.remove(tmp_path / "b" / "model.azr")
    r = ask_compare(client, run["id"], fit=second[4:])
    assert r.status_code == 200, r.text
    assert r.json()["fit"]["rows"] == [] and "deck of model B" in r.json()["fit"]["notes"][0]
    r = ask_figure(client, run["id"], view="posterior", params=[0], opts={"fit": True}, fit=second[4:])
    assert r.status_code == 200, r.text
    assert len(ask_compare(client, second, fit=second[4:]).json()["fit"]["rows"]) == 3, "a copy of the deck of its own run is kept"


def test_a_summary_that_appears_later(client, tmp_path):
    f = tmp_path / "brick" / "posterior_samples.txt"
    f.parent.mkdir()
    x = np.random.default_rng(0).normal(5e4, 1e3, size=(200, 2))
    np.savetxt(f, x, fmt="%.17g")
    cid = client.post("/api/mcmc/chains", json={"path": str(f)}).json()["id"]
    opened(client, cid)
    assert info_of(client, cid)["params"][0]["label"] == "param0"
    (f.parent / "posterior_summary.csv").write_text("run_time,parameter,mean\n" + "".join(f"1,$\\Gamma_{i}$,{m!r}\n" for i, m in enumerate(map(float, x.mean(0)))))
    assert info_of(client, cid)["params"][0]["label"] == r"\Gamma_0"


# ------------------------------------------------------------------ the look of the figures
def styles(client):
    return client.get("/api/mcmc/styles").json()


def test_a_figure_tells_its_axes_and_obeys_the_look(client, run):
    opened(client, run["id"])
    a = ask_figure(client, run["id"], view="posterior", params=[0]).json()
    b = ask_figure(client, run["id"], view="posterior", params=[0], opts={"parts": {"posterior": {"color": "#ff0000"}}}).json()
    assert a["image"] != b["image"] and [x["key"] for x in a["axes"]] == ["0"] and a["axes"][0]["lo"] < a["axes"][0]["hi"]


def test_the_colours_of_the_chains_reach_the_tables(client, run, tmp_path):
    opened(client, run["id"])
    got = ask_compare(client, run["id"], opts={"parts": {"chain1": {"color": "#123456"}}}).json()
    assert got["chains"][0]["color"] == "#123456"


def test_the_page_gets_the_list_of_things_drawn(client):
    m = client.get("/api/meta").json()
    assert m["mcmc_look"]["parts"]["median"]["color"] == "#000000" and m["mcmc_look"]["ready"][0]["name"] == "Standard" and m["defaults"]["mcmc"]["grid"] is False


def test_save_replace_and_delete_a_style(client):
    assert styles(client) == []
    look = {"parts": {"median": {"color": "#112233"}}, "grid": True, "title": "not part of it", "mark": False}
    assert client.put("/api/mcmc/styles", json={"name": "  Thesis ", "look": look}).json() == [{"name": "Thesis", "look": {"parts": {"median": {"color": "#112233"}}, "grid": True}}]
    client.put("/api/mcmc/styles", json={"name": "Beamer", "look": {}})
    assert [s["name"] for s in styles(client)] == ["Beamer", "Thesis"]
    client.put("/api/mcmc/styles", json={"name": "Thesis", "look": {"grid": False, "label_size": 20}})
    assert styles(client)[1] == {"name": "Thesis", "look": {"label_size": 20}}
    assert [s["name"] for s in client.delete("/api/mcmc/styles", params={"name": "Thesis"}).json()] == ["Beamer"]
    assert client.delete("/api/mcmc/styles", params={"name": "Thesis"}).status_code == 404
    client.patch("/api/mcmc/chains/x", json={"label": "a"})
    assert [s["name"] for s in styles(client)] == ["Beamer"]


@pytest.mark.parametrize("name", ["", "   ", None, 3, "x" * 61, "Standard", "standard", "a\nb"])
def test_names_that_a_style_cannot_have(client, name):
    r = client.put("/api/mcmc/styles", json={"name": name, "look": {}})
    assert r.status_code == 400 and styles(client) == []


@pytest.mark.parametrize("name", ["a/b?c=1&d", "../../x", "épreuve 100 %", "<b>\"'", "."])
def test_names_with_odd_characters(client, name):
    assert client.put("/api/mcmc/styles", json={"name": name, "look": {}}).status_code == 200
    assert [s["name"] for s in styles(client)] == [name]
    assert client.delete("/api/mcmc/styles", params={"name": name}).json() == []


@pytest.mark.parametrize("text", ["{", "3", '{"a": 1}', '[3, {"name": 4}, {"look": {}}, {"name": "ok", "look": {"grid": 1}}]'])
def test_a_damaged_file_of_styles(client, tmp_path, text):
    """What can be read is shown. Before it is written again, a file that cannot be read is put aside."""
    f = tmp_path / "mcmc_styles.json"
    f.write_text(text, encoding="utf-8")
    assert styles(client) == ([{"name": "ok", "look": {"grid": True}}] if "ok" in text else [])
    assert client.put("/api/mcmc/styles", json={"name": "new", "look": {}}).status_code == 200
    assert "new" in [s["name"] for s in styles(client)]
    assert (tmp_path / "mcmc_styles.json.damaged").exists() == (text[0] != "[")


def test_no_end_of_styles(client, monkeypatch):
    monkeypatch.setattr(mcmc_api, "MOST_STYLES", 2)
    assert [client.put("/api/mcmc/styles", json={"name": n, "look": {}}).status_code for n in ("a", "b", "c", "b")] == [200, 200, 400, 200]


def test_a_style_needs_a_look(client):
    assert client.put("/api/mcmc/styles", json={"name": "a", "look": 3}).status_code == 400
