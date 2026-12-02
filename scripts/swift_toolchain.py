#!/usr/bin/env python3
"""Resolve a Swift compiler and matching macOS SDK for standalone validators.

Xcode builds already pass an explicit SDK.  Small physics harnesses previously
invoked bare ``swiftc``, which can pair an Xcode compiler with a newer
CommandLineTools SDK and fail before any physics test runs.  Keep this helper
dependency-free so every benchmark can select one coherent toolchain.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path


XCODE_DEVELOPER = Path("/Applications/Xcode.app/Contents/Developer")


def swift_compile_prefix() -> tuple[list[str], dict[str, str]]:
    developer = Path(os.environ.get("DEVELOPER_DIR", str(XCODE_DEVELOPER)))
    compiler = developer / "Toolchains/XcodeDefault.xctoolchain/usr/bin/swiftc"
    swiftc = str(compiler) if compiler.exists() else (shutil.which("swiftc") or "swiftc")
    sdk = developer / "Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk"
    command = [swiftc]
    env = os.environ.copy()
    if developer.exists():
        env["DEVELOPER_DIR"] = str(developer)
    if sdk.exists():
        command += ["-sdk", str(sdk)]
        env["SDKROOT"] = str(sdk)
    return command, env
