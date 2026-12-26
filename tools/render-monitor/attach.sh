# shellcheck shell=bash
# Sourced by run_pipeline.sh and run_scene.sh. When the render monitor is
# running, the script starts itself again through attach.py, so that the monitor
# shows the render. Otherwise nothing changes. BH_RENDER_MONITOR=0 turns this off;
# =timing shows only that a timed render runs, so that nothing is sent meanwhile.
render_monitor_attach() {  # SCRIPT [ARG ...]
  # Already shown (launch.py sets the event pipe), or no render at all.
  [[ "${BH_RENDER_MONITOR:-1}" != 0 && -z "${BH_RENDER_EVENT_FD:-}" ]] || return 0
  [[ -z "${BH_PRINT_CMD:-}${BH_PRINT_GRMHD_PREPROCESS_CMD:-}" ]] || return 0
  local arg python
  for arg in "$@"; do
    case "$arg" in
      -h|--help|--serve|--print-*|classify|--accretion=classify) return 0 ;;
    esac
  done
  (exec 3<>"/dev/tcp/127.0.0.1/${BH_RENDER_MONITOR_PORT:-3737}") 2>/dev/null || return 0
  for python in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    if "$python" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
      exec "$python" "$(dirname "${BASH_SOURCE[0]}")/attach.py" /bin/bash "$@"
    fi
  done
  echo "note: the render monitor needs Python 3.10 or later; this render is not shown there" >&2
}
