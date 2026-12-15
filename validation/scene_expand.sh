#!/bin/bash
# Gate: every scene file expands (extends chain, ${VAR}, duplicate keys).
set -u
BH_REPO="${BH_REPO:-$(cd "$(dirname "$0")" && git rev-parse --show-toplevel)}"
B="${BH_BIN:?set BH_BIN to the renderer binary}"
cd "$BH_REPO"
n=0; bad=0
while IFS= read -r f; do
  n=$((n + 1))
  if ! "$B" --scene "$f" --print-scene-args > /dev/null 2> /tmp/bh_scene_expand.err; then
    echo "FAIL $f: $(head -1 /tmp/bh_scene_expand.err)"; bad=$((bad + 1))
  fi
done < <(find scenes -name '*.json' | sort)
echo "$n scene files, $bad failed"
echo "SCENE EXPAND: $([[ $bad -eq 0 ]] && echo PASS || echo FAIL)"
exit $((bad > 0))
