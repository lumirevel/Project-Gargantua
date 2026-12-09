# Accretion regime selector v1: result (doc 25)

Status: **PASS** (R-G1 to R-G6), 2026-12-09.  Contract:
`25_accretion_regime_selector_v1.md` at 3ec1758.  Implementation: 68a96aa
(`scripts/accretion_regime_selector_v1.py`, the `--accretion` pre-pass in
`Blackhole/run_pipeline.sh`, `scripts/validate_accretion_regime_selector_v1.py`).
Report: `/private/tmp/bh_ks/regime/val1/c/report.json` (scratch, not
committed).

## Declared deviation (product line only)

The contract named the build `/private/tmp/bh_ks/dd_s1`.  The first R-G4/R-G5
attempt (`val1/b`) started no render: the pipeline's product guard refused
that build ("current cached renderer product triplet not found") because it
was built from exp/s1-scene-v2 renderer sources, which differ from this
branch's (fe13602).  All gates were rerun once (`val1/c`) with a build made
from 68a96aa (`/private/tmp/bh_ks/dd_regime`); the parent checkout at
fe13602 has the same renderer sources and accepted the same build.  No
threshold, case or scene changed.

## Results

| gate | result | detail |
| --- | --- | --- |
| R-G1 | PASS | 8 cases: regime and boundary as in the design table, worst relative difference to the prototype 4.6e-16; 7 anchors within tolerance (Mdot_Edd(1 Msun) 1.3910e18 g/s; eta(0) exact; eta(0.8) 0.122139; r_isco(a -> -1) 8.999997 M; r_sg quasar 386.33 r_s; LMC X-3 r_out 1.7446e5 r_s) |
| R-G2 | PASS | 24 edge checks (4 edges x 3 alpha x 2 spins), sides and band switches as documented |
| R-G3 | PASS | 35 refusal cases, each exit 2 with the expected reason, no image written |
| R-G4 | PASS | Q and X below |
| R-G5 | PASS | T3 preview command and `thin-disk-visible-reference` default: HDR raws byte-identical to the parent checkout |
| R-G6 | PASS | diff fe13602..68a96aa touches only `scripts/`, `docs/`, `Blackhole/run_pipeline.sh` |

R-G4 renders (camX 30, camZ 3, fov 60, 640 x 360, SSAA 1, KS chart):

| scene | emitted | rays | sidecar |
| --- | --- | --- | --- |
| Q (1e8 Msun, a 0.8, l 0.08, nucleus) | `--kerr-chart ks --disk-mdot-edd 0.08 --disk-radiative-efficiency 0.122139 --rcp 349.86` | 191,764 disk, 3,084 horizon, 35,552 escape; 0 invalid, 0 step limit | regime thin, no boundary; max H/r 0.050; T_peak 1.16e5 K |
| X (7 Msun, a 0.25, l 0.08, binary:1.7,3.6, override rcp=5000) | `--kerr-chart ks --disk-mdot-edd 0.08 --disk-radiative-efficiency 0.066893 --rcp 5000` | 195,111 disk, 3,877 horizon, 31,412 escape; 0 invalid, 0 step limit | departure recorded: derived r_out 1.7446e5, used 5000; T_peak 5.4e6 K |

Both HDR raws are finite; the render sidecars' `diskMdotEdd`, `rcp` and
`diskRadiativeEfficiency` equal the emitted flags.

## What this does and does not show

- Shown: the selector classifies the eight reference objects as the P1
  literature check does, refuses every regime and input it cannot render
  with a stated reason, and drives the existing thin route with consistent
  l, eta and r_out without changing any command that does not use it.
- Not shown: that the thresholds are right for a given object (they are
  order-of-magnitude literature values; the boundary band carries that),
  or anything about hot, slim or super-Eddington rendering (refused in v1).
- Before this change `thin-disk-visible-reference` rendered every spin with
  eta 0.1 unless told otherwise; through the selector it now gets the
  Novikov-Thorne eta of the spin.

## Remaining risks

- The route limit (10,000 r_s) and the KS-only restriction come from a few
  probe cameras; another camera can fail closed below the limit (a closed
  failure, not a wrong image).
- Whole X-ray binary disks (~10^5 r_s) need the step-limit failure beyond
  10^4 r_s diagnosed and fixed first.
- The Schwarzschild route's disk orbits the opposite way to the Kerr routes'
  (found in this work, handled separately on exp/schwarzschild-orbit-sense);
  the selector does not render a = 0, so it is not affected.

## Rebase onto doc 26 before merge (2026-12-09)

To merge into wip by fast-forward, this branch was rebased from fe13602 onto
exp/schwarzschild-orbit-sense (abfa62a, doc 26 PASS).  Content unchanged;
commit ids above refer to the pre-rebase history:

| pre-rebase | after rebase | commit |
| --- | --- | --- |
| 04c12b6 | 1007860 | design v1 + P0 prototype |
| b9848a4 | b962d4a | P1 literature check |
| 1c0d9d3 | 085caae | P1 thin bound and self-gravity cross-check |
| 3ec1758 | beb6321 | doc 25 contract v1 |
| 68a96aa | 521009d | selector and `--accretion` pre-pass |
| 2cb6548 | 86e290d | doc 25 result v1 |

All six gates were rerun on the rebased tree (product built from 86e290d,
parent checkout abfa62a for R-G5 and R-G6): R-G1 to R-G6 PASS, R-G4 Q and X
with 0 invalid and 0 step-limit rays, R-G5 byte-identical.  The rebase does
not touch the R-G4 routes (Kerr KS; doc 26 S-G5 shows them byte-identical).
