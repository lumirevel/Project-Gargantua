#!/bin/bash
BH_REPO="${BH_REPO:-$(cd "$(dirname "$0")" && git rev-parse --show-toplevel)}"; BH_MRI_TOOLS="$BH_REPO/validation/mri"
# Formal run of contract docs/realism/mri_local_realization_mosaic_time_v2.md (atlas mode 4, v2).
set -u
WT="${WT:-$BH_REPO}"
export BH_PROJECT_ROOT="$WT"; cd "$WT"
W=$HOME/bh_toolchain/mri_work; O=$W/formal_time_v2; mkdir -p $O/neg $O/sweep $O/reg
T=$BH_MRI_TOOLS; R=$T/render_mosaic_v1.sh
S=$W/seq_q19_o18_24
H5="${BH_MRI_SNAPSHOT_H5:-$HOME/Documents/개인 프로젝트/Blackhole/data/mri/shearing_box_snapshot.h5}"
B=$W/dd_mosaic/Build/Products/Release/Blackhole
git -C "$WT" rev-parse HEAD > $O/head.txt; git -C "$WT" status --short > $O/status.txt
# build + C3b (M6) probe
BH_DERIVED_DATA_PATH=$W/dd_mosaic BH_MRI_SHEARING_BOX_HDF5="$H5" ./Blackhole/run_pipeline.sh --source-model mri-shearing-box-disk-v1 \
  --width 320 --height 180 --output $O/C3b_probe.png > $O/build.log 2>&1; echo "build+probe rc=$?"
cmp $O/C3b_probe.png $W/renders/base_probe.png > /dev/null 2>&1; echo "C3b $?" > $O/c3b.txt
LIBARGS=(--seq $S/s1:18.0:24.01 $S/s2:18.0:24.01 --source-provenance $W/hc32_q1.9_2seed_o24.provenance.json --box-q 1.9 \
  --kerr-spin 0.9 --h-over-r 0.05 --rmin 0.5 --rmax 30 --life-orbits 0.75)
# library under test (contract command) and the S2b control (v1 ln blend, same maps and floor)
/usr/bin/python3 -I "$WT/Blackhole/scripts/build_mri_mosaic_time_library.py" "${LIBARGS[@]}" --out $O/lib.bin > $O/lib.log 2>&1; echo "library rc=$?"
/usr/bin/python3 -I "$WT/Blackhole/scripts/build_mri_mosaic_time_library.py" "${LIBARGS[@]}" --marginal ln --out $O/control_v1.bin > $O/control.log 2>&1; echo "control rc=$?"
A=$O/lib.bin
rr() { BH_BIN=$B bash $R "$@"; }
# C3c: v1 path
/usr/bin/python3 -I "$WT/Blackhole/scripts/build_mri_mosaic_time_library.py" --seq $HOME/bh_toolchain/athenak/mac_rel/runs/hc_q1.9_s1:19.0:20.01 \
  --source-provenance $W/hc_q1.9.provenance.json --box-q 1.9 --kerr-spin 0.9 --h-over-r 0.05 --rmin 0.5 --rmax 30 --life-orbits 0.75 \
  --marginal ln --flux-floor 1e-4 --out $O/reg/v1.bin > $O/reg/v1.log 2>&1; echo "v1 rebuild rc=$?"
: > $O/c3c.txt
cmp $O/reg/v1.bin $W/formal_time_v1/lib.bin > /dev/null 2>&1; echo "texture $?" >> $O/c3c.txt
for t in 0 50; do rr $O/reg/v1.bin $O/reg/C1_t$t.png --width 480 --height 270 --tile-size 64 --metric kerr --spin 0.9 --debug --disk-time $t > $O/reg/C1_t$t.log 2>&1
  cmp $O/reg/C1_t$t.collisions.bin $W/formal_time_v1/C1_t$t.collisions.bin > /dev/null 2>&1; echo "collisions$t $?" >> $O/c3c.txt
  cmp $O/reg/C1_t$t.png $W/formal_time_v1/C1_t$t.png > /dev/null 2>&1; echo "png$t $?" >> $O/c3c.txt; done
# C1
for t in 0 50; do rr $A $O/C1_t$t.png --width 480 --height 270 --tile-size 64 --metric kerr --spin 0.9 --debug --disk-time $t > $O/C1_t$t.log 2>&1; echo "C1 t=$t rc=$?"; done
# C2
rr $A $O/C2_first.png --width 1280 --height 720 --tile-size 64 --metric kerr --spin 0.9 --disk-time 0 --trace-hdr-direct off \
  --disk-time-sweep 0:119:1 --disk-time-sweep-dir $O/sweep > $O/C2_sweep.log 2>&1; echo "C2 sweep rc=$?"
: > $O/c2.txt
for k in 0 50 119; do
  rr $A $O/C2_direct$k.png --width 1280 --height 720 --tile-size 64 --metric kerr --spin 0.9 --disk-time $k --trace-hdr-direct off > $O/C2_direct$k.log 2>&1
  cmp $O/sweep/f$(printf %03d $k).png $O/C2_direct$k.png > /dev/null 2>&1; echo "C2 $k $?" >> $O/c2.txt
done
# C3a
rr $W/mosaic64_v5_kerr09_area.bin $O/C3a_F1.png --width 1920 --height 1080 --tile-size 64 --metric kerr --spin 0.9 \
  --linear32-intermediate --hdr-out $O/C3a_F1.f32 > $O/C3a.log 2>&1
