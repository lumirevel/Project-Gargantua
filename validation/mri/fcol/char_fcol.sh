#!/bin/bash
BH_REPO="${BH_REPO:-$(cd "$(dirname "$0")" && git rev-parse --show-toplevel)}"; BH_MRI_TOOLS="$BH_REPO/validation/mri"
# Characterization / formal harness for docs/realism/mri_profile7_color_factor_v1.md.
# usage: char_fcol.sh OUTDIR   (OLD = dd_mosaic build before the change, NEW = dd_fcol)
set -u
WT="${WT:-$BH_REPO}"
export BH_PROJECT_ROOT="$WT"; cd "$WT"
W=$HOME/bh_toolchain/mri_work; O=$1; mkdir -p $O/other $O/p7 $O/m6
OLD=$W/dd_mosaic; NEW=${NEW_DD:-$W/dd_fcol}
H5="${BH_MRI_SNAPSHOT_H5:-$HOME/Documents/개인 프로젝트/Blackhole/data/mri/shearing_box_snapshot.h5}"
L=$W/formal_time_v2/lib.bin
git rev-parse HEAD > $O/head.txt; git status --short > $O/status.txt
# --- old-source phase: pipeline renders with the OLD build need the pre-change sources in the tree
CHANGED="Blackhole/Metal/Compose/helpers.metalh Blackhole/run_pipeline.sh"; BK=$O/bk; mkdir -p $BK
for f in $CHANGED; do cp "$f" "$BK/$(basename $f)"; done
restore() { for f in $CHANGED; do cp "$BK/$(basename $f)" "$f"; done; }
trap restore EXIT
for f in $CHANGED; do git show 81f946c:"$f" > "$f"; done; chmod +x Blackhole/run_pipeline.sh
git diff --quiet 81f946c -- $CHANGED && echo "old sources in place" >> $O/f1.log
for sm in canonical-visible-disk-v1 physics-constrained-cinematic-disk-v1 grmhd-surrogate-disk-v1 cinematic-physical-disk-v1 \
          volumetric-visible-disk-v1 slim-disk-visible-v1 mri-eddy-thin-disk-v1 thin-disk-visible-reference; do
  BH_DERIVED_DATA_PATH=$OLD ./Blackhole/run_pipeline.sh --source-model $sm --width 320 --height 180 \
    --output $O/other/${sm}_old.png > $O/other/${sm}_old.log 2>&1; echo "$sm old rc=$?" >> $O/f1.log; done
BH_DERIVED_DATA_PATH=$OLD BH_MRI_SHEARING_BOX_HDF5="$H5" ./Blackhole/run_pipeline.sh --source-model mri-shearing-box-disk-v1 \
  --width 320 --height 180 --output $O/m6/old_default.png > $O/m6/old_default.log 2>&1; echo "m6 old default rc=$?" >> $O/f1.log
restore; trap - EXIT; git diff --stat >> $O/f1.log
# --- F1: other profiles byte-identical (old vs new build, same pipeline script)
: > $O/f1.txt
for sm in canonical-visible-disk-v1 physics-constrained-cinematic-disk-v1 grmhd-surrogate-disk-v1 cinematic-physical-disk-v1 \
          volumetric-visible-disk-v1 slim-disk-visible-v1 mri-eddy-thin-disk-v1 thin-disk-visible-reference; do
  BH_DERIVED_DATA_PATH=$NEW ./Blackhole/run_pipeline.sh --source-model $sm --width 320 --height 180 \
    --output $O/other/${sm}_new.png > $O/other/${sm}_new.log 2>&1; echo "$sm new rc=$?" >> $O/f1.log
  if [ -s $O/other/${sm}_old.png ]; then cmp -s $O/other/${sm}_old.png $O/other/${sm}_new.png; echo "$sm $?" >> $O/f1.txt
  else echo "$sm norender" >> $O/f1.txt; fi
done
for rp in observational cinematic physical-flow; do
  for b in old new; do dd=$OLD; [ $b = new ] && dd=$NEW
    $dd/Build/Products/Release/Blackhole --output $O/other/rp_${rp}_$b.collisions.bin --image-out $O/other/rp_${rp}_$b.png \
      --realism-profile $rp --width 320 --height 180 --metric kerr --spin 0.9 --fcol 1.0 > $O/other/rp_${rp}_$b.log 2>&1
    echo "rp $rp $b rc=$?" >> $O/f1.log; rm -f $O/other/rp_${rp}_$b.collisions.bin; done
  if [ -s $O/other/rp_${rp}_old.png ]; then cmp -s $O/other/rp_${rp}_old.png $O/other/rp_${rp}_new.png; echo "rp-$rp $?" >> $O/f1.txt
  else echo "rp-$rp norender" >> $O/f1.txt; fi
