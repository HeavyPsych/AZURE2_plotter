"""What each column of a chain is (azplot/chain_names.py)."""
import os

import numpy as np
import pytest

from azplot.chain import read_chain
from azplot.chain_names import level_groups, name_params, read_mcmc_block
from azplot.run import Run
from tests.made_chain import write_run

# two levels, p + 12C and alpha + 9B: one fixed width and one that is not used (0)
LEVELS = [(0.5, 1, 10.365, 1, [(1, 0.5, 1, 0, 5.0), (2, 0.5, 2, 1, 7.0)]),
          (1.5, -1, 12.5, 1, [(1, 0.5, 2, 0, 0.0), (2, 1.5, 2, 0, -3.0), (2, 0.5, 1, 0, 2.0)])]
FREE = [(0.5, 1, 10.365, 1, [(1, 0.5, 1, 0, 5.0), (2, 0.5, 2, 0, 0.0)]), LEVELS[1]]          # every width that is not 0 is varied


def samples(k, seed=0, scale=1e4):
    """scale: one for all parameters, or one for each"""
    x = np.multiply(scale, np.random.default_rng(seed).normal(size=(40, 6, k)))
    return x, -np.ones((40, 6))


def names(folder, deck, **more):
    c = read_chain(os.path.join(folder, "samples.mcmc"))
    return name_params(c, os.path.join(folder, "param.mcmc"), Run(folder, deck) if deck else None, **more)


def test_names_from_a_deck_that_fits(tmp_path):
    params, notes = names(*write_run(tmp_path, *samples(3), LEVELS))
    assert [(p.level, p.channel, p.pair, p.l, p.s) for p in params] == [(1, 1, 1, 1, 0.5), (2, 2, 2, 2, 1.5), (2, 3, 2, 1, 0.5)]
    assert notes == [] and [p.kind for p in params] == ["width"] * 3 and {p.unit for p in params} == {"eV"}
    assert params[0].label == "10.365 MeV 1/2+, p0, ℓ = 1, s = 0.5" and params[2].label == "12.5 MeV 3/2-, a0, ℓ = 1, s = 0.5"
    assert (params[1].J, params[1].pi, params[1].E, params[1].index) == (1.5, -1, 12.5, 1)
    assert level_groups(params) == [[0], [1, 2]]


def test_a_deck_edited_after_the_run(tmp_path):
    out, deck = write_run(tmp_path, *samples(3), FREE)
    text = open(deck, encoding="utf-8").read()
    line = next(ln for ln in text.splitlines() if ln.startswith("1.5 -1"))
    open(deck, "w", encoding="utf-8").write(text.replace(line, line + "\n" + line.replace(" 1 1 1 4 ", " 1 1 1 3 "), 1))
    params, notes = names(out, deck)
    assert [p.label for p in params] == ["10.365 MeV, channel 1", "12.5 MeV, channel 2", "12.5 MeV, channel 3"]
    assert all(p.l is None and p.pair is None and p.J is None for p in params) and params[0].kind == "width"
    assert len(notes) == 1 and "does not fit this chain" in notes[0]
    assert "level 2 has 3 channels in the chain and 4 in the deck" in notes[0]


def test_a_level_moved_in_the_deck_after_the_run(tmp_path):
    out, deck = write_run(tmp_path, *samples(3), FREE)
    text = open(deck, encoding="utf-8").read()
    open(deck, "w", encoding="utf-8").write(text.replace(" 12.5 1 ", " 12.6 1 "))
    params, notes = names(out, deck)
    assert params[1].l is None and "level 2 is at 12.5 MeV in the chain and at 12.6 MeV in the deck" in notes[0]


def test_without_a_deck(tmp_path):
    out, _ = write_run(tmp_path, *samples(3), FREE)
    params, notes = names(out, None)
    assert params[1].label == "12.5 MeV, channel 2" and "No deck" in notes[0]


def test_two_levels_at_one_energy(tmp_path):
    same = [(0.5, 1, 25.0, 1, [(1, 0.5, 1, 0, 5.0)]), (1.5, -1, 25.0, 1, [(1, 0.5, 2, 0, 5.0)]), (1.5, -1, 25.0, 1, [(1, 0.5, 2, 0, 5.0)])]
    out, deck = write_run(tmp_path, *samples(3), same)
    assert [p.label for p in names(out, None)[0]] == [f"25 MeV (level {n}), channel 1" for n in (1, 2, 3)]
    assert [p.label for p in names(out, deck)[0]] == ["25 MeV 1/2+, p0, ℓ = 1, s = 0.5"] + [
        f"25 MeV 3/2- (level {n}), p0, ℓ = 2, s = 0.5" for n in (2, 3)]


