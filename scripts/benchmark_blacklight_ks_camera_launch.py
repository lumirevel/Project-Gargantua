#!/usr/bin/env python3
"""Compare the opt-in Metal KS camera launch with pristine Blacklight bytes.

The external side is the native geodesic checkpoint written by pristine
Blacklight commit a7c721529d45a767ae51b9b965ebb93483fd1995 for the frozen
16x16, a=+0.5, r_cam=1000 M, width=40 M pinhole run.  The checkpoint contains
the camera event, observer, image axes, every pixel covector, and the
observer-frequency normalization factor.

The project side is the validation-only ``kerrKSObserverLaunchProbeV1`` Metal
kernel.  It consumes the Blacklight event/tetrad after the documented
camera-frame-to-spacetime conversion and launches all 256 pixel-center rays.
The normal renderer is not dispatched or modified.  A pass is therefore a
scoped camera-launch equality result, not a trajectory, transfer, image, or
production-camera promotion.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_source_files

import argparse
import datetime as dt
import hashlib
import json
import math
import shutil
import struct
import sys
import tarfile
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import validate_blacklight_checkpoint_framing as framing  # noqa: E402
import validate_kerr_ks_observer_launch_metal as launch  # noqa: E402


DEFAULT_EXTERNAL_ROOT = Path(
    "/private/tmp/bh_external_grrt_common_snapshot_final_v10d_20260727"
)
DEFAULT_ARCHIVE = Path(
    "/private/tmp/bh_reference_pins/"
    "blacklight-a7c721529d45a767ae51b9b965ebb93483fd1995.tar.gz"
)
DEFAULT_OUT = Path("/private/tmp/bh_blacklight_ks_camera_launch")

BLACKLIGHT_COMMIT = "a7c721529d45a767ae51b9b965ebb93483fd1995"
BLACKLIGHT_ARCHIVE_SHA256 = (
    "d5643533025b97209b83287bd7e4ca04652f0eabea2056f2143f4396f5c7eee0"
)
BLACKLIGHT_CAMERA_SHA256 = (
    "90a403c9a023fed4a09eafbfa793ef01646422b0d092c8d34aab27dd4c98391d"
)
BLACKLIGHT_CHECKPOINT_SOURCE_SHA256 = (
    "7363e7043348adc747c445d5587bbad339da85904b964a0af0db26123180fb31"
)
EXTERNAL_REPORT_SHA256 = (
    "9aa7b062175f488b8a0d3ec2aad760098b8742188366dc32b1f738a6a6b179e1"
)
EXTERNAL_FINAL_MANIFEST_SHA256 = (
    "8a37e0512997d77d49d789906440ce582c99dcb4867d597494d5a0b79a8949e6"
)
CHECKPOINT_SHA256 = (
    "82867bae9b30612503369a473946cc5663abf1771d3928694218dec2d1edef49"
)

RESOLUTION = 16
PIXELS = RESOLUTION * RESOLUTION
NUM_FREQUENCIES = 1
RAY_MAX_STEPS = 16000
MASS_M = 1.0
SPIN_A = 0.5
CAMERA_R_M = 1000.0
CAMERA_WIDTH_M = 40.0
CAMERA_THETA_DEG = 17.0
CAMERA_PHI_DEG = 0.0
FREQUENCY_HZ = 2.3e11

# Operation-count budgets declared before dispatch.  These are not fitted to
# this run.  The Metal hook independently enforces its tighter invariant caps.
FLOAT32_EPSILON = 2.0**-23
CAPS: Mapping[str, float] = {
    "externalFormulaAbsolute": 1.0e-12,
    "eventScaled": 128.0 * FLOAT32_EPSILON,
    "localDirectionAbsolute": 128.0 * FLOAT32_EPSILON,
    "externalCovectorScaled": 512.0 * FLOAT32_EPSILON,
    "externalVectorScaled": 512.0 * FLOAT32_EPSILON,
    "negativeControlSeparation": 8.0 * 512.0 * FLOAT32_EPSILON,
}

RAW_CAMERA_VECTOR_COUNT = 7 * 4
ARRAY_HEADER = struct.Struct("<5i")
DOUBLE4 = struct.Struct("<4d")


class BenchmarkError(RuntimeError):
    """A provenance, framing, build, dispatch, or numerical gate failed."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--external-root", type=Path, default=DEFAULT_EXTERNAL_ROOT)
    parser.add_argument("--blacklight-archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise BenchmarkError(message)


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    )


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def max_abs(values: Iterable[float]) -> float:
    return max((abs(float(value)) for value in values), default=0.0)


