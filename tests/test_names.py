"""Names of channels in LaTeX style: on the page (HTML), in the report (raised and lowered characters), and where they are used"""
import os

import numpy as np
import pytest
from fastapi.testclient import TestClient

import server
from azplot import names, report
from azplot.run import Run

from .made_run import P12C, block, excited, made_run, seg
from .test_page_logic import js

THIN, FIRM = "\u2009", "\u00a0"                 # on the page and in the report, whose font has no thin space
E = np.linspace(1.0, 2.0, 11)
X = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "example", "13N")


@pytest.mark.parametrize("tex, html, plain", [
    (r"$^{11}\mathrm{B}+\mathrm{p}_{0}$", f"<sup>11</sup>B{THIN}+{THIN}p<sub>0</sub>", f"¹¹B{FIRM}+{FIRM}p₀"),
    (r"$^{8}\mathrm{Be}^{*}(3.03)+\alpha$", f"<sup>8</sup>Be<sup>*</sup>(3.03){THIN}+{THIN}α", f"⁸Be*(3.03){FIRM}+{FIRM}α"),
    (r"$\alpha$(3.03)", "α(3.03)", "α(3.03)"),
    (r"$0^{+}$ state", "0<sup>+</sup> state", "0⁺ state"),                              # a raised + is no sum
    ("p + 12C, a <b> & c", "p + 12C, a &lt;b&gt; &amp; c", "p + 12C, a <b> & c"),        # what the user typed in Runs, with its own spaces
    (r"$\nosuch{", r"$\nosuch{", r"$\nosuch{")])
def test_a_name_on_the_page_and_in_the_report(tex, html, plain):
    assert (names.html(tex), names.plain(tex)) == (html, plain)


def test_letters_below_the_line_in_the_report():
    """There is no small g below the line among the characters, so it is marked in another way"""
    assert report._runs(names.plain(r"$^{7}\mathrm{Li}(\alpha,\gamma_\mathrm{gs})$")) == [("7", 0.36), ("Li(α,γ", 0), ("gs", -0.16), (")", 0)]
    assert report._runs("p₀ 4⁺") == [("p", 0), ("0", -0.16), (" 4", 0), ("+", 0.36)]


def test_the_page_splits_a_name():
    got = js("tex.js", "return m.parts('<sup>8</sup>Be<sup>*</sup>(3.03) + <i>R</i><sub>7</sub> a &lt;b&gt; &amp;amp;')")
    assert [(p["t"], p["up"]) for p in got] == [("8", 1), ("Be", 0), ("*", 1), ("(3.03) + ", 0), ("R", 0), ("7", -1), (" a <b> &amp;", 0)]
    assert [p["i"] for p in got] == [False, False, False, False, True, False, False]
    assert js("tex.js", "return [m.parts(''), m.parts(null)]") == [[], []]


def test_short_names_of_a_run(tmp_path):
    pairs = {1: P12C, 2: excited(P12C, 4.4389), 3: "0 1 0 1 0 12 12 6 6 1.9435 1.9435 0 0 0 0 5 0 0 0", 4: "0 1 0 1 4.44 12 12 6 6 1.9435 6.4 0 0 0 0 5 0 0 0"}
    run = made_run(tmp_path, [(seg("a.dat"), block(E, 60.0, 0.1, 0.101, 0.01))], pairs=pairs)
    assert [names.plain(run.pair_info(k)["short_tex"]) for k in (1, 2, 3, 4, -1)] == ["p₀", "p(4.44)", "¹²C₀", "¹²C(4.44)", "γ(all)"]
    assert names.plain(run.channel_short_tex(1, 2)) == "p(4.44)"


def test_names_from_two_entrances(tmp_path):
    run = made_run(tmp_path, [(seg("a.dat"), block(E, 60.0, 0.1, 0.101, 0.01)), (seg("b.dat", entrance=2), block(E, 60.0, 0.1, 0.101, 0.01))])
    assert [names.plain(s["short_tex"]) for s in run.segments()[0]] == ["p → p₀", "α → p₀"]


def test_the_multipole_is_in_the_long_name_too(tmp_path):
    """E1 and E2 parts of one capture are two channels: with one name their totals could not be told apart"""
    run = made_run(tmp_path, [(seg(f"{t}.dat", exit=3, isdiff=t), block(E, 0.0, 0.1, 0.101, 0.01)) for t in (5, 6)])
    assert [names.plain(s["channel_tex"]) for s in run.segments()[0]] == [f"¹³N{FIRM}+{FIRM}γ₀ E1", f"¹³N{FIRM}+{FIRM}γ₀ E2"]
    assert [names.plain(s["short_tex"]) for s in run.segments()[0]] == ["γ₀ E1", "γ₀ E2"]


@pytest.fixture
def client(monkeypatch):
    run = Run(os.path.join(X, "output"), os.path.join(X, "13N.azr"), "x")
    monkeypatch.setattr(server, "registry_run", lambda i: (dict(label="x"), run))
    return TestClient(server.app)


P0 = f"<sup>12</sup>C{THIN}+{THIN}p"                    # one state of 12C in this deck, so no index, as in the figures


def test_results_say_the_names_for_the_page(client):
    r = client.get("/api/runs/x/results").json()
    assert [c["html"] for c in r["summary"]["channels"]] == [f"<sup>13</sup>N{THIN}+{THIN}γ<sub>0</sub>", P0]
    s = next(s for s in r["segments"] if s["channel"] == "p0")
    assert (s["html"], s["short_html"]) == (P0, "p<sub>0</sub>")
    assert P0 in [p["html"] for p in client.get("/api/runs/x/levels?observed=0").json()["pairs"].values()]
    assert P0 in [p["html"] for p in client.get("/api/runs/x/segments").json()["pairs"]]


def test_two_runs_side_by_side_say_them_too(client):
    r = client.get("/api/compare?a=x&b=x").json()
    assert P0 in [c["html"] for c in r["channels"]] and P0 in [s["html"] for s in r["segments"]]
    assert "p<sub>0</sub>" in [s["short_html"] for s in r["segments"]] and P0 in [c["html"] for v in r["levels"] for c in v["channels"]]


def test_the_report_has_no_plain_names():
    run = Run(os.path.join(X, "output"), os.path.join(X, "13N.azr"), "x")
    r, said = report.collect(run), " | ".join(report.texts(run, "x"))
    assert [c["name"] for c in r["channels"]] == [f"¹³N{FIRM}+{FIRM}γ₀", f"¹²C{FIRM}+{FIRM}p"] and all(c["name"] in said for c in r["channels"])
    assert "p₀" in said and "γ₀" in said and "p0" not in said and "g0" not in said


def test_the_report_of_a_real_fit_has_no_plain_names(p11b):
    said = " | ".join(report.texts(p11b, "x"))
    assert "α(3.03)" in said and "⁸Be*(3.03)" in said and not [n for n in ("p0", "a0", "n0", "a(3.03)") if n in said]


def test_a_long_name_that_does_not_fit_is_the_short_one(tmp_path):
    """Two entrances: "12C + p0 (from 12C + p)" is wider than the room of the table, and cut it would not say where it starts"""
    run = made_run(tmp_path, [(seg("a.dat"), block(E, 60.0, 0.1, 0.101, 0.01)), (seg("b.dat", entrance=2), block(E, 60.0, 0.1, 0.101, 0.01))])
    said = report.texts(run, "x")
    assert "p → p₀" in said and "α → p₀" in said and not any("(from" in t for t in said)
