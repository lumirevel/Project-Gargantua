#!/bin/bash
BH_REPO="${BH_REPO:-$(cd "$(dirname "$0")" && git rev-parse --show-toplevel)}"; BH_MRI_TOOLS="$BH_REPO/validation/mri"
# Scene addendum (SCENE env): V2 image gates (I1-I3) + f_col F3, same harness/thresholds, new scene args.
set -u
WT="${WT:-$BH_REPO}"; export BH_PROJECT_ROOT="$WT"; cd "$WT"
W=$HOME/bh_toolchain/mri_work; O=${1:-$W/w17_char}; mkdir -p $O/p7
T=$BH_MRI_TOOLS; A=$W/formal_time_v2/lib.bin; B=${BIN:-$W/dd_bloom/Build/Products/Release/Blackhole}
read -r -a SC <<< "${SCENE:?set SCENE to the scene arguments}"
git -C "$WT" rev-parse HEAD > $O/head.txt; git -C "$WT" status --short > $O/status.txt
r() { local n=$1 s=$2 ds=""; [ $s -gt 1 ] && ds="--downsample $s"
  BH_BIN=$B bash $T/render_mosaic_v1.sh $A $O/$n.png "${SC[@]}" --width $((1920*s)) --height $((1080*s)) $ds --tile-size 64 --metric kerr --spin 0.9 \
    --disk-time 37 --linear32-intermediate --hdr-out $O/$n.f32 > $O/$n.log 2>&1; echo "$n rc=$?"; rm -f $O/$n.collisions.bin; }
r U1 1; r U2 2; r U4 4
BH_BIN=$B bash $T/render_mosaic_v1.sh $A $O/M9.png "${SC[@]}" --width 1920 --height 1080 --tile-size 64 --metric kerr --spin 0.9 --disk-time 37 --debug > $O/M9.log 2>&1; echo "M9 rc=$?"
/usr/bin/python3 -I $T/eval_mode4_img.py $O img.json > $O/img.log 2>&1; echo "img eval rc=$?"
R=$W/proto_atm/render_nofcol.sh
for f in 1.25 1.1 1.0; do BH_BIN=$B bash $R $A $O/p7/u_$f.png "${SC[@]}" --fcol $f --width 1920 --height 1080 --tile-size 64 --metric kerr --spin 0.9 \
  --disk-time 37 --linear32-intermediate --hdr-out $O/p7/u_$f.f32 > $O/p7/u_$f.log 2>&1; echo "u_$f rc=$?"; rm -f $O/p7/u_$f.collisions.bin; done
BH_BIN=$B bash $R $A $O/p7/dbg.png "${SC[@]}" --fcol 1.0 --width 1920 --height 1080 --tile-size 64 --metric kerr --spin 0.9 --disk-time 37 --debug > $O/p7/dbg.log 2>&1; echo "dbg rc=$?"
/usr/bin/python3 -I $T/fcol/eval_f3.py $O/p7 > $O/f3.log 2>&1; echo "f3 rc=$?"
shasum -a 256 $0 $T/render_mosaic_v1.sh $R $T/eval_mode4_img.py $T/fcol/eval_f3.py $A $B > $O/inputs.sha256
