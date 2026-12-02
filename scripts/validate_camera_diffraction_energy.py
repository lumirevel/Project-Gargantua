#!/usr/bin/env python3
"""Validate the camera diffraction PSF's linear energy redistribution.

This is a double-precision Stage-0 optics gate.  It mirrors the finite,
log-spaced polygonal-aperture spike kernel used by Metal on a periodic image
so boundary cropping cannot masquerade as energy creation or loss.  The gate
checks a constant field and a coloured impulse and also audits that production
Metal mixes normalized core and spike PSFs instead of adding the spike image.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import numpy as np
except (ImportError, ModuleNotFoundError):
    candidates = [
        os.environ.get("BH_PYTHON", ""),
        str(Path.home() / "opt/anaconda3/bin/python3"),
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
        shutil.which("python3") or "",
    ]
    current = Path(sys.executable).resolve()
    for candidate in candidates:
        if not candidate or Path(candidate).resolve() == current:
            continue
        if subprocess.run(
            [candidate, "-c", "import numpy"],
            capture_output=True,
        ).returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise


ROOT = Path(__file__).resolve().parents[1]
METAL = ROOT / "Blackhole/Metal/Compose/helpers.metalh"
REPORT = Path("/private/tmp/bh_camera_diffraction_energy.json")


def periodic_bilinear_shift(image: np.ndarray, dx: float, dy: float) -> np.ndarray:
    """Return output[y,x] = image[y+dy,x+dx] with periodic bilinear sampling."""
    ix = math.floor(dx)
    iy = math.floor(dy)
    fx = dx - ix
    fy = dy - iy
    s00 = np.roll(np.roll(image, -iy, axis=0), -ix, axis=1)
    s10 = np.roll(np.roll(image, -iy, axis=0), -(ix + 1), axis=1)
    s01 = np.roll(np.roll(image, -(iy + 1), axis=0), -ix, axis=1)
    s11 = np.roll(np.roll(image, -(iy + 1), axis=0), -(ix + 1), axis=1)
    return (
        (1.0 - fx) * (1.0 - fy) * s00
        + fx * (1.0 - fy) * s10
        + (1.0 - fx) * fy * s01
        + fx * fy * s11
    )


def spike_psf(image: np.ndarray, spike_count: int, rotation: float, d0: float) -> np.ndarray:
    height, width, _ = image.shape
    d_min = max(1.75, 0.6 * d0)
    d_max = max(0.46 * min(width - 1, height - 1), d_min * 4.0)
    bead_freq = 0.55 / d0
    lambda_ratio = np.array([1.0 / 1.114, 1.0, 1.0 / 0.847], dtype=np.float64)
    sample_count = 9
    log_span = math.log(d_max / d_min)
    accumulated = np.zeros_like(image, dtype=np.float64)
    weight_sum = np.zeros(3, dtype=np.float64)
    for spike_index in range(spike_count):
        angle = rotation + 2.0 * math.pi * spike_index / spike_count
        direction = (math.cos(angle), math.sin(angle))
        for sample_index in range(sample_count):
            t = (sample_index + 0.5) / sample_count
            distance = d_min * math.exp(log_span * t)
            radial_weight = distance / (distance * distance + d0 * d0)
            bead = np.maximum(
                1.0 + 0.55 * np.cos(distance * bead_freq * lambda_ratio),
                0.0,
            )
            channel_weight = radial_weight * bead
            shifted = periodic_bilinear_shift(
                image,
                direction[0] * distance,
                direction[1] * distance,
            )
            accumulated += shifted * channel_weight
            weight_sum += channel_weight
    return accumulated / np.maximum(weight_sum, 1.0e-30)


def main() -> None:
    size = 257
    strength = 0.083
    spike_count = 10
    rotation = 0.37
    d0 = 5.25

    constant = np.empty((size, size, 3), dtype=np.float64)
    constant[...] = np.array([0.17, 0.83, 1.71])
    constant_spike = spike_psf(constant, spike_count, rotation, d0)
    constant_output = (1.0 - strength) * constant + strength * constant_spike
    constant_error = float(np.max(np.abs(constant_output - constant)))

    impulse = np.zeros_like(constant)
    impulse[size // 2, size // 2] = np.array([1.0, 0.63, 1.41])
    impulse_spike = spike_psf(impulse, spike_count, rotation, d0)
    impulse_output = (1.0 - strength) * impulse + strength * impulse_spike
    impulse_input_energy = np.sum(impulse, axis=(0, 1))
    impulse_output_energy = np.sum(impulse_output, axis=(0, 1))
    impulse_relative_error = float(
        np.max(np.abs(impulse_output_energy - impulse_input_energy) / impulse_input_energy)
    )

    # This is the former additive operator, evaluated with the same normalized
    # linear spike kernel. It must visibly fail the conservation check so the
    # test cannot pass merely because the fixture contains no signal.
    former_additive = impulse + strength * impulse_spike
    former_energy_gain = float(
        np.max(np.sum(former_additive, axis=(0, 1)) / impulse_input_energy - 1.0)
    )

    source = METAL.read_text(encoding="utf-8")
    start = source.index("static inline float3 comp_add_aperture_diffraction")
    end = source.index("static inline float3 comp_add_cinematic_flare_full", start)
    function = source[start:end]
    source_gates = {
        "channelwise_kernel_normalization": "float3 wSum = float3(0.0);" in function,
        "linear_scene_samples": "comp_flare_bright_pass_scene" not in function,
        "core_energy_is_removed": "(1.0 - strength) * base + strength * spikePSF" in function,
        "legacy_additive_return_absent": "return base + acc" not in function,
    }
    gates = {
        **source_gates,
        "constant_field_invariant": constant_error <= 2.0e-12,
        "coloured_impulse_energy_conserved": impulse_relative_error <= 2.0e-12,
        "former_additive_operator_detected": former_energy_gain >= 0.99 * strength,
    }
    report = {
        "phase": "CAM-OPTICS-1 normalized aperture diffraction",
        "passed": all(gates.values()),
        "gates": gates,
        "metrics": {
            "constantFieldMaxAbsError": constant_error,
            "colouredImpulseMaxRelativeEnergyError": impulse_relative_error,
            "formerAdditiveEnergyGain": former_energy_gain,
            "redistributedEnergyFraction": strength,
        },
        "limitations": [
            "The numerical gate uses periodic boundaries; a finite sensor may crop diffracted energy outside its active area.",
            "The production spike envelope is a parameterized straight-edge approximation, not a sampled wavelength-dependent FFT of the exact aperture pupil.",
            "This gate validates the scalar linear-energy ledger, not absolute lens throughput, wavefront aberrations, or measured camera calibration.",
        ],
    }
    REPORT.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={REPORT}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
