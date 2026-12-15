#!/bin/bash
BH_REPO="${BH_REPO:-$(cd "$(dirname "$0")" && git rev-parse --show-toplevel)}"; BH_MRI_TOOLS="$BH_REPO/validation/mri"
# Kerr a=0.9 formal run of local-realization-mosaic-v1 (gates V1.2/K1). Float buffers only.
set -u
W=$HOME/bh_toolchain/mri_work; O=$W/formal_kerr09; mkdir -p $O
R=$BH_MRI_TOOLS/render_mosaic_v1.sh; A=$W/mosaic64_v3.bin
FB=$W/dd_mosaic/Build/Products/Release/Blackhole; UB=$W/dd_nomip/Build/Products/Release/Blackhole
r() { # name bin ssaa
  local n=$1 b=$2 s=$3 ds=""; [ $s -gt 1 ] && ds="--downsample $s"
  BH_BIN=$b bash $R $A $O/$n.png --width $((1920*s)) --height $((1080*s)) $ds --tile-size 64 --metric kerr --spin 0.9 \
    --linear32-intermediate --hdr-out $O/$n.f32 > $O/$n.log 2>&1; echo "$n rc=$?"
}
r F1 $FB 1; r F2 $FB 2; r F4 $FB 4; r U1 $UB 1; r U4 $UB 4
BH_BIN=$FB bash $R $A $O/M9.png --width 1920 --height 1080 --tile-size 64 --metric kerr --spin 0.9 --debug > $O/M9.log 2>&1; echo "M9 collisions rc=$?"
shasum -a 256 $FB $UB $A > $O/inputs.sha256
# K2 radial coverage at a=0.998
BH_BIN=$FB bash $R $A $O/K2.png --width 1920 --height 1080 --tile-size 64 --metric kerr --spin 0.998 --debug > $O/K2.log 2>&1; echo "K2 rc=$?"
