"""LaTeX tables compile with pdflatex and carry the right numbers."""
import re
import shutil

import pytest

from azplot import latex

needs_tex = pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")


@needs_tex
@pytest.mark.parametrize("which", ["widths", "wigner", "datasets"])
def test_tables_compile(p11b, li7, which):
    for run in (p11b, li7):
        if which == "widths":
            tex = latex.widths_table(run, e_split=21.0)
        elif which == "wigner":
            tex = latex.wigner_table(run, e_split=21.0)
        else:
            tex = latex.datasets_table(run)
        pdf, log = latex.compile_pdf(tex)
        assert pdf is not None and pdf[:5] == b"%PDF-", log[-1500:]


def test_datasets_table_numbers(p11b):
    tex = latex.datasets_table(p11b)
    chi = p11b.chi_file()
    total = sum(r["chi2"] for r in chi["rows"]); n = sum(r["n"] for r in chi["rows"])
    m = re.search(r"all data\} & (\d+) & \$([\d.]+)\$", tex)
    assert int(m.group(1)) == n == 4237
    assert float(m.group(2)) == pytest.approx(total / n, abs=0.05)   # printed to 3 significant figures


def test_width_total_equals_sum(p11b):
    levels = p11b.levels()
    lev = next(l for l in levels if abs(l["E"] - 17.23) < 1e-6)
    tot = sum(c["width"] for c in lev["channels"] if c["width"] is not None)
    assert lev["total_width"] == pytest.approx(tot)
    tex = latex.widths_table(p11b, level_indices=[lev["index"]], unit="keV", rotate=False)
    assert f"${tot * 1e3:.2f}$" in tex


def test_wigner_flags_unphysical_widths(p11b):
    """The 1- level at 17.23 MeV: formal g_int = 70 MeV^1/2 in p+11B (formal theta^2 >> 1), while the
    observed p0 l=0 width stays below the observed limit and the l=2 one exceeds it."""
    rows = p11b.wigner_rows()
    lev = next(l for l in rows if abs(l["E"] - 17.23) < 1e-6)
    ch = next(c for c in lev["channels"] if c["R"] == 1 and c["l"] == 0)
    assert ch["theta2"] > 100
    assert 0.2 < ch["theta2_obs"] < 0.5
    ch2 = next(c for c in lev["channels"] if c["R"] == 1 and c["l"] == 2)
    assert ch2["theta2_obs"] > 1.0
    tex = latex.wigner_table(p11b, level_indices=[lev["index"]], rotate=False)
    assert r"^{\dagger}" in tex and "exceeds the Wigner limit" in tex


def test_fmt_num():
    assert latex.fmt_num(631.76357) == "$631.8$"
    assert latex.fmt_num(1.6531e-5) == r"$1.653\times10^{-5}$"
    assert latex.fmt_num(None) == "--"
    assert latex.tex_escape("A & B_1 50%") == r"A \& B\_1 50\%"


class _Proxy:
    """A run whose levels() can be edited, everything else from the real run."""
    def __init__(self, run, levels):
        self._run, self._levels = run, levels

    def levels(self):
        return self._levels

    def __getattr__(self, name):
        return getattr(self._run, name)


def test_zero_and_starred_cells_are_valid_math():
    assert latex.fmt_num(0) == "$0$"
    assert latex._starred(0) == r"${0}^{\ast}$"
    assert latex._starred(1.2e-7) == r"${1.200\times10^{-7}}^{\ast}$"   # no double superscript
    assert latex._starred(None) == "--"


@needs_tex
def test_widths_with_zero_widths_compile(p11b, li7):
    for run in (p11b, li7):
        tex = latex.widths_table(run, include_zero=True, e_split=21.0)
        assert "$0$" in tex or run is li7
        pdf, log = latex.compile_pdf(tex)
        assert pdf is not None, log[-1500:]


