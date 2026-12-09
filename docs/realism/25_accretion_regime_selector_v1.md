# Accretion regime selector v1 (physics: source parameter selection)

Status: contract, fixed 2026-12-09 before any validation run.  Parent:
`accretion_regime_selector_design_v1.md` (P0 prototype, P1 literature
check).  Thresholds below are the P1 values; they are not changed after a
result.

## What changes

A workflow option that turns physical accretion conditions into the
renderer's existing source flags, or refuses.

- `scripts/accretion_regime_selector_v1.py` (stdlib only) is the single
  implementation.  It is promoted from the P0/P1 prototype; the prototype
  file stays as the reference for R-G1.
- `run_pipeline.sh` gains `--accretion auto|classify` with its inputs
  (below), all prefixed `--accretion-` because `--mdot` is already a renderer
  flag.  A pre-pass at the top of the script removes them, calls the
  selector, appends its flags and re-reads the expanded arguments (so the
  paper-grade CLI validation sees the flags actually used).  In `auto` the
  selector writes `<output>.accretion.json`; `--output` is required there.
- `classify` prints the classification and derived values as JSON and
  renders nothing.  `auto` renders.
- v1 renders only the **thin** regime, on the Kerr-Schild thin route
  (`--metric kerr`, spin != 0, `--kerr-chart` absent or `ks`), with
  r_out <= 10000 r_s.  Every other regime exits 2 with the
  reason (hot flows need a GRMHD snapshot route, slim has no admitted model,
  super-Eddington needs the route-A flags; each is a later contract).

Not changed: Swift, Metal, `Params` ABI, any trace, emission, transfer or
interpreter code.  Without `--accretion` the pipeline behaves exactly as
before.

## Inputs and conventions

| input | flag | rule |
| --- | --- | --- |
| mass | `--bh-mass <kg>` (existing) | required with `--accretion`; finite, > 0 |
| accretion rate | `--accretion-mdot <x>` or `--accretion-mdot-msun-yr <x>` | exactly one; finite, > 0.  mdot = Mdot / Mdot_Edd, Mdot_Edd = 10 L_Edd / c^2, L_Edd = 4 pi G M c / kappa_es, kappa_es = 0.4 cm^2/g (the renderer's 0.04 m^2/kg) |
| spin | `--spin <a>` (existing) with `--metric kerr`; `--metric schwarzschild` means a = 0 | `--metric` must be given explicitly (route defaults differ); \|a\| <= 0.999 (the renderer clamps beyond it) |
| viscosity | `--accretion-alpha <x>` | default 0.1; 0.01 <= alpha <= 1 |
| feeding | `--accretion-feeding nucleus` \| `binary:<P_orb_days>,<M_donor_msun>` \| `wind` \| `rout:<r_s>` | required |

Constants: G = 6.674e-8, c = 2.998e10, Msun = 1.989e33 (cgs), yr = 3.156e7 s.
Derived ratio: l = mdot eta(a) / 0.1 = Mdot / Mdot_Edd(eta), the luminosity
ratio of a thin disk, which is what the renderer's `--disk-mdot-edd` means
(`thin_teff`).

## Decision rule (in this order)

| test | regime |
| --- | --- |
| mdot < 0.2 alpha^2 | `hot-adaf` |
| mdot < 0.07 alpha | `hot-lhaf` |
| l <= 0.3 | `thin` |
| l <= 1 | `slim` |
| otherwise | `super-eddington` |

Boundary band: for each edge x in {mdot/(0.2 alpha^2), mdot/(0.07 alpha),
l/0.3, l/1}, 1/3 <= x <= 3 adds that edge's name (`adaf|lhaf`, `hot|thin`,
`thin|slim`, `slim|super`) to `boundary`.  A boundary result renders with the
primary regime and is reported in the sidecar and on stderr.

## Derived values (thin regime)

