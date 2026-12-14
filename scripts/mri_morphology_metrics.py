#!/usr/bin/env python3
"""MRI local-box mapping artifact metrics and frozen synthetic controls.

These metrics are deliberately *not* a generic MRI morphology classifier.  A
single local shearing box does not measure a global disk phase.  The gates only
reject narrow, phase-coherent box-periodic structure introduced while mapping
that local field over a full disk.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np


HIGH_MODE_MIN = 5
HIGH_MODE_MAX = 64

HIGH_MODE_THRESHOLDS = {
    "globalDominantHighModeFractionMax": 0.08,
    "globalTopTwoHighModeFractionMax": 0.16,
    "globalThreeBinHighModeBandFractionMax": 0.22,
    "predictedBoxModeBandFractionMax": 0.20,
    "distantCoherentHighModePowerFractionMax": 0.04,
    "radialBoxFrequencyBandFractionMax": 0.18,
    "radialDominantThreeBinBandFractionMax": 0.24,
}


def _mapping_float(mapping: dict[str, Any], key: str, default: float) -> float:
    value = mapping.get(key, default)
    return float(value) if isinstance(value, (int, float)) else default


def _distant_phase_coherence(coefficients: np.ndarray, mode: int) -> float:
    values = coefficients[:, mode]
    amplitudes = np.abs(values)
    if amplitudes.size < 8 or float(np.max(amplitudes)) <= 1.0e-20:
        return 0.0
    floor = max(float(np.max(amplitudes)) * 1.0e-2, 1.0e-20)
    unit = values / np.maximum(amplitudes, floor)
    lag_min = max(values.size // 4, 1)
    lag_max = max(values.size // 2, lag_min)
    coherences: list[float] = []
    for lag in range(lag_min, lag_max + 1):
        valid = (amplitudes[:-lag] > floor) & (amplitudes[lag:] > floor)
        if int(np.count_nonzero(valid)) >= 8:
            cross = unit[:-lag][valid] * np.conj(unit[lag:][valid])
            coherences.append(float(np.abs(np.mean(cross))))
    return max(coherences, default=0.0)


def _radial_lattice_metrics(
    centered: np.ndarray,
    radii: np.ndarray,
    mapping: dict[str, Any],
) -> dict[str, float]:
    r0 = max(_mapping_float(mapping, "r0", 4.8), 1.0e-9)
    h0 = max(_mapping_float(mapping, "hOverR", 0.04), 1.0e-9)
    hp = _mapping_float(mapping, "hPower", 0.125)
    lx_h = max(_mapping_float(mapping, "lxH", 4.0), 1.0e-9)
    h_over_r = h0 * np.power(np.maximum(radii / r0, 1.0e-6), hp)
    u = np.log(np.maximum(radii / r0, 1.0e-9)) / np.maximum(h_over_r * lx_h, 1.0e-9)
    rows = mapping.get("tileCoordinateRows")
    if rows is not None:
        # Variable-scale mosaics give the per-row tile coordinate explicitly
        # (one unit per tile), e.g. the Kerr relativistic-local-box mapping.
        u = np.asarray(rows, dtype=np.float64)
        if u.shape != radii.shape:
            raise ValueError("tileCoordinateRows needs one value per radius row")
    if u.size < 16 or not np.all(np.isfinite(u)):
        return {
            "radialLocalBoxCoordinateSpan": 0.0,
            "radialPredictedBoxFrequencyBin": 0.0,
            "radialBoxFrequencyBandFraction": 0.0,
            "radialDominantThreeBinBandFraction": 0.0,
        }
    order = np.argsort(u)
    u_sorted = u[order]
    unique, unique_indices = np.unique(u_sorted, return_index=True)
    if unique.size < 16:
        return {
            "radialLocalBoxCoordinateSpan": 0.0,
            "radialPredictedBoxFrequencyBin": 0.0,
            "radialBoxFrequencyBandFraction": 0.0,
            "radialDominantThreeBinBandFraction": 0.0,
        }
    values = centered[order][unique_indices]
    uniform = np.linspace(float(unique[0]), float(unique[-1]), unique.size)
    # Limit the number of azimuthal traces only for validation cost.  The
    # uniformly spaced selection is source-coordinate sampling, not smoothing.
    column_indices = np.linspace(0, values.shape[1] - 1, min(values.shape[1], 256), dtype=np.int64)
    resampled = np.empty((uniform.size, column_indices.size), dtype=np.float64)
    for output_column, source_column in enumerate(column_indices):
        resampled[:, output_column] = np.interp(uniform, unique, values[:, source_column])
    resampled -= np.mean(resampled, axis=0, keepdims=True)
    radial_power = np.sum(np.abs(np.fft.rfft(resampled, axis=0)) ** 2, axis=1)
    total = float(np.sum(radial_power[1:]))
    span = abs(float(uniform[-1] - uniform[0]))
    predicted = int(np.clip(round(span), 1, max(radial_power.size - 1, 1)))
    lo, hi = max(1, predicted - 1), min(radial_power.size, predicted + 2)
    target_fraction = float(np.sum(radial_power[lo:hi]) / max(total, 1.0e-30))
    search = radial_power[1:min(radial_power.size, 65)]
    dominant_band = 0.0
    if search.size:
        padded = np.pad(search, (1, 1))
        dominant_band = float(
            max(np.sum(padded[index:index + 3]) for index in range(search.size))
            / max(total, 1.0e-30)
        )
    return {
        "radialLocalBoxCoordinateSpan": span,
        "radialPredictedBoxFrequencyBin": float(predicted),
        "radialBoxFrequencyBandFraction": target_fraction,
        "radialDominantThreeBinBandFraction": dominant_band,
    }


def high_order_periodicity_metrics(
    activity: np.ndarray,
    radii: np.ndarray,
    mapping: dict[str, Any],
) -> dict[str, float]:
    """Measure narrow local-box repetition without rejecting broadband power."""
    field = np.asarray(activity, dtype=np.float64)
    radii = np.asarray(radii, dtype=np.float64)
    if field.ndim != 2 or radii.ndim != 1 or radii.size != field.shape[0]:
        raise ValueError("high-order MRI metrics require [radius,phi] data and one radius per row")
    if not np.all(np.isfinite(field)) or not np.all(np.isfinite(radii)):
        raise ValueError("high-order MRI metrics require finite input")
    centered = field - np.mean(field, axis=1, keepdims=True)
    coefficients = np.fft.rfft(centered, axis=1)
    power = np.abs(coefficients) ** 2
    max_mode = min(HIGH_MODE_MAX, power.shape[1] - 1)
    total = float(np.sum(power[:, 1:]))
    if max_mode < HIGH_MODE_MIN or total <= 1.0e-30:
        return {
            "globalDominantHighMode": 0.0,
            "globalDominantHighModeFraction": 0.0,
            "globalTopTwoHighModeFraction": 0.0,
            "globalThreeBinHighModeBandFraction": 0.0,
            "globalHighModeFractionM5To64": 0.0,
            "predictedBoxModeMedian": 0.0,
            "predictedBoxModeBandFraction": 0.0,
            "distantHighModePhaseCoherencePowerWeighted": 0.0,
            "distantCoherentHighModePowerFractionMax": 0.0,
            **_radial_lattice_metrics(centered, radii, mapping),
        }

    global_power = np.sum(power, axis=0)
    high = global_power[HIGH_MODE_MIN:max_mode + 1]
    high_total = float(np.sum(high))
    dominant_offset = int(np.argmax(high))
    dominant_mode = HIGH_MODE_MIN + dominant_offset
    sorted_high = np.sort(high)[::-1]
    dominant_fraction = float(high[dominant_offset] / total)
    top_two_fraction = float(np.sum(sorted_high[:2]) / total)
    padded = np.pad(high, (1, 1))
    three_bin_fraction = float(
        max(np.sum(padded[index:index + 3]) for index in range(high.size)) / total
    )

    r0 = max(_mapping_float(mapping, "r0", 4.8), 1.0e-9)
    h0 = max(_mapping_float(mapping, "hOverR", 0.04), 1.0e-9)
    hp = _mapping_float(mapping, "hPower", 0.125)
    ly_h = max(_mapping_float(mapping, "lyH", 8.0), 1.0e-9)
    h_over_r = h0 * np.power(np.maximum(radii / r0, 1.0e-6), hp)
    predicted_modes = 2.0 * math.pi / np.maximum(h_over_r * ly_h, 1.0e-9)
    mode_rows = mapping.get("predictedBoxModeRows")
    if mode_rows is not None:
        predicted_modes = np.asarray(mode_rows, dtype=np.float64)
        if predicted_modes.shape != radii.shape:
            raise ValueError("predictedBoxModeRows needs one value per radius row")
    predicted_power = 0.0
    for row, predicted_value in enumerate(predicted_modes):
        predicted = int(np.clip(round(float(predicted_value)), HIGH_MODE_MIN, max_mode))
        predicted_power += float(np.sum(power[row, max(HIGH_MODE_MIN, predicted - 1):min(max_mode + 1, predicted + 2)]))

    weighted_coherence = 0.0
    coherent_power_max = 0.0
    for mode in range(HIGH_MODE_MIN, max_mode + 1):
        coherence = _distant_phase_coherence(coefficients, mode)
        mode_fraction = float(global_power[mode] / total)
        weighted_coherence += float(global_power[mode]) * coherence
        coherent_power_max = max(coherent_power_max, mode_fraction * coherence)

    return {
        "globalDominantHighMode": float(dominant_mode),
        "globalDominantHighModeFraction": dominant_fraction,
        "globalTopTwoHighModeFraction": top_two_fraction,
        "globalThreeBinHighModeBandFraction": three_bin_fraction,
        "globalHighModeFractionM5To64": high_total / total,
        "predictedBoxModeMedian": float(np.median(predicted_modes)),
        "predictedBoxModeBandFraction": predicted_power / total,
        "distantHighModePhaseCoherencePowerWeighted": weighted_coherence / max(high_total, 1.0e-30),
        "distantCoherentHighModePowerFractionMax": coherent_power_max,
        **_radial_lattice_metrics(centered, radii, mapping),
    }


def high_order_failures(metrics: dict[str, float], label: str) -> list[str]:
    checks = (
        ("globalDominantHighModeFraction", "globalDominantHighModeFractionMax"),
        ("globalTopTwoHighModeFraction", "globalTopTwoHighModeFractionMax"),
        ("globalThreeBinHighModeBandFraction", "globalThreeBinHighModeBandFractionMax"),
        ("predictedBoxModeBandFraction", "predictedBoxModeBandFractionMax"),
        ("distantCoherentHighModePowerFractionMax", "distantCoherentHighModePowerFractionMax"),
        ("radialBoxFrequencyBandFraction", "radialBoxFrequencyBandFractionMax"),
        ("radialDominantThreeBinBandFraction", "radialDominantThreeBinBandFractionMax"),
    )
    return [
        f"{label}: {metric}={metrics[metric]:.6g} exceeds {HIGH_MODE_THRESHOLDS[threshold]:.6g}"
        for metric, threshold in checks
        if metrics.get(metric, 0.0) >= HIGH_MODE_THRESHOLDS[threshold]
    ]


def synthetic_fixture_report() -> dict[str, Any]:
    """Frozen positive/negative controls chosen before production acceptance."""
    nr, nphi = 192, 512
    radii = np.linspace(1.05, 9.0, nr)
    phi = (np.arange(nphi, dtype=np.float64) + 0.5) / nphi * (2.0 * math.pi)
    mapping = {"r0": 4.8, "hOverR": 0.04, "hPower": 0.125, "lxH": 4.0, "lyH": 8.0}
    h_over_r = mapping["hOverR"] * np.power(np.maximum(radii / mapping["r0"], 1.0e-6), mapping["hPower"])
    u = np.log(np.maximum(radii / mapping["r0"], 1.0e-9)) / (h_over_r * mapping["lxH"])
    v = phi[None, :] / (h_over_r[:, None] * mapping["lyH"])
    regular = 0.5 + 0.22 * np.sin(2.0 * math.pi * v) + 0.14 * np.sin(2.0 * math.pi * u[:, None])

    rng = np.random.default_rng(0x4D524931)
    white = rng.standard_normal((nr, nphi))
    spectrum = np.fft.rfft2(white)
    kr = np.abs(np.fft.fftfreq(nr)[:, None] * nr)
    km = np.arange(spectrum.shape[1], dtype=np.float64)[None, :]
    radial_envelope = np.exp(-0.5 * ((kr - 15.0) / 9.0) ** 2)
    angular_envelope = np.exp(-0.5 * ((km - 30.0) / 17.0) ** 2)
    angular_envelope[:, :HIGH_MODE_MIN] = 0.0
    broadband = np.fft.irfft2(spectrum * radial_envelope * angular_envelope, s=white.shape)
    broadband /= max(float(np.std(broadband)), 1.0e-30)
    broadband = 0.5 + 0.12 * broadband

    regular_metrics = high_order_periodicity_metrics(regular, radii, mapping)
    broadband_metrics = high_order_periodicity_metrics(broadband, radii, mapping)
    regular_failures = high_order_failures(regular_metrics, "regular-tiling-negative-control")
    broadband_failures = high_order_failures(broadband_metrics, "finite-H-broadband-positive-control")
    return {
        "regularTilingNegativeControl": {
            "metrics": regular_metrics,
            "rejected": bool(regular_failures),
            "failures": regular_failures,
        },
        "finiteHBroadbandPositiveControl": {
            "metrics": broadband_metrics,
            "passed": not broadband_failures,
            "failures": broadband_failures,
        },
        "thresholds": HIGH_MODE_THRESHOLDS,
    }
