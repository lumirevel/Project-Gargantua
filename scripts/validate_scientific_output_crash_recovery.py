#!/usr/bin/env python3
"""Process-crash validation for ScientificOutputTransaction.

This harness uses SIGKILL at exact reservation/begin/terminal rename
checkpoints.  It proves only recovery after a process crash on a still-running
filesystem (or an orderly restart where the committed directory entries are
visible).  It does not simulate power loss, storage-controller cache loss, or
filesystem corruption, and it never opens completion, publication, signing, or
scientific promotion.
"""
from __future__ import annotations

import hashlib
import json
import os
import select
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
TRANSACTION_SWIFT = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Core"
    / "ScientificOutputTransaction.swift"
)
CHECKPOINT_ENV = "BH_SCIENTIFIC_TRANSACTION_TEST_SIGKILL_CHECKPOINT"


class ValidationError(RuntimeError):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


HARNESS = r"""
import Foundation
import Darwin

enum HarnessError: Error {
    case failed(String)
}

func require(_ value: @autoclosure () -> Bool, _ message: String) throws {
    if !value() {
        throw HarnessError.failed(message)
    }
}

func makeDirectory(_ path: String) throws {
    try FileManager.default.createDirectory(
        atPath: path,
        withIntermediateDirectories: true
    )
    guard chmod(path, 0o700) == 0 else {
        throw HarnessError.failed("chmod failed")
    }
}

func requested(_ parent: String) -> ScientificRequestedOutputPaths {
    ScientificRequestedOutputPaths(
        collision64: parent + "/run-collision64.bin",
        hdr32: parent + "/run-radiance.hdr32",
        image: parent + "/run-image.png"
    )
}

func binding(_ paths: ScientificRequestedOutputPaths) -> ScientificRunBindingV1 {
    ScientificRunBindingV1(
        schema: ScientificOutputTransaction.runBindingSchema,
        claimProfile: "crash-recovery-test-scoped",
        scopedAllowedClaim: "process-crash-recovery-test-only",
        sourceRadialWindow: "6M<=r<=80M",
        emissionAngularLaw: "isotropic-test",
        admissionLedgerSHA256: String(repeating: "1", count: 64),
        admissionSignatureSHA256: String(repeating: "2", count: 64),
        productPairManifestSHA256: String(repeating: "3", count: 64),
        executableSHA256: String(repeating: "4", count: 64),
        metalLibrarySHA256: String(repeating: "5", count: 64),
        rendererSourceFileCount: 69,
        rendererSourceAggregateSHA256: String(repeating: "6", count: 64),
        resolvedConfigSchema: "test-resolved-config-v1",
        resolvedConfigSHA256: String(repeating: "7", count: 64),
        packedParamsSchema: "test-packed-params-v1",
        packedParamsFieldCount: 256,
        packedParamsCanonicalSHA256: String(repeating: "8", count: 64),
        requestedOutputs: paths
    )
}

func ordinaryPaths(_ paths: ScientificRequestedOutputPaths) -> [String] {
    [
        paths.collision64,
        paths.hdr32,
        paths.image,
        paths.collision64 + ".json",
        paths.hdr32 + ".json",
        paths.image + ".physics.json",
        paths.image + ".exposure_debug.json",
        paths.image + ".science-result.json",
    ]
}

func assertOrdinaryAbsent(_ paths: ScientificRequestedOutputPaths) throws {
    for path in ordinaryPaths(paths) {
        try require(
            !FileManager.default.fileExists(atPath: path),
            "ordinary output escaped staging: \(path)"
        )
    }
}

func emit(_ object: Any) throws {
    let data = try JSONSerialization.data(
        withJSONObject: object,
        options: [.sortedKeys]
    )
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data([0x0a]))
    fflush(stdout)
}

func records(
    _ transaction: ScientificOutputTransaction
) throws -> [[String: Any]] {
    let data = try JSONEncoder().encode(
        transaction.processCrashRecoveryRecords
    )
    guard let value = try JSONSerialization.jsonObject(with: data)
            as? [[String: Any]] else {
        throw HarnessError.failed("recovery records did not encode as objects")
    }
    return value
}

func checkpoint(_ root: String) throws -> Never {
    let parent = root + "/outputs"
    try makeDirectory(parent)
    let paths = requested(parent)
    let transaction = try ScientificOutputTransaction.begin(
        requestedPaths: paths,
        runBinding: binding(paths)
    )
    let checkpoint = ProcessInfo.processInfo.environment[
        "BH_SCIENTIFIC_TRANSACTION_TEST_SIGKILL_CHECKPOINT"
    ] ?? ""
    if checkpoint == "staged-output-after-sync" {
        let handle = try transaction.openPrimaryArtifactExclusive(
            executionPath: transaction.executionPaths.collision64,
            expectedBytes: 4096
        )
        try handle.write(
            contentsOf: Data(Array(repeating: 0x5a, count: 4096))
        )
        try handle.synchronize()
        _ = kill(getpid(), SIGKILL)
        _exit(137)
    }
    if checkpoint.hasPrefix("terminal-journal-") {
        _ = try transaction.writeIncompleteResultExclusive(
            data: Data("{\"status\":\"INCOMPLETE-SCOPED-CLOSED\"}".utf8)
        )
    }
    throw HarnessError.failed(
        "configured SIGKILL checkpoint did not terminate the process"
    )
}

func recover(_ root: String) throws {
    let parent = root + "/outputs"
    try makeDirectory(parent)
    let paths = requested(parent)
    let transaction = try ScientificOutputTransaction.begin(
        requestedPaths: paths,
        runBinding: binding(paths)
    )
    try assertOrdinaryAbsent(paths)
    let recovered = try records(transaction)
    let newAttemptID = transaction.attemptID
    _ = try transaction.closeIncompleteAfterFailure(
        HarnessError.failed("close recovery probe attempt")
    )
    try assertOrdinaryAbsent(paths)
    try emit([
        "status": "PASS",
        "newAttemptID": newAttemptID,
        "records": recovered,
        "ordinaryPathsRemain": false,
        "completionOpened": false,
        "promotionOpened": false,
    ])
}

func hold(_ root: String) throws -> Never {
    let parent = root + "/outputs"
    try makeDirectory(parent)
    let paths = requested(parent)
    let transaction = try ScientificOutputTransaction.begin(
        requestedPaths: paths,
        runBinding: binding(paths)
    )
    try emit([
        "status": "HOLDING",
        "attemptID": transaction.attemptID,
        "runBindingID": transaction.runBindingID,
    ])
    while true {
        _ = pause()
    }
}

func duplicate(_ root: String) throws {
    let parent = root + "/outputs"
    try makeDirectory(parent)
    let paths = requested(parent)
    do {
        let transaction = try ScientificOutputTransaction.begin(
            requestedPaths: paths,
            runBinding: binding(paths)
        )
        _ = try transaction.closeIncompleteAfterFailure(
            HarnessError.failed("unexpected duplicate success")
        )
        throw HarnessError.failed("live duplicate binding unexpectedly opened")
    } catch HarnessError.failed {
        throw HarnessError.failed("live duplicate binding unexpectedly opened")
    } catch {
        let nsError = error as NSError
        try emit([
            "status": "DUPLICATE-BLOCKED",
            "errorDomain": nsError.domain,
            "errorCode": nsError.code,
            "ordinaryPathsRemain": false,
        ])
    }
}

do {
    guard CommandLine.arguments.count == 3 else {
        throw HarnessError.failed(
            "usage: harness <checkpoint|recover|hold|duplicate> <root>"
        )
    }
    let mode = CommandLine.arguments[1]
    let root = CommandLine.arguments[2]
    switch mode {
    case "checkpoint":
        try checkpoint(root)
    case "recover":
        try recover(root)
    case "hold":
        try hold(root)
    case "duplicate":
        try duplicate(root)
    default:
        throw HarnessError.failed("unknown mode \(mode)")
    }
} catch {
    fputs("HARNESS-FAIL: \(error)\n", stderr)
    exit(1)
}
"""