| value | rule id | rule | emitted as |
| --- | --- | --- | --- |
| r_isco | `kerr-isco-bpt72` | Bardeen, Press & Teukolsky (the renderer's disk orbits +phi, so a < 0 is a retrograde disk) | not emitted: the renderer derives it from the spin |
| eta | `nt-eta` | eta = 1 - sqrt(1 - 2/(3 r_isco/M)) | `--disk-radiative-efficiency eta`: `thin-disk-visible-reference` does not derive it (it used 0.1 for every spin in the prototype runs); the MRI-eddy routes accept a matching value |
| l | `l-from-mdot` | l = mdot eta / 0.1 | `--disk-mdot-edd l` |
| max H/r | `hrad-ss73` | max of (3/4)(mdot/0.1)(1 - sqrt(r_in/r)) r_s / r over a 200-point log grid from 1.0001 r_in to r_out | recorded only |
| r_out, nucleus | `rsg-laor-netzer-89` | 0.5 x 2150 (M/1e9 Msun)^-2/9 l^4/9 alpha^2/9 r_s | `--rcp` |
| r_out, binary | `rl-eggleton-83-x0.9` | 0.9 R_L, R_L / a_orb = 0.49 q^2/3 / (0.6 q^2/3 + ln(1 + q^1/3)), q = M / M_donor, Kepler a_orb | `--rcp` |
| r_out, wind | `wind-no-rout` | none: exit 2 asking for `rout:` | - |
| r_out, explicit | `rout-explicit` | as given; must exceed 1.5 r_isco | `--rcp` |
| route limit | `ks-thin-rout-max` | r_out (or the override) <= 10000 r_s, else exit 2; `--metric kerr` and spin != 0 required to render | - |
| T_peak | `ss73-tpeak` | Newtonian zero-torque peak at 49/36 r_in, recorded for orientation only | recorded only |

Emitted flags (thin): `--source-model` (when absent), `--kerr-chart ks`
(when absent: `auto` resolves to BL under some certification flags),
`--disk-mdot-edd l`, `--disk-radiative-efficiency eta`, `--rcp r_out`.

Conflicts: with `--accretion auto` each of these exits 2:

- a flag the selector derives, or its renderer alias: `--disk-mdot-edd`,
  `--mdot-edd`, `--rcp`, `--disk-radiative-efficiency`, `--eta`,
  `--disk-peak-temperature`;
- a flag that changes the thin route's physics: `--disk-physics`,
  `--disk-physics-mode`, `--science-regime`, `--teff-model` other than `nt`,
  `--disk-mode` other than `thin`, `--kerr-chart` other than `ks`,
  `--source-model` other than an admitted thin route;
- a second occurrence of `--bh-mass`, `--spin`, `--metric`, `--kerr-chart`,
  `--source-model`, `--output`, `--disk-mode` or `--teff-model` (the renderer
  reads the first, so a duplicate would make the selector and the render
  disagree);
- no `--output`, or an output alias (`--image-out`, `--png-out`,
  `--py-output`);
- a value that is not a number.

Valid renderer aliases (`--kerr-chart kerr-schild`, `*-hq` routes,
upper-case route names) are refused too: v1 fails closed on spellings it
does not list.

An explicit `--accretion-override rcp=<x>` (only `rcp` in v1) is accepted
when x > 1.5 r_isco and x <= the route limit, and is recorded as a departure.

Source model emitted for thin: `thin-disk-visible-reference` unless the
command already names `mri-eddy-thin-disk-v1` (the only other route whose
outer-radius behaviour was measured); the chosen route is recorded.

## Sidecar `<output>.accretion.json`

Written by `auto` only: `schema: "accretion_regime_selector_v1"`, the
selector file's SHA-256 (`selectorSHA256`), every input with units, the
conventions (Mdot_Edd definition, kappa_es), regime, boundary, the four
thresholds as evaluated, every derived value with its rule id, the emitted
flags, departures, the source model, and `renderOutput` (the image path;
the render's own sidecar is `<hdr-out>.json`).  `classify` writes no file;
it prints the same record without `selectorSHA256`, `renderOutput` and
`sourceModel`.

## Validation (none run before this contract)

Products: the selector at this contract's commit; renders with build
`/private/tmp/bh_ks/dd_s1` (wip product of exp/s1-scene-v2, unchanged
renderer).

**Cases.**  The eight P1 cases of the design doc, with the P1 inputs.
Two of them (LMC X-3 and the quasar, both at l = 0.1) sit exactly on the
`thin|slim` band edge: l evaluates to 0.10000000000000002, so l/0.3 lands one
ulp inside the band and their `thin|slim` label is a rounding result.  R-G1 checks
the selector reproduces it; it is not evidence about the physics.  The
render scenes use l = 0.08 to stay off that edge.

**Render scenes.**  Camera camX 30, camZ 3, fov 60, roll 0, 640 x 360,
SSAA 1, disk-time 0, exposure auto, `--hdr-intermediate`.

| id | inputs |
| --- | --- |
| Q | M 1e8 Msun, mdot from l = 0.08 at a = 0.8, a 0.8, nucleus |
| X | M 7 Msun, mdot from l = 0.08 at a = 0.25, a 0.25, binary:1.7,3.6, `--accretion-override rcp=5000` (derived r_out ~1.7e5 exceeds the route limit) |

## Acceptance (fixed now)

**R-G1 (reference parity and anchors).**  For the eight cases, regime and
boundary equal the design-doc table, and every derived number equals the P1
prototype's output to relative 1e-12.  Because the selector is promoted from
the prototype, parity alone only proves the copy; these independent anchors
must also hold:

| anchor | reference | tolerance |
| --- | --- | --- |
| Mdot_Edd(1 Msun) = 10 L_Edd / c^2, kappa 0.4 | 1.39e18 g/s | 5e-3 |
| eta(0) | 1 - sqrt(8/9) | 1e-12 |
| eta(0.8) | 0.1221 (Novikov-Thorne table) | 1e-3 |
| r_isco(a -> -1) | 9 M | 1e-4 |
| selector r_out, quasar (1e8 Msun, l 0.1, alpha 0.1, nucleus) | 386.3 r_s (by hand) | 1e-3 |
| selector r_out, LMC X-3 (7 Msun, binary:1.7,3.6) | 1.745e5 r_s (Eggleton and Kepler by hand) | 5e-3 |

**R-G2 (edges).**  For alpha in {0.05, 0.1, 0.3} and a in {0, 0.8}, inputs at
each threshold times (1 - 1e-9) and (1 + 1e-9) fall on the documented sides,
and the boundary band switches at factors 1/3 and 3 the same way.

**R-G3 (refusal).**  Each case exits 2, starts no render (no image file),
and its `error: accretion:` line contains the expected reason
(`scripts/validate_accretion_regime_selector_v1.py`, `gate_rg3`, lists the
substrings): a hot-adaf, a hot-lhaf, a slim and a super-Eddington input;
`--accretion-feeding wind`; the X inputs without the override (r_out above
10000); `--accretion-override rcp=20000`; `rcp=0.5` (below 1.5 r_isco);
`--metric schwarzschild` in auto mode; `--metric kerr --spin 0`; mdot 0,
mdot -1, mdot `abc`; spin 0.9995 and -1; alpha 0.005; missing mass;
missing `--metric`; both rates; a duplicate `--spin`; no `--output`;
`--image-out`; `--kerr-chart bl`; `--teff-model power`; `--disk-mode thick`;
a non-thin `--source-model`; and each derived or physics flag listed under
Conflicts.

**R-G4 (thin render).**  Q and X with `--accretion auto`:

- exit 0; ray terminal ledger complete with 0 invalid and 0 step-limit rays;
  0 non-finite HDR values;
- the render sidecar's `diskMdotEdd`, `rcp` and `diskRadiativeEfficiency`
  equal the emitted flags (relative 1e-6), and the emitted eta equals
  1 - E_isco(a) of the render's spin;
- the render sidecar's `kerrChart` is
  `outgoing-cartesian-kerr-schild-thin-surface-v1`, and the selector reports
  no boundary;
- X records the override as a departure (derived and used r_out);
- `<output>.accretion.json` carries every field listed above.

**R-G5 (no change without the flag).**  These two commands, without
`--accretion`, each with `--hdr-out <file> --output <file>` added, give HDR
raws byte-identical to the same commands run from a checkout of the parent
commit (same build):

1. `--maxSteps 20000 --preset realistic --bh-mass 1.989e38 --fcol 1.0
   --background off --look linear --spin 0.8 --metric kerr --kerr-chart ks
   --source-model mri-eddy-volume-v1 --disk-mode thin --realism-profile
   mri-eddy-thin-disk-v1 --disk-volume-ks-v1 1 --thin-limb-law
   grey-eddington-mono-v1 --disk-model flow --disk-turbulence 0.8
   --disk-precision-texture 0.0 --disk-cloud-coverage 0.0
   --disk-cloud-optical-depth 10.0 --disk-cloud-aspect 1.5 --teff-model nt
   --presentation-mode camera-rendered --disk-cloud-porosity 0
   --mri-eddy-physics v2 --disk-cloud-relief 1.0 --disk-mdot-edd 0.001
   --camX 30 --camZ 0.4 --fov 57.3 --roll 7 --rcp 20 --tile-size 64 --width
   640 --height 360 --ssaa 1 --disk-time 0 --exposure-mode auto
   --hdr-intermediate` (the T3 scene at preview size);
2. `--source-model thin-disk-visible-reference --width 640 --height 360
   --hdr-intermediate`.

**R-G6 (separation).**  The implementation diff touches only `scripts/`,
`Blackhole/run_pipeline.sh` and `docs/`.

A failure is reported as a failure.  Thresholds are not changed after a
result.

## Prototype findings before this contract (not scored)

Thin routes at physical outer radii (`/private/tmp/bh_ks/regime/rout/`,
camera camX 30, camZ 3, fov 60, 640 x 360, SSAA 1):

| route | spin | rcp [r_s] | result |
| --- | --- | --- | --- |
| W3 flags (KS thin, MRI texture) | 0.8 | 20, 386, 5000 | exit 0, 0 failed rays (21, 25, 29 s) |
| same | 0.8 | 170000 | 52 step-limit rays at `--maxSteps` 20000, 100000 and 400000: the KS loop caps a ray at 40000 steps (`ks_primary_ray.metalh`) whatever `--maxSteps` says; why these rays need that many steps was not diagnosed |
| `thin-disk-visible-reference`, KS chart | 0.8 | 386, 5000, 10000 | exit 0, 0 failed rays |
| same | 0.25 | 5000 | exit 0, 0 failed rays |
| same | 0.25 | 20000, 60000, 174000 | 17, 210, 684 step-limit rays (camZ 10 at 174000: 864) |
| same, Schwarzschild route | 0 | 30 | exit 0 |
| same, Schwarzschild route | 0 | 386, 1000, 2500, 5000 | 16 step-limit rays each |
| same, `--kerr-chart bl` (camX 30, camZ 8, fov 40, rcp 30) | 0.0001 to 0.5 | 30 | 1585 to 3396 step-limit rays at every spin tried |

Every failure failed closed (the renderer refused to write a partial image).
`thin-disk-visible-reference` used eta 0.1 at every spin unless
`--disk-radiative-efficiency` was given.

Found on the way (separate work, not this contract): with the same camera,
Kerr at a = +-1e-4 and Schwarzschild show the Doppler-bright side on
opposite sides, because the Schwarzschild route's disk orbits -phi and the
Kerr routes' +phi.  Separate contract: doc 26 on branch `exp/schwarzschild-orbit-sense`.

## Audit before commit

A Verification Agent audited the draft (contract, selector, validator,
pre-pass; no renders).  Physics and units were confirmed (Mdot_Edd,
l = 10 eta mdot against `thin_teff`, H/r, r_sg, Eggleton, ISCO/eta,
T_peak).  Fixed before this commit: renderer aliases `--eta` and
`--mdot-edd` bypassed the conflict check; first- versus last-occurrence
reads could make the selector and the render use different spins; spin
above the renderer's 0.999 clamp; R-G3 did not check the reason; override
below the ISCO; `auto` chart resolution to BL; output aliases and a sidecar
written into the repository root; sidecar wording; the l = 0.1 knife edge;
R-G1 circularity (anchors added); R-G5 not written down; physics-changing
flags not refused; non-numeric values.  While fixing the validator, R-G1 and
R-G2 were run once as a development check of the validator itself (both
passed); they are not scored and are rerun at the contract commit.

## Risks

- Thresholds are order-of-magnitude literature values from one model family
  (hot flows) or conventions (0.3, 1); the boundary band carries that.
- The self-gravity radius is an upper bound (measured edges ~0.22 r_sg).
- v1 renders one regime; the selector's value until later contracts is
  mostly classification and refusal.
- The route limit (10000 r_s) is one camera's measurement; another
  grazing camera could fail closed below it.  A failure is a closed failure
  of the render, not a wrong image.
- Real X-ray binary disks (~10^5 r_s) cannot be rendered whole until the
  step-limit failure beyond 10^4 r_s is diagnosed and fixed (later ticket).