done
# --- F2: profile 7 explicit f_col >= 1.24 byte-identical (old vs new)
R=$W/proto_atm/render_nofcol.sh; : > $O/f2.txt
for f in 1.25 1.3; do for b in old new; do dd=$OLD; [ $b = new ] && dd=$NEW
  BH_BIN=$dd/Build/Products/Release/Blackhole bash $R $L $O/p7/f${f}_$b.png --fcol $f --width 960 --height 540 --tile-size 64 --metric kerr \
    --spin 0.9 --disk-time 37 --linear32-intermediate --hdr-out $O/p7/f${f}_$b.f32 > $O/p7/f${f}_$b.log 2>&1; rm -f $O/p7/f${f}_$b.collisions.bin; done
  cmp -s $O/p7/f${f}_old.f32 $O/p7/f${f}_new.f32; echo "f$f $?" >> $O/f2.txt; done
# --- F3: profile 7 explicit f_col < 1.24 honored, against the independent recolor (new build, SSAA 1 1920x1080)
NB=$NEW/Build/Products/Release/Blackhole
for f in 1.25 1.1 1.0; do BH_BIN=$NB bash $R $L $O/p7/u_$f.png --fcol $f --width 1920 --height 1080 --tile-size 64 --metric kerr --spin 0.9 \
  --disk-time 37 --linear32-intermediate --hdr-out $O/p7/u_$f.f32 > $O/p7/u_$f.log 2>&1; echo "u $f rc=$?" >> $O/f1.log; rm -f $O/p7/u_$f.collisions.bin; done
BH_BIN=$NB bash $R $L $O/p7/dbg.png --fcol 1.0 --width 1920 --height 1080 --tile-size 64 --metric kerr --spin 0.9 --disk-time 37 --debug > $O/p7/dbg.log 2>&1
/usr/bin/python3 -I $BH_MRI_TOOLS/fcol/eval_f3.py $O/p7 > $O/f3.log 2>&1; echo "f3 rc=$?" >> $O/f1.log
# --- F4: M6 default route (pipeline): new default == explicit --fcol 1.0; old default == stored baseline
for c in "new default" "new explicit10"; do set -- $c; dd=$OLD; [ $1 = new ] && dd=$NEW; ex=(); [ $2 = explicit10 ] && ex=(--fcol 1.0)
  BH_DERIVED_DATA_PATH=$dd BH_MRI_SHEARING_BOX_HDF5="$H5" ./Blackhole/run_pipeline.sh --source-model mri-shearing-box-disk-v1 \
    --width 320 --height 180 ${ex[@]+"${ex[@]}"} --output $O/m6/$1_$2.png > $O/m6/$1_$2.log 2>&1; echo "m6 $1 $2 rc=$?" >> $O/f1.log; done
: > $O/f4.txt
cmp -s $O/m6/new_default.png $O/m6/new_explicit10.png; echo "newDefault==explicit1.0 $?" >> $O/f4.txt
cmp -s $O/m6/old_default.png $W/renders/base_probe.png; echo "oldDefault==storedBaseline $?" >> $O/f4.txt
cmp -s $O/m6/new_default.png $O/m6/old_default.png; echo "newDefault==oldDefault $?" >> $O/f4.txt
for d in $OLD $NEW; do shasum -a 256 $d/Build/Products/Release/Blackhole $d/Build/Products/Release/default.metallib; done > $O/inputs.sha256
shasum -a 256 $R $0 $BH_MRI_TOOLS/fcol/eval_f3.py $L >> $O/inputs.sha256
cat $O/f1.txt $O/f2.txt $O/f4.txt; tail -12 $O/f3.log
git -C "$WT" diff --numstat 81f946c c9b5aca > $O/f5_numstat.txt; git -C "$WT" diff -U0 81f946c c9b5aca -- Blackhole > $O/f5.diff
/usr/bin/python3 -I $BH_MRI_TOOLS/fcol/eval_fcol.py $O > $O/gates.log 2>&1; echo "gates rc=$?"; cat $O/gates.log
