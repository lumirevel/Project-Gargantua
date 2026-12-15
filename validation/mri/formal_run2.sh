#!/bin/bash
BH_REPO="${BH_REPO:-$(cd "$(dirname "$0")" && git rev-parse --show-toplevel)}"; BH_MRI_TOOLS="$BH_REPO/validation/mri"
# Formal run 2 of local-realization-mosaic-v1 (gates V1.1). Float buffers only.
set -u
W=$HOME/bh_toolchain/mri_work; O=$W/formal2; mkdir -p $O
R=$BH_MRI_TOOLS/render_mosaic_v1.sh; A=$W/mosaic64_v1.bin
FB=$W/dd_mosaic/Build/Products/Release/Blackhole; UB=$W/dd_nomip/Build/Products/Release/Blackhole
r() { # name bin ssaa
  local n=$1 b=$2 s=$3 ds=""; [ $s -gt 1 ] && ds="--downsample $s"
  BH_BIN=$b bash $R $A $O/$n.png --width $((1920*s)) --height $((1080*s)) $ds --tile-size 64 \
    --linear32-intermediate --hdr-out $O/$n.f32 > $O/$n.log 2>&1; echo "$n rc=$?"
}
r F1 $FB 1; r F2 $FB 2; r F4 $FB 4; r U1 $UB 1; r U4 $UB 4
BH_BIN=$FB bash $R $A $O/M9.png --width 1920 --height 1080 --tile-size 64 --debug > $O/M9.log 2>&1; echo "M9 collisions rc=$?"
shasum -a 256 $FB $UB $A > $O/inputs.sha256
