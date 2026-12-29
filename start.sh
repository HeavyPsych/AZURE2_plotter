#!/usr/bin/env bash
# AZURE2 Plotter: start the local server if it is not running, then open the page.
#
#   ./start.sh               start in the background (if needed) and open the browser
#   ./start.sh stop          stop the server started by this script or by start.py
#   ./start.sh restart       stop, then start
#   ./start.sh status        say whether it is running
#   ./start.sh check-build   say whether the page (web/dist) needs rebuilding, and why
#   ./start.sh check-server  say whether the running server is older than its Python code (needs a restart)
#   ./start.sh --foreground  run in this terminal (Ctrl+C stops it), for debugging
#   ./start.sh --no-browser  start without opening the browser
#
# The server listens on 127.0.0.1 only: it reads any local path typed into the page.
# Starting also rebuilds web/dist when the sources are newer, or when the build is missing or empty, and
# restarts a running server whose Python code is older than the files (see check-server).
# The address is http://127.0.0.1:8765 every time: the browser keeps your figure per address, and bookmarks hold.
# Only if another program (or another copy of this app) has that port does it take the next free one, up to 8785.
# Environment: AZPLOT_PYTHON (interpreter), AZPLOT_PORT (use exactly this port).
set -u
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
HOST=127.0.0.1
DEFAULT_PORT=8765
LAST_PORT=$((DEFAULT_PORT + 20))
use_port() { PORT="$1"; URL="http://$HOST:$PORT"; }
use_port "${AZPLOT_PORT:-$DEFAULT_PORT}"
STATE="$HERE/state"
PIDF="$STATE/server.pid"
LOG="$STATE/server.log"
mkdir -p "$STATE"

say() {
  echo "$*"
  # launched from the application menu there is no terminal: use a desktop notification
  if [ ! -t 1 ] && command -v notify-send >/dev/null 2>&1; then
    notify-send -i "$HERE/web/public/icon.svg" "AZURE2 Plotter" "$*" 2>/dev/null || true
  fi
}

pick_python() {
  if [ -n "${AZPLOT_PYTHON:-}" ]; then echo "$AZPLOT_PYTHON"; return; fi
  local p
  for p in "$HERE/.venv/bin/python3" "$HOME/miniconda3/envs/AZURE2/bin/python3"; do      # the first: the one of the README
    if [ -x "$p" ]; then echo "$p"; return; fi
  done
  command -v python3
}

# never through a proxy: http_proxy is often set for the whole computer, and this address is the computer itself
healthy() {
  if command -v curl >/dev/null 2>&1; then
    curl --noproxy '*' -fsS -m 2 "$URL/api/health" 2>/dev/null
  else
    "$(pick_python)" -c 'import sys, urllib.request as u; sys.stdout.write(u.build_opener(u.ProxyHandler({})).open(sys.argv[1], timeout=2).read().decode())' \
      "$URL/api/health" 2>/dev/null
  fi
}
server_pid() { healthy | sed -n 's/.*"pid":[[:space:]]*\([0-9]*\).*/\1/p'; }
# this script's server, or one that start.py runs in a terminal
is_ours() { [ -n "$1" ] && tr '\0' ' ' < "/proc/$1/cmdline" 2>/dev/null | grep -qE "uvicorn server:app|(^|[ /])start\.py( |$)"; }

# Is the server that answers on $PORT this folder's copy of the app (not another user's or another clone's)?
is_this_app() {
  local pid
  pid="$(server_pid)"
  is_ours "$pid" || return 1
  tr '\0' '\n' < "/proc/$pid/cmdline" 2>/dev/null | grep -qxF -- "$HERE" && return 0
  [ "$(readlink "/proc/$pid/cwd" 2>/dev/null)" = "$HERE" ]
}
port_busy() { (exec 3<>"/dev/tcp/$HOST/$1") 2>/dev/null; }

# Sets PORT: where this app already runs, else the first free port from the default on. An explicit AZPLOT_PORT
# is used as it is. Status 1: every port is taken.
find_port() {
  [ -z "${AZPLOT_PORT:-}" ] || return 0
  local p free=""
  for p in $(seq "$DEFAULT_PORT" "$LAST_PORT"); do
    if port_busy "$p"; then
      use_port "$p"
      is_this_app && return 0
    elif [ -z "$free" ]; then
      free="$p"
    fi
  done
  use_port "${free:-$DEFAULT_PORT}"
  [ -n "$free" ]
}

open_browser() {
  [ "${NO_BROWSER:-0}" = 1 ] && return
  if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$URL" >/dev/null 2>&1 &
  else
    echo "Open $URL in your browser."
  fi
}