def run(
    command: list[str],
    *,
    env: dict[str, str],
    timeout: float = 30.0,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=timeout,
    )


def source_contract(source: str) -> dict[str, bool]:
    tokens = {
        "binding_lock": "another live scientific attempt owns this run binding",
        "kernel_released_lock": "releaseBindingLock()",
        "reservation_schema": "blackhole-scientific-render-reservation-v1",
        "reservation_before_attempt": "checkpointPrefix: \"reservation\"",
        "process_crash_terminal": "process-crash-recovery.json",
        "rename_exclusive": "UInt32(RENAME_EXCL)",
        "directory_fsync": "fsync(journalDirectory.descriptor)",
        "terminal_commit_state": "state = terminalStateOnCommit",
        "power_loss_disclaimer": "powerLossSurvivalClaimed: false",
        "test_hooks_compile_gated":
            "#if SCIENTIFIC_OUTPUT_TRANSACTION_TEST_HOOKS",
    }
    checks = {name: token in source for name, token in tokens.items()}
    check(all(checks.values()), "one or more crash-recovery source anchors missing")
    reservation_index = source.index("checkpointPrefix: \"reservation\"")
    attempt_index = source.index(
        "leaf: attemptID,\n                mustBeNew: true"
    )
    check(
        reservation_index < attempt_index,
        "attempt directory can appear before its durable reservation",
    )
    commit_index = source.index("state = terminalStateOnCommit")
    terminal_sync_index = source.index(
        "fsync(journalDirectory.descriptor)", commit_index
    )
    check(
        commit_index < terminal_sync_index,
        "terminal in-memory close is not tied to the rename commit point",
    )
    forbidden = (
        'status: "COMPLETED"',
        "aliasesPublished: true",
        "resultSigned: true",
        "wholeRendererPromotionAllowed: true",
    )
    check(
        not any(token in source for token in forbidden),
        "crash recovery opened a completion or promotion surface",
    )
    return checks


