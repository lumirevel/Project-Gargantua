#!/bin/bash
BH_REPO="${BH_REPO:-$(cd "$(dirname "$0")" && git rev-parse --show-toplevel)}"; BH_MRI_TOOLS="$BH_REPO/validation/mri"
# usage: render_mosaic.sh ATLAS OUT.png [extra args...]
set -u
B=${BH_BIN:-$HOME/bh_toolchain/mri_work/dd_mosaic/Build/Products/Release/Blackhole}
A=$1; OUT=$2; shift 2
BH_MRI_MOSAIC_PROTOTYPE=1 "$B" --output "${OUT%.png}.collisions.bin" --image-out "$OUT" \
  --realism-profile mri-shearing-box-data-v1 --disk-model atlas --teff-model grmhd-hybrid --disk-mode thin \
  --disk-atlas-density-blend 1.0 --disk-atlas-temp-scale 1.0 --disk-atlas-vr-scale 0.0 --disk-atlas-vphi-scale 1.0 \
  --disk-turbulence 0.0 --disk-precision-texture 0.0 --disk-cloud-coverage 0.0 --disk-cloud-optical-depth 0.0 \
  --teff-T0 18000 --teff-r0 4.8 --teff-p 0.72 --fcol 1.25 --background off --look linear --presentation-mode scientific \
  --disk-atlas "$A" --disk-atlas-width 4096 --disk-atlas-height 1536 --disk-atlas-r-min 1 --disk-atlas-r-max 30 --disk-atlas-r-warp 1 \
  "$@"