def test_free_energies_and_norms(tmp_path):
    levels = [(*FREE[0][:3], 0, FREE[0][4]), FREE[1]]
    x, ll = samples(5)
    x[..., 0] = 10.365 + 1e-3 * x[..., 0] / 1e4
    x[..., 4] = 1 + 0.01 * x[..., 4] / 1e4
    out, deck = write_run(tmp_path, x, ll, levels, norms=[(1, 1.0, 5.0), (0, 1.0, 0.0)])
    for run in (deck, None):
        params, _ = names(out, run)
        assert [p.kind for p in params] == ["energy", "width", "width", "width", "norm"], run
        assert [p.unit for p in params] == ["MeV", "eV", "eV", "eV", ""]
        assert params[4].label == "norm of data set 1"
    assert names(out, deck)[0][0].label == "10.365 MeV 1/2+, energy"
    assert level_groups(params) == [[1], [2, 3]]


def test_amplitudes_are_recognised(tmp_path):
    x, ll = samples(3, scale=0.1)
    params, notes = names(*write_run(tmp_path, x, ll, LEVELS, reduced=True))
    assert {(p.kind, p.unit) for p in params} == {("amplitude", "MeV^1/2")} and notes == []


def test_a_bound_channel_is_an_anc(tmp_path):
    levels = [(0.5, 1, 5.0, 1, [(1, 0.5, 1, 0, 5.0), (2, 0.5, 2, 0, 7.0)])]          # alpha + 9B opens at 9.496 MeV
    params, _ = names(*write_run(tmp_path, *samples(2, scale=(1e3, 1.0)), levels))
    assert [(p.kind, p.unit) for p in params] == [("width", "eV"), ("anc", "fm^-1/2")]


def test_amplitudes_are_never_shown_as_widths(tmp_path):
    """A chain of amplitudes that is still running: param.mcmc holds a state later than what was read, with the same signs."""
    x = np.random.default_rng(1).normal([0.2, -0.3, 0.4], 0.01, (700, 12, 3))
    out, deck = write_run(tmp_path, x, -np.ones((700, 12)), FREE, reduced=True)
    from tests.made_chain import write_samples
    write_samples(os.path.join(out, "samples.mcmc"), x[:670], -np.ones((670, 12)))
    for run in (deck, None):
        params, notes = names(out, run)
        assert not {p.unit for p in params} & {"eV", "keV"} and {p.kind for p in params} == {"unknown"}, run
        assert "widths or amplitudes" in notes[-1]


