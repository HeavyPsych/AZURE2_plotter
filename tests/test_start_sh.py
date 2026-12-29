"""start.sh decides when web/dist must be rebuilt. A crash or forced power-off right after a build left
dist files that existed but were empty; the old rule (index.html exists and is newer than the sources)
passed them, and the page stayed blank after the reboot (2026-12-12).

start.sh also restarts a server older than its Python code (2026-12-17, see the second half)."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request

import pytest

import codehash

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="start.sh is for Linux (start.py is for every system)")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOOD_INDEX = ('<!doctype html><html><head><script type="module" crossorigin src="/assets/index-a1.js"></script>'
              '<link rel="stylesheet" crossorigin href="/assets/index-b2.css"></head><body></body></html>')


@pytest.fixture()
def tree(tmp_path):
    """A copy of start.sh next to a fake web/ whose build is good and newer than its sources."""
    shutil.copy(os.path.join(HERE, "start.sh"), tmp_path / "start.sh")
    web = tmp_path / "web"
    for p, text in [("src/main.jsx", "x"), ("public/icon.svg", "<svg/>"), ("index.html", "<html/>"),
                    ("package.json", "{}"), ("dist/index.html", GOOD_INDEX),
                    ("dist/assets/index-a1.js", "console.log(1)"), ("dist/assets/index-b2.css", "a{}")]:
        (web / p).parent.mkdir(parents=True, exist_ok=True)
        (web / p).write_text(text)
    t_src, t_dist = 1_700_000_000, 1_700_000_100
    (tmp_path / "CITATION.cff").write_text("title: x")        # the About tab takes the citation from it
    os.utime(tmp_path / "CITATION.cff", (t_src, t_src))
    for root, dirs, files in os.walk(web):         # directories too: find compares their mtimes as well
        for f in files + dirs:
            os.utime(os.path.join(root, f), (t_src, t_src) if "dist" not in root else (t_dist, t_dist))
    return tmp_path


def check(tree):
    r = subprocess.run(["bash", str(tree / "start.sh"), "check-build"], capture_output=True, text=True, timeout=30)
    return r.returncode, r.stdout.strip()


def test_good_build_is_up_to_date(tree):
    assert check(tree) == (0, "page build up to date")


DAMAGE = [
    (lambda d: (d / "index.html").unlink(), "web/dist/index.html is missing"),
    (lambda d: (d / "index.html").write_text(""), "web/dist/index.html is empty"),
    (lambda d: (d / "assets/index-a1.js").write_text(""), "web/dist/assets/index-a1.js is empty"),
    (lambda d: (d / "assets/index-b2.css").write_text(""), "web/dist/assets/index-b2.css is empty"),
    (lambda d: (d / "assets/index-a1.js").unlink(), "web/dist/assets/index-a1.js is missing"),
    (lambda d: (d / "index.html").write_text("<html></html>"), "web/dist/index.html names no script"),
]
DAMAGE_IDS = ["no-index", "empty-index", "empty-js", "empty-css", "missing-js", "no-script"]


@pytest.mark.parametrize("damage, why", DAMAGE, ids=DAMAGE_IDS)
def test_broken_build_needs_rebuilding(tree, damage, why):
    dist = tree / "web" / "dist"
    damage(dist)
    if (dist / "index.html").exists():           # keep the build newer than the sources: only the damage counts
        os.utime(dist / "index.html", (1_700_000_100, 1_700_000_100))
    assert check(tree) == (1, f"page needs building: {why}")


@pytest.mark.parametrize("source", ["web/src/main.jsx", "CITATION.cff"])
def test_newer_sources_need_rebuilding(tree, source):
    os.utime(tree / source, None)                # now
    assert check(tree) == (1, f"page needs building: {source} is newer than the build")


# ------------------------------------------------------------------ a server older than its Python code
# 2026-12-17: the page is read from disk on every request but the server's Python code only at startup. A server
# started before POST /api/plotly existed answered the new page with 405 "Method Not Allowed". /api/health now
# reports "code" (codehash.py, computed at import) and start.sh compares it with the files on disk.
FAKE_SERVER = r'''
"""Answers /api/health like server.py. FAKE_CODE: the code hash to report ("none": no "code" field, an old
server); unset: the hash of the files in --app-dir, as a freshly started server would."""
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
port = int(sys.argv[sys.argv.index("--port") + 1])
code = os.environ.get("FAKE_CODE")
if code is None:
    app_dir = sys.argv[sys.argv.index("--app-dir") + 1]
    sys.path.insert(0, app_dir)
    import codehash
    code = codehash.code_hash(app_dir)

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        body = {"ok": True, "pid": os.getpid(), "build": "b"}
        if code != "none":
            body["code"] = code
        data = json.dumps(body).encode()
        self.send_response(200 if self.path == "/api/health" else 404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def log_message(self, *a):
        pass

HTTPServer(("127.0.0.1", port), H).serve_forever()
'''


@pytest.fixture()
def app(tree):
    """The tree plus the app's Python files (codehash.py copied, the others stand-ins), a free port, a fake
    health server to launch, and an environment in which notify-send and xdg-open do nothing."""
    shutil.copy(os.path.join(HERE, "codehash.py"), tree / "codehash.py")
    (tree / "server.py").write_text("x = 1\n")
    (tree / "azplot").mkdir()
    (tree / "azplot/__init__.py").write_text("")
    (tree / "azplot/a.py").write_text("a = 1\n")
    (tree / "azplot/notes.txt").write_text("n\n")
    (tree / "fake_server.py").write_text(FAKE_SERVER)
    fakebin = tree / "fakebin"
    fakebin.mkdir()
    for tool in ("notify-send", "xdg-open"):              # never a desktop notification or a browser from a test
        (fakebin / tool).write_text("#!/bin/sh\nexit 0\n")
        (fakebin / tool).chmod(0o755)
    # start.sh runs "$AZPLOT_PYTHON -m uvicorn server:app ...": this one runs the fake server instead
    (fakebin / "python").write_text(f'#!/bin/bash\n[ "$1" = -m ] && exec "{sys.executable}" "{tree}/fake_server.py" "$@"\n'
                                    f'exec "{sys.executable}" "$@"\n')
    (fakebin / "python").chmod(0o755)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if k != "FAKE_CODE"}
    env.update(AZPLOT_PORT=str(port), AZPLOT_PYTHON=str(fakebin / "python"), PATH=f"{fakebin}{os.pathsep}{env['PATH']}")
    procs = []

    def launch(code, ours=True):
        """Start a fake server reporting this code hash. ours: its command line says "uvicorn server:app",
        which is how start.sh recognises this app's server (is_ours)."""
        args = ["-m", "uvicorn", "server:app"] if ours else []
        p = subprocess.Popen([sys.executable, str(tree / "fake_server.py"), *args, "--port", str(port),
                              "--app-dir", str(tree)], env={**env, "FAKE_CODE": code})
        threading.Thread(target=p.wait, daemon=True).start()   # reap it at once, so a stopped one is gone
        procs.append(p)
        assert health(port, wait=10)["pid"] == p.pid
        return p

    yield dict(tree=tree, port=port, env=env, launch=launch)
    for p in procs:
        if p.returncode is None:
            p.kill()
    h = health(port)                                       # a server start.sh started: stop it if it is ours
    if h and str(tree / "fake_server.py") in open(f"/proc/{h['pid']}/cmdline").read().replace("\0", " "):
        os.kill(h["pid"], 9)


