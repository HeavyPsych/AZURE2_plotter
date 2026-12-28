"""Readers and segment mapping, checked against real AZURE2 output."""
import glob
import os
import re

import numpy as np
import pytest

from azplot import outputs
from tests.conftest import local


def test_p11b_mapping_and_chi2(p11b):
    segs, problems = p11b.segments()
    assert problems == []
    assert len(segs) == 65
    chi = p11b.chi_file()
    assert chi["format"] == "new" and len(chi["rows"]) == 65
    for s, c in zip(segs, chi["rows"]):
        assert s["n"] == c["n"], s["order"]
        assert s["chi2"] == pytest.approx(c["chi2"], rel=1e-4), s["order"]
    assert p11b.summary()["total_chi2"] == pytest.approx(chi["total"], rel=1e-5)


def test_li7_mapping_old_format(li7):
    segs, problems = li7.segments()
    assert problems == []
    chi = li7.chi_file()
    assert chi["format"] == "old" and len(chi["rows"]) == len(segs) == 42
    for s, c in zip(segs, chi["rows"]):
        assert s["chi2"] / s["n"] == pytest.approx(c["chi2_per_n"], rel=1e-4)


def test_energy_frames_reproduce_lab_data(p11b_lab):
    """E_lab computed from the c.m. column equals the lab energy in the data file, for every point. The run whose data files are still those it was made with."""
    segs, _ = p11b_lab.segments()
    for s in segs:
        b, seg = p11b_lab.block(s["order"])
        kin = p11b_lab.kinematics(seg.entrance)
        data = np.loadtxt(seg.path, ndmin=2)
        inside = data[(data[:, 0] >= seg.emin - 1e-9) & (data[:, 0] <= seg.emax + 1e-9)]
        if s["isdiff"] == 1:
            inside = inside[(inside[:, 1] >= seg.amin - 1e-9) & (inside[:, 1] <= seg.amax + 1e-9)]
        assert len(inside) == len(b), s["file"]
        np.testing.assert_allclose(np.sort(b[:, 0] * kin.lab_factor), np.sort(inside[:, 0]), atol=2e-5)
        np.testing.assert_allclose(kin.from_ecm("Ex", b[:, 0]), b[:, 1], atol=2e-5)


def test_parameters_all_row_kinds(p11b, li7):
    for run in (p11b, li7):
        f = run.path("parameters.out")
        text = open(f, encoding="utf-8").read()
        nrows = len(re.findall(r"^\s*R\s*=", text, flags=re.M))
        levels = run.levels()
        assert sum(len(l["channels"]) for l in levels) == nrows
        assert sum(len(l["channels"]) for l in levels) == sum(1 for c in run.deck.channels if c.active == 1)
    kinds = [c["kind"] for l in p11b.levels() for c in l["channels"]]
    assert kinds.count("gamma") == 39 and kinds.count("bound") == 10


def test_runlog_progress(p11b):
    pr = p11b.progress()
    assert pr["finished"] and pr["mode"] == "fit"
    assert pr["calls"][-1] == 18620
    assert pr["chi2"][-1] == pytest.approx(60344.6, rel=1e-6)
    st = p11b.status()
    assert st["analytic_gradient"] and not st["running"]


def test_extrap_blocks(li7, p11b):
    ex = li7.extrap_blocks()
    assert len(ex) == 7 and all(e["n"] > 0 for e in ex)
    b, t = li7.extrap_block(ex[0]["index"])
    assert b.shape[1] == 5
    pe = p11b.extrap_blocks()
    assert len(pe) == 1 and pe[0]["n"] == 471


BAND_DIR = local("band")[0]


def test_band_reader_on_real_file():
    files = sorted(glob.glob(os.path.join(glob.escape(BAND_DIR), "AZUREOut_*.out.band")))
    if not files:
        pytest.skip("no AZURE2-main .band file on disk to test against (none was produced)")
    for f in files:
        band = outputs.read_blocks(f)
        out = outputs.read_blocks(f[:-len(".band")])
        assert len(band) == len(out)
        for b, o in zip(band, out):
            assert b.shape[1] == 7 and b.shape[0] == o.shape[0]
            np.testing.assert_allclose(b[:, 0], o[:, 0])      # same points, same order
            assert np.all(b[:, 4] >= 0)


def test_old_format_path_with_space():
    """AZURE2's SegLine takes the whole trimmed rest of an old-format line as the path."""
    from azplot.azr import _parse_seg_line
    s = _parse_seg_line("1 1 2 1.0 2.0 150 150 1 1.0 0 0.05 data/my file.dat", 1, "/base")
    assert s.raw_path == "data/my file.dat"
    s = _parse_seg_line('1 1 2 1.0 2.0 150 150 1 1.0 0 0.05 0.0 0.0 0 "data/my file.dat" 0', 1, "/base")
    assert s.raw_path == "data/my file.dat"
    s = _parse_seg_line("1 1 2 1.0 2.0 150 150 1 1.0 0 0.05 0.0 0.0 0 data/a.dat 1 2 3", 1, "/base")
    assert s.raw_path == "data/a.dat"
    s = _parse_seg_line("1 1 2 1.0 2.0 150 150 2 1 0 1.0 0 0.05 data/ph.dat", 1, "/base")
    assert (s.raw_path, s.isdiff) == ("data/ph.dat", 2)


def test_total_capture_routing():
    """isDiff 3 goes to AZUREOut_aa=<aa>_TOTAL_CAPTURE whatever its exit key (EData::WriteOutputFiles)."""
    from types import SimpleNamespace as NS
    assert outputs.segment_output_key(NS(entrance=1, exit=4, isdiff=3)) == (1, -1)
    assert outputs.segment_output_key(NS(entrance=1, exit=4, isdiff=0)) == (1, 4)
    assert outputs.output_file("/o", 1, -1).endswith("AZUREOut_aa=1_TOTAL_CAPTURE.out")


def test_sources_tolerates_unexpected_json(tmp_path, p11b):
    """A segments.json without a segment list is skipped and segments_used.json is read next
    (this used to crash: the folder variable was overwritten by the JSON it had just read)."""
    import json
    import shutil
    from azplot.run import Run
    shutil.copy(p11b.deck.path, tmp_path / "deck.azr")
    (tmp_path / "segments.json").write_text(json.dumps({"version": 2}), encoding="utf-8")
    (tmp_path / "segments_used.json").write_text(json.dumps([{"out": "x.dat", "source": "Someone 1999"}]), encoding="utf-8")
    r = Run(str(tmp_path), str(tmp_path / "deck.azr"))
    assert r._sources() == {"x.dat": {"out": "x.dat", "source": "Someone 1999"}}