# Says why web/dist must be (re)built, or nothing if it is up to date. A crash or forced power-off
# right after a build can leave dist files that exist but are empty (written, not yet on disk):
# the page is then blank, so an empty or missing file counts as "not built".
build_problem() {
  local idx="$HERE/web/dist/index.html" a n=0
  [ -f "$idx" ] || { echo "web/dist/index.html is missing"; return; }
  [ -s "$idx" ] || { echo "web/dist/index.html is empty"; return; }
  for a in $(grep -o '/assets/[^"]*' "$idx"); do
    [ -f "$HERE/web/dist$a" ] || { echo "web/dist$a is missing"; return; }
    [ -s "$HERE/web/dist$a" ] || { echo "web/dist$a is empty"; return; }
    case "$a" in *.js) n=$((n + 1)) ;; esac
  done
  [ "$n" -gt 0 ] || { echo "web/dist/index.html names no script"; return; }
  a="$(find "$HERE/web/src" "$HERE/web/public" "$HERE/web/index.html" "$HERE/web/package.json" "$HERE/CITATION.cff" \
           -newer "$idx" -print -quit 2>/dev/null)"
  [ -z "$a" ] || echo "${a#"$HERE/"} is newer than the build"
}
needs_build() { [ -n "$(build_problem)" ]; }

# The server reads web/dist on every request but its Python code only at startup: after an update the page
# can call a route the running process lacks (2026-12-17: POST /api/plotly answered 405 "Method Not Allowed").
# /api/health reports "code", the hash of the Python code the process loaded; codehash.py hashes the files now.
# Says why the server is older than its code, or nothing when it is current. Status 2: cannot tell.
server_problem() {
  local h ran now
  h="$(healthy)" || { echo "not running"; return 2; }
  now="$("$(pick_python)" "$HERE/codehash.py" "$HERE" 2>/dev/null)"
  [ -n "$now" ] || { echo "cannot hash the code with $(pick_python)"; return 2; }
  ran="$(printf '%s' "$h" | sed -n 's/.*"code":[[:space:]]*"\([0-9a-f]*\)".*/\1/p')"
  if [ -z "$ran" ]; then
    echo "it does not report its code version, so it predates that check"
  elif [ "$ran" != "$now" ]; then
    echo "it runs code $ran, the files are now $now"
  fi
  return 0
}

