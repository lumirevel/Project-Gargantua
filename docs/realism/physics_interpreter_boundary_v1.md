# Physics / interpreter boundary V1 (architecture stage D)

Status: measured and gated. No ABI layout change, no render change.
One known coupling (procedural sky) is recorded for a user decision
(section 4).

## 1. Question

The plan's stage D was "ABI split": give physics and interpreter separate
parameter blocks, so interpreter work cannot reach physics inputs. Before
moving bytes, this step measured where the boundary already is.

## 2. Measurement

GPU parameter blocks:

| Block | Fields | Read by |
|---|---|---|
| `PackedParams` | 152 | trace kernels (geodesics, hit, transport) |
| `ComposeParams` | 59 | compose kernels (collision -> radiance -> display) |

`PackedParams` has no exposure / look / camera / eye / bloom / dither /
display field: the trace side is already physics-only by construction.

`ComposeParams` mixes owners. Every field now has one owner
(`Blackhole/scripts/validate_compose_param_ownership.py`):

| Owner | Fields |
|---|---|
| geometry | 11 (tile and image layout) |
| diagnostic | 4 (`analysisMode`, luminance histogram) |
| physics | 18 (spectral resolve, cloud texture, disk noise, realism profile, sky source) |
| interpreter | 26 (exposure, look, camera, eye, bloom, dither) |

Of the 126 Metal functions that take `constant ComposeParams&`, 121 read
physics fields or interpreter fields but not both. Five read both:

| Function | Why | Verdict |
|---|---|---|
| `comp_shade_linear` | `realismProfile` only selects which diagnostic maps skip exposure / tone mapping | diagnostic routing, not physics |
| `comp_background_starfield_display`, `comp_background_starfield_footprint_display_v1` | `cameraGlareParams.x` carries the pixel angular size for the star footprint | misplaced geometry value |
| `comp_background_linear`, `comp_background_linear_footprint_v1` | procedural sky radiance = display-domain value / exposure | **real coupling** |

A full struct split would touch 20 kernels and 131 function signatures
for a boundary that is already clean in 121 of 126 functions. It is not
done; the gate below holds the boundary instead, and the split stays
available if a later change needs it.

## 3. Gates added

Static, CPU, seconds:

```bash
python3 Blackhole/scripts/validate_compose_param_ownership.py
python3 Blackhole/scripts/validate_compose_param_ownership.py --self-test
```

Fails when a new compose function reads both physics and interpreter
fields, a field has no owner, the Swift and Metal `ComposeParams` lists
differ, or an allowance is stale. The self-test plants a function that
multiplies a physics value by `exposure` and must detect it.

Runtime, GPU, 4 renders at 960x540 (`validation/exposure_invariance.sh`):
the hero scene on the linear32 route at `--exposure-mode fixed
--exposure-ev 0` and `2` (resolved exposure 1.0 and 4.0), background `off`
and `stars`. The linear `--hdr-out` frame must be byte-identical across
exposure with the background off.

Result (dd_route build, 2026-12-16): PASS. All four frames have the same
sha256 (`4c3f0602f3b7cad2...`), including background `stars`: 360,389 of
518,400 pixels are stored as deferred sky (`w <= -2.5`, escape direction
only), and the star layer is added in compose.

## 4. Known coupling (user decision)

The procedural sky (`--background stars`) never enters the stored linear
frame: escaping pixels keep only their direction, and compose evaluates
the sky per pixel. There `comp_background_linear` divides a
display-domain sky value by the exposure, and the display step multiplies
it back. Measured on the hero frame: sky pixel mean 188.36 at exposure 1.0
and 188.34 at 4.0 (PNG, 8-bit).

So the sky is in effect an interpreter overlay whose brightness is
designed to ignore exposure, unlike the disk. Its radiance is not physical. No
validated result depends on it (hero and MRI scenes run background off).

Options: (a) give the sky an absolute radiance scale and drop the
division (sky brightness then follows exposure like the disk); (b) keep
it and label background-on output as a display overlay in provenance;
(c) leave as is, held by the allowance.

Side observation, interpreter only: under `hdr-rich-bloom` the disk pixel
mean barely moved between exposure 1.0 and 4.0 (217.99 vs 217.94), so a
fixed `--exposure-ev` has almost no visible effect with that look. Not
investigated here.

## 5. Risks

- The static gate parses Metal by text (top-level functions, the
  `ComposeParams` parameter name). A field read through a helper that
  takes the value, not the struct, is not attributed.
- Ownership of `realismProfile` and the cloud-texture fields as physics
  is a judgment; they select or shape source radiance.
- The runtime gate covers one scene and route (linear32).

## 6. Sky ownership update (2026-12-16, sky_absolute_radiance_v1.md)

With the absolute-radiance sky (`--background sky-absolute`) the
star catalog is source data, so the sky fields are split by what they are:

| Owner | Fields |
|---|---|
| physics (sky source) | `backgroundMode`, `skyCatalogLayout`, `skyCatalogAddress`, `skyCatalogStarColorOffset` |
| interpreter (display-domain gains, mode 1 only) | `backgroundStarDensity`, `backgroundStarStrength`, `backgroundNebulaStrength`, `skyCatalogGain` |

Totals: physics 14, interpreter 30.

The gate gains a second rule. The physical-sky functions
(`PHYSICS_PATH`: `comp_sky_absolute_active_v1`,
`comp_sky_absolute_radiance_v1`, `comp_skycat_flux_v1`,
`comp_deferred_sky_w_v1`, `comp_background_linear_g_v1`) may read no
interpreter field. The one exception is `cameraGlareParams` in
`comp_sky_absolute_radiance_v1`, whose `.x` carries the pixel angular
size (geometry).

The self-test also plants a presentation gain in a physical-sky function
and must detect it.

One new allowed mixer: `comp_skycat_active_v1`. It is the display-mode
switch: catalog present and presentation gain > 0. The gate also now maps
the Metal pointer name `skyCatalog` when reading function bodies, so
catalog reads are attributed.
