"""Which data set of another run is the same one, so that the fits of several runs can be drawn on the same data."""
import numpy as np
import pytest
from fastapi.testclient import TestClient

import server
from azplot import render
from .conftest import local

A0 = dict(m1=4.0026, m2=8.0053, z1=2, z2=4, e2=0.0, gamma=False)
A1 = dict(A0, e2=3.03)
P0 = dict(m1=1.0078, m2=11.0093, z1=1, z2=5, e2=0.0, gamma=False)


class Made:
    """A run with these data sets: each a dict of what differs from the usual one, `y` and `E` being its points"""
    def __init__(self, *sets, pairs=None, label="made"):
        self.label, self.pairs = label, pairs or {1: P0, 2: A0, 3: A1}
        self.segs, self.points = [], {}
        for i, s in enumerate(sets, 1):
            s = dict(dict(file="a.dat", entrance=1, exit=2, isdiff=1, angle=90.0, emin_lab=0.0, emax_lab=9.0, E=[1.0, 2.0, 3.0], y=[5.0, 6.0, 7.0]), **s)
            E, y = np.array(s.pop("E"), float), s.pop("y")
            b = None if y is None else np.zeros((len(E), 9))
            if b is not None:
                b[:, 0], b[:, 5] = E, y
            self.points[i] = b
            self.segs.append(dict(s, order=i))

    def segments(self):
        return self.segs, []

    def block(self, order, kind="out"):
        return self.points[order], None

    def pair_info(self, key):
        return self.pairs[key]


def test_the_same_file_channel_and_angle_is_the_same_data():
    a = Made({}, dict(exit=3), dict(angle=120.0), dict(file="b.dat"))
    b = Made(dict(file="b.dat"), dict(angle=120.0), dict(exit=3), {})
    assert [render.same_set(a, i, b)["segment"] for i in (1, 2, 3, 4)] == [4, 3, 2, 1]
    got = render.same_set(a, 1, b)
    assert got["same"] is True and got["why"] is None and got["segment_key"] == render.segment_key(b, 4) and got["angle"] == 90.0


def test_a_channel_is_known_by_its_nuclei_not_by_its_number():
    a, b = Made({}), Made(dict(exit=2), dict(exit=5), pairs={1: P0, 2: A1, 5: A0})
    assert render.same_set(a, 1, b)["segment"] == 2


def test_a_file_of_the_same_name_in_another_reaction_is_other_data():
    he3 = dict(m1=3.016, m2=7.016, z1=2, z2=3, e2=0.0, gamma=False)
    assert render.same_set(Made({}), 1, Made({}, pairs={1: he3, 2: A0})) is None               # another entrance pair
    assert render.same_set(Made({}), 1, Made({}, pairs={1: P0, 2: dict(P0)})) is None          # another exit pair, both in their ground state


def test_a_set_that_the_other_run_does_not_have():
    a = Made({})
    for other in (Made(dict(file="b.dat")), Made(dict(exit=3)), Made(dict(isdiff=0)), Made(dict(y=None))):
        assert render.same_set(a, 1, other) is None


def test_the_same_file_at_another_angle_is_found_and_says_so():
    got = render.same_set(Made(dict(angle=67.5)), 1, Made(dict(file="b.dat"), dict(angle=63.045, y=[5.4, 6.4, 7.4])))
    assert got["segment"] == 2 and got["same"] is False and got["angle"] == 63.045
    assert "67.5°" in got["why"] and "63.045°" in got["why"]


def test_no_guess_when_the_file_is_used_at_several_angles():
    a = Made(dict(angle=115.0), dict(angle=125.0))
    assert render.same_set(a, 1, Made(dict(angle=116.0), dict(angle=126.0))) is None
    assert render.same_set(a, 1, Made(dict(angle=116.0))) is None
    assert render.same_set(a, 2, Made(dict(angle=115.0), dict(angle=125.0)))["segment"] == 2
    assert render.same_set(a, 2, Made(dict(angle=115.0))) is None                     # its own angle is not there, and 115 is another set


def test_points_at_another_height_are_not_the_same():
    a = Made({})
    higher = render.same_set(a, 1, Made(dict(y=[5.0, 6.0, 7.56])))
    assert higher["same"] is False and "7 %" in higher["why"]
    assert render.same_set(a, 1, Made(dict(y=[5.0, 6.0, 7.03])))["same"] is True         # below 1 %


