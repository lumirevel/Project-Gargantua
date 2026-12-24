#!/bin/bash
# Keeps the render monitor running: starts it at login and again if it stops.
#
#   service.sh install     build, copy to the user's Library and start (also: update)
#   service.sh uninstall   stop it and no longer start it at login; records stay
#   service.sh status
#
# The service runs a copy, because launchd may not read the Documents folder and
# iCloud can evict files there. Run install again after changing the server.
set -euo pipefail

LABEL=com.blackhole.render-monitor
SOURCE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVER="$HOME/Library/Application Support/Blackhole Render Monitor Server"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/blackhole-render-monitor.log"
PORT="${PORT:-3737}"
DOMAIN="gui/$(id -u)"

fail() {
  echo "error: $*" >&2
  exit 1
}

find_node() {
  local node
  for node in /opt/homebrew/bin/node /usr/local/bin/node "$(command -v node || true)"; do
    if [[ -x "$node" ]] && "$node" -e '
      const [major, minor] = process.versions.node.split(".").map(Number);
      process.exit(major > 22 || (major === 22 && minor >= 12) ? 0 : 1)'; then
      echo "$node"
      return
    fi
  done
  fail "Node.js 22.12 or later is needed"
}

loaded() {
  launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1
}

answers() {
  curl -fs -m 2 -o /dev/null "http://127.0.0.1:$PORT/api/runs"
}

stop() {
  loaded || return 0
  launchctl bootout "$DOMAIN/$LABEL" || true
  for _ in {1..50}; do
    loaded || return 0
    sleep 0.1
  done
  fail "the service does not stop"
}

install_service() {
  local node
  node="$(find_node)"
  [[ -d "$SOURCE/node_modules" ]] || fail "run first: npm --prefix tools/render-monitor ci"
  (cd "$SOURCE" && "$node" node_modules/typescript/bin/tsc)
  stop
  ! answers || fail "another server uses port $PORT; stop it first"
  mkdir -p "$SERVER" "$(dirname "$PLIST")" "$(dirname "$LOG")"
  rsync -a --delete --exclude /node_modules/typescript --exclude /node_modules/@types \
    "$SOURCE/dist" "$SOURCE/web" "$SOURCE/node_modules" "$SOURCE/package.json" "$SERVER/"
  python3 - "$PLIST" "$LABEL" "$node" "$SERVER" "$PORT" "$LOG" <<'PY'
import plistlib
import sys

path, label, node, server, port, log = sys.argv[1:]
with open(path, "wb") as file:
    plistlib.dump({
        "Label": label,
        "ProgramArguments": [node, "dist/main.js"],
        "WorkingDirectory": server,
        "EnvironmentVariables": {"PORT": port},
        "RunAtLoad": True,
        "KeepAlive": True,
        "StandardOutPath": log,
        "StandardErrorPath": log,
    }, file)
PY
  launchctl bootstrap "$DOMAIN" "$PLIST"
  for _ in {1..100}; do
    if answers; then
      echo "running, also after login: http://127.0.0.1:$PORT/"
      return
    fi
    sleep 0.1
  done
  fail "the server does not answer; see $LOG"
}

case "${1:-}" in
  install) install_service ;;
  uninstall)
    stop
    rm -f "$PLIST"
    echo "stopped; it no longer starts at login"
    ;;
  status)
    if loaded; then echo "service: on"; else echo "service: off"; fi
    if answers; then echo "server: answers on port $PORT"; else echo "server: no answer on port $PORT"; fi
    ;;
  *) fail "use: service.sh install | uninstall | status" ;;
esac