def health(port, wait=0):
    t_end = time.time() + wait
    while True:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
                return json.loads(r.read())
        except OSError:
            if time.time() > t_end:
                return None
            time.sleep(0.05)


def sh(app, *args):
    r = subprocess.run(["bash", str(app["tree"] / "start.sh"), *args], env=app["env"],
                       capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout.strip()


def test_code_hash_follows_the_python_files(app):
    tree = app["tree"]
    h0 = codehash.code_hash(tree)
    out = subprocess.run([sys.executable, str(tree / "codehash.py"), str(tree)], capture_output=True, text=True)
    assert out.stdout.strip() == h0                        # start.sh's way and the server's way agree
    assert len(h0) == 12 and int(h0, 16) >= 0
    os.utime(tree / "azplot/a.py", None)                   # the contents count, not the time stamps
    (tree / "azplot/notes.txt").write_text("other\n")      # nor files that are not Python
    (tree / "web/src/main.jsx").write_text("y")
    assert codehash.code_hash(tree) == h0
    for change in [lambda: (tree / "azplot/a.py").write_text("a = 2\n"),
                   lambda: (tree / "server.py").write_text("x = 2\n"),
                   lambda: (tree / "azplot/b.py").write_text("")]:
        before = codehash.code_hash(tree)
        change()
        assert codehash.code_hash(tree) != before


def test_server_with_current_code_is_up_to_date(app):
    app["launch"](codehash.code_hash(app["tree"]))
    assert sh(app, "check-server") == (0, "server code up to date")
    p = app["port"]
    assert sh(app, "status") == (0, f"running at http://127.0.0.1:{p} (pid {health(p)['pid']})")


def test_server_older_than_the_files_is_stale(app):
    tree = app["tree"]
    app["launch"](codehash.code_hash(tree))
    (tree / "azplot/a.py").write_text("a = 2\n")           # an update after the server started
    rc, out = sh(app, "check-server")
    assert rc == 1 and out.startswith("server needs restarting: it runs code ")
    assert out.endswith(f"the files are now {codehash.code_hash(tree)}")


def test_server_without_code_is_stale(app):
    app["launch"]("none")                                  # a server that predates the check
    assert sh(app, "check-server") == (
        1, "server needs restarting: it does not report its code version, so it predates that check")
    p = app["port"]
    assert sh(app, "status") == (0, f"running at http://127.0.0.1:{p} (pid {health(p)['pid']}), "
                                    f"but its code is older than the files: {app['tree'] / 'start.sh'} restart")


def test_check_server_when_not_running(app):
    assert sh(app, "check-server") == (2, "cannot tell: not running")


def test_start_restarts_a_stale_server(app):
    """What the menu entry runs: a stale server is stopped and a current one started in its place."""
    old = app["launch"]("none")
    rc, out = sh(app, "--no-browser")
    assert rc == 0, out
    assert "The server was running older code (it does not report its code version" in out
    assert f"Stopped AZURE2 Plotter (pid {old.pid})." in out
    old.wait(timeout=10)
    h = health(app["port"], wait=5)
    assert h["pid"] != old.pid and h["code"] == codehash.code_hash(app["tree"])
    assert sh(app, "check-server") == (0, "server code up to date")


def test_start_keeps_a_current_server(app):
    cur = app["launch"](codehash.code_hash(app["tree"]))
    rc, out = sh(app, "--no-browser")
    assert (rc, out) == (0, f"AZURE2 Plotter is already running at http://127.0.0.1:{app['port']} (pid {cur.pid}).")
    assert health(app["port"])["pid"] == cur.pid


def test_start_never_stops_a_server_it_does_not_own(app):
    """Only a process whose command line is this app's uvicorn is ever stopped, stale or not."""
    other = app["launch"]("none", ours=False)
    rc, out = sh(app, "--no-browser")
    assert rc == 0 and "but this script did not start it: restart it yourself." in out
    time.sleep(0.5)
    assert other.returncode is None and health(app["port"])["pid"] == other.pid


@pytest.mark.parametrize("computer", ["with a proxy", "without curl"])
def test_start_and_stop(app, computer):
    """http_proxy sent the question to the proxy, and without curl there was none: the server ran, and start.sh neither saw nor stopped it."""
    if computer == "with a proxy":
        app["env"].update(http_proxy="http://127.0.0.1:9", HTTP_PROXY="http://127.0.0.1:9", all_proxy="http://127.0.0.1:9")
    else:
        bins = app["tree"] / "bins"
        bins.mkdir()
        for folder in ("/bin", "/usr/bin"):                # every program of the system but curl
            for name in os.listdir(folder):
                if name != "curl" and not (bins / name).is_symlink():
                    (bins / name).symlink_to(os.path.join(folder, name))
        app["env"]["PATH"] = f"{app['tree'] / 'fakebin'}:{bins}"
    rc, out = sh(app, "--no-browser")
    h = health(app["port"])
    assert rc == 0 and h, out
    rc, out = sh(app, "status")
    assert rc == 0 and str(h["pid"]) in out
    sh(app, "stop")
    assert health(app["port"]) is None


# ------------------------------------------------------------------ the port
# The address stays the same between launches (the browser stores the figure per address). Only a port held by
# something else moves the app to the next free one.
@pytest.fixture()
def ports(app):
    """The app without AZPLOT_PORT, its default port moved to a free range so the tests never touch 8765."""
    del app["env"]["AZPLOT_PORT"]
    while True:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            base = s.getsockname()[1]
        if base < 65000 and all(_free(base + k) for k in range(4)):
            break
    f = app["tree"] / "start.sh"
    text = f.read_text()
    assert text.count("DEFAULT_PORT=8765\n") == 1
    f.write_text(text.replace("DEFAULT_PORT=8765\n", f"DEFAULT_PORT={base}\n"))
    yield dict(app, base=base)
    sh(app, "stop")


def _free(port):
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def test_the_default_port_is_used_when_free(ports):
    rc, out = sh(ports, "--no-browser")
    assert rc == 0 and f"running at http://127.0.0.1:{ports['base']} " in out
    assert "used by another program" not in out
    pid = health(ports["base"])["pid"]
    assert sh(ports, "--no-browser")[1] == (
        f"AZURE2 Plotter is already running at http://127.0.0.1:{ports['base']} (pid {pid}).")


def test_a_taken_port_moves_to_the_next_and_is_found_again(ports):
    base = ports["base"]
    with socket.socket() as other:                          # another program, which does not speak HTTP
        other.bind(("127.0.0.1", base))
        other.listen()
        rc, out = sh(ports, "--no-browser")
        assert rc == 0, out
        assert f"Port {base} is used by another program, so this copy opens at http://127.0.0.1:{base + 1}." in out
    # the other program is gone: the running server is still found, not started twice
    pid = health(base + 1)["pid"]
    assert sh(ports, "--no-browser")[1] == f"AZURE2 Plotter is already running at http://127.0.0.1:{base + 1} (pid {pid})."
    assert sh(ports, "status") == (0, f"running at http://127.0.0.1:{base + 1} (pid {pid})")
    assert health(base) is None
    assert sh(ports, "stop") == (0, f"Stopped AZURE2 Plotter (pid {pid}).")
    assert sh(ports, "status") == (1, "not running")


def test_another_copy_of_the_app_is_not_taken_for_this_one(ports, tmp_path_factory):
    """Another clone (or another user) runs the same app on the default port: leave it alone."""
    base, elsewhere = ports["base"], tmp_path_factory.mktemp("clone")
    shutil.copy(ports["tree"] / "fake_server.py", elsewhere)
    p = subprocess.Popen([sys.executable, str(elsewhere / "fake_server.py"), "-m", "uvicorn", "server:app", "--port", str(base),
                          "--app-dir", str(elsewhere)], env={**ports["env"], "FAKE_CODE": "none"}, cwd=elsewhere)
    try:
        assert health(base, wait=10)["pid"] == p.pid
        rc, out = sh(ports, "--no-browser")
        assert rc == 0 and f"running at http://127.0.0.1:{base + 1} " in out
        assert p.poll() is None and health(base)["pid"] == p.pid
    finally:
        p.kill()
        p.wait()


# ------------------------------------------------------------------ the packages of the page
# 2026-12-27: with two new packages in package.json an existing node_modules lacks them, and the build fails.
@pytest.fixture()
def npm(app):
    """A stand-in for npm that writes down what it is asked, and does with files what npm does"""
    web, said = app["tree"] / "web", app["tree"] / "npm.log"
    (app["tree"] / "node.py").write_text("import sys\nif sys.argv[1:2] in (['--version'], ['-v']):\n    print('v24.0.0')\n", encoding="utf-8")
    (app["tree"] / "npm.py").write_text(f"""import pathlib, sys
with open({str(said)!r}, "a", encoding="utf-8") as f:
    f.write(sys.argv[1] + "\\n")
if sys.argv[1] == "install":
    d = pathlib.Path({str(web / "node_modules")!r})
    d.mkdir(exist_ok=True)
    (d / ".package-lock.json").write_text("")
""", encoding="utf-8")
    for tool in ("node", "npm"):
        script = app["tree"] / f"{tool}.py"
        if os.name == "nt":          # Windows starts no script of a shell, and passed over it to the real npm; its npm is an npm.cmd too
            (app["tree"] / "fakebin" / f"{tool}.cmd").write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="utf-8")
        else:
            (app["tree"] / "fakebin" / tool).write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
            (app["tree"] / "fakebin" / tool).chmod(0o755)

    def asked(installed):
        """What npm is asked by a start, when its last install was at this time (None: never)"""
        shutil.rmtree(web / "node_modules", ignore_errors=True)
        said.unlink(missing_ok=True)
        if installed:
            (web / "node_modules").mkdir()
            (web / "node_modules" / ".package-lock.json").write_text("{}")
            os.utime(web / "node_modules" / ".package-lock.json", (installed, installed))
        os.utime(web / "src" / "main.jsx", None)         # so there is something to build
        return said
    return asked


