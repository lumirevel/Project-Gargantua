# Scientific Validator Execution Bundle v1

Status: `PASS-NONPROMOTION-FIXTURE`, production evidence registry `CLOSED`

## Purpose

A content-addressed evidence report is not trustworthy merely because its
bytes are hashed. The project must also bind and reproduce the exact program,
dependencies, inputs, arguments, interpreter/toolchain, environment, working
directory, and output-creation event that produced those bytes.

This contract defines that execution boundary. It does **not** admit any of the
eleven `analytic-thin-schwarzschild-static-v1` evidence IDs and does not remove
`EVIDENCE_SIGNING_BLOCKER`. The only reviewed v1 registry entry is
`NONPROMOTION_EXECUTION_FIXTURE`, whose report fixes both
`scientificPromotionGranted=false` and
`wholeRendererPromotionAllowed=false`.

Normative files:

- schema:
  `docs/realism/scientific_validator_execution_bundle_v1.schema.json`
- packer/verifier/runner:
  `scripts/scientific_validator_execution_bundle.py`
- sealed Python bootstrap:
  `scripts/scientific_validator_bundle_bootstrap.py`
- adversarial self-test:
  `scripts/validate_scientific_validator_execution_bundle.py`
- reviewed fixture:
  `scripts/fixtures/nonpromotion_bundle_*`

## Content Addressing

A bundle is stored as:

```text
<output-root mode=0700>/
  <sha256(bundle.json)>/
    bundle.json                 mode=0400
    objects/                    mode=0700
      <sha256(object bytes)>    mode=0400
```

The root name must equal the SHA-256 of the canonical manifest bytes. Every
validator, direct dependency, immutable input, and execution bootstrap is an
object whose filename and manifest digest equal its exact bytes. Undeclared
root entries, missing objects, extra objects, duplicate JSON keys, non-finite
JSON values, symlinks, non-regular files, wrong ownership, and wrong modes are
rejected. The definition, manifest, every object, every reviewed repository
source artifact, every staged artifact, and the generated report must also
have `st_nlink == 1`; a content-correct hard link is not accepted as exclusive
custody.

The runner performs descriptor-owned reads with `O_NOFOLLOW`, checks
device/inode/size/mtime/ctime before and after each read, stages only the owned
bytes, re-hashes staged files immediately before and after execution, and
re-verifies the original bundle after execution. A changed original object is
therefore not silently ignored merely because a clean copy was staged.

## Required Manifest Bindings

The manifest binds:

1. validator name, semantic version, mount path, bytes, and SHA-256;
2. every direct Python, shell, source, configuration, or data dependency used
   by that validator;
3. every immutable input and its mount path;
4. an exact evidence-ID-specific argv token schema with
   `allowExtraArguments=false`;
5. a closed host registry entry for the resolved CPython launcher bytes and
   stat identity, checked before the launcher is probed;
6. an exact isolated-interpreter probe: version, implementation, cache tag,
   prefix, platform, stdlib root, and Darwin identity;
7. the actual Python application runtime executable and `Python3` native
   runtime/dylib bytes;
8. a complete standard-library tree aggregate excluding only `__pycache__`,
   `.pyc`, and `.pyo`, including the final resolved path, byte digest, stat
   identity, and link count of every file symlink target;
9. the root-owned system loader read-root identities required on the reviewed
   host;
10. the exact `sandbox-exec` bytes and stat identity from the closed registry;
11. the content-addressed Python audit bootstrap;
12. the exact content-addressed SBPL profile artifact;
13. the sealed environment policy;
14. a relative output report path, maximum size, expected exit code, timeout,
    and fixed report semantic constants.

The reviewed argv registry lives in code, outside mutable bundle data. An
attacker cannot add an argument and make it valid by recalculating the
manifest/root hash. A new production evidence ID requires a separately
reviewed registry entry and exact dependency/input contract; none exists in v1.

## Sealed Execution

Execution occurs in a newly created `/private/tmp` directory owned by the
current user with mode `0700`. Validator, dependency, input, and bootstrap
files are staged read-only. `home`, `tmp`, and `outputs` are new mode-0700
directories. The declared report must not exist before launch, and the fixture
creates it with `O_CREAT|O_EXCL|O_NOFOLLOW`.

The caller environment is discarded. The only variables visible to the
validator are the exact fixed set:

```text
PATH=/nonexistent
PYTHONPATH=
HOME=${WORKDIR}/home
TMPDIR=${WORKDIR}/tmp
DEVELOPER_DIR=
SDKROOT=
LANG=C
LC_ALL=C
TZ=UTC
PYTHONHASHSEED=0
PYTHONDONTWRITEBYTECODE=1
PYTHONNOUSERSITE=1
```

