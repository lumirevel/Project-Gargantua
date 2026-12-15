#!/bin/bash
BH_REPO="${BH_REPO:-$(cd "$(dirname "$0")" && git rev-parse --show-toplevel)}"; BH_MRI_TOOLS="$BH_REPO/validation/mri"
# Characterization (unscored) image set for mode 4: U1/U2/U4 float buffers + M9 collisions at one time.
set -u
WT="${WT:-$BH_REPO}"
export BH_PROJECT_ROOT="$WT"; cd "$WT"
W=$HOME/bh_toolchain/mri_work; O=${2:-$W/char_mode4}; mkdir -p $O
R=$BH_MRI_TOOLS/render_mosaic_v1.sh; A=$1; TM=${3:-37}
B=$W/dd_mosaic/Build/Products/Release/Blackhole
r() { local n=$1 s=$2 ds=""; [ $s -gt 1 ] && ds="--downsample $s"
  BH_BIN=$B bash $R $A $O/$n.png --width $((1920*s)) --height $((1080*s)) $ds --tile-size 64 --metric kerr --spin 0.9 \
    --disk-time $TM --linear32-intermediate --hdr-out $O/$n.f32 > $O/$n.log 2>&1; echo "$n rc=$?"; }
r U1 1; r U2 2; r U4 4
BH_BIN=$B bash $R $A $O/M9.png --width 1920 --height 1080 --tile-size 64 --metric kerr --spin 0.9 --disk-time $TM --debug > $O/M9.log 2>&1; echo "M9 rc=$?"