def test_gamma_total_uses_level_total_width(p11b):
    """Gamma_tot is the level's total width even when the gamma rows are hidden."""
    import copy
    levels = copy.deepcopy(p11b.levels())
    lev = next(l for l in levels if abs(l["E"] - 17.23) < 1e-6)
    g = next(c for c in lev["channels"] if p11b.pair_info(c["R"])["gamma"])
    g["width"] = 1.0                      # 1 MeV, large enough to show
    lev["total_width"] = sum(c["width"] for c in lev["channels"] if c["width"] is not None)
    shown = sum(c["width"] for c in lev["channels"] if c["width"] is not None and not p11b.pair_info(c["R"])["gamma"])
    tex = latex.widths_table(_Proxy(p11b, levels), level_indices=[lev["index"]], include_gamma=False, rotate=False)
    assert f"${lev['total_width'] * 1e3:.2f}$" in tex
    assert f"${shown * 1e3:.2f}$" not in tex


def test_per_table_accepts_float_and_rejects_zero(p11b):
    a = latex.widths_table(p11b, per_table=2.0, rotate=False)
    assert a.count(r"\begin{table") >= 2
    assert latex.widths_table(p11b, per_table=0, rotate=False) == latex.widths_table(p11b, rotate=False)  # 0: no split
    with pytest.raises(ValueError):
        latex.widths_table(p11b, per_table=-1, rotate=False)


def test_datasets_empty_selection(p11b):
    tex = latex.datasets_table(p11b, channels=[])
    assert "no data sets selected" in tex and r"\begin{tabular" not in tex


class _Fake:
    """Three made-up levels and two pairs: what the tables need of a run, without one on disk."""
    def __init__(self):
        def ch(R, l, s, width, g, **kw):
            return dict(dict(R=R, kind="particle", l=l, s=s, width=width, g_int=g, theta2=g * g / 2, theta2_obs=width), **kw)
        self._levels = [
            dict(index=0, E=18.8, J=2.0, pi=1, total_width=0.23, channels=[
                ch(1, 1, 2.0, 0.01383, -0.5), ch(1, 1, 1.0, 0.1969, 2.0), ch(2, 3, 1.0, 2e-9, 1e-4)]),
            dict(index=1, E=20.1, J=1.5, pi=-1, total_width=0.5, channels=[ch(1, 0, 1.0, 0.5, 0.4)]),
            dict(index=2, E=21.1, J=1.0, pi=-1, total_width=3.0, channels=[ch(1, 0, 1.0, 1.0, 1.0), ch(1, 2, 1.0, 2.0, 1.0)])]

    def levels(self):
        return self._levels
    wigner_rows = levels

    def pair_info(self, R):
        return dict(tex=f"$P_{R}$")


def _rows(tex):
    return [line.rstrip("\\ ") for line in tex.splitlines()]


def test_width_table_has_the_layout_of_the_thesis_script():
    """The rows below are what width_latex_table_horizontal.py writes for the same levels, apart from \\ell, the math signs
    around the numbers, 3/2 for 1.5, and a width that would read 0.00."""
    rows = _rows(latex.widths_table(_Fake()))
    m2 = r"\multirow{2}{*}"
    k = rows.index(r"\hhline{=::=========}")
    assert rows[k + 1:k + 7] == [
        rf"{m2}{{$P_1$}} & {m2}{{$1$}} & 1 & $196.90$ & {m2}{{$0$}} & {m2}{{1}} & {m2}{{$500.00$}} & $0$ & 1 & $1000.00$",
        r"\cdashline{3-4}[1pt/1pt]\cdashline{8-10}[1pt/1pt]",
        r" &  & 2 & $-13.83$ &  &  &  & $2$ & 1 & $2000.00$",
        r"\hline",
        r"$P_2$ & $3$ & 1 & $2.00\times10^{-6}$ & - & - & - & - & - & -",
        r"\hhline{=::=========}"]
    assert rows[k + 7] == (r"$\Gamma_\mathrm{tot}$ (keV) & \multicolumn{3}{c|}{$230.00$} & \multicolumn{3}{c|}{$500.00$}"
                           r" & \multicolumn{3}{c}{$3000.00$}")
    head = next(r for r in rows if "Partition" in r)
    assert r"\makecell[c]{$E_\mathrm{x} = 20.10$~MeV,\\$J^\pi = 3/2^{-}$}" in head
    assert rows[k - 1] == r" & $\ell$ & $s$ & $\Gamma_c$ (keV)" * 3