def test_a_point_more_or_less_is_still_the_same_data():
    a, more = Made({}), Made(dict(E=[0.5, 1.0, 2.0, 3.0], y=[4.0, 5.0, 6.0, 7.0]))
    assert render.same_set(a, 1, more)["same"] is True and render.same_set(more, 1, a)["same"] is True
    moved = render.same_set(a, 1, Made(dict(E=[1.4, 2.4, 3.4, 4.4], y=[5.0, 6.0, 7.0, 8.0])))
    assert moved["same"] is False and "energies" in moved["why"]


def test_two_energy_ranges_of_one_file_are_told_apart():
    lo, hi = dict(emax_lab=2.0), dict(emin_lab=2.0)
    a, b = Made(lo, hi), Made(hi, lo)
    assert [render.same_set(a, i, b)["segment"] for i in (1, 2)] == [2, 1]
    assert render.same_set(a, 1, Made(hi, dict(emin_lab=1.0))) is None                   # neither has this range
    assert render.same_set(Made(dict(emax_lab=2.5)), 1, Made(dict(emax_lab=2.6)))["segment"] == 1       # one each: a changed limit does not matter


def test_the_angle_of_an_integrated_set_does_not_count():
    got = render.same_set(Made(dict(isdiff=0, angle=0.0)), 1, Made(dict(isdiff=0, angle=90.0)))
    assert got["segment"] == 1 and got["same"] is True and got["angle"] is None


def test_two_real_runs_before_and_after_the_angles_were_corrected(p11b, p11b_lab):
    got = {s["file"]: render.same_set(p11b, s["order"], p11b_lab) for s in p11b.segments()[0]}
    assert len(got) == 65 and None not in got.values()
    other = sorted(f for f, g in got.items() if not g["same"])
    assert other == ["b1pa0a.dat", *(f"b1pa0{c}.dat" for c in "ijklmnopqrstuvwx")]
    assert "67.5°" in got["b1pa0i.dat"]["why"] and "63.045°" in got["b1pa0i.dat"]["why"] and "8 %" in got["b1pa0i.dat"]["why"]
    assert all(render.same_set(p11b, s["order"], p11b)["segment"] == s["order"] for s in p11b.segments()[0])


def test_the_page_can_ask_for_the_same_sets_in_other_runs(p11b, p11b_lab, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "RUNS_FILE", str(tmp_path / "runs.json"))
    client = TestClient(server.app)
    a, b = (client.post("/api/runs", json=dict(output_dir=f, deck=d, label=n)).json()["id"] for n, (f, d) in (("old", local("p11b")), ("new", local("p11b_lab"))))
    sets = [dict(run=a, segment=1, segment_key=render.segment_key(p11b, o)) for o in (5, 1)] + [dict(run=b, segment=2), dict(run="gone", segment=1)]
    r = client.post("/api/same-data", json=dict(sets=sets, others=[b, a, "gone"])).json()["found"]
    assert set(r) == {a, b, "gone"} and r["gone"] == [None] * 4
    assert [x and x["segment"] for x in r[b]] == [render.same_set(p11b, 5, p11b_lab)["segment"], render.same_set(p11b, 1, p11b_lab)["segment"], 2, None]
    assert [x and x["segment"] for x in r[a]][:2] == [5, 1] and r[a][0]["same"] is True
    assert client.post("/api/same-data", json=dict(sets="x", others=[])).status_code == 400
    # a run of the layout that is not in the list of the Runs tab
    only = client.post("/api/same-data", json=dict(sets=[dict(run="L", segment=1)], others=[b], runs={"L": dict(output_dir=local("p11b")[0], deck=local("p11b")[1])})).json()["found"]
    assert only[b][0]["segment"] == render.same_set(p11b, 1, p11b_lab)["segment"]


def test_a_run_is_read_once_for_a_whole_figure(monkeypatch):
    """Reading what is new in a run asks the file system for each of its files, which took 0.07 s on a slow folder: 9 s for a grid"""
    a, b = (Made(*[dict(file=f"{i}.dat") for i in range(20)]) for _ in "ab")
    asked = []
    for r in (a, b):
        monkeypatch.setattr(r, "segments", lambda r=r: (asked.append(r), (r.segs, []))[1], raising=False)
    monkeypatch.setattr(server, "layout_getter", lambda lay: {"a": a, "b": b}.get)
    sets = [dict(run="a", segment=1, segment_key=dict(file=f"{i}.dat", exit=2, angle=90.0, entrance=1)) for i in range(20)]
    found = TestClient(server.app).post("/api/same-data", json=dict(sets=sets, others=["b", "a"])).json()["found"]
    assert [x["segment"] for x in found["b"]] == list(range(1, 21)) and len(asked) <= 2
