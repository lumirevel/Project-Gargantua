#!/bin/bash
BH_REPO="${BH_REPO:-$(cd "$(dirname "$0")" && git rev-parse --show-toplevel)}"; BH_MRI_TOOLS="$BH_REPO/validation/mri"
# V1.4 formal run: K1 image gates at a=0.9 on the v5 atlas, R3 spin binding. Float buffers only.
set -u
WT="${WT:-$BH_REPO}"
export BH_PROJECT_ROOT="$WT"; cd "$WT"
W=$HOME/bh_toolchain/mri_work; O=$W/formal_v14; mkdir -p $O
R=$BH_MRI_TOOLS/render_mosaic_v1.sh; A=$W/mosaic64_v5_kerr09_area.bin
FB=$W/dd_mosaic/Build/Products/Release/Blackhole; UB=$W/dd_nomip/Build/Products/Release/Blackhole
r() { # name bin ssaa
  local n=$1 b=$2 s=$3 ds=""; [ $s -gt 1 ] && ds="--downsample $s"
  BH_BIN=$b bash $R $A $O/$n.png --width $((1920*s)) --height $((1080*s)) $ds --tile-size 64 --metric kerr --spin 0.9 \
    --linear32-intermediate --hdr-out $O/$n.f32 > $O/$n.log 2>&1; echo "$n rc=$?"
}
for sp in 0.0 0.95 0.9; do
  BH_BIN=$FB bash $R $A $O/R3_$sp.png --width 320 --height 180 --tile-size 64 --metric kerr --spin $sp > $O/R3_$sp.log 2>&1
  echo "R3 spin $sp rc=$? $(grep -m1 'built for spin' $O/R3_$sp.log)"
done
r F1 $FB 1; r F2 $FB 2; r F4 $FB 4; r U1 $UB 1; r U4 $UB 4
BH_BIN=$FB bash $R $A $O/M9.png --width 1920 --height 1080 --tile-size 64 --metric kerr --spin 0.9 --debug > $O/M9.log 2>&1; echo "M9 collisions rc=$?"
shasum -a 256 $FB $UB $A $A.json > $O/inputs.sha256
