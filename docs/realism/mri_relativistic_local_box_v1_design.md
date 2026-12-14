# MRI relativistic local box v1: design

Status: **design and local verification**. This is not a contract. Before any
formal GPU production or renderer change, a contract with pre-registered gates
is written and approved, as `local-realization-mosaic-v1` was.

Parent: `mri_local_realization_mosaic_v1.md`. Its Kerr extension (V1.2) lists
this as an open limitation: every tile is a Newtonian box with q = 1.5 and
ν_z = Ω, at every radius.

## 1. Local frame of a Kerr circular orbit

Take a prograde circular geodesic at Boyer–Lindquist radius r (G = M = c = 1).
Nearby fluid obeys Hill-type equations in the comoving frame. That frame's
radial and azimuthal axes rotate relative to Fermi–Walker gyroscopes. Per
proper time:

| quantity | closed form |
|---|---|
| frame rate Ω_f | r^(-3/2) |
| κ²/Ω_f² | (r² − 6r + 8a√r − 3a²) / (r² − 3r + 2a√r) |
| ν_z²/Ω_f² | (r² − 4a√r + 3a²) / (r² − 3r + 2a√r) |
| proper shear S/Ω_f | q = 2 − κ²/(2Ω_f²) |

The sum κ² + ν_z² = 2Ω_f² holds exactly. It is the trace-free (Ricci-flat)
vacuum tidal tensor. It follows that a Newtonian shearing box in frame units
ω₀ = Ω_f reproduces the local dynamics exactly when it has:

- `qshear = q` for the shear, the Coriolis force and the tidal force,
  so that κ² = 2(2 − q)Ω_f²;
- an independent vertical gravity ν_z/Ω_f = √(2q − 2).

The relativistic local box is therefore a **one-parameter family in
q ∈ [1.5, 2)**. Spin and radius enter only through q(r, a).

| r / r_ISCO | a = 0 | a = 0.9 | a = 0.998 |
|---|---|---|---|
| 1.02 | 1.981 | 1.981 | 1.982 |
| 1.25 | 1.833 | 1.848 | 1.886 |
| 2 | 1.667 | 1.705 | 1.770 |
| 5 | 1.556 | 1.589 | 1.635 |
| 8 | 1.533 | 1.559 | 1.593 |

The table gives q. The visible inner disk covers q ≈ 1.5–2 for every spin.
Even at a = 0 the inner disk is not a q = 1.5 box.

This corrects an earlier statement. Coordinate-time quantities such as
−dlnΩ/dlnr and κ/Ω_coord seemed to require κ and the shear to move in
opposite directions. Measured in the comoving frame, they do not.

**Checks.**

- *Independent derivation.* A symbolic evaluation of the comoving shear tensor
  of the circular congruence gives S/Ω_f. It agrees with the closed forms to
  1e-14. The script is `~/bh_toolchain/mri_tools/kerr_local_box.py` (sympy).
- *Gyroscope precession.* Ω_f = r^(-3/2) equals the rate of the radial axis
  relative to a gyroscope, 2π√(1 − 3/r + 2a r^(-3/2)) per orbit, converted to
  proper time.
- *Newtonian limit.* At r → ∞, q → 1.5 and ν_z/Ω_f → 1.

The renderer-side module is `Blackhole/scripts/kerr_local_box_params.py`
(closed forms, numpy only).

## 2. AthenaK problem generator

`strat_cool.cpp` (in `~/bh_toolchain/athenak/gpu_kit/`) gains
`<problem>/nuz_over_omega`, default 1:

- The module's stratified gravity uses ω₀² z. The pgen adds the difference,
  −(ν_z² − ω₀²) ρ z, to the momentum equation.
- The gravity work term, the initial hydrostatic atmosphere (H² = T₀/ν_z²) and
  the vertical boundary extrapolation all use ν_z².
- `gpu_kit/make_input_rel.sh N SEED TLIM OUT Q NUZ [TCOOL_OMEGA]` writes the
  input. The box is 2H × 4H × 8H with H = c_s/ν_z.

**Cooling choice (open; needs approval in the contract).**
t_cool · S = 1.5, i.e. t_cool Ω_f = 1.5/q. This is the Newtonian t_cool = 1/Ω,
carried by the shear rate that powers the heating. The proper orbital
frequency has no dynamical role in the comoving box, so tying the cooling to it
was rejected.

## 3. Local verification (CPU, Apple M-series, serial)

| test | setup | result |
|---|---|---|
| bitwise regression | default ν_z, 16/H, t = 2, production input; new binary vs. pre-change binary | history and all 6 VTK dumps byte-identical |
| epicyclic frequency | box-mean radial momentum, β = 1e8, 8/H, t = 40 | κ = 1.0001 (q 1.5), 0.5477 (q 1.85), 0.2000 (q 1.98); expected 1, 0.5477, 0.2000 |
| vertical frequency | box-mean vertical momentum (centre-of-mass mode) | ν_z = 1.0004, 1.3006, 1.4006; expected 1, 1.3, 1.4 |
| negative control | q 1.85, ν_z 1.3 input on the pre-change binary | ν_z = 1.007, which **fails** as required |
| MRI sanity | β = 100, 8/H, 15 orbits; q 1.5 / ν 1 vs. q 1.85 / ν 1.3 | stable, not saturated (§3.1) |

