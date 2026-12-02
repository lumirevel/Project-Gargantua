#!/usr/bin/env python3
"""Regression-test the GUI MRI-preparation log path with output above 1 MiB."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_gui_mri_prepare_log_capture")


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    helper = ROOT / "tools/GargantuaLauncher/ProcessLogCapture.swift"
    launcher = ROOT / "tools/GargantuaLauncher/LauncherExecution.swift"
    source = launcher.read_text(encoding="utf-8")
    prepare_body = source.split("func prepareMRIPreviewData()", 1)[1].split(
        "func setMRITimePhase", 1
    )[0]
    harness = OUT / "Harness.swift"
    harness.write_text(
        r'''
import Foundation

@main
struct Harness {
    static func main() throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        process.arguments = [
            "-c",
            "import sys; sys.stdout.write('STDOUT_BEGIN\\n' + 'O'*1200000 + '\\nSTDOUT_END\\n'); sys.stderr.write('STDERR_BEGIN\\n' + 'E'*1200000 + '\\nSTDERR_END\\n')"
        ]
        let started = Date()
        let result = try ProcessLogCapture.run(process)
        let elapsed = Date().timeIntervalSince(started)
        let text = String(data: result.output, encoding: .utf8) ?? ""
        let passed = result.terminationStatus == 0
            && result.output.count > 2_000_000
            && text.contains("STDOUT_BEGIN")
            && text.contains("STDOUT_END")
            && text.contains("STDERR_BEGIN")
            && text.contains("STDERR_END")
            && elapsed < 20.0
        let payload: [String: Any] = [
            "passed": passed,
            "terminationStatus": result.terminationStatus,
            "capturedBytes": result.output.count,
            "elapsedSeconds": elapsed,
        ]
        let data = try JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted, .sortedKeys])
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data("\n".utf8))
        if !passed { exit(1) }
    }
}
''',
        encoding="utf-8",
    )
    executable = OUT / "log_capture_harness"
    compile_result = subprocess.run(
        [
            "xcrun", "swiftc",
            str(helper), str(harness),
            "-o", str(executable),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    failures: list[str] = []
    if compile_result.returncode != 0:
        failures.append("Swift log-capture harness failed to compile")
    runtime: dict[str, object] = {}
    if not failures:
        run_result = subprocess.run(
            [str(executable)],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=30,
        )
        try:
            runtime = json.loads(run_result.stdout)
        except json.JSONDecodeError:
            runtime = {}
        if run_result.returncode != 0 or runtime.get("passed") is not True:
            failures.append("large-output capture failed or deadlocked")
    if "ProcessLogCapture.run(process)" not in prepare_body or "Pipe()" in prepare_body:
        failures.append("GUI MRI preparation does not use the unbounded file-backed capture path")
    report = {
        "passed": not failures,
        "failures": failures,
        "runtime": runtime,
        "helper": str(helper),
        "guiUsesHelper": "ProcessLogCapture.run(process)" in prepare_body,
        "guiPrepareContainsBoundedPipe": "Pipe()" in prepare_body,
        "compileStderr": compile_result.stderr[-2000:],
    }
    report_path = OUT / "validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
