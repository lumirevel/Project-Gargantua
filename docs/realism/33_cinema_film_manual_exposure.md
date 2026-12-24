# 33. Manual exposure for `cinema-film`

Status: prototype on `interp/sensor-iso`, checked as listed below, not a
contract result. Interpreter only; no physics, no packed ABI change.

## What it does

`--look cinema-film --exposure-mode photographic` sets the exposure from camera
settings instead of the light meter of doc 32:

| Option | Range | Default |
|---|---|---|
| `--camera-f-number` | 2...22 | 2 |
| `--camera-shutter` | seconds or a fraction | 1/60 |
| `--camera-iso` | 100...25600 | 400 |
| `--camera-nd` | 0...40 stops | 0 |

    E = 683.002 * L_e * 0.65 * t / N^2 * ISO * 0.18 / 10 * 2^(EV - ND)

`L_e` is the CIE Y of the traced radiance in W m^-2 sr^-1. 0.65 is the lens
factor q of ISO 2720, which already holds pi/4. An 18 % grey lands on 0.18 at
H = 10 / ISO lux seconds (ISO 12232).

In every exposure mode of this look:

- The f-number sets the lens: glare, ghosts, aberration, diffraction.
- The ISO sets the sensor. It clips 40x above white at ISO 800, in proportion
  to ISO, so its full well stays at a fixed amount of light. A higher ISO at the
  same light brightens the picture; at the same brightness it has more noise.

The log prints the settings that match the meter, or in manual mode the
distance from it.

ISO 400 is the default in every exposure mode, chosen by eye from the 10 s
thick-disk video at ISO 400 and 800: grain is just visible in dark areas. The
sensor then clips at 20x exposure white. Doc 32 was validated at its original
default of 120x white, which is `--camera-iso 2400`; pass that to repeat it.

## Checks (one 1080p frame of the thick-disk video, composed from saved HDR)

- `--camera-iso 2400`: identical to doc 32 at the same fixed exposure (max
  difference 0).
- Default: identical to the chosen ISO 400 frame (max difference 0), and to an
  explicit `--camera-iso 400` in metered and manual mode.
- Twice the shutter time with one stop more ND: identical image.
- ISO x2 with one stop more ND: mean level 85.78 against 85.69, more noise.
- ISO x2 alone: the log reports +1.00 stop.
- The exposure in the log equals the formula computed apart from the renderer.
- Source units: luminance is 0.89 to 0.96 of a blackbody of the same colour,
  from 3500 K to 12 700 K, so the scene is in absolute units.
- Out-of-range values, and `--camera-nd` without this mode, are refused.

That frame needs ND 27.3 at f/2, 1/48 s, ISO 400 (28.3 at ISO 800).

## Limits

- Electrons follow from full well and clipping point; the electron count per
  lux second of a real camera was not calibrated separately.
- ND is neutral, and the shutter adds no motion blur by itself
  (`--motion-blur-samples`).
- Noise is independent per output pixel and channel; no demosaic correlation.
- The older photographic mode of the other looks multiplies q = 0.65 by pi/4
  again (0.35 stop darker) and is unchanged here.
- Not scored: sweeps, preview server, 4K, HDR10 output with this mode.
