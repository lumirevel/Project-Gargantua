# Spectral HDF5 Camera Bridge V1

## Status

`PASS-SCOPED-PRODUCTION`: the collision-to-spectrum and spectrum-to-sensor
equations, units, fail-closed metadata gates, streaming implementation, and
synthetic end-to-end test pass. The production Release Metal collision64 route
also passes for Schwarzschild and Kerr spins `+0.9` and `-0.9`; the resulting
HDF5 cubes are consumed by the absolute ideal-sensor RAW converter.

- `collisionTemperatureEncoding = authoritative_Teff_K_before_fcol_v1`
- `emissionAngleEncoding = direct_world.w=-(1+mu_emit),v1`
- `emissionAngleRoundoffEncoding = v_disk.w=max(mu_raw-1,0);projection<=16-float-ulp-at-unity-v1`

This promotes only the clean thin-surface spectral bridge. Full scientific
renderer promotion remains false: no shared observed-spectrum comparison with
KERRBB/grtrans, returning-radiation spectrum, atmosphere/scattering solution,
or measured commercial detector calibration is claimed.

No RGB image is inverted into a spectrum.

## Surface-to-observer spectrum

For the strict Page--Thorne thin surface,

\[
T_{\rm col}=f_{\rm col}T_{\rm eff},\qquad
I_{\lambda,{\rm obs}}(\lambda)
=f_{\rm col}^{-4}\,L(\mu_{\rm emit})
B_\lambda\!\left(\lambda,gT_{\rm col}\right),
\]

with the currently selected angular law

\[
L(\mu_{\rm emit})=0.5+0.75\mu_{\rm emit},\qquad
\mu_{\rm emit}=\frac{|k_\mu n^\mu|}{-k_\mu u_{\rm emit}^\mu}.
\]

This is the same flux-normalized law used by the production CLI
`diskPhysicsMode=thin` (`FC_PHYSICS_MODE=0`); the strict exporter is not
permitted to substitute the separate precision/scattering-mode prescription.

The invariant is evaluated in binary32 on production Metal. A grazing ray can
therefore land a few ULP above one even when its binary64 value is just below
one. Only the declared 16-ULP band at unity may be projected to one; the exact
per-pixel correction is stored in collision `v_disk.w` and HDF5
`/mu_emit_roundoff_correction`, with count, maximum, and ceiling attributes.
Anything above that ceiling is terminal-invalid. This is an auditable
roundoff projection, not the former 0.2% silent clamp.

The coefficients are hemispheric-flux normalized:

\[
2\int_0^1 \mu L(\mu)\,d\mu=1,
\]

so applying the limb law preserves the one-face Page--Thorne flux represented
by \(\sigma T_{\rm eff}^4\). The former proportional shape
\(0.4+0.6\mu\) integrated to 0.8 and is not used by the strict path.

The temperature form is equivalent to Liouville transport because

\[
B_\lambda(\lambda,gT)=g^5B_\lambda(g\lambda,T).
\]

The dilution is bolometrically conservative:

\[
f_{\rm col}^{-4}\int_0^\infty
B_\lambda(\lambda,f_{\rm col}T_{\rm eff})\,d\lambda
=\frac{\sigma}{\pi}T_{\rm eff}^4.
\]

The HDF5 dataset `/radiance_lambda` has unit
`W m-2 sr-1 m-1`, frame `observer-rest-frame`, and spectral-density convention
`per-unit-wavelength`. It additionally declares
`radiometric_quantity=spectral-radiance`, `solid_angle_unit=sr`,
`angular_sample_semantics=chief-ray-specific-intensity-v1`, and
`coordinate_system=observer-local-orthonormal-rest-frame-v1`. The file must
carry `absoluteFluxClaimAllowed=true`, an admitted analytic-SI or measured-
SI-traceable calibration status, and non-empty calibration provenance. A unit
string without those bindings is rejected by the camera bridge.

## Camera electrons

The strict v2 sensor path integrates an ideal circular on-axis acceptance cone,

\[
N_e=\frac{\pi p^2}{4N_f^2+1}\,\Delta\tau
\int L_\lambda(\lambda)\,T(\lambda)\,{\rm QE}(\lambda)
\frac{\lambda}{hc}\,d\lambda.
\]

This follows from
\(A_{\rm pixel}\int_{\rm cone}\cos\theta\,d\Omega
=A_{\rm pixel}\pi\sin^2[\arctan(1/(2N_f))]\). The former
\(\pi p^2/(4N_f^2)\) expression is retained only as
`paraxial-on-axis-legacy-v1`; it is a reproduction route and sets
`absoluteFluxClaimAllowed=false`.

The v2 bridge is an ideal distant-radiance camera: the radiance at each
pixel's chief ray is assumed uniform across an axisymmetric pupil acceptance
cone in the observer-local rest space. It does not launch geodesics from
finite pupil positions and therefore does not establish depth of field,
near-field parallax, or aperture-integrated critical-curve convergence.