def test_wigner_table_has_the_layout_of_the_thesis_script():
    tex = latex.wigner_table(_Fake(), e_split=21.0, flag_threshold=None)
    physical, background = tex.split(r"\end{table}")[:2]
    rows = _rows(physical); m2 = r"\multirow{2}{*}"
    k = rows.index(r"\hhline{=::==========}")
    assert rows[k + 1:k + 6] == [
        rf"{m2}{{$P_1$}} & {m2}{{$1$}} & 1 & $4.0000$ & $2.0000$ & $0.1969$ & {m2}{{$0$}} & {m2}{{1}} & {m2}{{$0.1600$}} & "
        rf"{m2}{{$0.0800$}} & {m2}{{$0.5000$}}",
        r"\cdashline{3-6}[1pt/1pt]",
        r" &  & 2 & $0.2500$ & $0.1250$ & $0.0138$ &  &  &  &  &",
        r"\hline",
        r"$P_2$ & $3$ & 1 & ${<}10^{-4}$ & ${<}10^{-4}$ & ${<}10^{-4}$ & \multicolumn{5}{c}{-}"]
    assert r"\rotatebox{90}" in physical and "Physical Resonance Level Width Amplitudes" in physical
    # the background table: upright, no observed factor
    assert r"\rotatebox" not in background and r"\begin{tabular}{c||cccc}" in background
    assert r"\tilde" not in background and "Background Level Width Amplitudes" in background
    assert r"$\sum\theta^2$ & \multicolumn{3}{c}{} & \multicolumn{1}{c}{$1.0000$}" in background


def test_many_background_levels_are_turned_like_the_others():
    run = _Fake()
    run._levels = [dict(run._levels[2], index=i, J=float(i)) for i in range(latex.UPRIGHT_LEVELS + 1)]
    assert r"\rotatebox{90}" in latex.wigner_table(run, e_split=21.0)
    assert r"\rotatebox{90}" not in latex.wigner_table(run, e_split=21.0, rotate=False)


def test_level_tables_write_ell_and_only_the_notes_that_are_needed():
    run = _Fake()
    for table in (latex.widths_table, latex.wigner_table):
        plain, noted = table(run), table(run, notes=True)
        assert "$l$" not in noted and "P_l" not in noted and "S_l" not in noted
        assert noted.count("footnotesize") == 1
    assert "footnotesize" not in latex.widths_table(run) and "dagger" not in latex.widths_table(run)
    assert "exceeds the Wigner limit" in latex.wigner_table(run)
    assert "dagger" not in latex.wigner_table(run, flag_threshold=None)
    assert "above 0.4 of the Wigner limit" in latex.wigner_table(run, flag_threshold=0.4)


def test_wigner_sums_above_the_threshold_are_marked():
    run = _Fake()
    for c, t in zip(run._levels[0]["channels"], (0.7, 0.6, 0.1)):      # none above 1, their sum is
        c.update(theta2=t, theta2_obs=t / 10)
    one = latex.wigner_table(run, level_indices=[0])
    assert r"$\sum\theta^2$ & \multicolumn{3}{c}{} & $\mathbf{1.4000}^{\dagger}$ & \multicolumn{1}{c}{$0.1400$} \\" in one
    assert one.count(r"\mathbf") == 1
    assert r"$^{\dagger}$ sum over the channels above 1." in one and "Wigner limit" not in one
    run._levels[0]["channels"][0]["theta2"] = 2.0
    assert "exceeds the Wigner limit; in the last row, sum over the channels above 1." in latex.wigner_table(run, level_indices=[0])
    assert "dagger" not in latex.wigner_table(run, level_indices=[0], flag_threshold=None)


@needs_tex
def test_made_up_levels_compile():
    """Without any run on disk: the package order matters (arydshln after makecell), and so do all the options."""
    run = _Fake()
    for tex in (latex.widths_table(run, e_split=21.0, notes=True), latex.widths_table(run, unit="MeV", per_table=2, rotate=False),
                latex.wigner_table(run, e_split=21.0, notes=True), latex.wigner_table(run, flag_threshold=0.1, rotate=False)):
        pdf, log = latex.compile_pdf(tex)
        assert pdf is not None, log[-1500:]


