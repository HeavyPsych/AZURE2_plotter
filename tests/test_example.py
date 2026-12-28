"""The run that comes with the app (example/13N), for those who have none of their own."""
import os
import re

import pytest

from azplot import outputs
from azplot.azr import find_decks_for_output
from azplot.run import Run

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLE = os.path.join(HERE, "example", "13N")
# AZURE2's own reference for this test case (tests/13N/expected/chiSquared.out): χ² and number of points of each data set
REFERENCE = {1: (814.439, 17), 2: (39.7061, 20), 3: (1863.87, 44), 4: (158.464, 32), 5: (2945.86, 60), 6: (561.285, 32), 7: (4622.14, 18), 8: (93930.7, 75),
             9: (1840.96, 50), 10: (684.028, 67), 11: (211230, 25), 12: (3683.82, 24), 13: (605.142, 25), 14: (9898.42, 38), 15: (357.237, 36), 16: (3285.5, 30)}


@pytest.fixture(scope="module")
def run():
    return Run(os.path.join(EXAMPLE, "output"), os.path.join(EXAMPLE, "13N.azr"), "13N example")


def files():
    return [os.path.join(d, n) for d, _, names in os.walk(EXAMPLE) for n in names]


def test_the_example_is_a_whole_run_without_problems(run):
    segs, problems = run.segments()
    assert problems == [] and len(segs) == 16
    assert find_decks_for_output(run.output_dir) == [run.deck_path]
    assert {os.path.basename(p) for p in files() if p.endswith(".dat")} == {os.path.basename(s.path) for s in run.deck.active_data_segments()}
    assert len(run.levels()) >= 5


def test_its_chi_squared_is_the_reference_of_azure2(run):
    with open(os.path.join(EXAMPLE, "output", "chiSquared.out"), encoding="utf-8") as f:
        got = {int(a[0]): (float(a[1]), int(a[2])) for a in (line.split(",") for line in f) if a[0].strip().isdigit()}
    assert set(got) == set(REFERENCE)
    for k, (chi2, n) in REFERENCE.items():
        assert got[k][1] == n and got[k][0] == pytest.approx(chi2, rel=1e-4), k


def test_it_has_curves_without_data_for_both_channels(run):
    blocks = run.extrap_blocks()
    assert len(blocks) >= 10 and all(run.extrap_block(b["index"])[0] is not None for b in blocks)


def test_it_is_small_and_tells_nothing_about_the_computer_it_was_made_on():
    assert len(files()) > 20 and sum(os.path.getsize(p) for p in files()) < 1.5e6
    for p in files():
        with open(p, encoding="utf-8") as f:
            assert not re.search(r"/home/|/Users/|[A-Z]:\\", f.read()), p


def test_the_readme_of_the_example_gives_source_and_licence():
    with open(os.path.join(EXAMPLE, "README.md"), encoding="utf-8") as f:
        text = f.read()
    assert "https://github.com/AZURE2DEV/AZURE2/tree/main/tests/13N" in text and "General Public License" in text
