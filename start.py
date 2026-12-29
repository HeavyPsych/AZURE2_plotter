#!/usr/bin/env python3
"""AZURE2 Plotter on Windows, macOS and Linux: builds the page if needed, starts the app and opens the browser.

    python start.py                start and open the browser; Ctrl+C stops it
    python start.py --no-browser   start without opening the browser
    python start.py --check        start, ask for the page and a figure, stop: does it work on this computer?

The address is http://127.0.0.1:8765, or the next free port up to 8785 when another program has that one.
AZPLOT_PORT sets the port. On Linux, start.sh does the same in the background, and has the application menu entry.
"""
import argparse
import base64
import fnmatch
import importlib.metadata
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
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
HOST = "127.0.0.1"
PORTS = range(8765, 8786)
# this computer, never through the proxy that the system may be set to
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def package_problems(root=HERE):
    """What requirements.txt asks for and this Python lacks. Reads the two forms used there: name, name==version."""
    out = []
    with open(os.path.join(root, "requirements.txt"), encoding="utf-8") as f:
        wanted = [line.split("#")[0].strip() for line in f]
    for name, _, version in (w.partition("==") for w in wanted if w):
        try:
            found = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            out.append(f"{name} is missing")
            continue
        if version and not fnmatch.fnmatchcase(found, version):
            out.append(f"{name} is {found}, the app needs {version}")
    return out


# ------------------------------------------------------------------ the page
def build_problem(root=HERE):
    """Why web/dist must be built, or None. The rules of start.sh: a file that is there but empty (a crash right after
    a build) counts as missing."""
    web = os.path.join(root, "web")
    index = os.path.join(web, "dist", "index.html")

    def unusable(name):
        f = os.path.join(web, "dist", *name.split("/"))
        return (f"web/dist/{name} is missing" if not os.path.isfile(f)
                else f"web/dist/{name} is empty" if os.path.getsize(f) == 0 else None)

    if unusable("index.html"):
        return unusable("index.html")
    with open(index, encoding="utf-8") as f:
        assets = re.findall(r'/(assets/[^"]*)', f.read())
    for a in assets:
        if unusable(a):
            return unusable(a)
    if not any(a.endswith(".js") for a in assets):
        return "web/dist/index.html names no script"
    built = os.path.getmtime(index)
    sources = [os.path.join(web, "index.html"), os.path.join(web, "package.json")]
    sources += [f for f in [os.path.join(root, "CITATION.cff")] if os.path.exists(f)]      # the About tab has the citation from it
    for folder in ("src", "public"):
        for d, _, files in os.walk(os.path.join(web, folder)):
            sources += [d, *(os.path.join(d, f) for f in files)]
    for s in sources:
        if os.path.getmtime(s) > built:
            return os.path.relpath(s, root).replace(os.sep, "/") + " is newer than the build"
    return None


def node_problem():
    """Why the page cannot be built here, or None: Vite needs Node.js 20.19 or later in the 20 series, or 22.12 or later."""
    node = shutil.which("node")
    if not node or not shutil.which("npm"):
        return "Node.js with npm was not found (https://nodejs.org)"
    version = subprocess.run([node, "--version"], capture_output=True, encoding="utf-8").stdout.strip()
    major, minor = (int(x) for x in (re.findall(r"\d+", version) + ["0", "0"])[:2])
    ok = major > 22 or (major == 22 and minor >= 12) or (major == 20 and minor >= 19)
    return None if ok else f"Node.js {version} is too old: the page needs 20.19 or later in the 20 series, or 22.12 or later"


def build_page(why):
    """Build web/dist. Without a suitable Node.js, an older build that works is good enough."""
    problem = node_problem()
    if problem:
        if why.endswith("is newer than the build"):
            print(f"The page is not the newest: {problem}.")
            return
        sys.exit(f"The page has to be built ({why}), but {problem}.")
    print(f"Building the page: {why}", flush=True)
    npm, web = shutil.which("npm"), os.path.join(HERE, "web")
    steps = [["run", "build"]]
    installed = os.path.join(web, "node_modules", ".package-lock.json")          # npm writes it when it installs
    if not os.path.exists(installed) or os.path.getmtime(installed) < os.path.getmtime(os.path.join(web, "package.json")):
        steps.insert(0, ["install", "--no-audit", "--no-fund"])
    for step in steps:
        if subprocess.run([npm, *step], cwd=web).returncode != 0:
            sys.exit("Building the page failed. The reason is in the lines above.")