cmp $O/C3a_F1.f32 $W/formal_v14/F1.f32 > /dev/null 2>&1; echo "C3a $?" > $O/c3a.txt
# C4 negatives
/usr/bin/python3 -I - "$A" "$O/neg" <<'PY'
import json, shutil, sys, os
A, N = sys.argv[1], sys.argv[2]; base = json.load(open(A + '.json'))
def make(name, mutate, flip=False):
    shutil.copy(A, f'{N}/{name}.bin')
    if flip:
        with open(f'{N}/{name}.bin', 'r+b') as f: f.seek(12345 * 16); b = f.read(1); f.seek(12345 * 16); f.write(bytes([b[0] ^ 1]))
    d = json.loads(json.dumps(base)); mutate(d); json.dump(d, open(f'{N}/{name}.bin.json', 'w'))
make('ok', lambda d: None)
make('byteflip', lambda d: None, flip=True)
make('builderhash', lambda d: d['builder'].__setitem__('scriptSHA256', '0' * 64))
make('missingsource', lambda d: d['sources'][3].__setitem__('path', '/nonexistent/flux.00003.npz'))
make('wrongcontract', lambda d: (d.__setitem__('contract', 'local-realization-mosaic-time-v0'), d['mapping'].__setitem__('contract', 'local-realization-mosaic-time-v0')))
make('header', lambda d: d['mapping'].__setitem__('snapshotsPerSequence', d['mapping']['snapshotsPerSequence'] - 1))
make('v1contract', lambda d: (d.__setitem__('contract', 'local-realization-mosaic-time-v1'), d['mapping'].__setitem__('contract', 'local-realization-mosaic-time-v1')))
# v2 sidecar on a texture whose header texel 7.y is 0 (payload hash re-recorded so only the header check can reject)
import hashlib, struct
shutil.copy(A, f'{N}/h7zero.bin')
with open(f'{N}/h7zero.bin', 'r+b') as f: f.seek(7 * 16 + 4); f.write(struct.pack('<f', 0.0))
d = json.loads(json.dumps(base)); d['atlasSHA256'] = hashlib.sha256(open(f'{N}/h7zero.bin', 'rb').read()).hexdigest()
json.dump(d, open(f'{N}/h7zero.bin.json', 'w'))
PY
# a project root whose time builder differs by one byte
OR=$O/neg/other_root; mkdir -p $OR/Blackhole/scripts
for f in build_shearing_box_atlas.py build_shearing_box_atlas_stack.py mri_scientific_identity.py build_mri_mosaic_time_library.py; do cp "$WT/Blackhole/scripts/$f" $OR/Blackhole/scripts/; done
echo "# other builder" >> $OR/Blackhole/scripts/build_mri_mosaic_time_library.py
neg() { local n=$1 lib=$2; shift 2; rr $lib $O/neg/$n.png --width 160 --height 90 --tile-size 64 --metric kerr "$@" > $O/neg/$n.log 2>&1
  echo "$n $? $(grep -m1 -E '^error' $O/neg/$n.log)" >> $O/c4.txt; }
: > $O/c4.txt
neg ok $O/neg/ok.bin --spin 0.9
neg byteflip $O/neg/byteflip.bin --spin 0.9
neg builderhash $O/neg/builderhash.bin --spin 0.9
( export BH_PROJECT_ROOT=$OR; neg builder_other_root $O/neg/ok.bin --spin 0.9 )
neg missingsource $O/neg/missingsource.bin --spin 0.9
neg wrongcontract $O/neg/wrongcontract.bin --spin 0.9
neg header $O/neg/header.bin --spin 0.9
neg v1contract $O/neg/v1contract.bin --spin 0.9
neg h7zero $O/neg/h7zero.bin --spin 0.9
neg spin0 $O/neg/ok.bin --spin 0.0
neg spin095 $O/neg/ok.bin --spin 0.95
neg sweep_nontime $W/mosaic64_v5_kerr09_area.bin --spin 0.9 --trace-hdr-direct off --disk-time-sweep 0:2:1 --disk-time-sweep-dir $O/neg/sweep_nt
cat $O/c4.txt
# D, S
/usr/bin/python3 -I $T/char_mode4_ms.py "$WT" $A $O/stats.json --guards > $O/stats.log 2>&1; echo "stats rc=$?"
/usr/bin/python3 -I $T/char_v2_extra.py "$WT" $A $O/control_v1.bin $O/extra.json > $O/extra.log 2>&1; echo "extra rc=$?"
# I
$T/char_mode4_img.sh $A $O 37
/usr/bin/python3 -I $T/eval_mode4_img.py $O img.json > $O/img.log 2>&1; echo "img eval rc=$?"
shasum -a 256 $B $W/dd_mosaic/Build/Products/Release/default.metallib $A $A.json $W/renders/base_probe.png $W/formal_v14/F1.f32 \
  "$WT/Blackhole/scripts/build_mri_mosaic_time_library.py" $T/char_mode4_ms.py $T/char_v2_extra.py $T/eval_mode4_img.py $T/char_mode4_img.sh \
  $T/eval_time_v2.py $T/render_mosaic_v1.sh $0 $O/control_v1.bin $O/reg/v1.bin > $O/inputs.sha256
echo done
/usr/bin/python3 -I $T/eval_time_v2.py "$WT" $O > $O/gates.log 2>&1; echo "gates rc=$?"; tail -40 $O/gates.log | /usr/bin/grep -A20 "\"pass\""
