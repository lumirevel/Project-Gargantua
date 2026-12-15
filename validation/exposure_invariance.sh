#!/bin/bash
# Gate: the linear radiance frame does not depend on interpreter exposure.
# Renders the hero scene (960x540, linear32 route) at fixed exposure EV 0
# and EV 2 and compares the --hdr-out frames byte for byte.
#   background off   must be identical (gate)
#   background stars reported only (known coupling, physics_interpreter_boundary_v1.md)
# Needs BH_BIN (Release renderer) and BH_MRI_V2_LIBRARY. OUT defaults to a new
# directory under ~/bh_toolchain/route_probe.
set -u
BH_REPO="${BH_REPO:-$(cd "$(dirname "$0")" && git rev-parse --show-toplevel)}"
B="${BH_BIN:?set BH_BIN to the renderer binary}"
: "${BH_MRI_V2_LIBRARY:?set BH_MRI_V2_LIBRARY}"
O="${OUT:-$HOME/bh_toolchain/route_probe/exposure_invariance_$(date +%Y%m%d_%H%M%S)}"
mkdir -p "$O"; export BH_PROJECT_ROOT="$BH_REPO"; cd "$BH_REPO"
render() { # name bg ev
  "$B" --scene scenes/w13_hero_1080p.json --width 960 --height 540 --downsample 1 --tile-size 64 \
    --linear32-intermediate --exposure-mode fixed --exposure-ev "$3" --background "$2" \
    --output "$O/$1.bin" --image-out "$O/$1.png" --hdr-out "$O/$1.f32" > "$O/$1.log" 2>&1
  local rc=$?
  if [[ $rc -ne 0 || ! -s "$O/$1.f32" ]]; then echo "$1: render failed rc=$rc (see $O/$1.log)"; return 1; fi
  echo "$1: $(shasum -a 256 "$O/$1.f32" | cut -c1-16) $(/usr/bin/grep -m1 -o '^exposure=[^ ]*' "$O/$1.log")"
}
ok=1
render off_ev0 off 0 && render off_ev2 off 2 || ok=0
if [[ $ok -eq 1 ]] && cmp -s "$O/off_ev0.f32" "$O/off_ev2.f32"; then
  echo "background off: linear frame exposure-invariant PASS"
else
  echo "background off: FAIL"; ok=0
fi
if render stars_ev0 stars 0 && render stars_ev2 stars 2; then
  cmp -s "$O/stars_ev0.f32" "$O/stars_ev2.f32" \
    && echo "background stars: linear frame exposure-invariant (info)" \
    || echo "background stars: linear frame depends on exposure (known coupling, info)"
else
  echo "background stars: render failed (info)"
fi
echo "EXPOSURE INVARIANCE: $([[ $ok -eq 1 ]] && echo PASS || echo FAIL)"
exit $((1 - ok))