def parse_json_output(
    result: subprocess.CompletedProcess[str],
    label: str,
) -> dict[str, Any]:
    check(
        result.returncode == 0,
        f"{label} failed:\n{result.stdout}\n{result.stderr}",
    )
    try:
        value = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise ValidationError(f"{label} returned invalid JSON: {error}") from error
    check(isinstance(value, dict), f"{label} JSON is not an object")
    return value


def canonical_reservations(case_root: Path) -> list[Path]:
    directory = (
        case_root
        / "outputs"
        / ".blackhole-science-v1"
        / "reservations"
    )
    if not directory.is_dir():
        return []
    return sorted(
        path
        for path in directory.iterdir()
        if not path.name.startswith(".") and path.suffix == ".json"
    )


def validate_record(
    record: dict[str, Any],
    *,
    expected_begin: bool,
    expected_status: str,
    expected_terminal_leaf: str,
) -> None:
    check(
        record.get("beginMarkerPresent") is expected_begin,
        "recovery begin-marker classification mismatch",
    )
    check(
        record.get("status") == expected_status,
        "recovery status mismatch",
    )
    check(
        str(record.get("terminalJournalPath", "")).endswith(
            "/" + expected_terminal_leaf
        ),
        "recovery terminal journal path mismatch",
    )
    check(
        record.get("journalDirectoryDurabilityReestablished") is True,
        "recovery did not re-fsync the visible terminal journal",
    )
    check(
        record.get("processCrashRecoveryOnly") is True
        and record.get("powerLossSurvivalClaimed") is False,
        "process-crash evidence was mislabeled as power-loss evidence",
    )
    terminal = Path(str(record["terminalJournalPath"]))
    check(terminal.is_file(), "recovery terminal journal is absent")
    known = [
        terminal.parent / "incomplete-scoped-result.json",
        terminal.parent / "render-failure-custody.json",
        terminal.parent / "process-crash-recovery.json",
    ]
    check(
        sum(path.exists() for path in known) == 1,
        "recovered attempt has zero or contradictory terminal journals",
    )