def scaled_error(
    actual: Sequence[float],
    expected: Sequence[float],
    *,
    floor: float = 1.0,
) -> float:
    scale = max(max_abs(expected), floor)
    return max_abs(actual[index] - expected[index] for index in range(len(expected))) / scale


def manifest_entry(
    manifest: Mapping[str, Any], relative_path: str
) -> Mapping[str, Any]:
    rows = [
        row for row in manifest.get("files", [])
        if row.get("path") == relative_path
    ]
    require(len(rows) == 1, f"manifest entry is not unique: {relative_path}")
    return rows[0]


def read_archive_sources(archive: Path) -> dict[str, Any]:
    require(archive.is_file(), f"Blacklight archive missing: {archive}")
    archive_hash = sha256_file(archive)
    require(
        archive_hash == BLACKLIGHT_ARCHIVE_SHA256,
        f"Blacklight archive hash mismatch: {archive_hash}",
    )
    root = f"blacklight-{BLACKLIGHT_COMMIT}"
    wanted = {
        "camera": f"{root}/src/geodesic_integrator/camera.cpp",
        "checkpoint": f"{root}/src/geodesic_integrator/geodesic_checkpoint.cpp",
    }
    payloads: dict[str, bytes] = {}
    with tarfile.open(archive, "r:gz") as bundle:
        names = {member.name for member in bundle.getmembers()}
        for label, member_name in wanted.items():
            require(member_name in names, f"archive member missing: {member_name}")
            extracted = bundle.extractfile(member_name)
            require(extracted is not None, f"cannot read archive member: {member_name}")
            payloads[label] = extracted.read()
    hashes = {label: sha256_bytes(payload) for label, payload in payloads.items()}
    require(hashes["camera"] == BLACKLIGHT_CAMERA_SHA256, "camera.cpp hash mismatch")
    require(
        hashes["checkpoint"] == BLACKLIGHT_CHECKPOINT_SOURCE_SHA256,
        "geodesic_checkpoint.cpp hash mismatch",
    )
    camera_text = payloads["camera"].decode("utf-8")
    checkpoint_text = payloads["checkpoint"].decode("utf-8")
    source_checks = {
        "halfPixelCenters": (
            "(m1 - camera_resolution / 2.0 + 0.5) / camera_resolution"
            in camera_text
            and "(m2 - camera_resolution / 2.0 + 0.5) / camera_resolution"
            in camera_text
        ),
        "pinholeCoordinates": all(
            token in camera_text for token in (
                "double u = u_ind * bh_m * camera_width;",
                "double v = v_ind * bh_m * camera_width;",
                "double normalization = std::hypot(u, v, camera_r);",
                "double frac_norm = camera_r / normalization;",
                "double frac_hor = -u / normalization;",
                "double frac_vert = -v / normalization;",
            )
        ),
        "cameraFrequencyNormalization": (
            "factor(m) = 1.0 / nu_local;" in camera_text
        ),
        "checkpointWritesRequiredCameraState": all(
            token in checkpoint_text for token in (
                "WriteBinary(&checkpoint_stream, cam_x, 4);",
                "WriteBinary(&checkpoint_stream, u_con, 4);",
                "WriteBinary(&checkpoint_stream, u_cov, 4);",
                "WriteBinary(&checkpoint_stream, norm_con, 4);",
                "WriteBinary(&checkpoint_stream, norm_con_c, 4);",
                "WriteBinary(&checkpoint_stream, hor_con_c, 4);",
                "WriteBinary(&checkpoint_stream, vert_con_c, 4);",
                "WriteBinary(&checkpoint_stream, camera_pos[0]);",
                "WriteBinary(&checkpoint_stream, camera_dir[0]);",
            )
        ),
    }
    require(all(source_checks.values()), f"pinned source contract failed: {source_checks}")
    return {
        "commit": BLACKLIGHT_COMMIT,
        "archive": str(archive),
        "archiveSHA256": archive_hash,
        "memberSHA256": hashes,
        "sourceChecks": source_checks,
    }


