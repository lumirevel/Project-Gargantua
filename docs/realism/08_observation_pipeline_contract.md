# Observation Pipeline Contract

The observer pipeline consumes physical radiance. It must not rewrite what the
source model, geodesics, redshift, optical depth, or radiative transfer produced.

## Required Pipeline Separation

```text
same_physical_radiance
  -> scientific_false_color
  -> human_eye_perception
  -> camera_raw
  -> camera_rendered
  -> cinematic_grade
```

The same source radiance should be usable across these outputs. If a mode needs
different input data, the required physical fields must be added to the render
contract rather than inferred with image-space tricks.

## Human Eye Mode

Human eye mode may model:

- absolute or relative luminance adaptation
- pupil or aperture-like eye response
- photopic, scotopic, and mesopic weighting where implemented
- color appearance and chromatic adaptation approximations
- physiologically motivated glare or veiling response
- display transform from a perceptual image

Human eye mode must not:

- change disk density, emissivity, opacity, or source morphology
- change geodesic hit logic
- erase critical-curve artifacts with masks presented as physics
- manufacture missing plasma structure

## Camera RAW Mode

Camera RAW is the closest device record of the physical image. The idealized
pipeline is:

```text
scene spectral radiance
  -> lens transmission / aperture / shutter
  -> sensor quantum efficiency
  -> CFA sampling
  -> signal/dark charge and shot noise
  -> full-well charge clipping
  -> read noise
  -> ISO gain
  -> black level
  -> RAW buffer
```

RAW output may include sensor and exposure metadata. It should avoid filmic
tone curves, creative color grading, and bloom that cannot be separated from the
recorded signal.

For an absolute photon-counting path, each CFA channel must use observer-frame
spectral radiance rather than display RGB. Unit text alone is insufficient: the
input must also state the observer-local coordinate frame, chief-ray angular
sampling semantics, steradian measure, absolute-calibration status, and
calibration provenance. For an ideal circular on-axis acceptance cone,

```text
N_e,c = A_lens Omega_pixel Delta_tau
        integral L_lambda T_lambda QE_c(lambda) lambda/(h c) d lambda.

A_lens Omega_pixel
  = A_pixel pi sin^2(arctan(1/(2 N_f)))
  = pi p_pixel^2 / (4 N_f^2 + 1).
```

where `Delta_tau` is shutter time in observer proper seconds, `p_pixel` is
pixel pitch, and `N_f` is f-number. The older
`pi p_pixel^2/(4 N_f^2)` expression is only the paraxial limit; in particular,
it overestimates the ideal on-axis etendue by 25% at f/1. Field angle, pupil aberrations,
microlenses, and angular sensor response require a refined etendue model.
The strict reference is an ideal distant-radiance camera: each pixel's
chief-ray radiance is assumed uniform over an axisymmetric pupil acceptance
cone in the observer-local rest space. This is not finite-aperture geodesic
sampling and must not be presented as depth of field or a measured lens.
Signal and dark expectations (including PRNU/DSNU where enabled) produce
charge, signal/dark shot noise is realized, and full-well clipping is applied
to that collected charge. Read noise is then added in electron-equivalent
units before electronic conversion gain, black level, and ADC quantization.
Read noise must not consume full-well capacity, and its negative tail must not
be clipped at zero before black-level encoding. A deterministic expectation
mode must perform no random draws and remain seed-independent. ISO must not
change the number of photons collected. A scene
percentile may be useful for display exposure, but it is not a physical sensor
white level and must not appear in an absolute photoelectron claim.

The executable strict reference path is
`Blackhole/scripts/spectral_hdf5_to_camera_raw.py`. It requires an HDF5 cube
whose `radiance_lambda[height,width,wavelength]` dataset is explicitly in
`W m-2 sr-1 m-1`, a strictly increasing wavelength grid in metres, separate
R/G/B QE curves, and an optical-transmission curve. It also requires explicit
angular/coordinate semantics and an admitted analytic-SI or measured-
SI-traceable calibration status with non-empty provenance. It writes
expected-photoelectron, collected-charge, and post-read electron-equivalent
audit buffers, binds each binary artifact by SHA-256, and records an
incident-energy/photon/transmitted-photon/photoelectron/full-well/readout
ledger before the uint16 ADC mosaic. Missing units, calibration provenance,
or calibration arrays are hard errors. The strict v2 scope uses the exact
finite-cone on-axis etendue; the former paraxial route is reproduction-only and
sets `absoluteFluxClaimAllowed=false`. Field-angle etendue/vignetting,
microlenses, charge diffusion/crosstalk, correlated read noise, measured lens
and sensor curves, wavelength-dependent diffraction, and a rolling shutter
remain unmodeled, so `scientificPromotion=false` remains mandatory.

`linear32_to_camera_raw.py` remains useful for an ideal linear CFA audit and a
relative reference ADC preview, but its input is display RGB and its default
u16 white is image-percentile-derived. Its metadata therefore sets
`absoluteFluxClaimAllowed=false`. No conversion from that RGB buffer may be
used for an absolute photon, SNR, limiting-magnitude, or instrument-comparison
claim.

## Camera Rendered Mode

Camera rendered output may apply:

- demosaic approximation
- white balance
- color transform
- tone curve
- output display transform
- named-camera approximations when documented

It must remain downstream of RAW-like sensor formation. A camera-rendered image
cannot be used as proof that physics improved unless scientific and RAW-like
diagnostics also support the claim.

## Cinematic Layer

Cinematic output may apply:

- bloom
- lens flare
- film look
- grading
- artistic framing

Cinematic output must not modify physics buffers. It must be possible to render
the same scene without cinematic effects and inspect physical diagnostics.

## Moving-Observer Attitude Interpretation

A stationary axisymmetric Kerr spacetime does not acquire a new black-hole
rotation because the camera moves. The moving-observer diagnostic is the full
same-event, same-four-velocity rest-space matrix

```text
R_ij = g(e_reference_i, e_transported_j).
```

It measures camera-attitude holonomy relative to a declared coordinate-seed
gauge. The principal `SO(3)` angle is not accumulated rotation, and a single
screen-roll scalar cannot represent general three-dimensional attitude change.
The equatorial disk-normal position angle is a projected geometric diagnostic;
it is not a signed-spin observable for negative Kerr spin. Ill-conditioned
antipodal roll and face-on disk-normal projections must be reported as
undefined with event-local uncertainty conditioning.

Observer diagnostics are read-only consumers of `x^mu`, `u^mu`, and the
transported tetrad. They must not rotate source textures, modify black-hole
spin, change intrinsic emissivity/heating/turbulence, or feed a post-process
swirl. Image motion must come from retraced rays and invariant frequency/
radiance transfer at each shutter event.

## Observer Validation

Observer changes require:

- same physical source rendered through scientific, human-eye, camera-RAW,
  camera-rendered, and cinematic modes where available
- tone-mapped-no-bloom output when bloom/glare is touched
- bloom-only or glare-only output when such effects are touched
- exposure/adaptation debug JSON or equivalent scalar diagnostics
- a non-black-hole HDR stress scene when validating generic camera/eye behavior