def main() -> int:
    out_dir = Path(
        os.environ.get(
            "BH_SCIENTIFIC_OUTPUT_CRASH_RECOVERY_OUT",
            "/private/tmp/bh_scientific_output_crash_recovery",
        )
    )
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, mode=0o700)
    os.chmod(out_dir, 0o700)
    report_path = out_dir / "scientific_output_crash_recovery_validation.json"
    checks: dict[str, bool] = {}
    details: dict[str, Any] = {}
    source_before = sha256(TRANSACTION_SWIFT)
    try:
        source = TRANSACTION_SWIFT.read_text(encoding="utf-8")
        details["sourceContract"] = source_contract(source)
        checks["production_source_contract"] = True

        harness_path = out_dir / "main.swift"
        harness_path.write_text(HARNESS, encoding="utf-8")
        executable = out_dir / "scientific_output_crash_recovery_harness"
        prefix, swift_env = swift_compile_prefix()
        compilation = run(
            [
                *prefix,
                "-D",
                "SCIENTIFIC_OUTPUT_TRANSACTION_TEST_HOOKS",
                str(TRANSACTION_SWIFT),
                str(harness_path),
                "-o",
                str(executable),
            ],
            env=swift_env,
            timeout=180.0,
        )
        check(
            compilation.returncode == 0,
            "crash-recovery harness compilation failed:\n"
            + compilation.stdout
            + compilation.stderr,
        )
        checks["swift_typecheck_and_link"] = True

        cases = [
            {
                "checkpoint": "reservation-before-rename",
                "recordCount": 0,
            },
            {
                "checkpoint": "reservation-after-rename",
                "begin": False,
                "status": "PROCESS-CRASH-RECOVERED-INCOMPLETE",
                "terminal": "process-crash-recovery.json",
            },
            {
                "checkpoint": "attempt-directory-created",
                "begin": False,
                "status": "PROCESS-CRASH-RECOVERED-INCOMPLETE",
                "terminal": "process-crash-recovery.json",
            },
            {
                "checkpoint": "begin-journal-before-rename",
                "begin": False,
                "status": "PROCESS-CRASH-RECOVERED-INCOMPLETE",
                "terminal": "process-crash-recovery.json",
            },
            {
                "checkpoint": "begin-journal-after-rename",
                "begin": True,
                "status": "PROCESS-CRASH-RECOVERED-INCOMPLETE",
                "terminal": "process-crash-recovery.json",
            },
            {
                "checkpoint": "staged-output-after-sync",
                "begin": True,
                "status": "PROCESS-CRASH-RECOVERED-INCOMPLETE",
                "terminal": "process-crash-recovery.json",
            },
            {
                "checkpoint": "terminal-journal-before-rename",
                "begin": True,
                "status": "PROCESS-CRASH-RECOVERED-INCOMPLETE",
                "terminal": "process-crash-recovery.json",
            },
            {
                "checkpoint": "terminal-journal-after-rename",
                "begin": True,
                "status": "ALREADY-TERMINAL-DURABILITY-REESTABLISHED",
                "terminal": "incomplete-scoped-result.json",
            },
        ]
        case_results: dict[str, Any] = {}
        for spec in cases:
            checkpoint = str(spec["checkpoint"])
            case_root = out_dir / "cases" / checkpoint
            case_root.mkdir(parents=True, mode=0o700)
            env = os.environ.copy()
            env[CHECKPOINT_ENV] = checkpoint
            killed = run(
                [str(executable), "checkpoint", str(case_root)],
                env=env,
            )
            check(
                killed.returncode == -signal.SIGKILL,
                f"{checkpoint} did not terminate by SIGKILL: "
                f"rc={killed.returncode}\n{killed.stdout}\n{killed.stderr}",
            )
            recovered = parse_json_output(
                run(
                    [str(executable), "recover", str(case_root)],
                    env=os.environ.copy(),
                ),
                f"recovery after {checkpoint}",
            )
            records = recovered.get("records")
            check(isinstance(records, list), "recovery records are not a list")
            expected_count = int(spec.get("recordCount", 1))
            check(
                len(records) == expected_count,
                f"{checkpoint} recovery record count mismatch: {records}",
            )
            if expected_count:
                validate_record(
                    records[0],
                    expected_begin=bool(spec["begin"]),
                    expected_status=str(spec["status"]),
                    expected_terminal_leaf=str(spec["terminal"]),
                )
            else:
                check(
                    not canonical_reservations(case_root)[:-1],
                    "pre-reservation kill published an older canonical attempt",
                )
            ordinary_parent = case_root / "outputs"
            check(
                not any(
                    (ordinary_parent / name).exists()
                    for name in (
                        "run-collision64.bin",
                        "run-radiance.hdr32",
                        "run-image.png",
                    )
                ),
                f"{checkpoint} exposed an ordinary output",
            )
            if checkpoint == "staged-output-after-sync":
                recovered_terminal = Path(
                    str(records[0]["terminalJournalPath"])
                )
                staged = recovered_terminal.parent.parent / "work" / "collision64.bin"
                check(
                    staged.is_file() and staged.stat().st_size == 4096,
                    "staged-output crash did not retain its private partial stream",
                )
            case_results[checkpoint] = {
                "sigkillReturnCode": killed.returncode,
                "records": records,
                "ordinaryPathsRemain": False,
            }
        checks["sigkill_checkpoint_matrix"] = True

        recovery_commit_results: dict[str, Any] = {}
        for recovery_checkpoint, expected_status in (
            (
                "recovery-terminal-before-rename",
                "PROCESS-CRASH-RECOVERED-INCOMPLETE",
            ),
            (
                "recovery-terminal-after-rename",
                "ALREADY-TERMINAL-DURABILITY-REESTABLISHED",
            ),
        ):
            recovery_root = out_dir / "recovery-commit" / recovery_checkpoint
            recovery_root.mkdir(parents=True, mode=0o700)
            seed_env = os.environ.copy()
            seed_env[CHECKPOINT_ENV] = "begin-journal-after-rename"
            seed = run(
                [str(executable), "checkpoint", str(recovery_root)],
                env=seed_env,
            )
            check(
                seed.returncode == -signal.SIGKILL,
                "failed to seed recovery-of-recovery checkpoint",
            )
            recovery_env = os.environ.copy()
            recovery_env[CHECKPOINT_ENV] = recovery_checkpoint
            interrupted_recovery = run(
                [str(executable), "recover", str(recovery_root)],
                env=recovery_env,
            )
            check(
                interrupted_recovery.returncode == -signal.SIGKILL,
                f"{recovery_checkpoint} did not terminate by SIGKILL",
            )
            final_recovery = parse_json_output(
                run(
                    [str(executable), "recover", str(recovery_root)],
                    env=os.environ.copy(),
                ),
                f"final recovery after {recovery_checkpoint}",
            )
            check(
                len(final_recovery["records"]) == 1,
                "recovery-of-recovery returned an ambiguous record set",
            )
            validate_record(
                final_recovery["records"][0],
                expected_begin=True,
                expected_status=expected_status,
                expected_terminal_leaf="process-crash-recovery.json",
            )
            recovery_commit_results[recovery_checkpoint] = {
                "sigkillReturnCode": interrupted_recovery.returncode,
                "finalRecord": final_recovery["records"][0],
            }
        checks["recovery_journal_commit_is_recoverable"] = True

        # A second recovery pass must not add a contradictory terminal beside
        # the first recovery terminal.
        idempotent_root = (
            out_dir / "cases" / "begin-journal-after-rename"
        )
        second = parse_json_output(
            run(
                [str(executable), "recover", str(idempotent_root)],
                env=os.environ.copy(),
            ),
            "second idempotent recovery",
        )
        old_attempt = next(
            record
            for record in second["records"]
            if record["terminalJournalPath"].endswith(
                "/process-crash-recovery.json"
            )
        )
        validate_record(
            old_attempt,
            expected_begin=True,
            expected_status="ALREADY-TERMINAL-DURABILITY-REESTABLISHED",
            expected_terminal_leaf="process-crash-recovery.json",
        )
        checks["recovery_is_idempotent"] = True

        # A live attempt owns the deterministic binding lock.  The competing
        # process must fail before creating another reservation or attempt.
        live_root = out_dir / "live-binding"
        live_root.mkdir(parents=True, mode=0o700)
        holder = subprocess.Popen(
            [str(executable), "hold", str(live_root)],
            cwd=ROOT,
            env=os.environ.copy(),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            assert holder.stdout is not None
            ready, _, _ = select.select([holder.stdout], [], [], 10.0)
            check(bool(ready), "live binding holder did not become ready")
            holding = json.loads(holder.stdout.readline())
            check(
                holding.get("status") == "HOLDING",
                "live binding holder returned an invalid state",
            )
            duplicate = parse_json_output(
                run(
                    [str(executable), "duplicate", str(live_root)],
                    env=os.environ.copy(),
                ),
                "live duplicate binding probe",
            )
            check(
                duplicate.get("status") == "DUPLICATE-BLOCKED"
                and duplicate.get("errorCode") == 105,
                "live same-binding attempt was not rejected by the lock",
            )
            check(
                len(canonical_reservations(live_root)) == 1,
                "rejected live duplicate created a reservation",
            )
        finally:
            if holder.poll() is None:
                holder.kill()
            holder.wait(timeout=10.0)
        check(
            holder.returncode == -signal.SIGKILL,
            "live binding holder was not killed at the test boundary",
        )
        post_kill = parse_json_output(
            run(
                [str(executable), "recover", str(live_root)],
                env=os.environ.copy(),
            ),
            "same-binding retry after holder SIGKILL",
        )
        check(
            len(post_kill["records"]) == 1
            and post_kill["records"][0]["status"]
                == "PROCESS-CRASH-RECOVERED-INCOMPLETE",
            "same-binding lock was not released/recovered after SIGKILL",
        )
        checks["same_binding_live_exclusion_and_crash_release"] = True

        source_after = sha256(TRANSACTION_SWIFT)
        check(
            source_after == source_before,
            "ScientificOutputTransaction changed during crash validation",
        )
        checks["production_source_stable_during_run"] = True

        report = {
            "schema":
                "blackhole-scientific-output-crash-recovery-validation-v1",
            "status": "PASS-SCOPED-PROCESS-CRASH",
            "scope": (
                "SIGKILL recovery of private incomplete attempts, "
                "rename-commit recognition, visible-terminal re-fsync, and "
                "live same-binding exclusion"
            ),
            "processCrashRecoveryProven": True,
            "powerLossRecoveryProven": False,
            "powerLossSurvivalClaimed": False,
            "completionOpened": False,
            "scientificPromotionGranted": False,
            "checks": checks,
            "cases": case_results,
            "recoveryCommitCases": recovery_commit_results,
            "liveBinding": {
                "holderAttemptID": holding["attemptID"],
                "duplicateErrorCode": duplicate["errorCode"],
                "postKillRecords": post_kill["records"],
            },
            "notProven": [
                "survival across sudden power loss before directory fsync",
                "storage-controller volatile-cache persistence",
                "filesystem corruption recovery",
                "mixed-version concurrent writers that do not use the binding lock",
                "distributed or network filesystem advisory-lock semantics",
                "same-uid malicious mutation of private staging paths",
                "eager startup sweep without a retry of the exact run binding",
                "reservation and closed-attempt retention or garbage collection",
                "content-addressed completion, alias publication, signing, or promotion",
            ],
            "productionSourceSHA256": source_after,
        }
        report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    except (
        ValidationError,
        OSError,
        subprocess.SubprocessError,
        json.JSONDecodeError,
        StopIteration,
    ) as error:
        report = {
            "schema":
                "blackhole-scientific-output-crash-recovery-validation-v1",
            "status": "FAIL",
            "processCrashRecoveryProven": False,
            "powerLossRecoveryProven": False,
            "completionOpened": False,
            "scientificPromotionGranted": False,
            "checks": checks,
            "details": {**details, "error": str(error)},
        }
        report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(report, indent=2, sort_keys=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