# A menu launch does not read ~/.bashrc, so nvm's node is not on PATH, and /usr/bin may hold an
# older system node (18) that Vite 8 refuses (it needs ^20.19 or >=22.12). Find one that works.
node_ok() {
  command -v npm >/dev/null 2>&1 && command -v node >/dev/null 2>&1 || return 1
  node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>22||(a===22&&b>=12)||(a===20&&b>=19)?0:1)' 2>/dev/null
}
find_npm() {
  node_ok && return 0
  local nvm_dir="${NVM_DIR:-$HOME/.nvm}" d
  if [ -s "$nvm_dir/nvm.sh" ]; then
    # shellcheck disable=SC1091
    . "$nvm_dir/nvm.sh" >/dev/null 2>&1 && node_ok && return 0
  fi
  for d in $(ls -d "$nvm_dir"/versions/node/*/bin 2>/dev/null | sort -V -r); do
    PATH="$d:$PATH"
    node_ok && { export PATH; return 0; }
  done
  return 1
}

build_web() {
  if ! find_npm; then
    [ -s "$HERE/web/dist/index.html" ] || { say "No node >= 20.19 with npm found, and there is no usable page build ($(build_problem))."; exit 1; }
    say "No node >= 20.19 with npm found: the page sources changed but the old build is being served."
    return
  fi
  echo "Building the page (web/dist): $(build_problem)…"
  # npm writes .package-lock.json when it installs: older than package.json, or not there, means packages are missing
  ( cd "$HERE/web" && { [ ! package.json -nt node_modules/.package-lock.json ] || npm install --no-audit --no-fund; } && npm run build ) >>"$LOG" 2>&1 \
    || { say "Building the page failed; see $LOG"; exit 1; }
  # put the new files on disk now, so a crash just after the build cannot leave them empty
  sync -f "$HERE/web/dist/index.html" 2>/dev/null || sync
}

kill_server() {
  local pid="$1"
  kill "$pid"
  for _ in $(seq 1 40); do kill -0 "$pid" 2>/dev/null || break; sleep 0.25; done
  kill -0 "$pid" 2>/dev/null && kill -9 "$pid"
  rm -f "$PIDF"
  echo "Stopped AZURE2 Plotter (pid $pid)."
}

stop_server() {
  local pid
  pid="$(cat "$PIDF" 2>/dev/null)"
  is_ours "$pid" || pid="$(server_pid)"
  if ! is_ours "$pid"; then
    echo "AZURE2 Plotter is not running."
    rm -f "$PIDF"
    return 0
  fi
  kill_server "$pid"
}

start_server() {
  # one launch at a time (a double-click in the menu): the second waits, then finds the server up
  if command -v flock >/dev/null 2>&1; then
    exec 9>"$HERE/state/start.lock"
    flock -w 90 9 || { say "Another launch is still starting the server."; exit 1; }
  fi
  # under the lock, so two launches cannot pick different ports
  find_port || { say "Ports $DEFAULT_PORT to $LAST_PORT are all in use. Choose one yourself: AZPLOT_PORT=9000 $0"; exit 1; }
  # before the "already running" check: a running server reads web/dist from disk on every request,
  # so rebuilding repairs a stale or broken page without a restart (an open tab offers a reload)
  needs_build && build_web
  if healthy >/dev/null; then
    local why pid
    why="$(server_problem)" || why=""      # cannot tell (no python to hash the files): leave it running
    pid="$(server_pid)"
    if [ -z "$why" ]; then
      echo "AZURE2 Plotter is already running at $URL (pid $pid)."
      open_browser
      return 0
    fi
    # the process that answered on $PORT, not the pid file (which another port's server may have written)
    if ! is_ours "$pid"; then
      say "The server at $URL (pid $pid) is older than its code ($why), but this script did not start it: restart it yourself."
      open_browser
      return 0
    fi
    say "The server was running older code ($why): restarting it."
    kill_server "$pid"
  fi
  [ -n "${AZPLOT_PORT:-}" ] || [ "$PORT" = "$DEFAULT_PORT" ] \
    || say "Port $DEFAULT_PORT is used by another program, so this copy opens at $URL."
  local py
  py="$(pick_python)"
  echo "=== $(date '+%F %T') starting with $py" >>"$LOG"
  cd "$HERE" || exit 1
  setsid nohup "$py" -m uvicorn server:app --host "$HOST" --port "$PORT" --app-dir "$HERE" \
    >>"$LOG" 2>&1 </dev/null 9>&- &
  local child=$!
  for _ in $(seq 1 80); do
    healthy >/dev/null && break
    if ! kill -0 "$child" 2>/dev/null; then
      say "The server did not start. Last lines of $LOG: $(tail -n 5 "$LOG")"
      exit 1
    fi
    sleep 0.25
  done
  if ! healthy >/dev/null; then
    say "The server did not answer within 20 s; see $LOG"
    exit 1
  fi
  echo "$(server_pid)" >"$PIDF"
  echo "AZURE2 Plotter running at $URL (pid $(cat "$PIDF")). Stop it with: $0 stop"
  open_browser
}

NO_BROWSER=0
CMD=start
for a in "$@"; do
  case "$a" in
    stop|restart|status|start|check-build|check-server) CMD="$a" ;;
    --foreground|-f) CMD=foreground ;;
    --no-browser) NO_BROWSER=1 ;;
    -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
    *) echo "unknown argument: $a"; exit 2 ;;
  esac
done

# start looks for its port itself, under the launch lock
case "$CMD" in stop|restart|status|check-server|foreground) find_port ;; esac

case "$CMD" in
  start) start_server ;;
  stop) stop_server ;;
  restart) stop_server; start_server ;;
  check-build)
    why="$(build_problem)"
    if [ -z "$why" ]; then echo "page build up to date"; else echo "page needs building: $why"; exit 1; fi ;;
  check-server)
    why="$(server_problem)"
    case "$?:$why" in
      0:) echo "server code up to date" ;;
      0:*) echo "server needs restarting: $why"; exit 1 ;;
      *) echo "cannot tell: $why"; exit 2 ;;
    esac ;;
  status)
    healthy >/dev/null || { echo "not running"; exit 1; }
    if why="$(server_problem)" && [ -n "$why" ]; then
      echo "running at $URL (pid $(server_pid)), but its code is older than the files: $0 restart"
    else
      echo "running at $URL (pid $(server_pid))"
    fi ;;
  foreground)
    healthy >/dev/null && { echo "Already running in the background (pid $(server_pid)); stop it first."; exit 1; }
    needs_build && build_web
    cd "$HERE" && exec "$(pick_python)" -m uvicorn server:app --host "$HOST" --port "$PORT" --app-dir "$HERE" ;;
esac
