# Blackhole Renderer

## Scientific Claim Boundary

This worktree is a physics-informed relativistic renderer under active
promotion toward a conference-grade simulator. The production Metal path now
passes internal finite-observer Schwarzschild/Kerr `a=0`, exact-pole,
two-sided `a -> 0`, explicit past-directed `q=-k` launch, terminal-class,
mass-scaling, invalid-redshift rejection, RAW isolation, and HDF5-loading
gates. A separate versioned single-event observer buffer now supports static,
ZAMO, signed circular-equatorial, and custom local-boost frames in the actual
Metal ray/redshift path; its production pixel grid passes the binary64 tetrad
and contraction oracle. A scoped production worldline path now uploads
binary64-built parallel/Fermi-Walker schedules, retraces every primary ray at
global or rolling-shutter proper-time events, exports raw observer-frame
radiance, and fails closed on incomplete terminal ledgers. It is deliberately
limited to a frozen, fast-light physical thin-surface source. Scoped external
checks now pass for finite-ZAMO photon constants and Page-Thorne local flux
versus pinned SIM5. Pinned Gyoto's public `Worldline` API also passes a scoped
proper-time trajectory and parallel-transport comparison for a complete
Schwarzschild `r=24M` orbit and stable signed-Kerr circular orbits, including
the identical 72-event production schedule; this is one external
transported-worldline family, not broad observer promotion. Known HARM/KHARMA
primitive vectors also pass pinned pyharm/iharm/KHARMA preprocessing
identities. The MRI preview rejects camera-selected source overrides and
disk-wide Fourier reconstruction.

It does **not** yet claim a complete scientific accretion-flow simulation or
broad observer-worldline promotion: independent transported-worldline
reference families are only `1/2`, and slow light, horizon-regular production
freefall, per-step production invariant histories, bolometric annular energy
ledgers, calibrated electron/physical units, covariant GRMHD Metal transfer,
and independent endpoint/image/spectrum equality remain explicit blockers.

Run the auditable status report with:

```bash
python3 scripts/validate_phase_completion_audit.py
```

The expected result is `incomplete` until those promotion blockers pass. See
`docs/realism/14_external_benchmark_promotion_matrix.md` for the exact external
reference-code matrix and `docs/realism/observer_worldline_contract_v1.md` for
the camera/observer contract.

The separate `--science-certification paper-grade` authority gate is currently
closed. Its tracked ledger is `BLOCKED`; it exits before build, render, or
output creation. `--presentation scientific` remains an uncertified linear
audit mode and must not be described as paper-grade certification. The v1
validator, typed evidence schemas, and adversarial admission suite are:

```bash
python3 scripts/validate_scientific_promotion_ledger.py --default
python3 scripts/validate_paper_grade_admission.py
```

The signing command is intentionally disabled before it opens the real
authority key. Positive signing remains blocked until every one of the eleven
validators has a reproducible, content-addressed execution/input contract and
standard typed report output.

## Current Layout

Swift host:
- `Blackhole/main.swift`: thin entrypoint only
- `Blackhole/Sources/AppMain.swift`: app coordinator
- `Blackhole/Sources/CLI.swift`: flag parsing helpers
- `Blackhole/Sources/ParamsBuilder.swift`: resolved config + `PackedParams` construction
- `Blackhole/Sources/AccretionModel.swift`: disk-mode policy boundary
- `Blackhole/Sources/Renderer.swift`: orchestration only
- `Blackhole/Sources/RenderSetup.swift`: Metal device/library/pipeline setup
- `Blackhole/Sources/RenderExecution.swift`: trace/light/compose execution path
- `Blackhole/Sources/RenderOutputs.swift`: image + metadata writing
- `Blackhole/Sources/Resources.swift`: atlas/volume IO helpers
- `Blackhole/Sources/PackedParams.swift`: Swift/Metal ABI mirror + validation helpers