`Delta tau` is observer proper shutter time. ISO is electronic gain applied
after photoelectron collection. Signal/dark expectations, PRNU/DSNU, and
signal/dark Poisson draws form charge; full-well clipping is applied to that
charge before signed read noise is added. Read noise therefore cannot consume
full-well capacity, and negative read-noise samples survive until black-level
and ADC clipping. `expectation` mode makes no random draws and is exactly
seed-independent; `stochastic` mode realizes the configured components.
Frame-percentile exposure, display RGB, tone mapping, bloom, and demosaicing
are excluded.

The JSON sidecar records incident/transmitted radiant energy, incident/
transmitted photon expectation, photoelectron expectation, dark expectation,
full-well loss, read-noise electron-equivalent contribution, gain, black level,
saturation, and ADC clipping as separate ledgers. The RAW and all three float32
audit buffers (expected photoelectrons, collected charge, and post-read
electron-equivalent values) carry byte count and SHA-256 provenance.

## Automatic detector data

The exporter embeds `ideal-unit-qe-monochrome-v1` by default: all three RGGB
sites have unit QE and the optics have unit transmission. This is a completely
specified hypothetical photon counter, not a guess for a commercial camera.
Consequently absolute radiometry is allowed, while
`commercialCameraClaimAllowed=false` and
`measuredCommercialSensorCalibration=false` remain mandatory. A later measured
sensor profile may replace these datasets without changing the transport
contract.

## Scalability and atomicity

Both conversions stream spectral row blocks. The collision exporter selects a
block size whose float64 Planck temporaries are at most approximately 128 MiB;
for 3840 pixels and 131 wavelengths this is eight rows. It writes a temporary
HDF5 and atomically renames it only after all validation succeeds. The sensor
converter also integrates row blocks and retains only the two-dimensional
charge/electron/ADC arrays; optical energy and photon totals are accumulated as
binary64 ledgers rather than extra image cubes.

## Strict v2 limitations

`absoluteFluxClaimAllowed=true` means only that the declared SI radiance and
ideal on-axis sensor equation are dimensionally usable. It is not a commercial
camera or full scientific-instrument promotion. `scientificPromotion=false`
remains mandatory because field-angle etendue/cos4 falloff, mechanical
vignetting, finite-aperture production ray launch, aberrations, microlenses,
angular QE, charge diffusion/crosstalk, hot/dead pixels, correlated read noise,
rolling shutter, polarization response, and wavelength-dependent diffraction
are absent. The embedded unit-QE profile remains a hypothetical detector, not
measured calibration.

## Strict exclusions

The collision exporter rejects atlas/volume sources, returning radiation,
procedural clouds, ray bundles, observer-worldline schedules, and nested motion
blur. It also rejects legacy coordinate-space limb angles or a temperature
whose source model is not
`page_thorne_teff_mdot_edd_outer_taper_v1`. These exclusions are deliberate:
an approximate or averaged collision record must not silently acquire an
absolute-flux label.

The exporter additionally accepts only terminal classes `1=disk-hit`,
`2=horizon-capture`, and `3=outer-escape`, with hit/status consistency. Unset,
invalid, accepted-step-limit, and adaptive-rejection-limit records fail before
an HDF5 file is published. They are not converted into zero-radiance pixels
under an absolute-flux claim.

## Verification

Run:

```bash
python3 scripts/validate_emitter_limb_angle_reference.py
python3 scripts/validate_collisions_to_spectral_hdf5.py
python3 scripts/validate_absolute_spectral_camera_raw.py
python3 scripts/validate_production_thin_surface_spectrum.py \
  --derived-data /private/tmp/BlackholeDD_integrated1 --no-build
```

The synthetic bridge gate checks the wavelength-form Liouville identity,
bolometric color-correction conservation, float32/float64 streaming agreement,
strict rejection cases, automatic ideal-detector injection, and the complete
HDF5-to-RGGB-RAW path. It does not by itself promote the production renderer.

The production gate writes
`/private/tmp/bh_production_thin_surface_spectrum/production_thin_surface_spectrum_metrics.json`
by default. The integrated Release evidence on 2026-07-12 used 64x36 rays and
reported, across all three signed-metric cases:

- only disk-hit, horizon-capture, and outer-escape terminal classes;
- maximum refined equatorial residual `1.63e-5 r_s`;
- Page--Thorne temperature-vs-recorded-radius p99 relative error at most
  `2.96e-6` for significant samples;
- invariant `mu_emit` inside `[0,1]` for every hit;
- finite non-negative HDF5 radiance, exact zero radiance on physical misses,
  finite positive hit photoelectrons, and zero ADC/full-well clipping for the
  declared ideal-detector fixture.
