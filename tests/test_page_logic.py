"""The parts of the page that calculate (web/src/spin.js and layout.js), run with Node. Skipped without it."""
import json
import math
import os
import pathlib
import re
import shutil
import subprocess

import pytest

SRC = pathlib.Path(__file__).resolve().parent.parent / "web" / "src"


def _node():
    """A Node.js new enough for these files: the one on the PATH, or the newest of nvm."""
    nvm = sorted(pathlib.Path.home().glob(".nvm/versions/node/v*/bin/node"), key=lambda p: [int(n) for n in re.findall(r"\d+", p.parts[-3])], reverse=True)
    for exe in [shutil.which("node"), *map(str, nvm)]:
        if exe:
            v = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout
            if int((re.findall(r"\d+", v) or [0])[0]) >= 20:
                return exe
    return None


NODE = _node()
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js 20 or newer is not installed")


def js(file, body):
    """What `body` returns, run in the module `m` of this file"""
    code = f"import * as m from {json.dumps((SRC / file).as_uri())};\nconst out = await (async () => {{ {body} }})();\nconsole.log(JSON.stringify(out));"
    r = subprocess.run([NODE, "--input-type=module", "-e", code], capture_output=True, text=True, encoding="utf-8", timeout=60, env=dict(os.environ, NODE_NO_WARNINGS="1"))
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# ------------------------------------------------------------------ a 3D plot that turns by itself (spin.js)
CAM = "{ eye: { x: 1.8, y: -1.8, z: 0.82 }, center: { x: 0.1, y: 0, z: -0.24 }, up: { x: 0, y: 0, z: 1 } }"

# A figure with one 3D scene, 60 pictures in a second, and a clock that only runs when told to. `flips(degrees)`: where plotly.js
# would put an axis title at the back corner. run(seconds) returns how far the camera has turned after each picture.
STAGE = """
const D = 180 / Math.PI, angle = (c) => Math.atan2(c.eye.x - c.center.x, -(c.eye.y - c.center.y)) * D;
let clock = 0, next = null, id = 0, draws = 0, flips = () => false; const heard = {};
globalThis.requestAnimationFrame = (f) => { next = f; return ++id; };
globalThis.cancelAnimationFrame = () => { next = null; };
globalThis.addEventListener = (k, f) => { heard[k] = f; }; globalThis.removeEventListener = (k) => { delete heard[k]; };
let cam = """ + CAM + """;
const axes = { lastCubeProps: { cubeEdges: [0, 0, 0] } };
const scene = { getCamera: () => JSON.parse(JSON.stringify(cam)), setViewport: (v) => { cam = JSON.parse(JSON.stringify(v.camera)); },
  glplot: { axes, redraw: () => { draws += 1; const a = ((angle(cam) % 360) + 360) % 360; axes.lastCubeProps.cubeEdges = [flips(a) ? 5 : 1, 0, 0]; } } };
const gd = { layout: { scene: {} }, _fullLayout: { scene: { _scene: scene, camera: { projection: { type: "perspective" } }, aspectratio: { x: 1.6, y: 1, z: 0.85 } } },
  addEventListener: (k, f) => { heard["gd " + k] = f; }, removeEventListener: (k) => { delete heard["gd " + k]; } };
const start = angle(cam);
const run = (seconds, step = 1000 / 60) => { const at = []; let sum = 0, was = angle(cam);
  for (const end = clock + seconds * 1000; clock < end - 1e-6;) { clock += step; const f = next; next = null; f?.(clock);
    const now = angle(cam); sum += ((now - was + 540) % 360) - 180; was = now; at.push(sum); } return at; };
"""


def test_turning_keeps_the_height_and_the_distance():
    c = js("spin.js", f"const c = {CAM}; const one = m.turnBy(c, 90); let all = c; for (let i = 0; i < 36; i++) all = m.turnBy(all, 10); return {{ c, one, all }};")
    flat = lambda v: [v[k][a] for k in ("eye", "center", "up") for a in "xyz"]
    assert flat(c["all"]) == pytest.approx(flat(c["c"]))                              # once around
    assert c["one"]["eye"] == pytest.approx({"x": 0.1 + 1.8, "y": 1.7, "z": 0.82})    # about the point looked at, not about 0
    assert c["one"]["center"] == c["c"]["center"]