CASES = pytest.mark.parametrize("installed, want", [(None, ["install", "run"]), (1_600_000_000, ["install", "run"]), (1_800_000_000, ["run"])],
                                ids=["never", "before the list changed", "after"])


@CASES
def test_new_packages_are_installed_before_the_build(app, npm, installed, want):
    said = npm(installed)
    sh(app, "--no-browser")
    assert said.read_text().split() == want


def test_the_environment_of_the_readme_is_found_from_the_menu(tmp_path):
    """The README installs the packages into .venv, and a start from the application menu knows of no activated environment"""
    shutil.copy(os.path.join(HERE, "start.sh"), tmp_path / "start.sh")
    text = (tmp_path / "start.sh").read_text(encoding="utf-8")
    (tmp_path / "ask.sh").write_text(re.search(r"^pick_python\(\) \{.*?^\}", text, re.M | re.S)[0] + "\npick_python\n", encoding="utf-8")

    def python(**env):
        return subprocess.run(["bash", "ask.sh"], cwd=tmp_path, env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path / "home"), "HERE": str(tmp_path), **env},
                              capture_output=True, text=True).stdout.strip()
    conda, own = tmp_path / "home/miniconda3/envs/AZURE2/bin/python3", tmp_path / ".venv/bin/python3"
    assert python().endswith("/python3") and str(tmp_path) not in python()
    for f in (conda, own):
        f.parent.mkdir(parents=True)
        f.write_text("#!/bin/sh\n")
        f.chmod(0o755)
        assert python() == str(f)
    assert python(AZPLOT_PYTHON="/x/python") == "/x/python"