The first verification attempt compared the pre-change binary with itself.
Two source copies landed in the same second, so `make` skipped the rebuild.
The tests above were rerun after a forced rebuild, and the binary was checked
to contain `nuz_over_omega`.

### 3.1 MRI sanity (8/H, under-resolved, qualitative only)

α is defined as (Reynolds + Maxwell) / (T₀ · mass). On the same definition
the 32/H production gives 0.030.

| box | α, orbits 5–10 | α, orbits 10–15 | mass change | NaN / errors |
|---|---|---|---|---|
| q 1.5, ν_z 1 | 0.0001 | 0.0004 | −3.5e-5 | none |
| q 1.85, ν_z 1.3 | 0.0013 | 0.0022 | −7.8e-5 | none |

At 8/H the β = 100 toroidal MRI is barely resolved: about 5 cells per fastest
wavelength. **Neither box saturates within 15 orbits**, so these numbers are
not saturated stresses.

What the runs do establish:

- the generalized box runs stably,
- it conserves mass to 1e-4,
- the q = 1.85 box develops stress earlier.

Saturated α per q-bin needs ≥ 32/H on GPU (§4).

## 4. Mosaic plan (later steps)

1. **Tile family.** GPU boxes at q ∈ {1.6, 1.7, 1.8, 1.9, 1.96}, plus the
   existing q = 1.5 boxes. Use ≥ 2 seeds each at 64/H, same health checks as
   the v1 production.
2. **Tile selection.** A mosaic tile at radius r uses realizations from the
   q-bin nearest to q(r, a). Fields from different q are never blended inside
   a tile; the half-overlap windows blend only neighbouring tiles. The
   q-quantization error is reported.
3. **Thickness.** The physical H = c_s/ν_z enters the tile size in ln r. This is
   an atlas-mapping change, in a separate commit from any physics change.
4. **Gates.** Contract V2 pre-registers:
   - per-q-bin α and flux statistics,
   - the q(r, a) mapping test,
   - the V1.1 image gates at a = 0 and a = 0.9.

## 4a. Tile-scale mapping (implemented as a prototype, not yet under contract)

`build_mri_mosaic_atlas.py --kerr-spin A` sizes each 2H × 4H tile from the
comoving box:

- **Thickness.** H = c_s/ν_z (proper), with c_s fixed by the Newtonian
  convention c_s = (H/r)_N · r^(-1/2). It follows that
  H = (H/r)_N · r / √(2q − 2).
- **Radial extent.** Proper radial length gives
  dr_BL = dℓ · √Δ / r, so du/du_N = √Δ / (r √(2q − 2)).
- **Azimuthal extent.** The box is Lorentz-contracted in the ZAMO frame, so
  dφ/dφ_N = r² / (√(2q − 2) · γ · √A). γ is the fluid Lorentz factor
  relative to the ZAMO; it is checked against α·u^t to 1e-6.
- **Inside the ISCO** there is no circular orbit. The factors are held at
  their ISCO values there. This continues the texture; it is not a model of
  the plunging region.

| a = 0.9 | r / r_ISCO = 1.1 | 2 | 8 |
|---|---|---|---|
| radial tile extent vs. v3 | 0.43 | 0.66 | 0.90 |
| azimuthal tile extent vs. v3 | 0.53 | 0.72 | 0.92 |

**Layout.** Tiles are uniform in s(r) = ∫ du/du_tile. Each tile row takes its
azimuthal tile count from its centre radius.

**Guards.** The periodicity guards receive the per-row tile coordinate
(`tileCoordinateRows`) and the per-row predicted box mode
(`predictedBoxModeRows`). This is an optional extension of
`scripts/mri_morphology_metrics.py`. Without those keys its results are
unchanged.

**Spin binding.** The sidecar records `mapping.kerrSpin`. The renderer refuses
a Kerr-scaled mosaic whose spin differs from the render spin by more than
1e-6. A Schwarzschild metric counts as spin 0.

**Prototype checks.**

- Without `--kerr-spin`, the new builder reproduces `mosaic64_v3.bin`
  byte for byte.
- `mosaic64_v4_kerr09.bin` (a = 0.9, same 187 tiles, seed 7):
  - guards pass, and the negative control fails;
  - 12,914 tile placements (v3: 5,208);
  - sd ln F 0.427 (v3: 0.424).
- The default profile-7 route is still byte-identical to `cbbe5a0`.
- A spin-0 render with the a = 0.9 atlas is refused with exit code 3.
- In a 1600 × 900 render at a = 0.9, the per-radius sd ln T is unchanged
  within realization noise: 0.055–0.15 for both v3 and v4.

**Not done.** The V1.1/V1.2 image gates have not been run on v4. A contract
amendment fixing this mapping, and its open choice of the c_s convention, comes
first.

## 5. Risks

- The box keeps Newtonian thermodynamics and non-relativistic gas. That is
  valid while c_s ≪ c, as for a thin disk. It is not valid for slim disks.
- No radial inflow or plunging-region physics. Inside the ISCO there is no
  circular orbit, so the mapping refuses r < r_ISCO.
- Near q → 2, κ → 0 and the epicyclic period exceeds the run length.
  Saturation statistics at q = 1.96 need a longer run or explicit
  verification.
- The cooling convention (§2) is a model choice. It sets the flux-fluctuation
  amplitude.
