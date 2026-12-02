#!/usr/bin/env python3
"""Adversarial self-test for scientific validator execution bundle v1.

This suite uses only the reviewed non-promotion fixture.  It never reads or
writes the real science-authority key/store and cannot remove the production
signer's intentional evidence blocker.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
from typing import Any, Callable, Dict, List, Mapping, Optional

import scientific_validator_execution_bundle as bundle


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = (
    ROOT
    / "docs/realism/scientific_validator_execution_bundle_v1.schema.json"
)
DEFAULT_OUT_DIR = Path(
    "/private/tmp/bh_scientific_validator_execution_bundle"
)
REPORT_NAME = "scientific_validator_execution_bundle_self_test.json"


class TestFailure(RuntimeError):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise TestFailure(message)


def expect_rejected(
    checks: Dict[str, bool],
    name: str,
    action: Callable[[], Any],
) -> None:
    try:
        action()
    except bundle.BundleError:
        checks[name] = True
        return
    raise TestFailure(name + " was accepted")


def make_private_directory(path: Path) -> None:
    if path.exists():
        value = path.lstat()
        check(stat.S_ISDIR(value.st_mode), str(path) + " is not a directory")
        check(value.st_uid == os.getuid(), str(path) + " owner mismatch")
        check(
            stat.S_IMODE(value.st_mode) == 0o700,
            str(path) + " must have mode 0700",
        )
        return
    path.mkdir(mode=0o700)


def load_manifest(path: Path) -> Dict[str, Any]:
    data, _ = bundle.secure_read_regular(
        path / "bundle.json",
        label="self-test manifest",
        maximum=bundle.MAX_MANIFEST_BYTES,
        allowed_uids={os.getuid()},
        required_mode=0o400,
    )
    value = bundle.strict_json_bytes(data, "self-test manifest")
    check(isinstance(value, dict), "self-test manifest is not an object")
    return value


def referenced_artifacts(manifest: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [
        manifest["validator"]["artifact"],
        *[row["artifact"] for row in manifest["dependencies"]],
        *[row["artifact"] for row in manifest["immutableInputs"]],
        manifest["toolchain"]["bootstrap"]["artifact"],
        manifest["toolchain"]["sandboxProfile"]["artifact"],
    ]


def materialize_manifest(
    parent: Path,
    source_bundle: Path,
    manifest: Dict[str, Any],
    *,
    overrides: Optional[Mapping[str, bytes]] = None,
) -> Path:
    manifest_bytes = bundle.canonical_json(manifest)
    digest = bundle.sha256_bytes(manifest_bytes)
    destination = parent / digest
    check(not destination.exists(), "mutated bundle path already exists")
    destination.mkdir(mode=0o700)
    objects = destination / "objects"
    objects.mkdir(mode=0o700)
    override_map = dict(overrides or {})
    for artifact in referenced_artifacts(manifest):
        artifact_digest = artifact["sha256"]
        if artifact_digest in override_map:
            data = override_map[artifact_digest]
        else:
            data, _ = bundle.secure_read_regular(
                source_bundle / "objects" / artifact_digest,
                label="source mutation object",
                maximum=bundle.MAX_ARTIFACT_BYTES,
                allowed_uids={os.getuid()},
                required_mode=0o400,
            )
        check(
            bundle.sha256_bytes(data) == artifact_digest,
            "mutation object does not match its addressed digest",
        )
        target = objects / artifact_digest
        if not target.exists():
            bundle.write_file_exclusive(target, data, 0o400)
    bundle.write_file_exclusive(
        destination / "bundle.json", manifest_bytes, 0o400
    )
    return destination


def clone_bundle(source: Path, parent: Path, name: str) -> Path:
    container = parent / name
    container.mkdir(mode=0o700)
    destination = container / source.name
    shutil.copytree(source, destination, symlinks=True)
    os.chmod(str(destination), 0o700)
    os.chmod(str(destination / "objects"), 0o700)
    return destination


def mutate_file(path: Path, data: bytes) -> None:
    os.chmod(str(path), 0o600)
    path.write_bytes(data)
    os.chmod(str(path), 0o400)


def write_result(path: Path, value: Dict[str, Any]) -> None:
    data = bundle.canonical_json(value)
    if path.exists():
        value_stat = path.lstat()
        check(stat.S_ISREG(value_stat.st_mode), "result path is not regular")
        check(value_stat.st_uid == os.getuid(), "result owner mismatch")
        os.chmod(str(path), 0o600)
        path.write_bytes(data)
        os.chmod(str(path), 0o600)
    else:
        bundle.write_file_exclusive(path, data, 0o600)


def sandbox_probe(
    parent: Path,
    name: str,
    manifest: Mapping[str, Any],
    source: str,
    *,
    sensitive_paths: Optional[List[str]] = None,
    bootstrap_bytes: Optional[bytes] = None,
    extra_files: Optional[Mapping[str, bytes]] = None,
) -> None:
    workspace = parent / name
    workspace.mkdir(mode=0o700)
    for directory_name in ("home", "tmp", "outputs"):
        (workspace / directory_name).mkdir(mode=0o700)
    for relative, data in sorted((extra_files or {}).items()):
        target = workspace / relative
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        bundle.write_file_exclusive(target, data, 0o400)
    probe_path = workspace / "probe.py"
    profile_path = workspace / "profile.sb"
    bundle.write_file_exclusive(probe_path, source.encode("utf-8"), 0o400)
    profile_bytes = bundle.sandbox_profile_template(
        manifest["toolchain"]["python"],
        manifest["toolchain"]["pythonRuntimeExecutable"],
        manifest["toolchain"]["pythonNativeRuntime"],
        manifest["toolchain"]["pythonStandardLibrary"],
        manifest["toolchain"]["systemLoaderReadRoots"],
        (
            bundle.SENSITIVE_READ_DENY_PATHS
            if sensitive_paths is None
            else sensitive_paths
        ),
    )
    bundle.write_file_exclusive(profile_path, profile_bytes, 0o400)
    command = [
        manifest["toolchain"]["sandboxExec"]["path"],
        *bundle.sandbox_parameters(workspace),
        "-f",
        str(profile_path),
        manifest["toolchain"]["python"]["path"],
        *manifest["toolchain"]["pythonFlags"],
    ]
    if bootstrap_bytes is not None:
        bootstrap_path = workspace / "_probe_bootstrap.py"
        bundle.write_file_exclusive(
            bootstrap_path, bootstrap_bytes, 0o400
        )
        command.extend([str(bootstrap_path), str(probe_path)])
    else:
        command.append(str(probe_path))
    result = bundle.run_bounded_process(
        command,
        cwd=workspace,
        environment=bundle.expand_environment(workspace),
        timeout_seconds=5,
    )
    if result.returncode != 0 or result.stdout or result.stderr:
        raise TestFailure(
            "{} failed with exit {}; stdout={!r}; stderr={!r}".format(
                name,
                result.returncode,
                result.stdout[:1024],
                result.stderr[:1024],
            )
        )


def run_self_test(
    out_dir: Path,
    python_executable: Path,
    sandbox_executable: Path,
) -> Dict[str, Any]:
    checks: Dict[str, bool] = {}
    with tempfile.TemporaryDirectory(
        prefix="blackhole-validator-bundle-self-test-",
        dir=str(bundle.PRIVATE_TMP),
    ) as raw:
        workspace = Path(raw)
        os.chmod(str(workspace), 0o700)
        pack_a = workspace / "pack-a"
        pack_b = workspace / "pack-b"
        mutation_root = workspace / "mutations"
        pack_a.mkdir(mode=0o700)
        pack_b.mkdir(mode=0o700)
        mutation_root.mkdir(mode=0o700)

        bundle_a = bundle.pack_bundle(
            bundle.DEFINITION_SOURCE,
            pack_a,
            python_executable.resolve(strict=True),
            sandbox_executable.resolve(strict=True),
        )
        bundle_b = bundle.pack_bundle(
            bundle.DEFINITION_SOURCE,
            pack_b,
            python_executable.resolve(strict=True),
            sandbox_executable.resolve(strict=True),
        )
        check(bundle_a.name == bundle_b.name, "bundle packing is not deterministic")
        checks["deterministicBundleIdentity"] = True

        verified = bundle.verify_bundle(bundle_a, verify_toolchain=True)
        checks["contentAddressedBundleVerified"] = (
            verified["bundleSHA256"] == bundle_a.name
        )
        manifest = load_manifest(bundle_a)

        schema_data, _ = bundle.secure_read_regular(
            SCHEMA_PATH,
            label="execution bundle JSON schema",
            maximum=bundle.MAX_MANIFEST_BYTES,
            allowed_uids={os.getuid(), 0},
        )
        schema = bundle.strict_json_bytes(
            schema_data, "execution bundle JSON schema"
        )
        check(
            isinstance(schema, dict)
            and schema.get("$schema")
            == "https://json-schema.org/draft/2020-12/schema"
            and set(schema.get("required", [])) == set(manifest),
            "JSON schema document does not match manifest top-level keys",
        )
        check(
            set(schema["properties"]["toolchain"]["required"])
            == set(manifest["toolchain"])
            and set(schema["$defs"]["executable"]["required"])
            == set(manifest["toolchain"]["python"])
            and set(schema["$defs"]["treeIdentity"]["required"])
            == set(manifest["toolchain"]["pythonStandardLibrary"]),
            "JSON schema toolchain definitions do not match the manifest",
        )
        checks["contractSchemaParsed"] = True

        first = bundle.run_bundle(bundle_a)
        second = bundle.run_bundle(bundle_a)
        check(
            first["reportBytes"] == second["reportBytes"],
            "deterministic executions produced different report bytes",
        )
        check(
            first["reportSHA256"] == second["reportSHA256"],
            "deterministic executions produced different report digests",
        )
        checks["deterministicExecutionReport"] = True
        checks["networkActuallyDenied"] = (
            first["report"]["checks"]["networkDenied"] is True
        )
        checks["nonPromotionSemanticsPreserved"] = (
            first["scientificPromotionGranted"] is False
            and first["wholeRendererPromotionAllowed"] is False
            and first["report"]["scientificPromotionGranted"] is False
            and first["report"]["wholeRendererPromotionAllowed"] is False
        )

        poisoned = {
            "PATH": "/attacker/bin",
            "PYTHONPATH": "/attacker/python",
            "HOME": "/attacker/home",
            "DEVELOPER_DIR": "/attacker/Xcode",
            "SDKROOT": "/attacker/SDK",
            "DYLD_LIBRARY_PATH": "/attacker/dylib",
        }
        saved = {key: os.environ.get(key) for key in poisoned}
        try:
            os.environ.update(poisoned)
            poisoned_result = bundle.run_bundle(bundle_a)
        finally:
            for key, previous in saved.items():
                if previous is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = previous
        check(
            poisoned_result["reportBytes"] == first["reportBytes"],
            "caller environment changed generated report bytes",
        )
        checks["callerEnvironmentInfluenceRemoved"] = True

        profile_artifact = manifest["toolchain"]["sandboxProfile"]["artifact"]
        profile_bytes = verified["objects"][profile_artifact["sha256"]]
        profile_text = profile_bytes.decode("utf-8")
        check(
            "(allow process*)" not in profile_text
            and "(allow file-read*)\n" not in profile_text
            and "(deny process-fork)" in profile_text
            and "(deny network*)" in profile_text
            and all(
                path in profile_text
                for path in bundle.SENSITIVE_READ_DENY_PATHS
            ),
            "sealed sandbox profile retained a blanket capability",
        )
        checks["sealedSandboxProfileArtifact"] = True

        probe_root = workspace / "sandbox-probes"
        probe_root.mkdir(mode=0o700)
        outside_secret = probe_root / "outside-secret.txt"
        bundle.write_file_exclusive(outside_secret, b"not-readable\n", 0o400)
        sandbox_probe(
            probe_root,
            "outside-read",
            manifest,
            (
                "from pathlib import Path\n"
                "try:\n"
                "    Path({!r}).read_bytes()\n"
                "except PermissionError:\n"
                "    raise SystemExit(0)\n"
                "raise SystemExit(91)\n"
            ).format(str(outside_secret)),
        )
        checks["outsideFileReadActuallyDenied"] = True

        mock_key_workspace = probe_root / "mock-key-deny"
        mock_key_root = mock_key_workspace / "ScienceAuthority"
        mock_key_path = mock_key_root / "private.key"
        sandbox_probe(
            probe_root,
            "mock-key-deny",
            manifest,
            (
                "from pathlib import Path\n"
                "try:\n"
                "    Path({!r}).read_bytes()\n"
                "except PermissionError:\n"
                "    raise SystemExit(0)\n"
                "raise SystemExit(92)\n"
            ).format(str(mock_key_path)),
            sensitive_paths=[str(mock_key_root)],
            extra_files={"ScienceAuthority/private.key": b"mock-only\n"},
        )
        checks["explicitAuthorityPathDenyActuallyEnforced"] = True

        outside_module = probe_root / "outside_absolute_module.py"
        bundle.write_file_exclusive(
            outside_module, b"VALUE = 'must-not-load'\n", 0o400
        )
        sandbox_probe(
            probe_root,
            "absolute-import",
            manifest,
            (
                "import importlib.util\n"
                "spec = importlib.util.spec_from_file_location("
                "'outside_absolute_module', {!r})\n"
                "module = importlib.util.module_from_spec(spec)\n"
                "try:\n"
                "    spec.loader.exec_module(module)\n"
                "except PermissionError:\n"
                "    raise SystemExit(0)\n"
                "raise SystemExit(93)\n"
            ).format(str(outside_module)),
        )
        checks["absoluteOutsideImportActuallyDenied"] = True

        sandbox_probe(
            probe_root,
            "kernel-network",
            manifest,
            (
                "import errno\n"
                "import socket\n"
                "try:\n"
                "    candidate = socket.socket("
                "socket.AF_INET, socket.SOCK_STREAM)\n"
                "    candidate.settimeout(0.1)\n"
                "    candidate.connect(('127.0.0.1', 9))\n"
                "except PermissionError as error:\n"
                "    raise SystemExit(0 if error.errno in "
                "{errno.EACCES, errno.EPERM} else 94)\n"
                "except OSError:\n"
                "    raise SystemExit(95)\n"
                "raise SystemExit(95)\n"
            ),
        )
        checks["kernelNetworkDeniedWithoutAuditHook"] = True

        runtime_executable = manifest["toolchain"][
            "pythonRuntimeExecutable"
        ]["path"]
        sandbox_probe(
            probe_root,
            "kernel-direct-fork-exec",
            manifest,
            (
                "import _posixsubprocess\n"
                "import errno\n"
                "import os\n"
                "executable = {!r}.encode()\n"
                "err_read, err_write = os.pipe()\n"
                "try:\n"
                "    _posixsubprocess.fork_exec(\n"
                "        [executable, b'-I', b'-S', b'-B', b'-c', b'pass'],\n"
                "        (executable,), True, (err_write,), None, None,\n"
                "        -1, -1, -1, -1, -1, -1, err_read, err_write,\n"
                "        True, False, None, None, None, -1, None)\n"
                "except PermissionError as error:\n"
                "    raise SystemExit(0 if error.errno in "
                "{{errno.EACCES, errno.EPERM}} else 96)\n"
                "except OSError as error:\n"
                "    raise SystemExit(0 if error.errno in "
                "{{errno.EACCES, errno.EPERM}} else 97)\n"
                "raise SystemExit(98)\n"
            ).format(runtime_executable),
        )
        checks["kernelDirectPosixForkExecDenied"] = True

        bootstrap_artifact = manifest["toolchain"]["bootstrap"]["artifact"]
        sandbox_probe(
            probe_root,
            "bootstrap-direct-fork-exec",
            manifest,
            (
                "import _posixsubprocess\n"
                "import errno\n"
                "try:\n"
                "    _posixsubprocess.fork_exec()\n"
                "except PermissionError as error:\n"
                "    raise SystemExit(0 if error.errno == errno.EPERM else 99)\n"
                "raise SystemExit(100)\n"
            ),
            bootstrap_bytes=verified["objects"][
                bootstrap_artifact["sha256"]
            ],
        )
        checks["bootstrapDirectPosixForkExecDenied"] = True

        sandbox_probe(
            probe_root,
            "bootstrap-posix-spawn",
            manifest,
            (
                "import errno\n"
                "import os\n"
                "executable = {!r}\n"
                "try:\n"
                "    os.posix_spawn("
                "executable, [executable, '-I', '-S', '-B', '-c', 'pass'], "
                "{{}})\n"
                "except PermissionError as error:\n"
                "    raise SystemExit(0 if error.errno == errno.EPERM else 101)\n"
                "raise SystemExit(102)\n"
            ).format(runtime_executable),
            bootstrap_bytes=verified["objects"][
                bootstrap_artifact["sha256"]
            ],
        )
        checks["bootstrapPosixSpawnDenied"] = True

        extra_argv_manifest = copy.deepcopy(manifest)
        extra_argv_manifest["argvSchema"]["tokens"].append(
            {"kind": "literal", "value": "--unexpected"}
        )
        extra_argv_bundle = materialize_manifest(
            mutation_root, bundle_a, extra_argv_manifest
        )
        expect_rejected(
            checks,
            "extraArgvMutationRejected",
            lambda: bundle.verify_bundle(extra_argv_bundle),
        )

        environment_manifest = copy.deepcopy(manifest)
        environment_manifest["environment"]["variables"]["PATH"] = (
            "/attacker/bin"
        )
        environment_bundle = materialize_manifest(
            mutation_root, bundle_a, environment_manifest
        )
        expect_rejected(
            checks,
            "sealedEnvironmentMutationRejected",
            lambda: bundle.verify_bundle(environment_bundle),
        )

        network_manifest = copy.deepcopy(manifest)
        network_manifest["environment"]["networkPolicy"] = "allow"
        network_bundle = materialize_manifest(
            mutation_root, bundle_a, network_manifest
        )
        expect_rejected(
            checks,
            "networkPolicyMutationRejected",
            lambda: bundle.verify_bundle(network_bundle),
        )

        symlink_bundle = clone_bundle(
            bundle_a, mutation_root, "symlink-object"
        )
        dependency_digest = manifest["dependencies"][0]["artifact"]["sha256"]
        symlink_object = symlink_bundle / "objects" / dependency_digest
        symlink_object.unlink()
        os.symlink("/dev/null", str(symlink_object))
        expect_rejected(
            checks,
            "symlinkObjectRejected",
            lambda: bundle.verify_bundle(symlink_bundle),
        )

        changed_dependency_bundle = clone_bundle(
            bundle_a, mutation_root, "changed-dependency"
        )
        changed_dependency_object = (
            changed_dependency_bundle / "objects" / dependency_digest
        )
        original_dependency = changed_dependency_object.read_bytes()
        mutate_file(
            changed_dependency_object,
            original_dependency + b"\n# adversarial mutation\n",
        )
        expect_rejected(
            checks,
            "dependencyObjectMutationRejected",
            lambda: bundle.verify_bundle(changed_dependency_bundle),
        )

        readdressed_manifest = copy.deepcopy(manifest)
        readdressed_bytes = original_dependency + b"\n# readdressed mutation\n"
        readdressed_digest = bundle.sha256_bytes(readdressed_bytes)
        readdressed_manifest["dependencies"][0]["artifact"] = {
            "path": "objects/" + readdressed_digest,
            "sha256": readdressed_digest,
            "size": len(readdressed_bytes),
        }
        readdressed_bundle = materialize_manifest(
            mutation_root,
            bundle_a,
            readdressed_manifest,
            overrides={readdressed_digest: readdressed_bytes},
        )
        expect_rejected(
            checks,
            "readdressedDependencyMutationRejected",
            lambda: bundle.verify_bundle(readdressed_bundle),
        )

        toolchain_manifest = copy.deepcopy(manifest)
        python_symlink = Path(
            "/Applications/Xcode.app/Contents/Developer/usr/bin/python3"
        )
        if python_symlink.is_symlink():
            toolchain_manifest["toolchain"]["python"]["path"] = str(
                python_symlink
            )
            toolchain_bundle = materialize_manifest(
                mutation_root, bundle_a, toolchain_manifest
            )
            expect_rejected(
                checks,
                "symlinkToolchainPathRejected",
                lambda: bundle.verify_bundle(toolchain_bundle),
            )
        else:
            checks["symlinkToolchainPathRejected"] = True

        def mutate_staged_dependency(run_workspace: Path) -> None:
            path = run_workspace / "fixture_dependency.py"
            mutate_file(path, path.read_bytes() + b"\n# staged mutation\n")

        expect_rejected(
            checks,
            "preExecStagedTOCTOUMutationRejected",
            lambda: bundle.run_bundle(
                bundle_a, _pre_exec_test_hook=mutate_staged_dependency
            ),
        )

        def preauthor_report(run_workspace: Path) -> None:
            path = run_workspace / "outputs/report.json"
            descriptor = os.open(
                str(path),
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
            try:
                os.write(descriptor, b"pre-authored\n")
            finally:
                os.close(descriptor)

        expect_rejected(
            checks,
            "preauthoredReportRejected",
            lambda: bundle.run_bundle(
                bundle_a, _pre_exec_test_hook=preauthor_report
            ),
        )

        original_toctou_bundle = clone_bundle(
            bundle_a, mutation_root, "original-object-toctou"
        )
        original_toctou_object = (
            original_toctou_bundle / "objects" / dependency_digest
        )

        def mutate_original_object(_run_workspace: Path) -> None:
            mutate_file(
                original_toctou_object,
                original_toctou_object.read_bytes()
                + b"\n# original bundle changed during run\n",
            )

        expect_rejected(
            checks,
            "bundleTOCTOUMutationRejected",
            lambda: bundle.run_bundle(
                original_toctou_bundle,
                _pre_exec_test_hook=mutate_original_object,
            ),
        )

        manifest_hardlink_bundle = clone_bundle(
            bundle_a, mutation_root, "manifest-hardlink"
        )
        os.link(
            manifest_hardlink_bundle / "bundle.json",
            manifest_hardlink_bundle.parent / "bundle-manifest.alias",
        )
        expect_rejected(
            checks,
            "hardlinkedManifestRejected",
            lambda: bundle.verify_bundle(manifest_hardlink_bundle),
        )

        object_hardlink_bundle = clone_bundle(
            bundle_a, mutation_root, "object-hardlink"
        )
        object_hardlink_path = (
            object_hardlink_bundle / "objects" / dependency_digest
        )
        os.link(
            object_hardlink_path,
            object_hardlink_bundle.parent / "bundle-object.alias",
        )
        expect_rejected(
            checks,
            "hardlinkedObjectRejected",
            lambda: bundle.verify_bundle(object_hardlink_bundle),
        )

        linked_definition = mutation_root / "linked-definition.json"
        linked_definition_alias = mutation_root / "linked-definition.alias"
        definition_bytes, _ = bundle.secure_read_regular(
            bundle.DEFINITION_SOURCE,
            label="reviewed definition for hardlink fixture",
            maximum=bundle.MAX_MANIFEST_BYTES,
            allowed_uids={os.getuid(), 0},
            required_nlink=1,
        )
        bundle.write_file_exclusive(
            linked_definition, definition_bytes, 0o400
        )
        os.link(linked_definition, linked_definition_alias)
        hardlink_pack_root = mutation_root / "hardlink-pack"
        hardlink_pack_root.mkdir(mode=0o700)
        expect_rejected(
            checks,
            "hardlinkedDefinitionRejected",
            lambda: bundle.pack_bundle(
                linked_definition,
                hardlink_pack_root,
                python_executable.resolve(strict=True),
                sandbox_executable.resolve(strict=True),
            ),
        )

        def hardlink_staged_dependency(run_workspace: Path) -> None:
            os.link(
                run_workspace / "fixture_dependency.py",
                run_workspace / "fixture_dependency.alias",
            )

        expect_rejected(
            checks,
            "hardlinkedStagedArtifactRejected",
            lambda: bundle.run_bundle(
                bundle_a,
                _pre_exec_test_hook=hardlink_staged_dependency,
            ),
        )

        symlink_tree = mutation_root / "stdlib-symlink-tree"
        symlink_tree.mkdir(mode=0o700)
        symlink_target = mutation_root / "stdlib-symlink-target.bin"
        bundle.write_file_exclusive(
            symlink_target, b"reviewed-target-v1\n", 0o400
        )
        os.symlink(str(symlink_target), str(symlink_tree / "target-link"))
        symlink_identity = bundle.aggregate_tree(
            symlink_tree, "self-test symlink tree"
        )
        mutate_file(symlink_target, b"substituted-target-v2\n")
        expect_rejected(
            checks,
            "resolvedSymlinkTargetSubstitutionRejected",
            lambda: bundle.validate_tree_identity(
                symlink_identity, "self-test symlink tree"
            ),
        )

        extra_report = copy.deepcopy(first["report"])
        extra_report["attackerField"] = True
        expect_rejected(
            checks,
            "reportExtraTopLevelKeyRejected",
            lambda: bundle.validate_report(
                bundle.canonical_json(extra_report), manifest
            ),
        )
        wrong_digest_report = copy.deepcopy(first["report"])
        wrong_digest_report["dependencySHA256"] = "0" * 64
        expect_rejected(
            checks,
            "reportDependencyDigestMismatchRejected",
            lambda: bundle.validate_report(
                bundle.canonical_json(wrong_digest_report), manifest
            ),
        )

        expect_rejected(
            checks,
            "streamingStdoutLimitRejected",
            lambda: bundle.run_bounded_process(
                [
                    str(python_executable.resolve(strict=True)),
                    "-I",
                    "-S",
                    "-B",
                    "-c",
                    (
                        "import os; os.write(1, b'x' * {})"
                        .format(bundle.MAX_STDOUT_BYTES + 1)
                    ),
                ],
                cwd=workspace,
                environment=bundle.probe_environment(),
                timeout_seconds=5,
            ),
        )
        expect_rejected(
            checks,
            "timeoutProcessGroupTerminationTriggered",
            lambda: bundle.run_bounded_process(
                [
                    str(python_executable.resolve(strict=True)),
                    "-I",
                    "-S",
                    "-B",
                    "-c",
                    "import time; time.sleep(2)",
                ],
                cwd=workspace,
                environment=bundle.probe_environment(),
                timeout_seconds=1,
            ),
        )

        expected_checks = {
            "absoluteOutsideImportActuallyDenied",
            "bootstrapDirectPosixForkExecDenied",
            "bootstrapPosixSpawnDenied",
            "bundleTOCTOUMutationRejected",
            "callerEnvironmentInfluenceRemoved",
            "contentAddressedBundleVerified",
            "contractSchemaParsed",
            "dependencyObjectMutationRejected",
            "deterministicBundleIdentity",
            "deterministicExecutionReport",
            "explicitAuthorityPathDenyActuallyEnforced",
            "extraArgvMutationRejected",
            "hardlinkedDefinitionRejected",
            "hardlinkedManifestRejected",
            "hardlinkedObjectRejected",
            "hardlinkedStagedArtifactRejected",
            "kernelDirectPosixForkExecDenied",
            "kernelNetworkDeniedWithoutAuditHook",
            "networkActuallyDenied",
            "networkPolicyMutationRejected",
            "nonPromotionSemanticsPreserved",
            "outsideFileReadActuallyDenied",
            "preExecStagedTOCTOUMutationRejected",
            "preauthoredReportRejected",
            "readdressedDependencyMutationRejected",
            "reportDependencyDigestMismatchRejected",
            "reportExtraTopLevelKeyRejected",
            "resolvedSymlinkTargetSubstitutionRejected",
            "sealedEnvironmentMutationRejected",
            "sealedSandboxProfileArtifact",
            "streamingStdoutLimitRejected",
            "symlinkObjectRejected",
            "symlinkToolchainPathRejected",
            "timeoutProcessGroupTerminationTriggered",
        }
        check(
            set(checks) == expected_checks,
            "self-test check set mismatch: missing={}, extra={}".format(
                sorted(expected_checks - set(checks)),
                sorted(set(checks) - expected_checks),
            ),
        )
        check(all(checks.values()), "one or more self-test checks failed")

        return {
            "authorityKeyAccessed": False,
            "authorityStoreAccessed": False,
            "bundleSHA256": first["bundleSHA256"],
            "checks": dict(sorted(checks.items())),
            "evidenceID": bundle.FIXTURE_EVIDENCE_ID,
            "evidenceSigningBlockerRemoved": False,
            "productionEvidenceIDsRegistered": [],
            "reportSHA256": first["reportSHA256"],
            "schema":
                "blackhole-scientific-validator-execution-bundle-self-test-v1",
            "scientificPromotionGranted": False,
            "status": "PASS-NONPROMOTION-FIXTURE",
            "wholeRendererPromotionAllowed": False,
        }


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate sealed non-promotion validator execution bundle"
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--python-executable", type=Path, default=bundle.default_python()
    )
    parser.add_argument(
        "--sandbox-executable",
        type=Path,
        default=Path("/usr/bin/sandbox-exec"),
    )
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    make_private_directory(arguments.out_dir)
    output_path = arguments.out_dir / REPORT_NAME
    try:
        report = run_self_test(
            arguments.out_dir,
            arguments.python_executable,
            arguments.sandbox_executable,
        )
        write_result(output_path, report)
        sys.stdout.write(
            "PASS-NONPROMOTION-FIXTURE: {} checks; report={}\n".format(
                len(report["checks"]), output_path
            )
        )
        return 0
    except (bundle.BundleError, TestFailure, OSError) as error:
        report = {
            "authorityKeyAccessed": False,
            "authorityStoreAccessed": False,
            "error": str(error),
            "evidenceSigningBlockerRemoved": False,
            "productionEvidenceIDsRegistered": [],
            "schema":
                "blackhole-scientific-validator-execution-bundle-self-test-v1",
            "scientificPromotionGranted": False,
            "status": "FAIL-NONPROMOTION-FIXTURE",
            "wholeRendererPromotionAllowed": False,
        }
        write_result(output_path, report)
        sys.stderr.write("FAIL-NONPROMOTION-FIXTURE: " + str(error) + "\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