def test_fixed_decimals():
    assert latex._fixed(-13.826, 2) == "$-13.83$" and latex._fixed(0, 4) == "$0.0000$"
    assert latex._fixed(-0.004, 2) == "$-0.00400$"                     # not -0.00
    assert latex._fixed(3.1e-7, 2) == r"$3.10\times10^{-7}$"
    assert latex._fixed(-102919.62, 2) == "$-102919.62$" and latex._fixed(2.16e12, 4) == r"$2.16\times10^{12}$"
    assert latex._fixed(3e-5, 4, narrow=True) == "${<}10^{-4}$" and latex._fixed(6e-5, 4, narrow=True) == "$0.0001$"
    assert latex._fixed(None, 2) == latex._fixed(float("nan"), 2) == "-"


# ------------------------------------------------------------------ tables longer or wider than a page
def _text(tex, tmp_path, notes=None):
    """The words on the pages of the compiled table: what stands outside the paper is not among them"""
    import subprocess
    pdf, log = latex.compile_pdf(tex, notes=notes)
    assert pdf is not None, log[-1500:]
    (tmp_path / "t.pdf").write_bytes(pdf)
    return subprocess.run(["pdftotext", "-layout", str(tmp_path / "t.pdf"), "-"], capture_output=True, encoding="utf-8").stdout


def _many_sets(tmp_path, n):
    from . import made_run as M
    ecm = [0.5, 1.0, 1.5]
    sets = [(M.seg(f"set{k:02d}.dat", 10 + 2 * k), M.block(ecm, 10 + 2 * k, 0.1, 0.11, 0.01)) for k in range(n)]
    return M.made_run(tmp_path, sets)


@needs_tex
@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext not installed")
def test_a_long_table_of_data_sets_goes_on_over_the_pages(tmp_path):
    """149 data sets: 67 of them, the totals and the caption stood below the end of the paper"""
    tex = latex.datasets_table(_many_sets(tmp_path, 80), caption="All of them", label="tab:all")
    text = _text(tex, tmp_path, notes := [])
    assert [k for k in range(80) if f"set{k:02d}" not in text] == []
    assert "all data" in text and "All of them" in text and notes == []
    assert text.count("Source") == text.count("\f") >= 2                    # the heads of the columns are on every page
    assert "table}" not in tex.replace("longtable}", "") and tex.count(r"\label{tab:all}") == 1


def test_a_short_table_of_data_sets_is_an_ordinary_table(tmp_path):
    tex = latex.datasets_table(_many_sets(tmp_path, 20))
    assert "\\begin{table}[h!]" in tex and "{longtable}" not in tex and "\\multirow{20}{*}" in tex


@needs_tex
def test_a_table_that_stands_out_of_the_page_gives_a_note():
    run = _Fake()
    first = run._levels[0]
    notes = []
    latex.compile_pdf(latex.widths_table(run), notes=notes)
    assert notes == []
    run._levels = [dict(first, index=k, E=first["E"] + k) for k in range(30)]
    latex.compile_pdf(latex.widths_table(run), notes=notes)
    assert len(notes) == 1 and "wider than the page" in notes[0] and "Levels per table" in notes[0]
    notes = []
    latex.compile_pdf(latex.widths_table(run, per_table=4), notes=notes)
    assert notes == []
    ch = first["channels"][0]
    run._levels = [dict(first, channels=[dict(ch, l=k, s=0.5) for k in range(60)])]
    for rotate, what in ((True, "Landscape"), (False, "zero-width")):          # too many lines: fewer levels do not help
        notes = []
        latex.compile_pdf(latex.widths_table(run, rotate=rotate), notes=notes)
        assert len(notes) == 1 and "too many lines" in notes[0] and what in notes[0], notes


def test_the_notes_come_with_the_pdf(monkeypatch):
    import json
    import urllib.parse

    from fastapi.testclient import TestClient

    import server

    def compile_pdf(tex, timeout=60, notes=None):
        notes.append("too wide, γ")
        return b"%PDF-", ""
    monkeypatch.setattr(server.latex, "compile_pdf", compile_pdf)
    r = TestClient(server.app).post("/api/latex/pdf", json=dict(tex="x"))
    assert r.content == b"%PDF-" and json.loads(urllib.parse.unquote(r.headers["X-Warnings"])) == ["too wide, γ"]
