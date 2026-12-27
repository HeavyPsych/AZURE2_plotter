import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

# Real projects that some tests read are private. Where they are stands in tests/local_projects.json, which git ignores:
# {"p11b": [output folder, deck], "li7": .., "band": .., "p11b_lab": .., "chain_a": .., "chain_b": ..}. A test whose project is missing is skipped.
LOCAL = {}
if os.path.exists(os.path.join(HERE, "local_projects.json")):
    with open(os.path.join(HERE, "local_projects.json"), encoding="utf-8") as _f:
        LOCAL = json.load(_f)


def local(name):
    """(output folder, deck) of a real project; paths that do not exist if it is not on this computer."""
    return tuple(os.path.expanduser(p) for p in LOCAL.get(name, [os.path.join(HERE, "not_here", name), os.path.join(HERE, "not_here", name + ".azr")]))


P11B_RUN, P11B_DECK = local("p11b")
LI7_RUN, LI7_DECK = local("li7")


@pytest.fixture(scope="session")
def p11b():
    if not os.path.isdir(P11B_RUN):
        pytest.skip("p11B gradient-fit snapshot not present")
    from azplot.run import Run
    return Run(P11B_RUN, P11B_DECK, label="grad fit")


@pytest.fixture(scope="session")
def li7():
    if not os.path.isdir(LI7_RUN):
        pytest.skip("7Li+3He run not present")
    from azplot.run import Run
    return Run(LI7_RUN, LI7_DECK, label="Model D")


@pytest.fixture(scope="session")
def p11b_lab():
    """A later run of the same reaction: 17 of its data files were changed from c.m. to lab values in between"""
    folder, deck = local("p11b_lab")
    if not os.path.isdir(folder):
        pytest.skip("second p11B run not present")
    from azplot.run import Run
    return Run(folder, deck, label="lab run")


# two real MCMC chains, only read: (samples.mcmc, deck)
CHAIN_A, CHAIN_B = local("chain_a"), local("chain_b")


def _real_chain(folder, deck):
    f = os.path.join(folder, "samples.mcmc")
    if not os.path.exists(f):
        pytest.skip(f"{f} not present")
    from azplot.chain import open_chain
    from azplot.run import Run
    return open_chain(f), Run(folder, deck)


@pytest.fixture(scope="session")
def chain_a():
    return _real_chain(*CHAIN_A)


@pytest.fixture(scope="session")
def chain_b():
    return _real_chain(*CHAIN_B)