Metal side:
- `Blackhole/Metal/integral.metal`: include aggregator, kernel entry names stay stable
- `Blackhole/Metal/gr_math.metal`
- `Blackhole/Metal/disk_models.metal`
- `Blackhole/Metal/volume_rt.metal`
- `Blackhole/Metal/spectrum_visible.metal`
- `Blackhole/Metal/post_compose.metal`

Automation / regression:
- `Blackhole/run_pipeline.sh`: main build + run wrapper
- `run_pipeline.sh`: root wrapper that delegates to `Blackhole/run_pipeline.sh`
- `tests/baseline/manifest.json`: default regression/perf anchor
- `tests/baseline/extended_manifest.json`: extended branch coverage
- `docs/architecture.md`: runtime/config/ABI overview

Physics extension points:
- new disk-policy defaults/validation: `Blackhole/Sources/AccretionModel.swift`
- new Metal routing: `Blackhole/Metal/disk_models.metal`, `Blackhole/Metal/volume_rt.metal`

## Architecture Summary

Runtime flow:
1. `main.swift` -> `AppMain.run(arguments:)`
2. `CLI.parse` -> `ParamsBuilder.build`
3. `Renderer.render(config:params:)`
4. `RenderSetup.prepare(...)`
5. `RenderExecution.execute(...)`
6. `RenderOutputs` writes image + metadata

ABI boundary:
- `PackedParams` mirrors Metal `Params`
- debug checks:
  - `--print-packed-layout`
  - `--dump-packed-params <path>`
  - `--validate-packed-abi`

## One-Command Render

```bash
./run_pipeline.sh
```

Output defaults:
- `collisions.bin`
- `collisions.bin.json`
- `blackhole_gpu.png`

## Common Options

```bash
./run_pipeline.sh --width 1200 --height 1200 --preset interstellar --output blackhole_gpu.png
```