# ------------------------------------------------------------------ the server
def health(port):
    """What a server on this port says about itself, or None when it is not this app."""
    try:
        with _opener.open(f"http://{HOST}:{port}/api/health", timeout=3) as r:
            answer = json.loads(r.read())
            return answer if isinstance(answer, dict) and answer.get("ok") else None
    except (OSError, ValueError):
        return None


def is_free(port):
    with socket.socket() as s:
        if os.name != "nt":            # as the server does; on Windows this option would share a port that is in use
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((HOST, port))
            return True
        except OSError:
            return False


def same_folder(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def find_port():
    """(port, None) to start on, or (port, its health) where this copy of the app already runs."""
    fixed = os.environ.get("AZPLOT_PORT")
    first_free = None
    for p in [int(fixed)] if fixed else PORTS:
        if is_free(p):
            first_free = first_free or p
            continue
        h = health(p)
        if h and h.get("folder") and same_folder(h["folder"], HERE):
            return p, h
    if first_free is None:
        sys.exit(f"Port {fixed} is in use." if fixed else
                 f"Ports {PORTS[0]} to {PORTS[-1]} are all in use. Set AZPLOT_PORT to choose another one.")
    return first_free, None


def check(url):
    """Ask the running app for the page, its files and a figure. Raises when one is not as it should be."""
    def get(path, body=None):
        req = urllib.request.Request(url + path, None if body is None else json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        with _opener.open(req, timeout=60) as r:
            return r.headers.get_content_type(), r.read()

    page = get("/")[1].decode("utf-8")
    types = {".js": "text/javascript", ".css": "text/css"}
    for f in re.findall(r'/assets/[^"]*', page):
        got, content = get(f)
        if not content or got != types.get(os.path.splitext(f)[1], got):
            raise RuntimeError(f"{f} came as {got}, {len(content)} bytes")
    figure = json.loads(get("/api/preview", {"layout": {"panels": [{"title": "$E_x$"}], "figure": {"hide_empty": False}}})[1])
    if not base64.b64decode(figure["image"]).startswith(b"\x89PNG"):
        raise RuntimeError("the test figure is not a PNG image")


def serve(port, when_up):
    """Run the app in this process until Ctrl+C, and call when_up(server) once it answers."""
    import uvicorn
    server = uvicorn.Server(uvicorn.Config("server:app", host=HOST, port=port, log_level="warning"))

    def wait():
        while not server.started:
            time.sleep(0.1)
        when_up(server)

    threading.Thread(target=wait, daemon=True).start()
    try:
        server.run()
    except KeyboardInterrupt:          # uvicorn has already stopped cleanly and passes Ctrl+C on
        pass


def main():
    ap = argparse.ArgumentParser(description="Start AZURE2 Plotter.")
    ap.add_argument("--no-browser", action="store_true", help="start without opening the browser")
    ap.add_argument("--check", action="store_true", help="start, ask for the page and a figure, and stop")
    a = ap.parse_args()

    problems = package_problems()
    if problems:
        sys.exit("The Python packages are not the ones the app needs:\n  " + "\n  ".join(problems) + "\nThis installs them:\n"
                 f'  "{sys.executable}" -m pip install -r "{os.path.join(HERE, "requirements.txt")}"')
    why = build_problem()
    if why:
        build_page(why)
    port, running = find_port()
    url = f"http://{HOST}:{port}"
    if running and a.check:
        sys.exit(f"The app is running at {url}. Stop it first, or set AZPLOT_PORT to check on another port.")
    if running:
        if running.get("code") != running.get("code_files"):
            print(f"The app at {url} is running older code than its files. Stop it (Ctrl+C in its window, "
                  "or ./start.sh stop on Linux) and start it again.")
            return 1
        print(f"AZURE2 Plotter is already running at {url}")
        if not a.no_browser:
            webbrowser.open(url)
        return 0

    result = []

    def checked(server):
        try:
            check(url)
            result.append(None)
        except Exception as e:
            result.append(e)
        server.should_exit = True

    def opened(server):
        print(f"AZURE2 Plotter runs at {url}   (Ctrl+C stops it)", flush=True)
        if not a.no_browser:
            webbrowser.open(url)

    # server.py is found from here, whatever folder this was started from
    os.chdir(HERE)
    sys.path.insert(0, HERE)
    if port != PORTS[0] and not os.environ.get("AZPLOT_PORT"):
        print(f"Port {PORTS[0]} is used by another program, so this copy opens at {url}")
    serve(port, checked if a.check else opened)
    if not a.check:
        return 0
    if result == [None]:
        print("The app works on this computer.")
        return 0
    print(f"The check failed: {result[0] if result else 'the server stopped before it answered'}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
