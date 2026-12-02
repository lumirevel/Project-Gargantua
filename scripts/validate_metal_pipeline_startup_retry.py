#!/usr/bin/env python3
"""Fail-closed source gate for the bounded Metal compiler-service retry."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "Blackhole/Sources/Render/Core/MetalPipelines.swift"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def checks_for(text: str) -> dict[str, bool]:
    matcher = re.search(
        r"static func isCompilerServiceUnavailable\(_ error: Error\) -> Bool \{"
        r"(?P<body>.*?)\n    \}",
        text,
        flags=re.DOTALL,
    )
    compile_one = re.search(
        r"func compileOne\(_ name: String, attempt: String\) throws"
        r" -> MTLComputePipelineState \{(?P<body>.*?)\n        \}",
        text,
        flags=re.DOTALL,
    )
    matcher_body = matcher.group("body") if matcher else ""
    compile_body = compile_one.group("body") if compile_one else ""
    return {
        "dedicated_error_chain_matcher": bool(matcher),
        "matcher_requires_service_name": 'contains("mtlcompilerservice")' in matcher_body,
        "matcher_requires_transport_phrase": (
            'contains("unable to reach")' in matcher_body
            and 'contains("reentrancy avoided")' in matcher_body
        ),
        "matcher_does_not_use_numeric_141": "141" not in matcher_body,
        "matcher_walks_underlying_error": "NSUnderlyingErrorKey" in matcher_body,
        "fresh_constants_per_specialization": (
            "makeFunctionConstants(" in compile_body
            and "constantValues: constants" in compile_body
        ),
        "specialization_error_not_erased_by_try_optional": (
            "try library.makeFunction" in compile_body
            and "try? library.makeFunction" not in compile_body
        ),
        "retry_requires_all_failures_to_match": (
            "concurrentErrors.allSatisfy(isCompilerServiceUnavailable)" in text
        ),
        "partial_pipeline_set_discarded": (
            "compiled.removeAll(keepingCapacity: true)" in text
        ),
        "single_serial_retry_loop": (
            text.count('attempt: "serial-retry"') == 1
            and text.count("pipeline-retry mode=serial") == 1
        ),
        "nonretryable_error_returned": (
            "guard retryable else { throw concurrentErrors[0] }" in text
        ),
        "no_sleep_or_recursive_retry": (
            "sleep(" not in text
            and "usleep(" not in text
            and "makeRenderPipelines(" not in text[text.find("if !concurrentErrors.isEmpty"): text.find("func pipeline(")]
        ),
        "deterministic_kernel_order": "let nameList = names.sorted()" in text,
    }


def apply_mutations(text: str) -> dict[str, str]:
    return {
        "numeric_code_only": text.replace(
            'if text.contains("mtlcompilerservice")\n'
            '                && (text.contains("unable to reach")\n'
            '                    || text.contains("reentrancy avoided")) {',
            "if current.code == 141 {",
            1,
        ),
        "any_error_retry": text.replace(
            "concurrentErrors.allSatisfy(isCompilerServiceUnavailable)",
            "concurrentErrors.contains(where: isCompilerServiceUnavailable)",
            1,
        ),
        "shared_or_missing_constants": text.replace(
            "constantValues: constants",
            "constantValues: sharedConstants",
            1,
        ),
        "erased_specialization_error": text.replace(
            "try library.makeFunction(",
            "try? library.makeFunction(",
            1,
        ),
        "keeps_partial_set": text.replace(
            "compiled.removeAll(keepingCapacity: true)",
            "// partial set retained",
            1,
        ),
        "unbounded_second_retry": text.replace(
            'compiled[name] = try compileOne(name, attempt: "serial-retry")',
            'compiled[name] = try compileOne(name, attempt: "serial-retry")\n'
            "                _ = try makeRenderPipelines(",
            1,
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    data = SOURCE.read_bytes()
    text = data.decode("utf-8")
    checks = checks_for(text)
    mutants: dict[str, object] = {}
    if args.self_test:
        baseline_keys = {key for key, value in checks.items() if value}
        for name, mutant in apply_mutations(text).items():
            changed = mutant != text
            mutant_checks = checks_for(mutant)
            rejected = changed and any(
                not mutant_checks.get(key, False) for key in baseline_keys
            )
            mutants[name] = {
                "changed": changed,
                "rejected": rejected,
                "failedChecks": sorted(
                    key for key in baseline_keys if not mutant_checks.get(key, False)
                ),
            }

    passed = all(checks.values()) and (
        not args.self_test
        or all(bool(item["rejected"]) for item in mutants.values())
    )
    report = {
        "schema": "blackhole-metal-pipeline-startup-retry-validation-v1",
        "status": "PASS-SCOPED" if passed else "FAIL",
        "passed": passed,
        "source": str(SOURCE.relative_to(ROOT)),
        "sourceSha256": sha256_bytes(data),
        "checks": checks,
        "mutationControls": mutants,
        "scientificPromotion": False,
        "hostStableExecutionProven": False,
        "limitations": [
            "This gate checks source structure; a source-current Release build is required.",
            "A successful launch or retry does not establish repeatable host stability.",
            "The retry does not validate any physics or MRI morphology claim.",
        ],
    }
    encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(encoded, encoding="utf-8")
    print(encoded, end="")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
