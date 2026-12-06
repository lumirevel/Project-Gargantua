"""Source inspection for the ordered volume_rt.metal / gr_math.metal include trees.

Expand only Trace/ and Validation/ fragments. Existing shared Metal includes
remain directives, as they were in the old monolithic source. This preserves
source-level validator slices (including comments, guards and mutation
branches); actual compilation still uses the Metal preprocessor.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

# Wrappers whose Trace/ and Validation/ fragments are expanded when read:
# volume_rt.metal (trace modules) and gr_math.metal (the probe-only KS
# certified-event core in Validation/ks_cert_core.metalh).
_EXPANDED = frozenset({"volume_rt.metal", "gr_math.metal"})

_FRAGMENT = re.compile(
    rb'^#include "((?:Trace|Validation)/[^"\r\n]+\.metalh)"\r?\n',
    re.MULTILINE,
)


def trace_fragments(path: Path) -> tuple[Path, ...]:
    """Return the ordered fragment paths belonging to this trace wrapper."""
    return tuple(
        path.parent / match[1].decode("utf-8")
        for match in _FRAGMENT.finditer(path.read_bytes())
    )


def trace_source_files(path: Path) -> tuple[Path, ...]:
    """Physical files to bind when recording source provenance."""
    return (path, *trace_fragments(path))


def read_source(path: Path) -> str:
    """Read a source file, reconstructing the trace definition order if needed."""
    if path.name not in _EXPANDED:
        return path.read_text(encoding="utf-8")
    return _FRAGMENT.sub(
        lambda match: (path.parent / match[1].decode("utf-8")).read_bytes(),
        path.read_bytes(),
    ).decode("utf-8")


def trace_fragment_hashes(path: Path) -> dict[str, str]:
    """Bind physical include files in reports that already hash the wrapper."""
    if path.name not in _EXPANDED:
        return {}
    return {
        str(fragment.relative_to(path.parent)): hashlib.sha256(fragment.read_bytes()).hexdigest()
        for fragment in trace_fragments(path)
    }
