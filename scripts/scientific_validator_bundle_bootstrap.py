#!/usr/bin/env python3
"""Pure-Python bootstrap for a sealed scientific-validator bundle.

This file is copied into each supported bundle as a content-addressed
toolchain component.  The outer runner also applies a macOS sandbox profile.
The audit hook is a second, independent guard against a reviewed Python
validator accidentally opening a network connection or spawning an undeclared
process.

It is not a scientific validator and grants no promotion.
"""

from __future__ import annotations

import errno
import runpy
import sys


DENIED_EXACT_EVENTS = {
    "ctypes.dlopen",
    "os.exec",
    "os.fork",
    "os.forkpty",
    "os.posix_spawn",
    "os.spawn",
    "os.system",
    "pty.spawn",
    "subprocess.Popen",
}
DENIED_EVENT_PREFIXES = (
    "socket.",
)


def deny_undeclared_capabilities(event: str, _arguments: object) -> None:
    if event in DENIED_EXACT_EVENTS or event.startswith(DENIED_EVENT_PREFIXES):
        raise PermissionError(
            errno.EPERM,
            "sealed validator bundle denied audit event: " + event,
        )


def disable_direct_fork_exec() -> None:
    # CPython's private extension is reachable without subprocess.Popen.
    # The kernel sandbox independently denies process-fork; replacing this
    # entry point closes the same bypass at the interpreter boundary.
    import _posixsubprocess

    def denied_fork_exec(*_args: object, **_kwargs: object) -> object:
        raise PermissionError(
            errno.EPERM,
            "sealed validator bundle denied _posixsubprocess.fork_exec",
        )

    _posixsubprocess.fork_exec = denied_fork_exec


def main() -> int:
    if len(sys.argv) < 2:
        raise SystemExit("sealed bootstrap requires one validator path")
    validator = sys.argv[1]
    validator_argv = sys.argv[1:]
    sys.addaudithook(deny_undeclared_capabilities)
    disable_direct_fork_exec()
    sys.argv = validator_argv
    runpy.run_path(validator, run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