def swap(deck, a, b):
    """Exchange two channel lines of the deck, as somebody would who edits it after the run."""
    lines = open(deck, encoding="utf-8").read().splitlines()
    i, j = (next(n for n, ln in enumerate(lines) if ln.startswith(t)) for t in (a, b))
    lines[i], lines[j] = lines[j], lines[i]
    open(deck, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def test_channels_exchanged_in_the_deck_after_the_run(tmp_path):
    """As many levels and channels, at the same energies: only the widths show that the deck is another."""
    out, deck = write_run(tmp_path, *samples(3), FREE)
    assert names(out, deck)[0][1].l == 2
    swap(deck, "1.5 -1 12.5 1 1 2 3 4", "1.5 -1 12.5 1 1 2 1 2")
    params, notes = names(out, deck)
    assert [p.label for p in params] == ["10.365 MeV, channel 1", "12.5 MeV, channel 2", "12.5 MeV, channel 3"] and params[1].l is None
    assert len(notes) == 1 and "does not fit this chain" in notes[0] and "widths" in notes[0]


def test_the_width_that_is_fixed_was_changed_in_the_deck(tmp_path):
    levels = [(0.5, 1, 10.365, 1, [(1, 0.5, 1, 0, 5.0), (2, 0.5, 2, 0, 9.0), (2, 1.5, 0, 1, 7.0)])]
    x, ll = samples(2, scale=(1e3, 10.0))
    out, deck = write_run(tmp_path, x, ll, levels)
    text = open(deck, encoding="utf-8").read()
    rows = [ln for ln in text.splitlines() if ln.startswith("0.5 1 10.365")]
    new = [rows[0], rows[1].replace(" 0 9.0 ", " 1 9.0 "), rows[2].replace(" 1 7.0 ", " 0 7.0 ")]
    assert names(out, deck)[0][1].l == 2
    open(deck, "w", encoding="utf-8").write(text.replace("\n".join(rows), "\n".join(new)))
    params, notes = names(out, deck)
    assert all(p.l is None for p in params) and "does not fit this chain" in notes[0]


def test_a_sampled_norm_in_a_chain_of_widths(tmp_path):
    """In this mode AZURE2 writes the norm of the deck to param.mcmc, not the sampled one, and does not use the sampled one either."""
    x, ll = samples(4)
    x[..., 3] = np.random.default_rng(3).normal(1.1, 0.05, x.shape[:2])
    out, deck = write_run(tmp_path, x, ll, FREE, norms=[None, (1, 1.1, 5.0)])
    params, notes = names(out, deck)
    assert [p.kind for p in params] == ["width", "width", "width", "norm"] and params[0].l == 1
    assert params[3].segment == 2 and params[3].label == "norm of data set 2"
    assert len(notes) == 1 and "does not use the sampled norms" in notes[0]
    y = 1e-2 * x
    y[..., 3] = x[..., 3]
    params, notes = names(*write_run(tmp_path / "b", y * [1e-3, 1e-3, 1e-3, 1], ll, FREE, norms=[None, (1, 1.1, 5.0)], reduced=True))
    assert params[3].kind == "norm" and params[0].kind == "amplitude" and notes == [], "in the other mode the norm is used"


def test_a_parameter_file_of_another_run(tmp_path):
    x, ll = samples(3)
    x[-20:] = x[-1, -1]                                    # every one of the last states has the same signs
    out, deck = write_run(tmp_path, x, ll, FREE)
    f = os.path.join(out, "param.mcmc")
    rows = [ln.split() for ln in open(f, encoding="utf-8")]
    open(f, "w", encoding="utf-8").write("".join(f"{n} {-float(v) if n == 'width_2_2' else v} {e}\n" for n, v, e in rows))
    for run in (deck, None):
        params, notes = names(out, run)
        assert [(p.kind, p.label) for p in params] == [("unknown", f"param{i}") for i in range(3)] and "signs" in notes[-1]


def test_a_fixed_width_and_no_deck_that_fits(tmp_path):
    """Four widths that are not zero, three columns: any of the four could be the fixed one."""
    out, _ = write_run(tmp_path, *samples(3), LEVELS)
    params, notes = names(out, None)
    assert params[0].label == "param0" and "some were fixed" in notes[-1]
    x, ll = samples(3, scale=0.1)                          # amplitudes are written as they are, so they tell
    out, _ = write_run(tmp_path / "b", x, ll, LEVELS, reduced=True)
    assert [(p.level, p.channel) for p in names(out, None)[0]] == [(1, 1), (2, 2), (2, 3)]


def test_another_number_of_parameters(tmp_path):
    out, deck = write_run(tmp_path, *samples(3), LEVELS)
    from tests.made_chain import write_samples
    write_samples(os.path.join(out, "samples.mcmc"), *samples(5))
    params, notes = names(out, deck)
    assert params[3].label == "param3" and "5 parameters in the chain, and 3 free parameters in the deck" in notes[0]
    assert "5 parameters in the chain, and 4 widths that are not zero" in notes[1]


def test_no_parameter_file(tmp_path):
    out, deck = write_run(tmp_path, *samples(3), LEVELS)
    os.remove(os.path.join(out, "param.mcmc"))
    params, notes = names(out, deck)
    assert params[0].label == "param0" and "param.mcmc" in notes[0]


def test_brick_names(tmp_path):
    x = np.random.default_rng(0).normal(5e4, 1e3, size=(200, 2))
    np.savetxt(tmp_path / "posterior_samples_2026-03-31_18h30m.txt", x)
    row = lambda t, name, mean: f'{t},"{name}",1.0,{float(mean)!r},1,1,1,1\n'
    (tmp_path / "posterior_summary.csv").write_text(
        "run_time,parameter,start_value,mean,std,q16,median,q84\n"
        + row("2026-03-30 10:00:00.1", "$other$", 3) + row("2026-03-30 10:00:00.1", "$one$", 4)
        + row("2026-03-31 18:30:50.1", r"$\Gamma_{1,1}^{(-1.0)}$", x[:, 0].mean())
        + row("2026-03-31 18:30:50.1", r"$\Gamma_{1,4}^{(-1.0)}$", x[:, 1].mean()), encoding="utf-8")
    c = read_chain(str(tmp_path / "posterior_samples_2026-03-31_18h30m.txt"))
    params, notes = name_params(c, summary_file=str(tmp_path / "posterior_summary.csv"))
    assert [p.tex for p in params] == [r"$\Gamma_{1,1}^{(-1.0)}$", r"$\Gamma_{1,4}^{(-1.0)}$"] and notes == []
    assert {(p.kind, p.unit) for p in params} == {("width", "eV")} and level_groups(params) == []
    params, notes = name_params(c)
    assert params[0].label == "param0" and len(notes) == 1


def test_typed_names_win(tmp_path):
    params, _ = names(*write_run(tmp_path, *samples(3), LEVELS), typed={"1": r"\Gamma_{\alpha}"})
    assert params[1].label == r"\Gamma_{\alpha}" and params[1].tex.startswith("$") and params[1].l == 2
    assert params[0].label.startswith("10.365")


def test_the_settings_in_the_deck(tmp_path):
    pri = [("width: J^pi=2-, E=18.2 MeV (J-group 4, level 1), channel 2: 3He+7Li, L=0, S=2", 0.3, 10000.0, 1000.0, True),
           ("width: J^pi=2-, E=18.2 MeV (J-group 4, level 1), channel 3: p+9Be, L=0, S=2", 0.3, 1.0, 0.1, False)]
    _, deck = write_run(tmp_path, *samples(3), LEVELS, mcmc=dict(priors=pri))
    b = read_mcmc_block(deck)
    assert (b["nwalkers"], b["nsteps"], b["reduced"]) == (6, 40, False) and b["priors"] == pri
    assert read_mcmc_block(write_run(tmp_path / "b", *samples(3), LEVELS)[1]) is None


def test_chain_b_has_full_names(chain_b):
    c, run = chain_b
    params, notes = name_params(c, run.path("param.mcmc"), run)
    assert len(params) == 65 and notes == [] and all(p.l is not None and p.kind == "width" for p in params)
    assert len({p.label for p in params}) == 65


def test_chain_a_has_levels_only(chain_a):
    c, run = chain_a
    params, notes = name_params(c, run.path("param.mcmc"), run)
    assert len(params) == 44 and {p.level for p in params} == {1, 3, 5} and all(p.l is None for p in params)
    assert len(notes) == 1 and "8 levels in the chain and 13 in the deck" in notes[0] and len({p.label for p in params}) == 44


# ------------------------------------------------------------------ the second review
@pytest.mark.parametrize("reduced", [False, True])
def test_an_energy_shift_is_free_only_if_it_is_varied(tmp_path, reduced):
    """In a chain of widths param.mcmc holds the shift of the deck, which can be 0. A fixed shift need not be 0."""
    size = 1e-5 if reduced else 1.0
    x, ll = samples(4, scale=(1e4 * size, 1e4 * size, 1e4 * size, 0.01))
    params, notes = names(*write_run(tmp_path / "varied", x, ll, FREE, norms=[(0, 1.0, 0.0)], shifts={1: (0.0, 0.02, 1)}, reduced=reduced))
    assert [p.kind for p in params] == ["amplitude" if reduced else "width"] * 3 + ["shift"] and params[1].l == 2 and params[3].segment == 1 and notes == []
    params, notes = names(*write_run(tmp_path / "fixed", x[..., :3], ll, FREE, norms=[(0, 1.0, 0.0)], shifts={1: (0.01, 0.02, 0)}, reduced=reduced))
    assert [p.l for p in params] == [1, 2, 1] and notes == []


# far above the Wigner limit: AZURE2 warns "Denominator less than zero" and goes on with its size
WIDE = [(0.5, 1, 2.6, 1, [(1, 0.5, 0, 0, 5e6), (1, 0.5, 2, 1, 2e4)]), LEVELS[1]]


def test_a_level_whose_denominator_is_below_zero(tmp_path):
    from azplot import physics
    from azplot.chain_names import fixed_widths, levels_of
    x, ll = samples(3)
    x[..., 0] = 5e6 + 1e3 * x[..., 0] / 1e4
    out, deck = write_run(tmp_path, x, ll, WIDE)
    run = Run(out, deck)
    q = run.pair_info(1)
    f = physics.level_factor(0, 2.6 - q["threshold"], q["m1"], q["m2"], q["z1"] * q["z2"], q["radius"])
    assert 1 - 5e6 / f[1] * f[2] < 0, "the case that is meant"
    params, notes = names(out, deck)
    assert [p.l for p in params] == [0, 2, 1] and [p.kind for p in params] == ["width"] * 3
    assert len(notes) == 1 and "2.6 MeV" in notes[0] and "Denominator less than zero" in notes[0]
    assert fixed_widths(os.path.join(out, "param.mcmc"), params, run, levels_of(run, params)) == {(1, 2): pytest.approx(2e4, rel=1e-3)}
    swap(deck, "1.5 -1 12.5 1 1 2 3 4", "1.5 -1 12.5 1 1 2 1 2")
    assert all(p.l is None for p in names(out, deck)[0]), "the other level is still compared"
    # a free gamma width with an external part, beside fixed particle widths: both signs are possible, so nothing is said
    out, deck = write_run(tmp_path / "g", *samples(3, scale=(0.5, 1e4, 1e4)), [(0.5, 1, 10.365, 1, [(1, 0.5, 0, 1, 5e3), (3, 0.5, 1, 0, 0.5)]), FREE[1]])
    f = os.path.join(out, "param.mcmc")
    rows = [ln.split() for ln in open(f, encoding="utf-8")]
    open(f, "w", encoding="utf-8").write("".join(f"{n} {float(v) * (3 if n == 'width_1_2' else 1)} {e}\n" for n, v, e in rows))
    params, notes = names(out, deck)
    assert params[0].pair == 3 and notes == []


GAMMA = [(0.5, 1, 10.365, 1, [(1, 0.5, 0, 1, 5e3), (3, 0.5, 1, 0, 0.5)]), (1.5, -1, 12.5, 1, [(1, 0.5, 2, 1, 4e3), (3, 0.5, 1, 0, 2.0), (3, 0.5, 2, 0, -0.1)])]


def test_a_chain_whose_only_free_widths_are_of_gamma_channels(tmp_path):
    """AZURE2 can add an external part to them, so a difference proves nothing. But amplitudes must not be shown as eV."""
    x = np.random.default_rng(1).normal([0.5, 2.0, -0.1], [0.02, 0.1, 0.005], (700, 12, 3))
    params, notes = names(*write_run(tmp_path / "eV", x, -np.ones((700, 12)), GAMMA))
    assert {(p.kind, p.unit) for p in params} == {("width", "eV")} and [p.l for p in params] == [1, 1, 2] and notes == []
    from tests.made_chain import write_samples
    x = np.random.default_rng(1).normal([0.05, 0.1, -0.2], [0.002, 0.005, 0.01], (700, 12, 3))
    out, deck = write_run(tmp_path / "amplitudes", x, -np.ones((700, 12)), GAMMA, reduced=True)
    assert {p.kind for p in names(out, deck)[0]} == {"amplitude"}
    write_samples(os.path.join(out, "samples.mcmc"), x[:670], -np.ones((670, 12)))          # param.mcmc is ahead of what was read
    params, notes = names(out, deck)
    assert {p.kind for p in params} == {"unknown"} and "widths or amplitudes" in notes[-1]


def test_without_a_deck_a_width_may_be_an_anc(tmp_path):
    levels = [(0.5, 1, 5.0, 1, [(1, 0.5, 1, 0, 5.0), (2, 0.5, 2, 0, 7.0)])]          # the second channel is closed
    out, _ = write_run(tmp_path, *samples(2, scale=(1e3, 1.0)), levels)
    params, notes = names(out, None)
    assert {p.kind for p in params} == {"width"} and len(notes) == 1 and "ANC" in notes[0] and "closed" in notes[0]
    out, _ = write_run(tmp_path / "b", *samples(2, scale=0.1), levels, reduced=True)
    assert "ANC" not in names(out, None)[1][0]


def test_an_anc_is_known_by_the_energy_of_the_samples(tmp_path):
    """AZURE2 decides at the energy of the level as it is sampled, not at that of the deck."""
    levels = [(0.5, 1, 9.45, 0, [(1, 0.5, 1, 0, 5e3), (2, 0.5, 0, 0, 7.0)])]         # alpha + 9B opens at 9.496 MeV
    x, ll = samples(3, scale=(1e-4, 50.0, 0.1))
    x += [9.52, 5e3, 7.0]
    params, _ = names(*write_run(tmp_path, x, ll, levels))
    assert [p.kind for p in params] == ["energy", "width", "width"] and params[2].l == 0


def test_a_free_level_that_is_far_from_that_of_the_deck(tmp_path):
    levels = [FREE[0], (*FREE[1][:3], 0, FREE[1][4])]
    x, ll = samples(4)
    x[..., 1] = 12.5 + 1e-3 * x[..., 1] / 1e4
    out, deck = write_run(tmp_path, x, ll, levels)
    assert names(out, deck)[0][2].l == 2
    text = open(deck, encoding="utf-8").read()
    open(deck, "w", encoding="utf-8").write(text.replace(" 12.5 0 ", " 13.4 0 "))
    params, notes = names(out, deck)
    assert all(p.J is None for p in params) and "level 2 is at 12.5" in notes[0] and "13.4 MeV in the deck" in notes[0]


def test_the_final_state_of_external_capture_is_not_turned(tmp_path):
    """The sign of its ANC counts against that of the direct capture (checked with AZURE2: chi2 3.74 and 2.07)."""
    bound = [(0.5, -1, 0.0, 1, [(1, 0.5, 1, 0, 1.6)]), (0.5, 1, 10.365, 1, [(1, 0.5, 0, 0, 5e3), (3, 0.5, 1, 0, 0.5)])]
    out, deck = write_run(tmp_path, *samples(3, scale=(1.0, 5e3, 0.5)), bound)
    params, _ = names(out, deck)
    assert params[0].kind == "anc" and level_groups(params) == [[0], [1, 2]]
    text = open(deck, encoding="utf-8").read()
    assert " 10 0 0 0 0\n" in text
    open(deck, "w", encoding="utf-8").write(text.replace(" 10 0 0 0 0\n", " 10 0 0 0 1\n"))          # E1 capture to the ground state
    assert level_groups(names(out, deck)[0]) == [[1, 2]]


def test_names_that_were_typed_stay_with_the_chain():
    """Without names it is not known that an energy is varied, so another value of it is no other model."""
    from azplot.chain_names import Param, model_of, one_model
    rows = lambda E, n=2: [("energy_1", E, 0), *((f"width_1_{m}", 0.1, 0) for m in range(1, n + 1))]
    unknown, known = [Param(i) for i in range(2)], [Param(0, "energy", 1), Param(1, "width", 1, 1)]
    a = model_of(rows(10.365), unknown)
    assert one_model(a, model_of(rows(10.371), unknown)) and one_model(a, model_of(rows(10.371), known)) and one_model(model_of(rows(10.36), known), a)
    assert not one_model(a, model_of(rows(11.5), unknown)) and not one_model(a, model_of(rows(10.365, 3), unknown))
    fixed = [Param(0, "width", 1, 1), Param(1, "width", 1, 2)]
    assert not one_model(model_of(rows(10.365), fixed), model_of(rows(10.371), fixed)), "with names, a fixed level that has moved is another model"


def test_which_changes_of_a_deck_count(tmp_path):
    """AZURE2's window saves the deck at every start, with other settings of the run."""
    from azplot.chain_names import facts
    out, deck = write_run(tmp_path, *samples(4), LEVELS, norms=[(1, 1.0, 5.0)], mcmc=dict(priors=[("a", 1, 2, 3, True), ("b", 1, 2, 3, False), ("c", 1, 2, 3, False)]))
    text, first = open(deck, encoding="utf-8").read(), facts(Run(out, deck))

    def after(a, b):
        assert a in text, a
        open(deck, "w", encoding="utf-8").write(text.replace(a, b))
        return facts(Run(out, deck))
    for a, b in (("nsteps 40", "nsteps 90"), ("</mcmc>", "</mcmc>\n<lastRun>\n10\n</lastRun>"), (" 1 0 5.0 ", " 1 0 6.0 "), ("b 1 2 3 0", "b 1 7 9 0"), ("a 1 2 3 1", "a 5 2 3 1")):
        assert after(a, b) == first, (a, b)
    for a, b in ((" 12.5 1 ", " 12.6 1 "), (" 1 1 7.0 ", " 1 1 8.0 "), (" 1 0 5.0 ", " 1 1 5.0 "), (" 1 0 5.0 ", " 1 0 0.0 "), (" 5.1 0 0 0", " 5.2 0 0 0"), ("set1.dat", "set2.dat"),
                 ("0.4 2.0 60 60 1 1.0 1 5.0", "0.4 2.0 60 60 1 1.0 1 6.0"), ("a 1 2 3 1", "a 1 2 4 1"), ("b 1 2 3 0", "b 1 2 3 1")):
        assert after(a, b) != first, (a, b)