The interpreter is invoked with `-I -S -B`. A content-addressed audit bootstrap
denies socket, process-spawn/exec/fork, and `ctypes.dlopen` events and replaces
the private `_posixsubprocess.fork_exec` entry point. The sealed macOS sandbox
profile permits process execution only for the two exact reviewed Python
launcher/runtime paths, denies `process-fork`, denies network operations,
allows reads only from the fresh workspace, the bound Python/stdlib/native
runtime closure, `/dev/urandom`, and the fixed root-owned system-loader roots,
and restricts writes to the fresh output, temporary, and home directories.
It explicitly denies both `ScienceAuthority` and `ScienceCertification`
subtrees even if a broader rule were later widened. There is no blanket
`file-read*` or `process*` grant.

The outer runner drains stdout/stderr incrementally and kills the whole fresh
process group on a streaming byte-limit violation or timeout. It does not wait
for an unbounded `subprocess.run(..., PIPE)` capture.

After execution, the runner requires:

- the exact expected integer exit code;
- bounded, empty fixture stdout/stderr;
- one new regular mode-0600 report;
- canonical strict JSON with the fixed non-promotion semantics;
- the exact report top-level key set and dependency/input SHA-256 values equal
  to the manifest artifacts;
- unchanged staged files and toolchain identity;
- no undeclared workspace files;
- unchanged original bundle identity.

## Fixture Validation

Run:

```bash
python3 -B scripts/validate_scientific_validator_execution_bundle.py \
  --out-dir /private/tmp/bh_scientific_validator_execution_bundle
```

The fixture executes a declared Python dependency, consumes one immutable JSON
input, checks the complete effective environment, deliberately attempts a
loopback socket, and succeeds only when the attempt is denied. Repeated packing
must produce the same bundle digest, and repeated execution must produce
byte-identical report bytes.

The self-test must reject or directly prove denial of all of:

- extra argv after re-addressing the manifest;
- changed sealed environment or network policy;
- a symlinked object or interpreter path;
- an object changed without re-addressing;
- a changed dependency that is re-addressed with a new manifest;
- a staged-file mutation in the pre-exec window;
- an original bundle mutation during execution;
- a pre-authored report;
- caller `PATH`, `PYTHONPATH`, `HOME`, `DEVELOPER_DIR`, `SDKROOT`, or
  `DYLD_LIBRARY_PATH` poisoning.
- reads of an existing file outside the fresh workspace;
- an absolute import from an undeclared external source file;
- a mock authority-key path that lies inside an otherwise readable workspace;
- a kernel network operation without relying on the Python audit hook;
- direct `_posixsubprocess.fork_exec` at both the kernel sandbox and bootstrap
  layers, and `os.posix_spawn` at the bootstrap layer;
- a substituted final target behind a standard-library-style symlink;
- hard-linked definitions, manifests, objects, and staged artifacts;
- extra report keys or mismatched dependency/input digests;
- streaming stdout overflow and timeout termination.

The current self-test passes all 34 gates and explicitly reports:

```text
status = PASS-NONPROMOTION-FIXTURE
productionEvidenceIDsRegistered = []
evidenceSigningBlockerRemoved = false
authorityKeyAccessed = false
authorityStoreAccessed = false
scientificPromotionGranted = false
```

## Remaining Promotion Blockers

This v1 closes only the generic execution-bundle mechanics on a fixture.
Scientific signing must remain closed until, for every one of the eleven
required evidence IDs:

1. the validator emits the standardized typed evidence report itself;
2. its exact reviewed argv registry is added;
3. all direct code, scripts, external comparator artifacts, renderer products,
   and immutable inputs are enumerated and content-addressed;
4. its required compiler/SDK/runtime tools are pinned and sandbox-compatible;
5. its ID-specific scientific predicates and mutation controls pass;
6. a fresh Release/Metal run succeeds on a recovered host;
7. the external observer-spectrum blocker and post-render null-invariant
   attestation are resolved.

The v1 manifest binds the Xcode Python launcher, actual runtime executable,
`Python3` dylib, standard-library/native-extension tree, and every resolved
stdlib symlink file target. It does not yet byte-enumerate the Darwin dyld
shared cache or turn the deprecated SBPL mechanism into a portable attested
container. Consequently the production evidence registry remains empty even
when this fixture passes.

Only after those independent reviews may the signer be changed. This fixture
is not evidence for a physical equation, renderer output, or scientific claim.