Notes:
- `--output *.png|*.ppm` controls final image output.
- `--output *.bin` controls collisions output path.
- Use one line (or `\` line continuation). Do not put options on a separate line alone.

More natural observational profile:
```bash
./run_pipeline.sh --width 1200 --height 1200 --preset realistic --presentation-mode eye --output blackhole_realistic.png
```

Presentation modes separate physical transport/source modeling from observer modeling:
- `--presentation-mode scientific` is the ideal-master/diagnostic presentation: no eye/camera response, no flare, no background by default.
- `--presentation-mode eye` is the recommended human-observer presentation for `--preset realistic`: no camera sensor noise/flare by default, observational thin-disk source profile, restrained human-vision color adaptation, and background context.
- `--presentation-mode cinema` enables camera/sensor/lens presentation defaults.
- `--scientific-master-out master.linear32f32` keeps an HDR32 scientific-master intermediate and defaults presentation to `scientific`.

The `realistic` preset leaves the geodesic/lensing implementation unchanged while changing presentation defaults; its image quality is not independent validation of that path:
- `--realism-profile physical` is the strict thin-disk baseline: NT-like color-temperature/emissivity, spectral emission, g-factor, and no phenomenological atmosphere/corona/microstructure layer.
- `--realism-profile observational` enables a phenomenological thin-disk surface layer for visual exploration. Its opacity is tied to a Shakura-Sunyaev-inspired radial proxy, but it is not a solved GRMHD or full radiative-transfer model.
- `--realism-profile cinematic` is the stronger look-development profile, not the strict science baseline.
- `--camera-profile scientific` applies a lens/sensor response only in a camera-rendered route; the `scientific` and `camera-raw` audit presentations reject non-ideal camera profiles.
- `--camera-profile cinema-digital` or `full-frame` shifts realism toward camera/lens/sensor behavior rather than modifying geodesic tracing.
- `--camera-profile-json path/to/profile.json` overrides the built-in camera response with explicit calibration parameters.
- `docs/camera_profile.example.json` is a starting point for a hand-fit camera response profile; `docs/camera_profiles/` contains sensor-physics-oriented examples.

Realism debug maps:
```bash
./run_pipeline.sh --preset realistic --realism-debug g --output debug_g.png
./run_pipeline.sh --preset realistic --realism-debug emissivity --output debug_emissivity.png
./run_pipeline.sh --preset realistic --realism-debug beaming --output debug_beaming.png
./run_pipeline.sh --preset realistic --realism-debug perturbation --output debug_perturbation.png
./run_pipeline.sh --preset realistic --realism-debug temperature --output debug_temperature.png
./run_pipeline.sh --preset realistic --realism-debug tau --output debug_tau.png
./run_pipeline.sh --preset realistic --realism-debug density --output debug_density.png
./run_pipeline.sh --preset realistic --realism-debug radial-tau --output debug_radial_tau.png
```

Debug values:
- `g`: raw frequency-shift factor map.
- `emissivity`: normalized Novikov-Thorne-like radial emissivity.
- `beaming`: relativistic transport beaming diagnostic; this is not an extra render multiplier.
- `photosphere`, `atmosphere`, `corona`: component-only contributions.
- `perturbation`: disk-coordinate turbulence/shear field.
- `hdr`: pre-tone-map HDR luminance map.
- `temperature`: observed thin-disk color-temperature proxy after g-factor and disk-space variation.
- `tau`: thin-atmosphere optical-depth proxy.
- `density`: disk-space density/opacity modulation proxy.
- `radial-tau`: thin-disk radial opacity baseline before turbulent modulation.
- `--camera-profile {ideal|scientific|cinema-digital|full-frame}`: post-render camera/lens/sensor response profile.
- `--camera-profile-json <path>`: custom camera calibration profile, for example `docs/camera_profile.example.json` or `docs/camera_profiles/imx455_full_frame_astro_like.json`.
- Direct response keys include `sceneMatrix`, `displayMatrix`, `sensorGain`, `fullWell`, `shoulderMix`, `blackLevel`, `vignette`, `chromaNoiseMix`, `rowNoise`, `toeStrength`, `saturation`, and `displayShoulder`.
- Physical camera keys include `fullWellElectrons`, `readNoiseElectrons`, `peakQuantumEfficiency`, `darkCurrentElectronsPerSecond`, `exposureSeconds`, `dsnuElectrons`, `prnuPercent`, `pixelPitchMicrons`, `lensFNumber`, `lensVignettingStops`, `psfSigmaPixels`, and `flareStrength`; these are converted to the renderer's internal camera response/noise/PSF parameters unless the direct keys or CLI overrides are provided.
- `--realism-profile {off|physical|observational|cinematic}`: thin-disk realism/presentation profile; use `physical` for strict comparisons and `observational`/`cinematic` for phenomenological surface structure.

## Kerr Render

```bash
./run_pipeline.sh --metric kerr --spin 0.92 --preset interstellar --output blackhole_kerr.png
```

Spin convention:
- `--spin` range is `[-0.999, 0.999]`
- negative spin is supported (retrograde disk convention)

Kerr tuning options (Swift side):
- `--kerr-radial-scale`
- `--kerr-azimuth-scale`
- `--kerr-impact-scale`
- `--kerr-substeps`
- `--kerr-escape-mult`

Disk flow options (streamline particle model):
- `--disk-time` (phase-like animation time)
- `--disk-orbital-boost` (azimuthal flow scale)
- `--disk-radial-drift` (inward drift strength)
- `--disk-turbulence` (divergence-free turbulence strength)
- `--disk-orbital-boost-inner`, `--disk-orbital-boost-outer` (inner/outer azimuth scale)
- `--disk-radial-drift-inner`, `--disk-radial-drift-outer` (inner/outer inflow drift)
- `--disk-turbulence-inner`, `--disk-turbulence-outer` (inner/outer turbulence amplitude)
- `--disk-flow-step` (streamline integration step size)
- `--disk-flow-steps` (streamline integration steps)

Example:
```bash
./run_pipeline.sh --metric kerr --spin 0.92 --preset interstellar --disk-time 0.35 --disk-orbital-boost 1.0 --disk-radial-drift 0.02 --disk-turbulence 0.3 --disk-flow-step 0.20 --disk-flow-steps 10 --output blackhole_kerr_flow.png
```

Stage-3 bridge note:
- collisions metadata now includes `bridgeFields` and sampled emission coordinates:
  `emit_r_norm`, `emit_phi`, `emit_z_norm` (stored in collision record tail).

## Single-Ray Comparison

```bash
python3 Blackhole/scripts/trace_ray_compare.py --preset interstellar --spin 0 --pixel-x 760 --pixel-y 640 --csv /tmp/ray_compare.csv
```

This prints per-ray hit/step stats and writes:
- pair csv (`--csv`)
- full state csv (`--full-state-csv`, default: `<csv>_full_state.csv`)
- analysis json (`--analysis-json`, default: `<csv>_analysis.json`)

## Kerr Gap Diagnosis

```bash
python3 Blackhole/scripts/analyze_kerr_gap.py --out-dir /tmp/kerr_diagnosis
```

Generated outputs:
- `/tmp/kerr_diagnosis/renders/*.bin|*.json|*.png`
- `/tmp/kerr_diagnosis/traces/*_pair.csv`
- `/tmp/kerr_diagnosis/traces/*_full_state.csv`
- `/tmp/kerr_diagnosis/traces/*_analysis.json`
- `/tmp/kerr_diagnosis/plots/*.png`
- `/tmp/kerr_diagnosis/report.md`

## Stage-3 Bridge Export

```bash
python3 Blackhole/scripts/export_stage3_bridge.py --input collisions.bin --meta collisions.bin.json --output collisions.stage3.npz
```

Optional CSV:
```bash
python3 Blackhole/scripts/export_stage3_bridge.py --input collisions.bin --csv collisions.stage3.csv
```

## Stage-3 Disk Atlas (Accuracy Mode)

Disk model selector:
- `--disk-model flow`: force streamline flow disk
- `--disk-model procedural`: legacy alias for `flow`
- `--disk-model perlin`: legacy alias for `perlin-ec7` Perlin texture disk (pre-streamline style)
- `--disk-model atlas`: force atlas disk (`--disk-atlas` required, non-precision render path)
- `--disk-model auto`: default. non-precision에서는 atlas 입력이 있으면 atlas를 쓰고, precision에서는 flow로 렌더
- `--disk-model` (형성 방식)과 `--disk-mode` (물리 모드)는 분리되어 동작
- Atlas path auto-pick (non-precision + `--disk-model atlas` + no `--disk-atlas`):
  - search order: `BH_DISK_ATLAS` -> `./disk_atlas.bin` -> `/tmp/stage3_ab/disk_atlas.bin`

Build atlas from bridge samples:
```bash
python3 Blackhole/scripts/build_disk_atlas.py --input collisions.stage3.npz --output disk_atlas.bin --width 1024 --height 512 --r-max 9.0 --r-warp 0.65 --density-source density
```

Build atlas directly from an offline GRMHD snapshot (stage-1 bridge):
```bash
python3 -m pip install h5py
python3 Blackhole/scripts/build_grmhd_atlas.py --input snapshot.h5 --output disk_atlas.bin --width 1024 --height 512 --r-min 1.0 --r-max 9.0 --r-warp 0.65 --density-log
```

Run in one command from HDF5 (pipeline auto-bridge):
```bash
./run_pipeline.sh --pipeline gpu-only --metric kerr --spin 0.92 --disk-mode thick --disk-model atlas --disk-hdf5 snapshot.h5 --disk-hdf5-density-log --disk-atlas-r-warp 0.65 --output blackhole_hdf5.png
```

Shortest practical command (auto temp atlas + auto cleanup):
```bash
./run_pipeline.sh --pipeline gpu-only --disk-hdf5 snapshot.h5 --output blackhole_hdf5.png
```

No snapshot yet? Generate a physically consistent FM torus HDF5 inside `run_pipeline.sh` and render:
```bash
./run_pipeline.sh --pipeline gpu-only --disk-hdf5-sample --output blackhole_hdf5_sample.png
```
FM sample tuning (optional):
```bash
./run_pipeline.sh --pipeline gpu-only --disk-hdf5-sample \
  --disk-hdf5-sample-spin 0.92 \
  --disk-hdf5-sample-r-in 4.5 \
  --disk-hdf5-sample-r-max-pressure 6.0 \
  --disk-hdf5-sample-target-beta 100 \
  --disk-hdf5-sample-perturb 0.01 \
  --output blackhole_hdf5_sample.png
```

Stage-3 direct flow bridge (precision path, atlas bypass):
```bash
./run_pipeline.sh --pipeline gpu-only --disk-mode precision --disk-hdf5 snapshot.h5 --output blackhole_hdf5_precision.png
```
`precision + --disk-hdf5`는 atlas 대신 HDF5 flow profile을 추출해 `disk-orbital-boost`, `disk-radial-drift`, `disk-turbulence`, `disk-flow-step`, `disk-flow-steps`를 자동 보정합니다.
추가로 `disk-orbital-boost-inner/outer`, `disk-radial-drift-inner/outer`, `disk-turbulence-inner/outer`도 자동 보정되어 반지름 의존 유동 프로파일을 반영합니다.

Direct GRMHD scalar-RT volumes (vol0/vol1):
```bash
python3 Blackhole/scripts/build_grmhd_volumes.py --input snapshot.h5 --vol0 grmhd_vol0.bin --vol1 grmhd_vol1.bin --meta grmhd_meta.json
./run_pipeline.sh --pipeline gpu-only --disk-mode grmhd --disk-vol0 grmhd_vol0.bin --disk-vol1 grmhd_vol1.bin --disk-meta grmhd_meta.json --output blackhole_grmhd_rt.png
```

One-command GRMHD path from HDF5 (auto vol0/vol1 build + auto cleanup):
```bash
./run_pipeline.sh --pipeline gpu-only --disk-mode grmhd --disk-hdf5 snapshot.h5 --output blackhole_grmhd_rt.png
```
`--disk-nu-obs-hz`, `--disk-grmhd-density-scale`, `--disk-grmhd-b-scale`, `--disk-grmhd-emission-scale`, `--disk-grmhd-absorption-scale`, `--disk-grmhd-vel-scale`로 RT 스칼라 계수를 조정할 수 있습니다.

Native 3D ingest (no mid-plane collapse, uses source `r-theta-phi` directly):
```bash
./run_pipeline.sh --pipeline gpu-only --disk-mode grmhd --disk-hdf5 snapshot.h5 \
  --disk-grmhd-native-3d on \
  --output blackhole_grmhd_native3d.png
```
- `--disk-grmhd-native-3d auto`(기본): 가능한 경우 3D 직접 매핑, 아니면 2D fallback
- `--disk-grmhd-native-3d on`: 3D 매핑 강제(불가하면 에러)
- `--disk-grmhd-native-3d off`: 기존 2D+수직프로파일 경로
- 필요 시 `--disk-hdf5-theta-key`로 theta 좌표 키를 지정합니다.

For seeded initial-condition perturbation on HDF5 (phenomenological reproducible clumps, pre-render):
```bash
./run_pipeline.sh --pipeline gpu-only --disk-mode precision --disk-pluto --disk-ic-amp 0.18 --disk-ic-seed 42 --disk-ic-scale 14 --output blackhole_pluto_ic.png
```
`--disk-ic-amp`가 0보다 크면 flow/volume 브리지 전에 HDF5 스냅샷 자체를 섭동합니다.

## Fishbone-Moncrief IC (Kerr-Schild)

`Blackhole/scripts/build_sample_hdf5.py`는 Kerr-Schild 좌표계에서 Fishbone-Moncrief 평형 토러스를 생성합니다.

핵심 식:

- 상수 비각운동량:
  - `l = l_K(r_max_pressure)`
- 각 셀에서:
  - `-u_t = sqrt((g_tphi^2 - g_tt g_phiphi) / (g_phiphi + 2 l g_tphi + l^2 g_tt))`
  - `h = (-u_t)_in / (-u_t)`
  - `rho = ((h - 1) / ((n + 1) K))^n`, `p = K rho^(1 + 1/n)` (토러스 내부)
- 자기장:
  - `A_phi ∝ max(rho - rho_cut, 0)`
  - `B^i = (1/sqrt(gamma)) eps^{ijk} d_j A_k`
  - `beta = p / (B^2 / 8pi)`가 `target_beta`가 되도록 전역 정규화
- MRI 시드:
  - `rho -> rho * (1 + delta)`, `delta ~ U[-amp, amp]` (기본 `amp=0.01`)

산출 HDF5 필드:

- `rho`, `p` (`press`, `prs` alias)
- `ucon`, `u0..u3` (4-velocity)
- `Br/Bphi/Bz` 및 `B1/B2/B3`
- `bcon`, `b0..b3`, `bsq`, `sigma`
- 진단: `Aphi_axisym`, `divB_axisym`, `torus_mask_axisym`

GPU 메모리 레이아웃(현재 renderer):

- `vol0(float4) = (log_rho, log_thetae, v_r, v_phi)`
- `vol1(float4) = (v_z, B_r, B_phi, B_z)`

안정성 체크리스트:

- `divB_rms_axisym`, `divB_rel_max_axisym` 확인 (`~0`에 가까울수록 좋음)
- `sigma_max_actual <= sigma_max_target` 확인
- 토러스 파라미터 제약: `r_max_pressure > r_in > r_horizon`
- `target_beta`/`rho_cut_frac` 조합으로 과자화(magnetization spike) 방지

PLUTO preset (recommended when your HDF5 uses `x1v/x3v/rho/vx1/vx3`):
```bash
./run_pipeline.sh --pipeline gpu-only --disk-mode precision --disk-hdf5 snapshot.h5 --disk-hdf5-preset pluto --output blackhole_pluto_precision.png
```

Shortest PLUTO command (auto-discover snapshot + auto key mapping):
```bash
./run_pipeline.sh --pipeline gpu-only --disk-mode precision --disk-pluto --output blackhole_pluto_precision.png
```

If auto-discovery misses the file, pass only one path option:
```bash
./run_pipeline.sh --pipeline gpu-only --disk-mode precision --disk-pluto-path /path/to/snapshot.h5 --output blackhole_pluto_precision.png
```
You can also set `BH_PLUTO_HDF5=/path/to/snapshot.h5` and keep using `--disk-pluto`.

You can override keys explicitly:
- `--disk-hdf5-r-key`, `--disk-hdf5-phi-key`, `--disk-hdf5-rho-key`
- `--disk-hdf5-vr-key`, `--disk-hdf5-vphi-key`
- atlas path only: `--disk-hdf5-temp-key`

Useful GRMHD mapping options:
- `--list-datasets`: list dataset paths before mapping
- `--r-key --phi-key --rho-key --temp-key --vr-key --vphi-key`: explicit key/path overrides
- `--theta-index` or `--theta-average`: mid-plane slice vs averaged projection
- `--r-to-rs`: convert input radius units to `r/rs` (e.g. if input is `r/rg`, use `0.5`)
- `--vr-is-ratio`, `--vphi-is-scale`, `--temp-is-scale`: skip normalization when fields are already atlas-ready

Render with GRMHD atlas:
```bash
./run_pipeline.sh --metric kerr --spin 0.92 --disk-mode thick --disk-model atlas --disk-atlas disk_atlas.bin --output blackhole_grmhd.png
```

Precision render path:
```bash
./run_pipeline.sh --metric kerr --spin 0.92 --disk-mode precision --disk-model flow --output blackhole_precision_flow.png
```

Render with atlas-driven disk model:
```bash
./run_pipeline.sh --metric kerr --spin 0.92 --preset interstellar --disk-mdot-edd 0.1 --disk-radiative-efficiency 0.1 --disk-atlas disk_atlas.bin --disk-atlas-temp-scale 1.0 --disk-atlas-density-blend 0.7 --disk-atlas-vr-scale 0.35 --disk-atlas-vphi-scale 1.0 --disk-atlas-r-min 1.0 --disk-atlas-r-max 9.0 --disk-atlas-r-warp 0.65 --output blackhole_stage3.png
```

Atlas channels (`float4`):
- `x`: temperature scale
- `y`: density (cloud/noise blending source)
- `z`: radial velocity ratio
- `w`: azimuthal velocity scale

Disk/source controls (the modes below have different scientific status):

`--presentation scientific` only selects the linear audit presentation. It
does not make a phenomenological source model a scientific reference.

- `--disk-mdot-edd <value>`: accretion rate in Eddington units (default `0.1`)
- `--disk-radiative-efficiency <value>`: thin-disk radiative efficiency `eta` (default `0.1`)
- `--disk-mode {thin|thick|precision|grmhd|auto}`:
  - `thin`: analytic thin-surface reference profile with an ISCO cutoff; it is not an evolved accretion-flow solution
  - `thick`: **puffed-thin phenomenological** geometry with prescribed plunging-region emission/kinematics; it does not solve vertical equilibrium, radial momentum, or advective energy transport
  - `precision`: analysis-oriented composite surrogate using a Page-Thorne baseline plus optional phenomenological clouds; returning radiation remains experimental/default-off and is not independently promoted
  - `grmhd`: diagnostic scalar transfer over `vol0(log_rho,log_thetae,v_r,v_phi)` + `vol1(v_z,B_r,B_phi,B_z)`; code-unit/default closure paths are not calibrated absolute GRRT
  - `auto`: `precision` alias with `diskH`-adaptive puffed-thin phenomenological defaults
- `--disk-physics-mode`: 레거시 별칭(호환용), `--disk-mode` 사용 권장
- `--disk-vol0`, `--disk-vol1`, `--disk-meta`: grmhd 볼륨 파일 경로
- `--disk-nu-obs-hz`: grmhd 관측 주파수(기본 `230e9`)
- `--disk-grmhd-density-scale`, `--disk-grmhd-b-scale`, `--disk-grmhd-emission-scale`, `--disk-grmhd-absorption-scale`, `--disk-grmhd-vel-scale`: grmhd 스칼라 RT 계수
- `--disk-plunge-floor <value>`: ISCO 내부 최소 방출 강도 (thick 기본 `0.02`, precision/auto는 `diskH` 기반 자동 기본값)
- `--disk-thick-scale <value>`: 반두께 배율 (thick 기본 `1.3`, precision/auto는 `diskH` 기반 자동 기본값)
- `--disk-color-factor <value>`: precision 모드 스펙트럴 hardening factor `f_col` (default `1.7`)
- `--disk-returning-rad <0..1>`: experimental Kerr returning-radiation LUT 강도. 모든 과학/precision 기본값은 `0`; invariant 및 benchmark 검증 전에는 명시적 opt-in만 허용
- `--disk-precision-texture <0..1>`: precision 모드 미세 난류 텍스처 강도 (default `0.58`)
- `--disk-precision-clouds {on|off}`: precision 모드 구름 점유/차폐 전달식 사용 여부 (default `on`)
- `--disk-cloud-coverage <0..1>`: 구름 덮임 비율 (default `0.88`)
- `--disk-cloud-optical-depth <0..12>`: 시선방향 광학깊이 기준값 (default `2.0`)
- `--disk-cloud-porosity <0..1>`: 빈 공간(갭) 비율 (default `0.18`)
- `--disk-cloud-shadow-strength <0..1>`: 차폐 강도 블렌드 (default `0.90`)
- `--disk-atlas-density-blend <value>`: atlas density 혼합 비율 (default thin=`0.70`, thick=`0.55`; precision render path에서는 atlas 비활성)
- `--disk-ic-amp <>=0>`: HDF5 초기조건 섭동 강도(현상론적 seeded perturbation, default `0`, 비활성)
- `--disk-ic-seed <int>`: HDF5 초기조건 섭동 시드 (default `1337`)
- `--disk-ic-scale <cells>`: HDF5 초기조건 섭동 상관 길이(셀 단위, default `12`)
- `--background {off|stars}`: miss ray 배경 (default: cinematic/realistic look에서 `stars`, 나머지는 `off`)
- `--bg-stars {on|off}`: `--background`의 on/off 별칭
- `--bg-star-density <0..4>`: 별 밀도
- `--bg-star-strength <0..4>`: 별 밝기
- `--bg-nebula-strength <0..2>`: 은하대(nebula) 강도

Analytic thin-surface reference-profile example:
```bash
./run_pipeline.sh --metric kerr --spin 0.92 --disk-mode thin --disk-mdot-edd 0.1 --disk-radiative-efficiency 0.1 --output blackhole_thin.png
```

Puffed-thin phenomenological (prescribed plunge emission) example:
```bash
./run_pipeline.sh --metric kerr --spin 0.92 --disk-mode thick --disk-plunge-floor 0.02 --disk-thick-scale 1.3 --disk-mdot-edd 0.1 --disk-radiative-efficiency 0.1 --output blackhole_thick.png
```

Precision composite-surrogate (analysis-oriented) example:
```bash
./run_pipeline.sh --metric kerr --spin 0.92 --disk-mode precision --disk-color-factor 1.7 --disk-returning-rad 0.0 --disk-precision-texture 0.58 --disk-precision-clouds on --disk-cloud-coverage 0.88 --disk-cloud-optical-depth 2.0 --disk-cloud-porosity 0.18 --disk-cloud-shadow-strength 0.90 --disk-mdot-edd 0.1 --disk-radiative-efficiency 0.1 --collisions debug --output blackhole_precision.png
```
`precision` 모드는 구현 경로를 하나로 유지하기 위해 `gpu-only` compose를
사용합니다. 이 모드 이름 자체는 수치 정밀도나 과학적 승격을 보증하지 않습니다.

Auto-unified (`diskH` 기반 thin↔puffed-thin phenomenological 전환) example:
```bash
./run_pipeline.sh --pipeline gpu-only --disk-mode auto --diskH 0.08 --output blackhole_auto_precision.png
```

Lensed star background example:
```bash
./run_pipeline.sh --pipeline gpu-only --disk-mode precision --camera-model cinematic --background stars --bg-star-density 1.2 --bg-star-strength 1.0 --bg-nebula-strength 0.5 --output blackhole_stars.png
```

Radial mapping:
- `--r-warp <value>` in atlas build and `--disk-atlas-r-warp <value>` in render must match.
- `< 1.0` allocates more radial bins near the inner ring (`r ~ rs`), `1.0` is linear.

## Stage-3 A/B Auto Report

Run no-atlas baseline vs atlas in one command and generate quality report:

```bash
python3 Blackhole/scripts/compare_stage3_ab.py --out-dir /tmp/stage3_ab --no-build --width 640 --height 640 --preset interstellar --metric kerr --spin 0.92 --atlas-r-warp 0.65
```

Pipeline shortcut (recommended):

```bash
./run_pipeline.sh stage3-ab --no-build --out-dir /tmp/stage3_ab --width 640 --height 640 --preset interstellar --metric kerr --spin 0.92 --atlas-r-warp 0.65
```

Outputs:
- `/tmp/stage3_ab/baseline_no_atlas.ppm`
- `/tmp/stage3_ab/atlas_stage3.ppm`
- `/tmp/stage3_ab/diff_abs_xgain.ppm`
- `/tmp/stage3_ab/report.json`
- `/tmp/stage3_ab/report.md`