def verify_external_package(root: Path) -> dict[str, Any]:
    report_path = root / "external_grrt_common_snapshot_report.json"
    manifest_path = root / "final_manifest.json"
    checkpoint = root / "outputs/blacklight_scalar_r1.geodesic.chk"
    repeat = root / "outputs/blacklight_scalar_r2.geodesic.chk"
    for path in (report_path, manifest_path, checkpoint, repeat):
        require(path.is_file(), f"external artifact missing: {path}")
    hashes = {
        "report": sha256_file(report_path),
        "manifest": sha256_file(manifest_path),
        "checkpoint": sha256_file(checkpoint),
        "repeatCheckpoint": sha256_file(repeat),
    }
    require(hashes["report"] == EXTERNAL_REPORT_SHA256, "external report hash mismatch")
    require(
        hashes["manifest"] == EXTERNAL_FINAL_MANIFEST_SHA256,
        "external final manifest hash mismatch",
    )
    require(hashes["checkpoint"] == CHECKPOINT_SHA256, "checkpoint hash mismatch")
    require(
        hashes["repeatCheckpoint"] == CHECKPOINT_SHA256,
        "repeat checkpoint is not byte-identical",
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    require(manifest.get("fileCount") == len(manifest.get("files", [])), "manifest count mismatch")
    for relative_path, expected_hash in (
        ("external_grrt_common_snapshot_report.json", hashes["report"]),
        ("outputs/blacklight_scalar_r1.geodesic.chk", hashes["checkpoint"]),
        ("outputs/blacklight_scalar_r2.geodesic.chk", hashes["repeatCheckpoint"]),
    ):
        entry = manifest_entry(manifest, relative_path)
        require(entry.get("sha256") == expected_hash, f"manifest hash mismatch: {relative_path}")
        require(
            int(entry.get("sizeBytes", -1)) == (root / relative_path).stat().st_size,
            f"manifest size mismatch: {relative_path}",
        )
    identity = report["blacklightPristineCheckpointIdentity"]
    require(identity["status"] == "PASS-IDENTITY-ARTIFACTS", "checkpoint identity did not pass")
    require(identity["externalSourcePatched"] is False, "external source was patched")
    abi = identity["nativeABI"]["observed"]
    require(
        abi == {"intBytes": 4, "doubleBytes": 8, "boolBytes": 1, "endianness": "little"},
        f"unexpected native ABI: {abi}",
    )
    camera = report["commonConfiguration"]["camera"]
    expected_camera = {
        "type": "pinhole",
        "rM": CAMERA_R_M,
        "thetaDeg": CAMERA_THETA_DEG,
        "phiDeg": CAMERA_PHI_DEG,
        "fovWidthM": CAMERA_WIDTH_M,
        "fastLight": True,
        "distancePcUsedOnlyForSolidAngleFluxIntegration": 16900000.0,
        "blacklightFrequencyNormalization": "camera",
    }
    require(camera == expected_camera, f"external camera contract mismatch: {camera}")
    return {
        "root": str(root),
        "report": str(report_path),
        "finalManifest": str(manifest_path),
        "checkpoint": str(checkpoint),
        "repeatCheckpoint": str(repeat),
        "sha256": hashes,
        "nativeABI": abi,
        "camera": camera,
        "checkpointIdentityStatus": identity["status"],
        "externalSourcePatched": identity["externalSourcePatched"],
    }


def read_array_header(handle: Any, expected: tuple[int, int, int, int, int], label: str) -> None:
    payload = handle.read(ARRAY_HEADER.size)
    require(len(payload) == ARRAY_HEADER.size, f"{label}: short header")
    dims = ARRAY_HEADER.unpack(payload)
    require(dims == expected, f"{label}: dimensions {dims} != {expected}")


def read_double_rows(handle: Any, count: int, label: str) -> list[tuple[float, ...]]:
    payload = handle.read(count * DOUBLE4.size)
    require(len(payload) == count * DOUBLE4.size, f"{label}: short payload")
    rows = [DOUBLE4.unpack_from(payload, index * DOUBLE4.size) for index in range(count)]
    require(
        all(math.isfinite(value) for row in rows for value in row),
        f"{label}: nonfinite payload",
    )
    return rows


def read_checkpoint_camera(path: Path, abi: Mapping[str, Any]) -> dict[str, Any]:
    framed = framing.parse_geodesic_checkpoint(
        path,
        resolution=RESOLUTION,
        num_frequencies=NUM_FREQUENCIES,
        ray_max_steps=RAY_MAX_STEPS,
        abi_mapping=dict(abi),
    )
    require(framed["exactEOF"], "strict checkpoint parser did not reach exact EOF")
    with path.open("rb") as handle:
        raw = handle.read(RAW_CAMERA_VECTOR_COUNT * 8)
        require(len(raw) == RAW_CAMERA_VECTOR_COUNT * 8, "short raw camera block")
        values = struct.unpack("<28d", raw)
        vectors = [
            tuple(values[offset:offset + 4])
            for offset in range(0, RAW_CAMERA_VECTOR_COUNT, 4)
        ]
        labels = (
            "event", "u", "uCov", "forwardNull", "forwardNullCamera",
            "rightCamera", "upCamera",
        )
        camera = dict(zip(labels, vectors))
        read_array_header(handle, (4, PIXELS, 1, 1, 1), "camera_pos")
        positions = read_double_rows(handle, PIXELS, "camera_pos")
        read_array_header(handle, (4, PIXELS, 1, 1, 1), "camera_dir")
        directions = read_double_rows(handle, PIXELS, "camera_dir")
        read_array_header(handle, (1, 1, 1, 1, 1), "image_frequencies")
        frequency_payload = handle.read(8)
        require(len(frequency_payload) == 8, "short image frequency")
        frequency = struct.unpack("<d", frequency_payload)[0]
        read_array_header(handle, (PIXELS, 1, 1, 1, 1), "momentum_factors")
        factor_payload = handle.read(PIXELS * 8)
        require(len(factor_payload) == PIXELS * 8, "short momentum factors")
        factors = list(struct.unpack(f"<{PIXELS}d", factor_payload))
    require(
        all(position == camera["event"] for position in positions),
        "pinhole camera positions are not one exact event",
    )
    require(frequency == FREQUENCY_HZ, f"unexpected image frequency: {frequency}")
    require(all(math.isfinite(value) and value > 0.0 for value in factors), "invalid factors")
    return {
        "framing": framed,
        "vectors": camera,
        "positions": positions,
        "directions": directions,
        "momentumFactors": factors,
        "frequencyHz": frequency,
    }


def camera_tetrad(camera: Mapping[str, Sequence[float]]) -> dict[str, tuple[float, ...]]:
    u = tuple(camera["u"])
    u_cov = tuple(camera["uCov"])
    forward_null = tuple(camera["forwardNull"])
    forward_camera = tuple(camera["forwardNullCamera"])
    right_camera = tuple(camera["rightCamera"])
    up_camera = tuple(camera["upCamera"])

    def spatial_axis(axis: Sequence[float]) -> tuple[float, ...]:
        require(axis[0] == 0.0, "screen axis has nonzero camera-frame time")
        time = -math.fsum(u_cov[index] * axis[index] for index in range(1, 4)) / u_cov[0]
        return (time, axis[1], axis[2], axis[3])

    right = spatial_axis(right_camera)
    up = spatial_axis(up_camera)
    back = tuple(
        forward_null[index] - forward_camera[0] * u[index]
        for index in range(4)
    )
    return {"u": u, "right": right, "up": up, "back": back}


def pixel_coordinates(index: int, *, edge_sample: bool = False) -> tuple[float, float]:
    row, column = divmod(index, RESOLUTION)
    offset = 0.0 if edge_sample else 0.5
    return (
        (column - RESOLUTION / 2.0 + offset) / RESOLUTION,
        (row - RESOLUTION / 2.0 + offset) / RESOLUTION,
    )


def local_direction(u_index: float, v_index: float) -> tuple[float, float, float]:
    raw = (
        u_index * CAMERA_WIDTH_M,
        v_index * CAMERA_WIDTH_M,
        -CAMERA_R_M,
    )
    norm = math.sqrt(math.fsum(value * value for value in raw))
    return tuple(value / norm for value in raw)


def formula_covector(
    geometry: Any,
    tetrad: Mapping[str, Sequence[float]],
    n_local: Sequence[float],
) -> tuple[float, ...]:
    spatial = tuple(
        n_local[0] * tetrad["right"][index]
        + n_local[1] * tetrad["up"][index]
        + n_local[2] * tetrad["back"][index]
        for index in range(4)
    )
    q_past = tuple(-tetrad["u"][index] + spatial[index] for index in range(4))
    return tuple(launch.reference.mat_vec(geometry.metric, q_past))


def build_rows(
    event: Sequence[float],
    tetrad: Mapping[str, Sequence[float]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for index in range(PIXELS):
        u_index, v_index = pixel_coordinates(index)
        row = {
            "id": f"blacklight-pixel-{index:03d}",
            "domain": "blacklight-pristine-camera-checkpoint",
            "mode": "stationary-normal-observer-pinhole",
            "source": "pristine-blacklight-checkpoint-v10d",
            "event": tuple(event),
            "u": tuple(tetrad["u"]),
            "right": tuple(tetrad["right"]),
            "up": tuple(tetrad["up"]),
            "back": tuple(tetrad["back"]),
            "scales": (6.2e9, SPIN_A / MASS_M, MASS_M, MASS_M),
            "diagnostics": (0.0, 0.0, 0.0, 1.0),
            "pinhole": (
                u_index * CAMERA_WIDTH_M / CAMERA_R_M,
                v_index * CAMERA_WIDTH_M / CAMERA_R_M,
                1.0,
                1.0,
            ),
            "spacetime": (SPIN_A, MASS_M, float(event[0]), 0.0),
            "tolerances": launch.INPUT_TOLERANCES,
            "expected": (0.0, 0.0, 0.0, 0.0),
            "reserved0": (0.0, 0.0, 0.0, 0.0),
            "reserved1": (0.0, 0.0, 0.0, 0.0),
            "reserved2": (0.0, 0.0, 0.0, 0.0),
            "header": (launch.VERSION, launch.INPUT_BYTES, 0, 0),
            "observerHeader": (
                launch.OBSERVER_VERSION, launch.OBSERVER_BYTES, 0, 0
            ),
        }
        rows.append(launch.finalize_valid_row(row))
    return rows


def compare_external(
    readback: Sequence[Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
    camera: Mapping[str, Any],
    tetrad: Mapping[str, Sequence[float]],
) -> tuple[dict[str, Any], dict[str, bool]]:
    event = tuple(camera["vectors"]["event"])
    geometry = launch.reference.ks_geometry(event, MASS_M, SPIN_A)
    tetrad_object = launch.reference.Tetrad(
        tuple(tetrad["u"]), tuple(tetrad["right"]),
        tuple(tetrad["up"]), tuple(tetrad["back"]),
    )
    gram = launch.reference.tetrad_gram_error(geometry, tetrad_object)
    handedness = launch.reference.tetrad_handedness(geometry, tetrad_object)
    maxima = {
        "externalFormulaCovectorAbsolute": 0.0,
        "eventScaled": 0.0,
        "localDirectionAbsolute": 0.0,
        "externalCovectorScaled": 0.0,
        "externalVectorScaled": 0.0,
    }
    records: list[dict[str, Any]] = []
    external_covectors: list[tuple[float, ...]] = []
    for index, actual in enumerate(readback):
        u_index, v_index = pixel_coordinates(index)
        n_external = local_direction(u_index, v_index)
        factor = float(camera["momentumFactors"][index])
        checkpoint_future = tuple(camera["directions"][index])
        checkpoint_past = tuple(-factor * value for value in checkpoint_future)
        formula_past = formula_covector(geometry, tetrad, n_external)
        checkpoint_q_past = tuple(
            launch.reference.mat_vec(geometry.inverse, checkpoint_past)
        )
        external_covectors.append(checkpoint_past)
        formula_error = max_abs(
            formula_past[component] - checkpoint_past[component]
            for component in range(4)
        )
        event_error = scaled_error(actual["event"], event)
        direction_error = max_abs(
            actual["n"][component] - n_external[component]
            for component in range(3)
        )
        p_error = scaled_error(actual["p"], checkpoint_past)
        q_error = scaled_error(actual["q"], checkpoint_q_past)
        maxima["externalFormulaCovectorAbsolute"] = max(
            maxima["externalFormulaCovectorAbsolute"], formula_error
        )
        maxima["eventScaled"] = max(maxima["eventScaled"], event_error)
        maxima["localDirectionAbsolute"] = max(
            maxima["localDirectionAbsolute"], direction_error
        )
        maxima["externalCovectorScaled"] = max(
            maxima["externalCovectorScaled"], p_error
        )
        maxima["externalVectorScaled"] = max(
            maxima["externalVectorScaled"], q_error
        )
        if index in {0, 127, 128, 255}:
            records.append({
                "pixel": index,
                "uvIndex": [u_index, v_index],
                "localDirection": n_external,
                "checkpointPastCovector": checkpoint_past,
                "metalPastCovector": actual["p"],
                "scaledCovectorError": p_error,
            })

    edge_max = 0.0
    reflected_max = 0.0
    perturbed_frequency_scale_max = 0.0
    wrong_sign_max = 0.0
    for index, expected in enumerate(external_covectors):
        u_edge, v_edge = pixel_coordinates(index, edge_sample=True)
        edge = formula_covector(geometry, tetrad, local_direction(u_edge, v_edge))
        u_center, v_center = pixel_coordinates(index)
        reflected = formula_covector(
            geometry, tetrad, local_direction(-u_center, v_center)
        )
        frequency_scale_wrong = tuple(1.001 * value for value in expected)
        future_wrong = tuple(-value for value in expected)
        edge_max = max(edge_max, scaled_error(edge, expected))
        reflected_max = max(reflected_max, scaled_error(reflected, expected))
        perturbed_frequency_scale_max = max(
            perturbed_frequency_scale_max,
            scaled_error(frequency_scale_wrong, expected),
        )
        wrong_sign_max = max(wrong_sign_max, scaled_error(future_wrong, expected))
    null_back_tetrad = launch.reference.Tetrad(
        tuple(tetrad["u"]), tuple(tetrad["right"]), tuple(tetrad["up"]),
        tuple(camera["vectors"]["forwardNull"]),
    )
    null_back_gram = launch.reference.tetrad_gram_error(
        geometry, null_back_tetrad
    )
    controls = {
        "edgePixelSamplingDetected": (
            edge_max > CAPS["negativeControlSeparation"]
        ),
        "horizontalReflectionDetected": (
            reflected_max > CAPS["negativeControlSeparation"]
        ),
        "observerFrequencyScalePerturbationDetected": (
            perturbed_frequency_scale_max > CAPS["negativeControlSeparation"]
        ),
        "wrongAffineOrientationDetected": (
            wrong_sign_max > CAPS["negativeControlSeparation"]
        ),
        "forwardNullMisusedAsSpatialBackDetected": null_back_gram > 0.1,
    }
    checks = {
        "externalTetradGramBinary64": gram <= 2.0e-12,
        "externalTetradRightHandedBinary64": abs(handedness - 1.0) <= 2.0e-12,
        "checkpointMatchesPinnedPinholeFormulaBinary64": (
            maxima["externalFormulaCovectorAbsolute"]
            <= CAPS["externalFormulaAbsolute"]
        ),
        "metalEventMatchesExternalCamera": (
            maxima["eventScaled"] <= CAPS["eventScaled"]
        ),
        "metalLocalDirectionsMatchAllPixelCenters": (
            maxima["localDirectionAbsolute"]
            <= CAPS["localDirectionAbsolute"]
        ),
        "metalCanonicalCovectorsMatchExternalCheckpoint": (
            maxima["externalCovectorScaled"]
            <= CAPS["externalCovectorScaled"]
        ),
        "metalContravariantVectorsMatchExternalCheckpoint": (
            maxima["externalVectorScaled"]
            <= CAPS["externalVectorScaled"]
        ),
        "allCameraMutationControlsDetected": all(controls.values()),
    }
    return {
        "pixelCount": PIXELS,
        "tetradGramMaximum": gram,
        "tetradHandedness": handedness,
        "maxima": maxima,
        "selectedRecords": records,
        "negativeControls": {
            "threshold": CAPS["negativeControlSeparation"],
            "edgePixelSamplingMaximum": edge_max,
            "horizontalReflectionMaximum": reflected_max,
            "observerFrequencyScalePerturbationMaximum": (
                perturbed_frequency_scale_max
            ),
            "wrongAffineOrientationMaximum": wrong_sign_max,
            "forwardNullAsSpatialBackGramMaximum": null_back_gram,
            "checks": controls,
        },
    }, checks


def artifact(path: Path) -> dict[str, Any]:
    return {
        "path": str(path),
        "sizeBytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def main() -> None:
    args = parse_args()
    out = args.out_dir.resolve()
    require(
        out.is_relative_to(Path("/private/tmp").resolve()),
        "--out-dir must remain under /private/tmp",
    )
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)

    external_root = args.external_root.resolve()
    relevant_sources = (
        Path(__file__).resolve(),
        *trace_source_files(launch.VOLUME_RT),
        launch.GR_MATH,
        launch.INTEGRAL,
        launch.CPU_ORACLE,
        SCRIPTS / "validate_kerr_ks_observer_launch_metal.py",
        SCRIPTS / "validate_blacklight_checkpoint_framing.py",
    )
    source_before = {str(path): sha256_file(path) for path in relevant_sources}
    external = verify_external_package(external_root)
    source_reference = read_archive_sources(args.blacklight_archive.resolve())
    camera = read_checkpoint_camera(
        Path(external["checkpoint"]), external["nativeABI"]
    )
    tetrad = camera_tetrad(camera["vectors"])
    rows = build_rows(camera["vectors"]["event"], tetrad)
    require(len(rows) == PIXELS, "fixture does not cover every pixel")

    fixture_path = out / "blacklight_camera_float32.bin"
    launch.write_fixture(fixture_path, rows)
    runner, swift_command, runner_evidence = launch.compile_runner(out)
    air, library, metal_command, link_command = launch.compile_library(
        out, "blacklight_camera"
    )
    _, library_default, metal_default, link_default = launch.compile_library(
        out, "default", enabled=False
    )
    readback, guard_tail, device, dispatch_command = launch.dispatch(
        runner, library, fixture_path, out / "metal_camera_output.bin",
        PIXELS, PIXELS, PIXELS + 7, out / "dispatch.log",
    )
    default_rows, default_tail, default_device, default_command = launch.dispatch(
        runner, library_default, fixture_path, out / "default_output.bin",
        PIXELS, PIXELS, PIXELS, out / "dispatch_default.log",
        expect_kernel=False,
    )
    internal_metrics, internal_checks = launch.verify(readback, rows)
    external_metrics, external_checks = compare_external(
        readback, rows, camera, tetrad
    )
    source_after = {str(path): sha256_file(path) for path in relevant_sources}
    source_stable = source_before == source_after

    source_text = read_source(launch.VOLUME_RT)
    project_text = (ROOT / "Blackhole.xcodeproj/project.pbxproj").read_text(
        encoding="utf-8"
    )
    hook_isolation = {
        "normalLibraryContainsKernel": (
            len(readback) == PIXELS
            and device.get("rowCount") == PIXELS
            and device.get("inputCount") == PIXELS
        ),
        "defaultLibraryOmitsKernel": default_device.get("kernelAbsent") is True,
        "defaultDispatchReturnedNoRows": default_rows == [] and default_tail == b"",
        "guardMacroAbsentFromProductionBuildSettings": launch.ENABLE not in project_text,
        "singleKernelDefinition": (
            source_text.count(f"kernel void {launch.KERNEL}(") == 1
        ),
    }
    hard_gates = {
        "sourceStableDuringExecution": source_stable,
        "externalPackageAndRepeatCheckpointExact": (
            external["sha256"]["checkpoint"]
            == external["sha256"]["repeatCheckpoint"]
            == CHECKPOINT_SHA256
        ),
        "strictNativeCheckpointFramingPassed": camera["framing"]["exactEOF"],
        "all256PixelInputsAndOutputsPresent": (
            len(rows) == len(readback) == PIXELS
        ),
        "MetalPackedOracleChecksPassed": all(internal_checks.values()),
        "externalBlacklightCameraChecksPassed": all(external_checks.values()),
        "validationHookIsExplicitOptInOnly": all(hook_isolation.values()),
        "guardTailUntouched": len(guard_tail) == 7 * launch.OUTPUT_BYTES,
    }
    passed = all(hard_gates.values())
    status = (
        "PASS-SCOPED-BLACKLIGHT-KS-CAMERA-LAUNCH"
        if passed else "FAIL-SCOPED-BLACKLIGHT-KS-CAMERA-LAUNCH"
    )
    report = {
        "schema": "blackhole-blacklight-ks-camera-launch-v1",
        "generatedAtUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": status,
        "passed": passed,
        "scientificPromotion": False,
        "productionRendererDispatched": False,
        "claim": (
            "pristine Blacklight checkpoint camera event/tetrad and all 256 "
            "pinhole pixel-center launches agree with the opt-in Metal KS launch"
        ),
        "scope": {
            "metric": "Cartesian ingoing Kerr-Schild",
            "massM": MASS_M,
            "spinA": SPIN_A,
            "cameraRadiusM": CAMERA_R_M,
            "cameraWidthM": CAMERA_WIDTH_M,
            "cameraThetaDeg": CAMERA_THETA_DEG,
            "cameraPhiDeg": CAMERA_PHI_DEG,
            "resolution": [RESOLUTION, RESOLUTION],
            "observer": "Blacklight stationary normal observer",
            "camera": "zero-aperture pinhole",
            "frequencyNormalization": "observer frequency equals one",
        },
        "claimBoundary": (
            "No trajectory, event, radiative coefficient, transfer, image, "
            "production BL/V1 camera, finite aperture, moving observer, or "
            "sensor claim follows from this validation-only launch comparison."
        ),
        "caps": dict(CAPS),
        "hardGates": hard_gates,
        "internalMetalChecks": internal_checks,
        "externalCameraChecks": external_checks,
        "hookIsolation": hook_isolation,
        "internalMetalMetrics": internal_metrics,
        "externalCameraMetrics": external_metrics,
        "externalPackage": external,
        "externalSource": source_reference,
        "checkpoint": {
            "frequencyHz": camera["frequencyHz"],
            "framingSchema": camera["framing"]["schemaVersion"],
            "geodesicNumSteps": camera["framing"]["geodesicNumSteps"]["value"],
            "cameraVectors": camera["vectors"],
        },
        "metal": {
            "kernel": launch.KERNEL,
            "enableMacro": launch.ENABLE,
            "device": device,
            "defaultDevice": default_device,
            "runner": runner_evidence,
            "commands": {
                "swift": swift_command,
                "metal": metal_command,
                "metallib": link_command,
                "metalDefault": metal_default,
                "metallibDefault": link_default,
                "dispatch": dispatch_command,
                "dispatchDefault": default_command,
            },
            "air": artifact(air),
            "metallib": artifact(library),
            "defaultMetallib": artifact(library_default),
            "input": artifact(fixture_path),
            "output": artifact(out / "metal_camera_output.bin"),
        },
        "source": {
            "before": source_before,
            "after": source_after,
            "stable": source_stable,
        },
    }
    report_path = out / "blacklight_ks_camera_launch_report.json"
    write_json(report_path, report)
    artifacts = [
        artifact(report_path),
        artifact(fixture_path),
        artifact(out / "metal_camera_output.bin"),
        artifact(library),
        artifact(library_default),
        artifact(runner),
    ]
    manifest = {
        "schema": "blackhole-blacklight-ks-camera-launch-artifacts-v1",
        "status": status,
        "passed": passed,
        "artifacts": artifacts,
        "artifactSetSHA256": canonical_sha256(artifacts),
        "externalCheckpointSHA256": CHECKPOINT_SHA256,
        "externalReportSHA256": EXTERNAL_REPORT_SHA256,
        "externalFinalManifestSHA256": EXTERNAL_FINAL_MANIFEST_SHA256,
    }
    manifest_path = out / "blacklight_ks_camera_launch_manifest.json"
    write_json(manifest_path, manifest)
    summary = {
        "status": status,
        "passed": passed,
        "pixelCount": PIXELS,
        "maxima": external_metrics["maxima"],
        "hardGates": hard_gates,
        "report": str(report_path),
        "reportSHA256": sha256_file(report_path),
        "manifest": str(manifest_path),
        "manifestSHA256": sha256_file(manifest_path),
    }
    if not args.quiet:
        print(json.dumps(summary, indent=2, sort_keys=True))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
