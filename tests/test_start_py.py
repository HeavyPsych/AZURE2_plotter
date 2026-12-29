"""start.py: the starter for every system. It builds the page when start.sh would, opens the page of a server that
already runs, and with --check starts the app, asks it for the page and a figure, and stops it."""
import os
import shutil
import socket
import subprocess
import sys
import time

import pytest

import start

from .test_start_sh import CASES, DAMAGE, DAMAGE_IDS, HERE, app, health, npm, tree  # noqa: F401  (app, npm and tree are fixtures)


def test_good_build_is_up_to_date(tree):
    assert start.build_problem(str(tree)) is None


@pytest.mark.parametrize("damage, why", DAMAGE, ids=DAMAGE_IDS)
def test_broken_build_needs_rebuilding(tree, damage, why):
    dist = tree / "web" / "dist"
    damage(dist)
    if (dist / "index.html").exists():
        os.utime(dist / "index.html", (1_700_000_100, 1_700_000_100))
    assert start.build_problem(str(tree)) == why


@pytest.mark.parametrize("source", ["web/src/main.jsx", "web/public/icon.svg", "web/index.html", "web/package.json", "CITATION.cff"])
def test_newer_sources_need_rebuilding(tree, source):
    os.utime(tree / source, None)
    assert start.build_problem(str(tree)) == f"{source} is newer than the build"


def test_a_package_that_is_missing_or_has_another_version_is_named(tmp_path):
    from importlib.metadata import version
    np, sp = version("numpy"), version("scipy")
    (tmp_path / "requirements.txt").write_text(
        f"# why\nnumpy\nnumpy=={np}\nscipy=={sp.rsplit('.', 1)[0]}.*\nno_such_package_of_mine\nscipy==0.1.*   # old\n", encoding="utf-8")
    assert start.package_problems(str(tmp_path)) == ["no_such_package_of_mine is missing", f"scipy is {sp}, the app needs 0.1.*"]


def test_this_environment_has_what_the_app_needs():
    assert start.package_problems(HERE) == []


@pytest.fixture()
def copy(tree):
    """The real app next to a stand-in page, so that nothing is built and this folder's state is not touched."""
    for f in [f for f in os.listdir(HERE) if f.endswith(".py")] + ["requirements.txt"]:
        shutil.copy(os.path.join(HERE, f), tree / f)
    shutil.copytree(os.path.join(HERE, "azplot"), tree / "azplot", ignore=shutil.ignore_patterns("__pycache__"))
    return tree


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _run(folder, *args, port, **kw):
    # from another folder, as a double click or a full path does
    return subprocess.run([sys.executable, str(folder / "start.py"), *args], cwd=os.path.dirname(folder), text=True,
                          encoding="utf-8", capture_output=True, timeout=120, env={**os.environ, "AZPLOT_PORT": str(port)}, **kw)


def test_check_starts_the_app_and_stops_it(copy):
    port = _free_port()
    r = _run(copy, "--check", port=port)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "The app works on this computer." in r.stdout
    assert health(port) is None


def test_check_fails_when_a_browser_would_refuse_the_page(copy):
    (copy / "server.py").write_text((copy / "server.py").read_text(encoding="utf-8")
                                    .replace("mimetypes.add_type(_type,", 'mimetypes.add_type("text/plain",'), encoding="utf-8")
    r = _run(copy, "--check", port=_free_port())
    assert r.returncode == 1 and "The app works" not in r.stdout and "/assets/index-a1.js came as text/plain" in r.stdout


def test_a_running_app_is_found_and_an_old_one_is_named(copy):
    port = _free_port()
    p = subprocess.Popen([sys.executable, str(copy / "start.py"), "--no-browser"], env={**os.environ, "AZPLOT_PORT": str(port)})
    try:
        t_end = time.time() + 180          # a first start on a busy machine is slow
        while health(port) is None and time.time() < t_end:
            time.sleep(0.2)
        assert health(port)["pid"] == p.pid
        r = _run(copy, "--no-browser", port=port)
        assert r.returncode == 0 and f"already running at http://127.0.0.1:{port}" in r.stdout and "older code" not in r.stdout
        with open(copy / "azplot" / "physics.py", "a", encoding="utf-8") as f:
            f.write("# an update\n")
        r = _run(copy, "--no-browser", port=port)
        assert r.returncode == 1 and "older code" in r.stdout
    finally:
        p.kill()
        p.wait()


@pytest.mark.skipif(sys.platform != "linux", reason="start.sh is for Linux")
def test_start_sh_stops_what_start_py_started(copy):
    port = _free_port()
    env = {**os.environ, "AZPLOT_PORT": str(port), "AZPLOT_PYTHON": sys.executable}
    p = subprocess.Popen([sys.executable, "start.py", "--no-browser"], cwd=copy, env=env)
    try:
        t_end = time.time() + 180          # a first start on a busy machine is slow
        while health(port) is None and time.time() < t_end:
            time.sleep(0.2)
        r = subprocess.run(["bash", str(copy / "start.sh"), "stop"], env=env, capture_output=True, encoding="utf-8", timeout=30)
        assert r.stdout.strip() == f"Stopped AZURE2 Plotter (pid {p.pid})."
        assert p.wait(timeout=10) is not None and health(port) is None
    finally:
        p.kill()
        p.wait()


def test_the_port(monkeypatch):
    """The usual address when it is free, the next one when another program has it, and this app's own where it runs."""
    base = _free_port()
    monkeypatch.delenv("AZPLOT_PORT", raising=False)
    monkeypatch.setattr(start, "PORTS", range(base, base + 5))
    assert start.find_port() == (base, None)
    with socket.socket() as other:
        other.bind(("127.0.0.1", base))
        other.listen()
        port, running = start.find_port()
        assert base < port < base + 5 and running is None
        monkeypatch.setattr(start, "health", lambda p: {"folder": start.HERE, "pid": 1} if p == base else None)
        assert start.find_port() == (base, {"folder": start.HERE, "pid": 1})
        monkeypatch.setattr(start, "health", lambda p: {"folder": "/another/copy", "pid": 1} if p == base else None)
        assert start.find_port()[0] > base


@CASES
def test_new_packages_are_installed_before_the_build(app, npm, monkeypatch, installed, want):
    said = npm(installed)
    monkeypatch.setenv("PATH", app["env"]["PATH"])
    monkeypatch.setattr(start, "HERE", str(app["tree"]))
    start.build_page("web/src/main.jsx is newer than the build")
    assert said.read_text().split() == want