def test_a_full_turn_takes_the_seconds_that_were_asked():
    for way, sign in (("left", 1), ("right", -1)):
        at = js("spin.js", STAGE + f"m.spinScenes(gd, () => [['scene', {{ seconds: 20, direction: '{way}', mode: 'turn' }}]]); return run(20);")
        assert at[len(at) // 2] == pytest.approx(sign * 180, abs=1) and at[-1] == pytest.approx(sign * 360, abs=1)


def test_back_and_forth_stays_within_its_angle_and_does_not_drift():
    at = js("spin.js", STAGE + "m.spinScenes(gd, () => [['scene', { seconds: 10, direction: 'left', mode: 'swing', swing: 30 }]]); return run(100);")
    assert max(at) == pytest.approx(30, abs=0.2) and min(at) == pytest.approx(-30, abs=0.2) and at[-1] == pytest.approx(0, abs=0.7)


def test_a_title_never_jumps_to_the_back_corner():
    """plotly.js 3.1 puts an axis title there within about 2 degrees of a quarter turn, where it is cut: those angles are stepped over"""
    body = """flips = (a) => (a + 1.7) % 90 < 2; const seen = [];
      const redraw = scene.glplot.redraw; m.spinScenes(gd, () => [['scene', { seconds: 20, direction: 'WAY', mode: 'MODE', swing: 60 }]]);
      for (let i = 0; i < 60 * 40; i++) { run(1 / 60); seen.push(axes.lastCubeProps.cubeEdges[0] & 4); } return { shown: seen.filter(Boolean).length, end: angle(cam) - start, draws };"""
    for way in ("left", "right"):
        for mode in ("turn", "swing"):
            r = js("spin.js", STAGE + body.replace("WAY", way).replace("MODE", mode))
            assert r["shown"] == 0, (way, mode)
            if mode == "swing":                   # after four times there and back it is where it began
                assert r["end"] == pytest.approx(0, abs=3)


def test_a_view_in_which_the_title_is_always_there_turns_all_the_same():
    """Seen from low, plotly.js keeps it at the back over 30 degrees and more: no search for a better angle in every picture"""
    r = js("spin.js", STAGE + "flips = () => true; m.spinScenes(gd, () => [['scene', { seconds: 20, direction: 'left', mode: 'turn' }]]); const at = run(10); return { at: at[at.length - 1], draws };")
    assert r["at"] == pytest.approx(180, abs=1) and r["draws"] < 700


def test_turning_waits_while_the_mouse_is_down_and_goes_on_from_there():
    r = js("spin.js", STAGE + """m.spinScenes(gd, () => [['scene', { seconds: 36, direction: 'left', mode: 'turn' }]]); run(1); const a = angle(cam);
      heard['gd pointerdown'](); run(5); const b = angle(cam);
      cam = m.turnBy({ ...cam, eye: { ...cam.eye, z: 1.5 } }, 100); heard.pointerup(); run(1); return { held: b - a, z: cam.eye.z, on: angle(cam) - b };""")
    assert r["held"] == 0 and r["z"] == pytest.approx(1.5) and r["on"] == pytest.approx(110, abs=0.5)


def test_turning_can_be_paused_stopped_and_does_not_jump_after_a_break():
    r = js("spin.js", STAGE + """let quiet = false; const stop = m.spinScenes(gd, () => [['scene', { seconds: 36, direction: 'left', mode: 'turn' }]], () => quiet);
      run(1); quiet = true; const a = run(3).pop(); quiet = false; clock += 60000; const b = run(0.1).pop(); stop(); const c = run(2).pop(); return { a, b, c, left: Object.keys(heard).length };""")
    assert r["a"] == 0 and 0 < r["b"] <= 2.1 and r["c"] == 0 and r["left"] == 0


def test_the_figure_knows_the_camera_that_is_shown():
    """or the picture button of the page would save the view from before the turn"""
    r = js("spin.js", STAGE + "m.spinScenes(gd, () => [['scene', { seconds: 10, direction: 'left', mode: 'turn' }]]); run(2); return { cam, a: gd.layout.scene.camera, b: gd._fullLayout.scene.camera };")
    assert r["a"]["eye"] == r["cam"]["eye"] == r["b"]["eye"] and r["b"]["projection"]["type"] == "perspective"


@pytest.mark.parametrize("bad", ["{}", "{ seconds: 0 }", "{ seconds: 'x', mode: 3 }", "{ seconds: null, swing: NaN }"])
def test_unusable_settings_turn_at_the_usual_speed(bad):
    at = js("spin.js", STAGE + f"m.spinScenes(gd, () => [['scene', {bad}]]); return run(15);")
    assert at[-1] == pytest.approx(180, abs=1)


# ------------------------------------------------------------------ suggested grids (layout.js)
PLACES = {"a full page": (6.3, 9.0, 7), "half a page": (6.3, 4.4, 7), "one row": (6.3, 4.4, 7), "one column": (6.3, 9.0, 7), "a slide": (12.3, 6.0, 11), "a large sheet": (10.2, 15, 7)}
FIG = {"tick_size": 12, "label_size": 18, "font_size": 15, "sharex": "none", "sharey": "none", "top_labels": "all"}


def suggest(n, three=False, **F):
    return js("layout.js", f"return m.suggestGrids({n}, {json.dumps(dict(FIG, **F))}, {json.dumps(three)});")


@pytest.mark.parametrize("three", [False, True])
@pytest.mark.parametrize("share", ["none", "all"])
def test_suggested_grids_have_the_size_of_their_place_and_text_that_can_be_read(three, share):
    """Six panels "for a page" were 11.5 x 15 in: printed 16 cm wide, the numbers of the axes were 6.6 pt high"""
    got = js("layout.js", f"return Array.from({{ length: 19 }}, (_, i) => m.suggestGrids(i + 2, {json.dumps(dict(FIG, sharex=share, sharey=share))}, {json.dumps(three)}));")
    for n, grids in enumerate(got, 2):
        uses = [g["use"] for g in grids]
        page, slide = (12, 6) if three else (20, 12)                # more than that cannot be read there
        assert ("a full page" in uses or n > page) and ("a slide" in uses or n > slide) and uses and len(set(uses)) == len(uses) <= 4, n
        for g in grids:
            w, h, least = PLACES[g["use"]]
            assert g["width_in"] <= w and g["height_in"] <= h and g["text"]["tick_size"] >= least, (n, g)
            assert g["text"]["label_size"] > g["text"]["tick_size"] and g["text"]["legend_size"] >= least
            assert g["rows"] * g["cols"] - n == g["empty"] >= 0 and (g["rows"] - 1) * g["cols"] < n and g["empty"] < g["cols"]
            assert f"{g['text']['tick_size']:g} pt" in g["numbers"]


def test_suggested_grids_use_the_page_well():
    shape = lambda n, use, **F: next(((g["rows"], g["cols"]) for g in suggest(n, **F) if g["use"] == use), None)
    assert shape(6, "a full page") == (3, 2) and shape(6, "a slide") == (2, 3) and shape(6, "half a page") == (2, 3)
    assert shape(2, "half a page") == (1, 2) and shape(4, "a full page") == (2, 2)
    assert max(g["text"]["tick_size"] for g in suggest(2)) > max(g["text"]["tick_size"] for g in suggest(20))      # fewer panels, larger text


def test_suggested_3d_panels_have_room_for_the_plot_between_their_labels():
    """Two on half a page were 2.2 in wide with text of 10 pt: the labels left a dot of the plot"""
    for n in range(2, 13):
        for g in suggest(n, True):
            t = g["text"]
            labels = 2 * (3.75 * min(t["tick_size"], 12) + 1.8 * 0.8 * t["label_size"]) + 5 * t["tick_size"] + 12      # both sides and the colour bar
            assert g["width_in"] / g["cols"] * 72 - labels >= 8 * t["tick_size"], (n, g)


def test_too_many_panels_for_a_page_get_a_larger_sheet():
    grids = suggest(60)
    assert [g["use"] for g in grids] == ["a large sheet"] and grids[0]["rows"] * grids[0]["cols"] >= 60 and grids[0]["text"]["tick_size"] >= 7
    assert suggest(1) == []


def test_a_suggested_grid_sets_the_text_sizes_of_both_views():
    lay = {"runs": {}, "figure": dict(FIG, rows=1, cols=3, width_in=20, height_in=5, legend={"mode": "figure", "fontsize": 14, "ncol": 2},
                                      plotly={"spikes": True, "text": {"font_size": 30}, "axes3d": {"tick_size": 30, "title_size": 9, "tick_gap": 5, "len_x": 2}, "axes2d": {"tick_size": 8}}),
           "panels": [{"row": 0, "col": c, "series": [{}], "view": "2d", "k": c} for c in range(3)]}
    r = js("layout.js", f"const L = {json.dumps(lay)}; const g = m.suggestGrids(3, L.figure)[0]; return {{ g, out: m.applyGrid(L, g), same: JSON.stringify(L) }};")
    F, T = r["out"]["figure"], r["g"]["text"]
    assert (F["tick_size"], F["label_size"], F["font_size"]) == (T["tick_size"], T["label_size"], T["font_size"])
    assert F["legend"] == {"mode": "figure", "fontsize": T["legend_size"], "ncol": 2}
    assert not F["plotly"].get("text") and F["plotly"]["spikes"] is True                # Plotly follows again
    assert F["plotly"]["axes3d"] == {"tick_size": None, "title_size": None, "tick_gap": 5, "len_x": 2} and F["plotly"]["axes2d"]["tick_size"] is None
    assert (F["rows"], F["cols"], F["width_in"], F["height_in"]) == tuple(r["g"][k] for k in ("rows", "cols", "width_in", "height_in"))
    assert [(p["row"], p["col"], p["k"]) for p in r["out"]["panels"]] == [(k // F["cols"], k % F["cols"], k) for k in range(3)]
    assert json.loads(r["same"]) == lay                                                 # a new layout: undo needs the old one


# ------------------------------------------------------------------ what the page does with these settings
def test_a_change_of_the_turning_does_not_ask_for_a_new_figure():
    lay = {"figure": {"rows": 1}, "panels": [{"row": 0, "col": 0, "channel": {"note": False, "spin": {"on": True, "seconds": 9}}}, {"row": 0, "col": 1}]}
    r = js("layout.js", f"const L = {json.dumps(lay)}; return {{ out: m.withoutSpin(L), same: L }};")
    assert r["out"] == {"figure": {"rows": 1}, "panels": [{"row": 0, "col": 0, "channel": {"note": False}}, {"row": 0, "col": 1}]}
    assert r["same"] == lay


def test_the_turning_panels_are_the_3d_ones_on_screen_with_turn_on():
    on, off = {"on": True, "seconds": 9}, {"on": False, "seconds": 9}
    lay = {"panels": [{"row": 0, "col": 0, "channel": {"spin": on}}, {"row": 0, "col": 1, "channel": {"spin": off}}, {"row": 1, "col": 0, "channel": {"spin": on}}, {"row": 1, "col": 1}]}
    drawn = [{"row": 0, "col": 0, "scene": "scene"}, {"row": 0, "col": 1, "scene": "scene2"}, {"row": 1, "col": 0, "scene": None}, {"row": 1, "col": 1, "scene": "scene3"}]
    assert js("layout.js", f"return m.turningPanels({json.dumps(lay)}, {json.dumps(drawn)});") == [["scene", on]]


@pytest.mark.skipif(not (SRC.parent / "node_modules" / "react").is_dir(), reason="the packages of the page are not installed")
def test_the_size_of_a_3d_view_in_percent():
    from azplot.plotly_fig import CAMERAS
    r = js("view3d.js", f"""const usual = {json.dumps(CAMERAS["default"])}; const half = m.cameraAtSize(usual, 50);
      return {{ usual: m.sizeOf(usual), half, says: m.sizeOf(half), angles: [m.anglesOf(usual), m.anglesOf(half)], least: m.sizeOf(m.cameraAtSize(usual, 1)) }};""")
    assert r["usual"] == 100 and r["says"] == 50 and r["least"] >= 10
    assert r["half"]["center"] == CAMERAS["default"]["center"]
    assert [r["angles"][1][k] for k in ("around", "height")] == [r["angles"][0][k] for k in ("around", "height")]


# ------------------------------------------------------------------ the fits of several runs on the same data (layout.js)
RUNS = """
const meta = %s; const names = { A: "run A", B: "run B", C: "run C" };
const key = (file, angle = 90) => ({ file, exit: 2, entrance: 1, angle, occurrence: 0 });
const ser = (run, kind, segment, k, more = {}) => m.newSeries(meta, { run, kind, segment, segment_key: k, ...more });
const pair = (run, n, k, c = "#E69F00", f = "#000000") => [ser(run, "data", n, k, { label: "Munch " + n, color: c }), ser(run, "fit", n, k, { label: "R-matrix fit", color: f })];
const grid = (...series) => ({ runs: {}, figure: { rows: 1, cols: series.length, width_in: 12, legend: { mode: "panel", fontsize: 10, ncol: 1 } }, panels: series.map((s, c) => ({ row: 0, col: c, series: s })) });
const L = grid(pair("A", 1, key("a.dat")), pair("A", 2, key("b.dat")), pair("A", 3, key("c.dat")));
// run B has a (the same) and b (at another angle), run C the same as B; C and B agree with each other
const ids = m.dataSets(L).map(m.setId), B1 = { segment: 7, segment_key: key("a.dat"), same: true }, B2 = { segment: 8, segment_key: key("b.dat", 85), same: false, why: "85° in its deck, not 90°" };
const found = { B: { [ids[0]]: B1, [ids[1]]: B2, [ids[2]]: null }, C: { [ids[0]]: B1, [ids[1]]: B2, [ids[2]]: null } };
for (const [x, y] of [["B", "C"], ["C", "B"]]) for (const t of [B1, B2]) found[x][m.setId({ run: y, ...t })] = { ...t, same: true };
const kinds = (l, run) => l.panels.map((p) => p.series.filter((s) => s.run === run).map((s) => s.kind + (s.mfc === "none" ? "*" : "")).join(" "));
""" % json.dumps(dict(markers=["o", "s", "^"], palette=["#000000", "#E69F00", "#56B4E9", "#009E73", "#0072B2", "#D55E00", "#CC79A7", "#F0E442"], defaults=dict(series=dict(
    run=None, kind="data", segment=None, segment_key=None, test=None, label=None, color=None, marker="o", ms=5, mec="black", mfc=None, ls="-", lw=2.0, in_legend=True))))


def test_the_fit_of_another_run_comes_into_every_panel_with_its_data():
    r = js("layout.js", RUNS + "const N = m.addRunFits(meta, L, 'B', found, names); return { kinds: kinds(N, 'B'), one: N.panels[0].series, two: N.panels[1].series, old: L, L0: JSON.stringify(L) };")
    assert r["kinds"] == ["fit", "fit data*", ""]                                   # hollow points where its data are others
    data, a, b = r["one"]
    assert (data["run"], a["run"], b["run"]) == ("A", "A", "B") and b["segment"] == 7 and b["segment_key"]["file"] == "a.dat"
    assert (a["label"], b["label"]) == ("run A", "run B") and data["label"] == "Munch 1"
    assert (a["color"], a["ls"]) == ("#000000", "-") and b["color"] not in ("#000000", "#E69F00") and b["ls"] == "--"
    fit, hollow = r["two"][2:]
    assert hollow["mfc"] == "none" and hollow["color"] == hollow["mec"] == fit["color"] == b["color"] and hollow["segment"] == 8 and "run B" in hollow["label"]


def test_taking_a_run_away_again_gives_the_figure_from_before():
    r = js("layout.js", RUNS + """const add = (l, run) => m.addRunFits(meta, l, run, found, names), off = (l, run) => m.removeRunFits(meta, l, run, found, names);
      return { L, one: off(add(L, 'B'), 'B'), two: off(off(add(add(L, 'B'), 'C'), 'C'), 'B'), twice: add(add(L, 'B'), 'B'), once: add(L, 'B') };""")
    assert r["one"] == r["two"] == r["L"] and r["twice"] == r["once"]


def test_the_points_stay_when_the_fit_of_their_run_goes():
    r = js("layout.js", RUNS + "const N = m.removeRunFits(meta, m.addRunFits(meta, L, 'B', found, names), 'A', found, names); return { kinds: kinds(N, 'A'), back: kinds(m.addRunFits(meta, N, 'A', found, names), 'A'), b: N.panels[0].series[1].label };")
    assert r["kinds"] == ["data"] * 3 and r["back"] == ["data fit"] * 3


def test_two_runs_that_agree_with_each_other_share_their_points():
    r = js("layout.js", RUNS + """const N = ['B', 'C'].reduce((l, run) => m.addRunFits(meta, l, run, found, names), L), M = m.removeRunFits(meta, N, 'B', found, names);
      return { b: kinds(N, 'B'), c: kinds(N, 'C'), looks: m.runFits(N).map((f) => [f.color, f.ls]), after: [kinds(M, 'B'), kinds(M, 'C')], c1: M.panels[1].series.filter((s) => s.run === 'C') };""")
    assert r["b"][1] == "fit data*" and r["c"] == ["fit", "fit", ""]
    assert len({c for c, _ in r["looks"]}) == 3 == len({s for _, s in r["looks"]})
    assert r["after"] == [["", "", ""], ["fit", "fit data*", ""]]                    # the points come back with the run that still needs them
    assert r["c1"][0]["color"] == r["c1"][1]["color"]


def test_the_list_of_runs_in_a_figure_and_one_look_for_all_panels():
    r = js("layout.js", RUNS + """const N = m.addRunFits(meta, L, 'B', found, names), S = m.styleRunFits(N, 'B', { color: '#D55E00', ls: ':', lw: 3, label: 'free energies' });
      return { runs: m.runFits(N), S, back: m.addRunFits(meta, m.removeRunFits(meta, S, 'A', found, names), 'A', found, names).panels[0].series.map((s) => s.label) };""")
    assert [(f["run"], f["panels"], f["label"]) for f in r["runs"]] == [("A", 3, "run A"), ("B", 2, "run B")]
    b = [s for p in r["S"]["panels"] for s in p["series"] if s["run"] == "B"]
    assert all(s["color"] == "#D55E00" for s in b) and [s["mec"] for s in b if s["kind"] == "data"] == ["#D55E00"]
    assert [(s["ls"], s["lw"], s["label"]) for s in b if s["kind"] == "fit"] == [(":", 3, "free energies")] * 2
    assert "free energies" in [s["label"] for s in b if s["kind"] == "data"][0]
    assert "free energies" in r["back"]                                             # a typed name stays


def test_a_panel_with_several_data_sets_keeps_a_colour_for_each():
    r = js("layout.js", RUNS + """const P = grid([...pair("A", 1, key("a.dat"), "#E69F00", "#E69F00"), ...pair("A", 2, key("b.dat"), "#56B4E9", "#56B4E9")]);
      const N = m.addRunFits(meta, P, 'B', found, names), S = m.styleRunFits(N, 'B', { color: '#D55E00', ls: ':' });
      return { b: N.panels[0].series.filter((s) => s.run === 'B'), s: S.panels[0].series.filter((s) => s.run === 'B'), look: m.runFits(N)[1] };""")
    fits = [s for s in r["b"] if s["kind"] == "fit"]
    assert [(s["color"], s["ls"], s["in_legend"]) for s in fits] == [("#E69F00", "--", True), ("#56B4E9", "--", False)]
    assert [(s["color"], s["in_legend"]) for s in r["b"] if s["kind"] == "data"] == [("#56B4E9", True)]       # hollow points are always explained
    assert [(s["color"], s["ls"]) for s in r["s"] if s["kind"] == "fit"] == [("#E69F00", ":"), ("#56B4E9", ":")] and r["look"]["color"] is None


def test_a_typed_name_is_not_replaced_by_the_name_of_the_run():
    r = js("layout.js", RUNS + """const T = m.styleRunFits(L, 'A', { label: 'my best fit' }), N = m.addRunFits(meta, T, 'B', found, names);
      return [m.runFits(N).map((f) => f.label), m.runFits(m.removeRunFits(meta, N, 'B', found, names)).map((f) => f.label)];""")
    assert r == [["my best fit", "run B"], ["my best fit"]]


def test_only_the_new_panels_of_a_filled_grid_get_the_other_runs():
    r = js("layout.js", RUNS + "return kinds(m.addRunFits(meta, L, 'B', found, names, (p) => p.col === 0), 'B');")
    assert r == ["fit", "", ""]


def test_a_filled_grid_of_several_runs_gets_one_legend():
    r = js("layout.js", RUNS + """const all = () => true, who = (s) => (s.segment === 1 ? 'Mayer (1998)' : s.segment === 2 ? 'Munch (2020)' : null);
      const N = m.addRunFits(meta, L, 'B', found, names), one = m.oneLegend(meta, N, all), out = { one: one.figure.legend, labels: one.panels[0].series.map((s) => s.label), hollow: one.panels[1].series[3].label };
      out.wide = m.oneLegend(meta, { ...N, figure: { ...N.figure, width_in: 3 } }, all).figure.legend.ncol;
      out.none = m.oneLegend(meta, { ...N, figure: { ...N.figure, legend: { mode: "none" } } }, all).figure.legend;
      const data = (l) => l.panels.map((p) => p.series.filter((s) => s.kind === "data").map((s) => [s.mfc === "none" ? "" : s.label, s.marker]));
      out.same = data(m.oneLegend(meta, N, all, () => "Munch (2020)")); out.two = data(m.oneLegend(meta, N, all, who)); return out;""")
    assert r["one"]["mode"] == "figure" and r["one"]["ncol"] == 4 and r["wide"] == 1 and r["none"] == {"mode": "none"}
    assert r["labels"] == ["data", "run A", "run B"] and "run B" in r["hollow"]
    # the authors, where they are known; other authors get another marker, and hollow points the marker of theirs
    assert r["same"] == [[["Munch (2020)", "o"]], [["Munch (2020)", "o"], ["", "o"]], [["Munch (2020)", "o"]]]
    assert r["two"] == [[["Mayer (1998)", "o"]], [["Munch (2020)", "s"], ["", "s"]], [["data", "^"]]]


def test_how_many_panels_a_run_can_join_and_where_its_points_are_others():
    r = js("layout.js", RUNS + "return [m.panelsFor(L, 'B', found), m.panelsFor(L, 'A', found), m.panelsFor(L, 'X', found), m.panelsFor(m.addRunFits(meta, L, 'B', found, names), 'B', found)];")
    assert [(x["n"], x["of"]) for x in r] == [(2, 3), (3, 3), (0, 3), (2, 3)]
    assert r[0]["other"] == r[3]["other"] == [{"row": 0, "col": 1, "why": "85° in its deck, not 90°"}] and r[1]["other"] == []


def test_a_run_with_the_same_points_is_not_said_to_have_others_because_of_a_third_run():
    r = js("layout.js", RUNS + """names.D = "run D"; found.D = Object.fromEntries(ids.map((id, i) => [id, { segment: i + 1, segment_key: L.panels[i].series[0].segment_key, same: true }]));
      found.D[m.setId({ run: 'B', ...B2 })] = { ...found.D[ids[1]], same: false, why: "90° in its deck, not 85°" };
      const N = ['B', 'D'].reduce((l, run) => m.addRunFits(meta, l, run, found, names), L); return { d: m.panelsFor(N, 'D', found), b: m.panelsFor(N, 'B', found), kinds: kinds(N, 'D') };""")
    assert r["d"] == {"n": 3, "of": 3, "other": []} and len(r["b"]["other"]) == 1 and r["kinds"] == ["fit"] * 3


# ------------------------------------------------------------------ the files of the Plotly view (plotlyFiles.js)
def test_the_legend_file_has_every_named_series_once():
    f = {"data": [{"type": "scatter", "name": "data", "showlegend": True, "legend": "legend", "x": [1, 2], "y": [3, 4], "marker": {"color": "red"}},
                  {"type": "scatter", "name": "fit", "showlegend": True, "legend": "legend2", "x": [1], "y": [1], "visible": "legendonly"},
                  {"type": "scatter3d", "name": "data", "showlegend": True, "x": [1], "y": [1], "z": [1]},
                  {"type": "scatter3d", "name": "θ 90°", "showlegend": True, "x": [1], "y": [1], "z": [1]},
                  {"type": "scatter", "name": "band", "showlegend": False}, {"type": "scatter", "showlegend": True}],
         "layout": {"width": 600, "height": 400, "font": {"size": 14}, "legend": {"x": 0.5, "y": -0.1, "xanchor": "center", "orientation": "h", "font": {"size": 11}},
                    "xaxis": {"title": "E"}, "annotations": [{}]}}
    g = js("plotlyFiles.js", f"return m.legendFigure({json.dumps(f)}, {{}})")
    assert [t["name"] for t in g["data"]] == ["data", "fit", "θ 90°"] and g["data"][0]["marker"] == {"color": "red"}
    assert all(t["x"] == [None] and t["y"] == [None] and t["legend"] == "legend" and t["visible"] is True for t in g["data"])
    assert "z" not in g["data"][0] and g["data"][2]["z"] == [None]
    L = g["layout"]["legend"]
    assert (L["x"], L["y"], L["xanchor"], L["orientation"], L["font"]) == (0, 1, "left", "v", {"size": 11})
    assert "annotations" not in g["layout"] and "xaxis" not in g["layout"] and g["layout"]["showlegend"] is True
    assert js("plotlyFiles.js", f"return m.legendFigure({json.dumps({**f, 'data': f['data'][4:]})}, {{}})") is None


def test_the_legend_file_has_the_columns_of_the_figure():
    """Plotly has no column count: a row holds as many entries of one width as fit"""
    f = {"data": [{"type": "scatter", "name": n, "showlegend": True} for n in "abcde"], "layout": {"width": 600, "legend": {}}}
    for n in (2, 3):
        g = js("plotlyFiles.js", f"return m.legendFigure({json.dumps(f)}, {{ columns: {n}, entry: 140 }})")["layout"]
        L, room = g["legend"], g["width"] - g["margin"]["l"] - g["margin"]["r"]
        assert L["orientation"] == "h" and L["entrywidthmode"] == "pixels" and L["entrywidth"] == 100      # 40 px of it are the sign
        assert n * 145 + 20 < room < (n + 1) * 145 - 20


def test_signs_that_the_font_of_the_pdf_lacks_get_another_font():
    has = "(ch) => (/[\\u2700-\\u27ff]/.test(ch) ? 1 : ch === '中' ? -1 : 0)"
    got = lambda s: js("plotlyFiles.js", f"return m.pieces({json.dumps(s)}, {has})")
    assert got("  dσ/dΩ (mb/sr) ") == [{"text": "dσ/dΩ (mb/sr)", "at": 2, "font": 0}]
    assert got("❚❚") == [{"text": "❚❚", "at": 0, "font": 1}]
    assert got("a ❚ b") == [{"text": "a", "at": 0, "font": 0}, {"text": "❚", "at": 2, "font": 1}, {"text": "b", "at": 4, "font": 0}]
    assert got("\u200b") == [] and got(" ") == [] and got("\u200bx") == [{"text": "x", "at": 1, "font": 0}]
    assert got("x中") == [{"text": "x", "at": 0, "font": 0}, {"text": "中", "at": 1, "font": -1}]


def test_the_page_asks_for_the_fonts_that_the_server_gives():
    import server
    from azplot import plotly_fig
    family, files = js("plotlyFiles.js", "return [m.FAMILY, m.FACES.map((f) => f[0])]")
    assert sorted(files) == sorted(server.PDF_FONTS) and plotly_fig.FONT.split(",")[0] == family


def test_the_warnings_of_a_download_reach_the_page():
    out = js("api.js", """globalThis.window = { location: { href: "http://x/" } };
      const answer = (h) => { globalThis.fetch = async () => new Response("x", { headers: h }); return m.postBlob("/api/export", {}); };
      const a = await answer({ "X-Warnings": encodeURIComponent(JSON.stringify(["no σ"])), "Content-Disposition": 'attachment; filename="g.zip"' }), b = await answer({});
      return [a.warnings, a.filename, b.warnings];""")
    assert out == [["no σ"], "g.zip", []]


def test_an_old_server_is_named_when_the_pdf_asks_for_its_fonts():
    """A server without /api/fonts answers it with the page itself, and status 200"""
    out = js("api.js", """globalThis.window = { location: { href: "http://x/" } };
      const ask = async (type) => { globalThis.fetch = async () => new Response("abc", { headers: { "Content-Type": type } });
        try { return (await m.getBuffer("/api/fonts/a.ttf")).byteLength; } catch (e) { return e.oldServer; } };
      return [await ask("font/ttf"), await ask("text/html; charset=utf-8")];""")
    assert out == [3, True]


# ------------------------------------------------------------------ what the About tab says (about.js)
ROOT = SRC.parent.parent
TEXTS = {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]}


def test_the_links_of_the_about_tab_are_those_of_the_documents():
    links = js("about.js", "return m.LINKS")
    assert {"azure2", "azure2_docs", "azure2_code", "paper", "code", "report", "propose", "guide"} == set(links)
    everything = "\n".join(TEXTS.values())
    for name, url in links.items():
        assert url.startswith("https://"), name
        page, _, part = url.partition("#")
        if "/blob/main/" in page:                        # a file of this repository: it is there, and has this heading
            text = TEXTS[page.split("/blob/main/")[1]]
            assert part in [re.sub(r"[^\w -]", "", h.lower()).strip().replace(" ", "-") for h in re.findall(r"^#+ (.*)", text, re.M)], url
        else:
            assert re.search(re.escape(url) + r"(?![\w/])", everything), f"{name}: {url} is in no document"


def test_about_is_the_first_tab_and_the_one_a_new_browser_opens():
    tabs, opened = js("tabs.js", 'return [m.TABS, ["figure", "about", "gone", null, 3, "toString"].map(m.known)]')
    assert [k for k, _ in tabs] == ["about", "runs", "figure", "results", "spectrum", "mcmc", "latex"]
    assert [name for _, name in tabs] == ["About", "Runs", "Figure", "Results", "Spectrum", "MCMC", "LaTeX"]
    assert opened == ["figure", "about", "about", "about", "about", "about"], "a tab that was saved stays; anything else is the first tab"


def test_the_about_tab_has_a_window_for_every_other_tab_in_their_order():
    windows, tabs = js("about.js", 'return [m.WINDOWS, (await import(new URL("tabs.js", %s))).TABS]' % json.dumps((SRC / "about.js").as_uri()))
    assert [w["tab"] for w in windows] == [k for k, _ in tabs if k != "about"]
    for w in windows:
        assert re.fullmatch(r"[A-Z][^—]{20,105}\.", w["does"]), w["does"]


def test_the_steps_to_a_first_figure_are_those_of_the_readme():
    """Also the words in bold, which are those on the page of the app"""
    listed = re.findall(r"^\d\. (.*)$", TEXTS["README.md"].split("### Make your first figure")[1].split("\n## ")[0], re.M)
    assert len(listed) == 4 and js("about.js", "return m.STEPS") == listed


def test_the_button_of_the_about_tab_says_what_there_is_to_open():
    say = js("about.js", """const n = (k) => Array(k).fill({});
      return [m.begin(n(0), true), m.begin(n(1), true), m.begin(n(10), true), m.begin(n(0), false)];""")
    assert say == ["Add your first run", "Open your run", "Open your 10 runs", "Open Runs"], "the last: the list has not been read yet"


def test_the_citation_of_the_about_tab_is_that_of_the_readme():
    bib, links = js("about.js", "return [m.BIBTEX, m.LINKS]")
    entry = dict(re.findall(r"^  (\w+) = \{(.*)\},?$", bib, re.M))
    cited = re.search(r"R\. E\. Azuma \*et al\.\*, (Phys\. Rev\. C) \*\*(\d+)\*\*, (\d+) \((\d+)\), \[doi:(\S+)\]", TEXTS["README.md"]).groups()
    assert (entry["journal"], entry["volume"], entry["pages"], entry["year"], entry["doi"]) == cited and links["paper"] == "https://doi.org/" + cited[4]
    assert entry["author"].startswith("Azuma, R. E. and Uberseder, E.") and entry["author"].count(" and ") == 10
    assert bib.count("{") == bib.count("}") and bib.isascii()


CFF = """cff-version: 1.2.0
message: "If you use this app, please cite it: it helps."
title: "AZURE2 Plotter"
version: 1.2.3
date-released: 2027-01-31      # the day of the release
license: GPL-3.0-only
repository-code: "https://github.com/x/some_app"
authors:
  - name: "Zoë Müller-Façon"
  - family-names: Ångström
    given-names: "José María"      # as in the paper
    orcid: "https://orcid.org/0000-0000-0000-0000"
"""


def test_the_app_is_cited_as_its_citation_file_says():
    got, doi, one = js("about.js", f"return [m.citation({json.dumps(CFF)}), m.citation({json.dumps(CFF + 'doi: 10.5281/zenodo.123' + chr(10))}), m.citation({json.dumps(CFF.split('  - family')[0])})]")
    assert (got["title"], got["version"], got["year"], got["url"], got["authors"]) == ("AZURE2 Plotter", "1.2.3", "2027", "https://github.com/x/some_app", "Zoë Müller-Façon and José María Ångström")
    assert got["bibtex"] == r"""@misc{AZURE2Plotter,
  author = {Zo{\"e} M{\"u}ller-Fa{\c c}on and {\AA}ngstr{\"o}m, Jos{\'e} Mar{\'\i}a},
  title = {{AZURE2 Plotter}},
  year = {2027},
  note = {Version 1.2.3},
  howpublished = {\url{https://github.com/x/some_app}}
}
"""
    assert doi["url"] == "https://doi.org/10.5281/zenodo.123" and "  doi = {10.5281/zenodo.123}\n" in doi["bibtex"] and "some_app" not in doi["bibtex"]
    assert one["authors"] == "Zoë Müller-Façon"


def test_the_citation_file_is_that_of_this_version():
    """The About tab takes the author from it, so that a name stands in one place only"""
    text = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    got, links = js("about.js", f"return [m.citation({json.dumps(text)}), m.LINKS]")
    assert got["title"] == "AZURE2 Plotter" and got["authors"] and got["bibtex"].isascii() and got["bibtex"].count("{") == got["bibtex"].count("}")
    assert got["version"] == json.loads((SRC.parent / "package.json").read_text(encoding="utf-8"))["version"] and re.fullmatch(r"20\d\d", got["year"])
    assert re.fullmatch(r"https://doi\.org/10\.5281/zenodo\.\d+", got["url"]) and f"]({got['url']})" in TEXTS["README.md"], "the DOI of the file, of About and of the README is one"
    page = (SRC / "AboutTab.jsx").read_text(encoding="utf-8")
    assert "CITATION.cff?raw" in page and "Cite the app" in page and "Cite AZURE2" in page


def test_the_about_tab_says_what_is_true_of_this_copy():
    page = (SRC / "AboutTab.jsx").read_text(encoding="utf-8") + (SRC / "about.js").read_text(encoding="utf-8")
    licence = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "GNU GENERAL PUBLIC LICENSE" in licence and "Version 3" in licence and "GNU General Public License, version 3" in re.sub(r"\s+", " ", page)
    assert "—" not in page and not re.search(r"/home/|/Users/|[\w.]+@\w+\.\w", page)
    needs = {re.split(r"[=<>#\s]", line)[0] for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines() if line and line[0] != "#"}
    assert {"matplotlib", "plotly", "arviz-stats", "scipy", "fastapi"} <= needs                   # "Built with"
    # "never runs AZURE2": the one program that the server starts is pdflatex
    starts = [f.name for f in [*ROOT.glob("*_api.py"), ROOT / "server.py", *(ROOT / "azplot").glob("*.py")] if re.search(r"subprocess|os\.system|Popen", f.read_text(encoding="utf-8"))]
    assert starts == ["latex.py"] and 'which("pdflatex")' in (ROOT / "azplot" / "latex.py").read_text(encoding="utf-8")


def test_the_example_of_the_about_tab_is_what_the_app_makes_of_that_file(tmp_path, monkeypatch):
    """The lines are in the format of parameters.out, and the numbers beside them are those of the Results tab: to three figures, marked above 1"""
    from azplot import physics
    from azplot import run as run_module
    from tests.test_any_system import PAIRS
    rows, kev = js("about.js", "return m.EXAMPLE"), 1e3
    monkeypatch.setattr(run_module, "CACHE_DIR", str(tmp_path / "cache"))
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "parameters.out").write_text("\n".join(r["line"] for r in rows) + "\n", encoding="utf-8")
    deck = tmp_path / "fit.azr"
    spins = [(1.5, -1, 11.74), (2.5, 1, 12.13)]
    deck.write_text("\n".join(["<config>", "true", "out/", "checks/", "none", "</config>", "<levels>",
                               *[f"{J} {pi} {E} 1 1 {n} 1 2 {k} 1 0 0.1 {PAIRS[n]}" for k, (J, pi, E) in enumerate(spins, 1) for n in PAIRS],
                               "</levels>", "<segmentsData>", "</segmentsData>", "<segmentsTest>", "</segmentsTest>", ""]), encoding="utf-8")
    r = run_module.Run(str(tmp_path / "out"), str(deck))
    levels = r.wigner_rows()
    assert [(lv["J"], lv["pi"], lv["E"], len(lv["channels"])) for lv in levels] == [(*s, 3) for s in spins]
    three = lambda v: f"{v:#.3g}".rstrip(".")
    want = []
    for lv in levels:
        factors = [c["theta2_obs"] for c in lv["channels"]]
        want += [(None, None, False)] + [(None, three(f), f > 1) for f in factors] + [(f"{sum(c['width'] for c in lv['channels']) * kev:.1f} keV", three(sum(factors)), sum(factors) > 1)]
        # the amplitudes belong to the widths: AZURE2 would write these widths for them
        made = physics.observed([physics.level_factor(c["l"], c["E_channel"], p.m1, p.m2, p.z1 * p.z2, p.radius) for c in lv["channels"] for p in [r.deck.pairs[c["R"]]]],
                                [c["g_int"] for c in lv["channels"]])[0]
        assert made / 1e6 == pytest.approx([c["width"] for c in lv["channels"]], rel=1e-4)
    assert [(x.get("total"), x.get("factor"), x.get("above", False)) for x in rows] == want
    assert any(x.get("above") for x in rows)


def test_a_narrow_window_can_leave_out_the_end_of_the_lines_of_the_example():
    cut = js("about.js", "return m.EXAMPLE.map((r) => [r.line, m.parts(r.line)])")
    for line, got in cut:
        assert "".join(got) == line and len(got) == (3 if "g_int" in line else 1)
        assert len(got) == 1 or (got[0].endswith("keV") and got[1].split()[0] == "g_int" and got[2].split()[0] == "g_ext")


# ------------------------------------------------------------------ the reaction behind the About tab (reaction.js)
# Lengths are in radii of a disc, from the centre of the rays, y downwards and z to the reader. The exits in their order, as (red, yellow) of each piece.
EXITS = [[(1, 0), (6, 6)], [(2, 2), (5, 4)], [(7, 6)], [(0, 1), (7, 5)], [(1, 0), (2, 2), (2, 2), (2, 2)]]


@pytest.fixture(scope="module")
def reaction():
    """Two times all exits, 30 pictures in a second"""
    r = js("reaction.js", """const n = Math.round(10 * m.TIMES.end * 30);
      return { times: m.TIMES, kinds: m.KINDS, still: m.frame(m.STILL), frames: Array.from({ length: n }, (_, i) => m.frame(i / 30)) };""")
    r["at"] = lambda turn, t: r["frames"][round((turn * r["times"]["end"] + t) * 30)]
    return r


TOUCH = 2.45      # balls whose centres are closer than this lie side by side in one nucleus


def apart(p, q):
    return math.dist((p["x"], p["y"], p["z"]), (q["x"], q["y"], q["z"]))


def pieces(kinds, f):
    """The groups of discs that touch each other, as sorted (red, yellow)"""
    left, out = set(range(len(kinds))), []
    while left:
        group, new = set(), {left.pop()}
        while new:
            group |= new
            new = {j for j in left if any(apart(f["discs"][i], f["discs"][j]) < TOUCH for i in new)}
            left -= new
        out.append((sum(kinds[i] == "red" for i in group), sum(kinds[i] == "yellow" for i in group)))
    return sorted(out)


def test_two_nuclei_meet_and_become_one(reaction):
    meet, breakup = reaction["times"]["meet"], reaction["times"]["breakup"]
    for turn in range(5):
        assert pieces(reaction["kinds"], reaction["at"](turn, 1)) == [(2, 2), (5, 4)]
        assert pieces(reaction["kinds"], reaction["at"](turn, (meet + breakup) / 2)) == [(7, 6)]


def test_each_round_shows_another_exit_and_no_disc_is_lost(reaction):
    late = reaction["times"]["end"] - 1.5
    seen = [pieces(reaction["kinds"], reaction["at"](turn, late)) for turn in range(10)]
    assert seen == [sorted(e) for e in EXITS] * 2
    assert all(tuple(map(sum, zip(*e))) == (7, 6) for e in seen)


def test_no_ball_ever_enters_another(reaction):
    """Two balls of radius 1 touch when their centres are 2 apart"""
    for i, f in enumerate(reaction["frames"]):
        near = min(apart(p, q) for k, p in enumerate(f["discs"]) for q in f["discs"][:k])
        assert near >= 1.99, (divmod(i / 30, reaction["times"]["end"]), near)


def test_no_disc_jumps_from_behind_another_one_to_the_front(reaction):
    """What balls that go through each other look like: of two discs that overlap in the picture, the other one is suddenly on top"""
    over = lambda p, q: math.dist((p["x"], p["y"]), (q["x"], q["y"])) < 1.95
    for i, (a, b) in enumerate(zip(reaction["frames"], reaction["frames"][1:])):
        if a["shown"] and b["shown"]:
            for k in range(13):
                for m in range(k):
                    p, q, r, s = a["discs"][k], a["discs"][m], b["discs"][k], b["discs"][m]
                    assert not (over(p, q) and over(r, s)) or (p["z"] > q["z"]) == (r["z"] > s["z"]), divmod(i / 30, reaction["times"]["end"])


def test_the_rays_come_when_two_nuclei_become_one_and_go_when_it_breaks_up(reaction):
    end, breakup = round(reaction["times"]["end"] * 30), reaction["times"]["breakup"]
    for turn in range(5):
        fs = reaction["frames"][turn * end: (turn + 1) * end]
        lit = [i for i, f in enumerate(fs) if f["rays"]]
        assert lit == list(range(lit[0], lit[-1] + 1)), "once in a round, without a gap"
        assert all(pieces(reaction["kinds"], fs[i]) == [(7, 6)] for i in lit), "never without a compound nucleus"
        first = next(i for i, f in enumerate(fs) if pieces(reaction["kinds"], f) == [(7, 6)])
        assert 15 <= lit[0] - first <= 27, "not at the first touch, but well within a second of it"
        assert abs(lit[-1] / 30 - breakup) < 0.1


def outline(f):
    """How far the middle of the picture of all discs is from the centre of the rays, at most in any direction, and how long it is for its width"""
    off, long = 0, []
    for a in range(0, 180, 5):
        s = [d["x"] * math.cos(math.radians(a)) + d["y"] * math.sin(math.radians(a)) for d in f["discs"]]
        off = max(off, abs(max(s) + min(s)) / 2)
        long.append(max(s) - min(s) + 2)
    return off, max(long) / min(long)


def test_the_rays_leave_one_round_nucleus_from_its_middle(reaction):
    """At the first touch there are still two nuclei, and the centre of the rays lies inside the large one (user, 2026-12-28: "the rays dont align")"""
    end = round(reaction["times"]["end"] * 30)
    for turn in range(5):
        fs = reaction["frames"][turn * end: (turn + 1) * end]
        lit = next(i for i, f in enumerate(fs) if f["rays"])
        for f in fs[lit: lit + 23]:                              # while they open (.75 s in brutalist.css)
            off, long = outline(f)
            assert off < 0.5 and long < 1.35, (turn, lit / 30, off, long)      # at the touch: 0.5 and 1.8 to 2.1


def test_the_motion_is_smooth(reaction):
    """No stop before the two nuclei touch, no snap when they do, and no trembling (user, 2026-12-28: "quite clunky")"""
    got = js("reaction.js", """const h = 1 / 60, T = m.TIMES.end, a = [], v = [];
      for (let e = 0; e < m.EXITS.length; e++) {
        const at = (t) => m.frame(e * T + t).discs, small = (t) => at(t).slice(0, 4).reduce((s, p) => s + p.y / 4, 0);
        for (let t = 0.9; t < T - 1.2; t += h) { const [p, q, r] = [at(t - h), at(t), at(t + h)]; a.push(Math.max(...q.map((_, i) => Math.hypot(r[i].x - 2 * q[i].x + p[i].x, r[i].y - 2 * q[i].y + p[i].y))) / h / h); }
        const near = (d) => Math.min(...d.slice(0, 4).flatMap((p) => d.slice(4).map((q) => Math.hypot(p.x - q.x, p.y - q.y, p.z - q.z))));
        let touch = 0; while (near(at(touch)) > 2.25) touch += h;
        for (let t = 1; t < touch; t += h) v.push((small(t - h) - small(t)) / h);
      }
      a.sort((x, y) => x - y); return { worst: a.at(-1), usual: a[Math.floor(0.95 * a.length)], slowest: Math.min(...v) };""")
    assert got["worst"] < 120 and got["usual"] < 35, got          # radii of a disc per s²; before: 464 and 61
    assert got["slowest"] > 2, got                                # radii per s; before: 0.8


def test_each_piece_flies_its_own_way(reaction):
    """The directions in the list of exits are chosen so that nothing meets the headline"""
    exits = js("reaction.js", "return m.EXITS")
    off = lambda x, y, way: abs((math.degrees(math.atan2(y, x)) - way + 180) % 360 - 180)
    for turn, e in enumerate(exits):
        at = [(d["x"], d["y"], d["z"]) for d in reaction["at"](turn, reaction["times"]["end"] - 1.2)["discs"]]
        groups = []
        for i in range(13):
            near = [g for g in groups if any(math.dist(at[i], at[j]) < TOUCH for j in g)]
            groups = [g for g in groups if g not in near] + [[i, *(j for g in near for j in g)]]
        middle = sorted((len(g), *(sum(at[i][k] for i in g) / len(g) for k in (0, 1))) for g in groups)
        if "out" in e:
            assert middle[0][0] == sum(e["out"].values()) and off(*middle[0][1:], e["way"]) < 4, turn
        if "then" in e:
            three = middle[1:]
            x, y = (sum(m[k] for m in three) / 3 for k in (1, 2))
            assert len(three) == 3 and all(min(off(m[1] - x, m[2] - y, way) for m in three) < 4 for way in e["then"]), turn


def test_only_the_gamma_ray_is_a_wave_and_it_flies_away(reaction):
    breakup, end = reaction["times"]["breakup"], reaction["times"]["end"]
    waves = [[reaction["at"](turn, i / 30)["wave"] for i in range(int(end * 30))] for turn in range(5)]
    assert [any(w["shown"] for w in ws) for ws in waves] == [False, False, True, False, False]
    ws = waves[2]
    first = next(i for i, w in enumerate(ws) if w["shown"])
    assert first >= breakup * 30 - 1 and math.hypot(ws[first]["x"], ws[first]["y"]) < 0.6        # it comes from inside the nucleus
    far = [math.hypot(w["x"], w["y"]) for w in ws[first:]]
    assert far == sorted(far) and far[-1] > 30


def test_the_centre_of_mass_never_moves(reaction):
    """So the pieces fly apart back to back, light ones fast and heavy ones slowly"""
    for f in reaction["frames"]:
        assert abs(sum(d["x"] for d in f["discs"])) < 1e-6 and abs(sum(d["y"] for d in f["discs"])) < 1e-6


def test_nothing_jumps_while_it_is_seen(reaction):
    frames = reaction["frames"]
    for f in frames:
        assert len(f["discs"]) == 13 and 0 <= f["shown"] <= 1
        assert isinstance(f["rays"], bool)
        assert all(isinstance(v, (int, float)) for d in [*f["discs"], f["wave"]] for v in d.values() if not isinstance(v, bool))      # NaN arrives as null
    for a, b in zip(frames, frames[1:]):
        if a["shown"] and b["shown"]:
            assert max(math.dist((p["x"], p["y"]), (q["x"], q["y"])) for p, q in zip(a["discs"], b["discs"])) < 1
        assert abs(a["shown"] - b["shown"]) < 0.1
    for turn in range(10):
        assert reaction["at"](turn, 0)["shown"] == 0


# In radii of a disc from the centre, measured in the page at four widths of the window: the right end, the top and the bottom of the headline, and
# the top and the bottom of the open sky to the right of it
HEADLINE = {1920: (-7.01, -5.49, -1.41, -6.38, -0.56), 1700: (-7.85, -2.4, 2.46, -3.6, 3.6), 1366: (-6.09, -2.44, 1.34, -3.6, 3.6), 600: (-4.84, -1.71, 1.47, -3.93, 3.93)}


@pytest.mark.parametrize("width", HEADLINE)
def test_nothing_flies_behind_the_headline_or_is_cut_off(reaction, width):
    right, top, bottom, sky, floor = HEADLINE[width]
    canvas = -float(re.search(r"^\.reaction \{[^}]*left: calc\(var\(--fx\) - ([\d.]+)em\)", (SRC / "brutalist.css").read_text(encoding="utf-8"), re.M)[1])
    for i, f in enumerate(reaction["frames"][: round(5 * reaction["times"]["end"] * 30)]):
        for d in [*f["discs"], *([f["wave"]] if f["wave"]["shown"] else [])] if f["shown"] else []:
            when = (divmod(i / 30, reaction["times"]["end"]), d)
            assert not (d["x"] - 1 < right and top < d["y"] + 1 and d["y"] - 1 < bottom), when
            assert not (d["x"] - 1.1 < canvas and sky < d["y"] + 1.1 and d["y"] - 1.1 < floor), when


def test_the_still_picture_is_the_compound_nucleus(reaction):
    f = reaction["still"]
    assert pieces(reaction["kinds"], f) == [(7, 6)] and f["shown"] == 1 and not f["wave"]["shown"]
    assert max(math.hypot(d["x"], d["y"]) for d in f["discs"]) < 3 and f["rays"]


def test_all_four_discs_of_a_small_nucleus_can_be_seen(reaction):
    """None hides behind another one: 4 are few enough to count"""
    def groups(f):
        left = set(range(13))
        while left:
            group, new = set(), {left.pop()}
            while new:
                group |= new
                new = {j for j in left if any(apart(f["discs"][i], f["discs"][j]) < TOUCH for i in new)}
                left -= new
            yield [(f["discs"][i]["x"], f["discs"][i]["y"]) for i in group]
    seen = 0
    for turn in range(5):
        for t in [1, 2, 3, *(reaction["times"]["end"] - v for v in (1.5, 1, 0.5))]:
            for g in groups(reaction["at"](turn, t)):
                if len(g) == 4:
                    seen += 1
                    assert min(math.dist(p, q) for k, p in enumerate(g) for q in g[:k]) > 1.1, (turn, t)
    assert seen == 15 + 3 + 9


# ------------------------------------------------------------------ a click on the name of a row (rowClick.js)
def test_the_name_of_a_row_with_several_controls_does_nothing():
    """The row is a <label>, and the browser hands a click on a label to the first control in it"""
    got = js("rowClick.js", """
      const row = (n) => { const r = { querySelectorAll: () => Array(n) }; return r; };
      const click = (r, own) => { let stopped = false; m.rowClick({ currentTarget: r, target: { closest: () => own ?? r }, preventDefault: () => { stopped = true; } }); return stopped; };
      const many = row(3), one = row(1);
      return { name_of_many: click(many), name_of_one: click(one), a_button_of_many: click(many, {}), an_inner_label: click(many, {}) };""")
    assert got == dict(name_of_many=True, name_of_one=False, a_button_of_many=False, an_inner_label=False)


# ------------------------------------------------------------------ the channels of the LaTeX table of data sets (latexChoice.js)
def test_channels_chosen_for_one_run_are_not_those_of_another():
    got = js("latexChoice.js", """
      const all = ["a0", "a1", "p0"], other = ["p0", "n0", "d0"];
      const o = m.tickChannel({}, "A", all, "a0", false);
      return { o, here: m.chosenChannels(o, "A", all), there: m.chosenChannels(o, "B", other), old: m.chosenChannels({ channels: ["a1"] }, "A", all),
        back: m.tickChannel(o, "A", all, "a0", true), next: m.tickChannel(o, "B", other, "n0", false),
        none: m.chosenChannels(m.tickChannel({}, "A", ["a0"], "a0", false), "A", ["a0"]) };""")
    assert got["o"] == dict(channels=["a1", "p0"], channels_run="A") and got["here"] == ["a1", "p0"]
    assert got["there"] is None and got["old"] is None                     # null: every channel
    assert got["back"] == dict(channels=None, channels_run="A")
    assert got["next"] == dict(channels=["p0", "d0"], channels_run="B")
    assert got["none"] == []


def test_a_channel_that_the_run_no_longer_has_never_counts_as_ticked():
    """["old", "p0"] and two channels in the deck: as many names as channels, but not all of them"""
    got = js("latexChoice.js", """
      const o = { channels: ["old", "a0"], channels_run: "A" }, all = ["a0", "p0"];
      return { shown: m.chosenChannels(o, "A", all), all: m.tickChannel(o, "A", all, "p0", true).channels, gone: m.chosenChannels({ channels: ["old"], channels_run: "A" }, "A", all) };""")
    assert got == dict(shown=["a0"], all=None, gone=None)


# ------------------------------------------------------------------ a figure follows the output of its runs (layout.js)
def test_only_new_output_of_a_run_in_the_figure_counts():
    got = js("layout.js", """
      const lay = { runs: { a: { output_dir: "/x/out" }, old: { output_dir: "/y/out" } } };
      const runs = (a, b, y) => [{ id: "a", output_dir: "/x/out", status: { updated: a } }, { id: "b", output_dir: "/z/out", status: { updated: b } }, { id: "new", output_dir: "/y/out", status: { updated: y } }];
      const s = (...t) => m.outputStamp(lay, runs(...t));
      return { same: s(1, 2, 3) === s(1, 2, 3), other: s(1, 2, 3) === s(1, 9, 3), own: s(1, 2, 3) !== s(5, 2, 3), by_folder: s(1, 2, 3) !== s(1, 2, 4), none: m.outputStamp({ runs: {} }, runs(1, 2, 3)), early: m.outputStamp(lay, []) };""")
    assert got == dict(same=True, other=True, own=True, by_folder=True, none="", early="")


def test_a_running_fit_is_drawn_at_most_every_ten_seconds():
    assert js("layout.js", "return [m.askDelay(true, 0), m.askDelay(false, 3000), m.askDelay(false, 9999), m.askDelay(false, 60000)];") == [350, 7000, 350, 350]


# ------------------------------------------------------------------ angular distributions (layout.js)
def test_the_angle_column_of_a_list():
    got = js("layout.js", """
      const s = [{ isdiff: 4, angle: 91.6, dist: true, theta_range: [16.42, 166.8] }, { isdiff: 1, angle: 90, dist: true, theta_range: [21.3, 162.4] }, { isdiff: 1, angle: 90 }, { isdiff: 4, angle: 47.1885 }, { isdiff: 0, angle: 0 }];
      return { text: s.map(m.angleText), angle: s.map(m.diffAngle) };""")
    assert got == dict(text=["16 to 167° c.m.", "21 to 162° c.m.", "90°", "47.1885° c.m.", "int."], angle=[None, None, 90, 47.1885, None])


# ------------------------------------------------------------------ limits copied to the other panels
def test_limits_go_only_to_panels_with_the_same_axis():
    """A range in E_x on an axis in E_lab left an empty panel"""
    got = js("layout.js", """
      const p = (o) => ({ series: [], x_bottom: "Ex", quantity: "xs", y_unit: "mb", xlim: [1, 2], ylim: [3, 4], ...o });
      const L = { panels: [p({ xlim: [17, 20], ylim: [0, 5] }), p({}), p({ x_bottom: "Elab" }), p({ quantity: "S" }), p({ y_unit: "ub" }), p({ x_bottom: "angle", quantity: "S" })] };
      const lim = (...g) => m.copyToAll(L, 0, g).panels.slice(1).map((q) => [q.xlim, q.ylim]);
      return { limits: lim("limits"), both: lim("limits", "axes"), axes: lim("axes") };""")
    new, old = [17, 20], [1, 2]
    assert got["limits"] == [[new, [0, 5]], [old, [0, 5]], [new, [3, 4]], [new, [3, 4]], [old, [3, 4]]]
    assert got["both"] == [[new, [0, 5]]] * 5
    assert got["axes"] == [[old, [3, 4]], [None, [3, 4]], [old, None], [old, None], [None, None]]


SETS = """const D = (e, o = {}) => ({ isdiff: 4, angle: 90, dist: true, theta_range: [16, 167], elab_range: [e, e], order: 1, ...o }),
  A = (t, o = {}) => ({ isdiff: 1, angle: t, dist: false, elab_range: [0.5, 2], order: 2, ...o }), I = { isdiff: 0, angle: 0, dist: false, order: 3 };"""


def test_the_axis_and_the_corner_text_that_suit_the_data_sets():
    got = js("layout.js", SETS + """
      return { axis: [[D(1.95), D(2.5)], [D(1.95), A(90)], [A(90)], [I], []].map(m.axisFor),
        corner: [D(1.949), D(2.5), A(150), A(47.1885, { isdiff: 4 }), I].map(m.cornerText), energy: m.energyText(D(1.949)) };""")
    assert got["axis"] == ["angle", None, None, None, None]
    assert got["corner"] == [r"$E_\mathrm{lab} = 1.95$ MeV", r"$E_\mathrm{lab} = 2.50$ MeV", r"$150^\circ$", r"$47.1885^\circ$", ""]
    assert got["energy"] == got["corner"][0]


def test_the_energy_of_a_distribution_stands_beside_its_name():
    """In + Add, in the list of series (data, fit, band, calculated curve) and in the cells of the grid"""
    got = js("layout.js", SETS + """
      const T = { index: 4, isdiff: 5, dist: true, elab: 2, label: "p0 extrap 1-179° c.m. (2 MeV lab)" }, U = { index: 5, isdiff: 1, dist: false, elab: null, label: "p0 extrap 90° (1-2 MeV lab)" };
      const segs = { r: { segments: [D(1.949), A(150), I], extrap: [T, U] } }, S = (kind, o) => ({ run: "r", kind, ...o });
      const all = [S("data", { segment: 1 }), S("fit", { segment: 1 }), S("band", { segment: 1, test: null }), S("extrap", { test: 4 }), S("band", { test: 4 }),
        S("data", { segment: 2 }), S("extrap", { test: 5 }), S("fit", { segment: 9 }), { run: "gone", kind: "data", segment: 1 }];
      return { text: [D(1.949), T, U, A(150), I, undefined].map(m.energyTag), series: all.map((s) => m.energyTag(m.setOf(s, segs))),
        cells: [[0, 1], [0, 3], [5], []].map((k) => m.cellEnergy(k.map((i) => all[i]), segs)),
        column: [D(1.949), A(150), I, { ...A(90), elab_range: [2.4, 2.4001] }].map(m.energyColumn) };""")
    assert got["text"] == ["1.95 MeV", "2.00 MeV", "", "", "", ""]
    assert got["series"] == ["1.95 MeV"] * 3 + ["2.00 MeV"] * 2 + [""] * 4
    assert got["cells"] == ["1.95 MeV", "2 energies", "", ""]
    assert got["column"] == ["1.95", "0.50 to 2.00", "", "2.40"]


def test_a_name_beside_its_energy_does_not_say_it_twice():
    got = js("layout.js", r"""return ["p0 Author (2001), $E_\\mathrm{lab} = 2.20$ MeV", "p0 Author2001_AD2.2MeV.dat 2.20 MeV", "p0 a.dat 150°", "my own name", "2.20 MeV", null].map((l) => m.nameBesideEnergy(l, "2.20 MeV"))
      .concat(m.nameBesideEnergy("p0 a.dat 2.20 MeV", ""), m.nameBesideEnergy("p0 a.dat 2.20 MeV", "3.00 MeV"));""")
    assert got == ["p0 Author (2001)", "p0 Author2001_AD2.2MeV.dat", "p0 a.dat 150°", "my own name", "2.20 MeV", None, "p0 a.dat 2.20 MeV", "p0 a.dat 2.20 MeV"]


def test_a_calculated_curve_over_the_angles_is_named_by_its_energy():
    got = js("layout.js", """const meta = { palette: ["#000000", "#E69F00"], defaults: { series: {} } }, X = { ls: "--", lw: 2, color: null, label: "R-matrix" };
      return [{ index: 1, dist: true, elab: 2.2, label: "p0 extrap 1-179° c.m. (2.2 MeV lab)" }, { index: 2, label: "p0 extrap 150° (1-2 MeV lab)" }].map((t) => m.extrapSeries(meta, [], "r", t, X).label);""")
    assert got == [r"R-matrix $E_\mathrm{lab} = 2.20$ MeV", "R-matrix 150°"]


def test_a_panel_takes_the_axis_of_what_it_gets():
    """A copy of a panel against energy that gets a distribution goes to the angle, and back; limits, log scale and title of the other axis are dropped"""
    got = js("layout.js", SETS + """
      const e = { x_bottom: "Elab", xlim: [1, 2], xlog: true, xlabel: "own", x_top: "Ecm", ylog: true }, a = { ...e, x_bottom: "angle" };
      return [[e, [D(1)]], [e, [A(90)]], [e, [D(1), A(90)]], [a, [A(90)]], [a, [D(1)]], [a, [D(1), A(90)]], [e, []]].map(([p, s]) => { const q = m.axisOfSets(p, s, "Ex"); return [q.x_bottom, q.xlim, q.xlog, q.xlabel, q.x_top, q.ylog]; });""")
    kept, new = [[1, 2], True, "own", "Ecm", True], [None, False, "auto", "Ecm", True]
    assert got == [["angle", *new], ["Elab", *kept], ["Elab", *kept], ["Ex", *new], ["angle", *kept], ["Ex", *new], ["Elab", *kept]]


def test_no_energy_is_read_off_an_angle_axis():
    got = js("layout.js", """const ax = { x_bottom: "angle", threshold: 7, lab_factor: 1.1 };
      return [m.frames(90, ax), m.frames(1, { ...ax, x_bottom: "Ecm" }).Ex, m.FRAME_LABELS.angle];""")
    assert got == [None, 8, "Angle (c.m.)"]


def test_distributions_stand_in_the_order_of_their_energies():
    got = js("layout.js", SETS + """
      const key = (f) => ({ file: f, entrance: 1, exit: 1, angle: 90 }), G = [D(2.5, { order: 1, file: "a", segment_key: key("a") }), D(0.9, { order: 2, file: "z", segment_key: key("z") }), A(60, { order: 3, file: "c", segment_key: key("c") })];
      const series = G.map((g) => ({ run: "r", kind: "data", segment: g.order, segment_key: g.segment_key }));
      return [G.slice().sort(m.segmentTies).map((g) => g.file), m.sortSeries(series, { r: { segments: G } }, ["#000"]).map((s) => s.segment)];""")
    assert got == [["c", "z", "a"], [3, 2, 1]]


# ------------------------------------------------------------------ the levels of Results in the order of a column (levels.js)
# Three levels in the order of a deck: 1- 9.59, 0+ 12.05 and a bound 0+ 6.05. `order` tells the levels by their energy, `inside` the channels of the first one shown
LEVELS = """
const ch = (R, l, s, g_int, width, theta2, more = {}) => ({ R, kind: "particle", l, mult: null, s, g_int, width, anc: null, theta2, theta2_obs: theta2, ...more });
const levels = [
  { index: 0, J: 1, pi: -1, E: 9.59, total_width: 0.5, channels: [ch(1, 1, 0, 0.2, 0.1, 0.3), ch(2, 0, 1, -0.9, 0.4, 0.1)] },
  { index: 1, J: 0, pi: 1, E: 12.05, total_width: 0.002, channels: [ch(1, 0, 0, 0.5, 0.002, 0.05)] },
  { index: 2, J: 0, pi: 1, E: 6.05, total_width: 0, channels: [ch(1, 0, 0, 0.1, null, 0.7, { kind: "bound", anc: 3 }), ch(2, 1, 1, 0.3, null, null, { kind: "bound", anc: 14 })] },
];
const names = { 1: { short: "p(4.44)" }, 2: { short: "p0" } };
const by = (key, dir = 1, list = levels) => m.sortLevels(list, { key, dir }, m.levelColumns(names));
const order = (key, dir, list) => by(key, dir, list).map((l) => l.E);
"""


def test_levels_are_sorted_by_energy_and_back():
    o = js("levels.js", LEVELS + "return [order('E'), order('E', -1)];")
    assert o == [[6.05, 9.59, 12.05], [12.05, 9.59, 6.05]]


def test_levels_of_one_spin_and_parity_are_sorted_by_energy_in_both_directions():
    o = js("levels.js", LEVELS + "return [order('Jpi'), order('Jpi', -1), order('Jpi', 1, [{ ...levels[1], pi: 1 }, { ...levels[1], pi: -1, E: 20 }])];")
    assert o == [[6.05, 12.05, 9.59], [9.59, 6.05, 12.05], [20, 12.05]]             # 0- before 0+, as in the Spectrum tab


def test_a_level_stands_where_its_last_row_puts_it():
    """Widths and Wigner factors: by the total of the level, not by one of its channels"""
    o = js("levels.js", LEVELS + "return [order('width', -1), order('theta2', -1), order('theta2_obs')];")
    assert o == [[9.59, 12.05, 6.05], [6.05, 9.59, 12.05], [12.05, 9.59, 6.05]]


def test_the_channels_of_a_level_follow_the_column():
    o = js("levels.js", LEVELS + "return [by('width', -1)[0].channels.map((c) => c.width), by('width')[0].channels.map((c) => c.anc), by('width', -1)[2].channels.map((c) => c.anc)];")
    assert o == [[0.4, 0.1], [3, 14], [14, 3]]


def test_widths_stand_before_the_ancs_of_bound_channels():
    o = js("levels.js", LEVELS + "const L = [{ ...levels[0], channels: [levels[2].channels[0], ...levels[0].channels] }]; return [1, -1].map((d) => by('width', d, L)[0].channels.map((c) => c.width));")
    assert o == [[0.1, 0.4, None], [0.4, 0.1, None]]


def test_the_sign_of_an_amplitude_does_not_count():
    o = js("levels.js", LEVELS + "return [order('g_int', -1), by('g_int', -1)[0].channels.map((c) => c.g_int), order('g_int')];")
    assert o == [[9.59, 12.05, 6.05], [-0.9, 0.2], [6.05, 9.59, 12.05]]


def test_a_ground_state_stands_before_the_excited_states_and_these_by_energy():
    o = js("levels.js", LEVELS + """const n = { 1: { short: "p(16.1)" }, 2: { short: "p(4.44)" }, 3: { short: "p0" }, 4: { short: "a0" }, 5: { short: "my name" } };
      return m.sortLevels([{ E: 1, channels: [1, 2, 3, 4, 5].map((R) => ({ R })) }], { key: "R", dir: 1 }, m.levelColumns(n))[0].channels.map((c) => n[c.R].short);""")
    assert o == ["a0", "my name", "p0", "p(4.44)", "p(16.1)"]


def test_multipoles_stand_after_the_orbital_momenta():
    o = js("levels.js", LEVELS + "const c = [ch(1, null, 0, 0, 0, null, { kind: 'gamma', mult: 'M1' }), ch(1, 2, 0), ch(1, null, 0, 0, 0, null, { kind: 'gamma', mult: 'E2' }), ch(1, 0, 0)];"
           "return by('l', 1, [{ E: 1, channels: c }])[0].channels.map((x) => x.mult ?? x.l);")
    assert o == [0, 2, "E2", "M1"]


def test_missing_numbers_go_last_in_both_directions():
    o = js("levels.js", LEVELS + "const L = [{ index: 9, J: 2, pi: 1, E: 1, total_width: null, channels: [] }, ...levels]; return [order('width', 1, L), order('width', -1, L), order('theta2', -1, L)].map((v) => v.at(-1));")
    assert o == [1, 1, 1]


def test_without_a_column_the_levels_stay_in_the_order_of_the_deck():
    o = js("levels.js", LEVELS + "const was = JSON.stringify(levels); by('E'); by('width', -1);"
           "return [[null, undefined, {}, { key: 'gone', dir: 1 }, 'x'].map((s) => m.sortLevels(levels, s, m.levelColumns(names)) === levels), was === JSON.stringify(levels)];")
    assert o == [[True] * 5, True]                                                  # and sorting changes nothing in the answer of the server


def test_a_column_goes_up_then_down_then_back_to_the_deck():
    o = js("levels.js", "let s = null; const out = []; for (const k of ['E', 'E', 'E', 'E', 'Jpi']) { s = m.nextSort(s, k); out.push(s); } return out;")
    assert o == [{"key": "E", "dir": 1}, {"key": "E", "dir": -1}, None, {"key": "E", "dir": 1}, {"key": "Jpi", "dir": 1}]


def test_compared_levels_are_sorted_by_either_run_and_by_the_change():
    o = js("levels.js", """const c = (a, b, kind = "particle", kind_b = kind) => ({ pair: "p0", l: 0, mult: null, s: 1, a, b, kind, kind_b });
      const L = [{ J: 1, pi: 1, E_a: 3, E_b: null, total_a: 2, total_b: null, channels: [c(2, null, "particle", null)] },
                 { J: 0, pi: 1, E_a: 2, E_b: 2.1, total_a: 4, total_b: 2, channels: [c(1, 1.5), c(3, 0.5)] },
                 { J: 2, pi: 1, E_a: null, E_b: 1, total_a: null, total_b: 9, channels: [c(null, 9, null, "particle")] },
                 { J: 3, pi: 1, E_a: 1, E_b: 1.2, total_a: 1, total_b: 3, channels: [c(1, 3)] }];
      const o = (key, dir) => m.sortLevels(L, { key, dir }, m.compareColumns).map((l) => l.J);
      return [o("E_a", 1), o("E_b", -1), o("a", -1), o("b", 1), o("change", 1), m.sortLevels(L, { key: "change", dir: 1 }, m.compareColumns)[0].channels.map((x) => x.b)];""")
    assert o == [[3, 0, 1, 2], [0, 3, 2, 1], [0, 1, 3, 2], [0, 3, 2, 1], [0, 3, 2, 1], [0.5, 1.5]]
