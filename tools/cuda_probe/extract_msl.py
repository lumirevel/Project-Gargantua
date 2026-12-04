#!/usr/bin/env python3
"""Extract one Metal kernel and its transitive dependencies as portable C++.

The renderer's Metal shaders are the source of truth.  This tool does not
re-implement any physics: it preprocesses the same amalgamation Xcode builds,
keeps only the top-level items the chosen kernel reaches, and applies purely
syntactic MSL -> C++ rewrites (address-space qualifiers, attributes, swizzles,
float literals).  The result compiles against msl_shim.h on the CPU (clang++/
g++) or on NVIDIA GPUs (nvcc), so a port can be checked against Metal output
before any GPU is rented.

Usage:
  extract_msl.py --metal-root Blackhole --kernel traceKerrReferenceCorpusV2 \
      --out kerr_ref_generated.h
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

AMALGAMATION = """\
#define M_PI 3.14159265358979323846f
#include "Metal/cie_cmf.metalh"
#define BH_INCLUDE_GR_MATH 1
#include "Metal/gr_math.metal"
#undef BH_INCLUDE_GR_MATH
#define BH_INCLUDE_DISK_MODELS 1
#include "Metal/disk_models.metal"
#undef BH_INCLUDE_DISK_MODELS
#define BH_INCLUDE_VOLUME_RT 1
#include "Metal/volume_rt.metal"
#undef BH_INCLUDE_VOLUME_RT
"""

IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
KEYWORDS = {
    "if", "else", "for", "while", "do", "return", "break", "continue",
    "switch", "case", "default", "struct", "static", "inline", "const",
    "constant", "device", "thread", "threadgroup", "kernel", "void", "bool",
    "int", "uint", "float", "true", "false", "sizeof", "enum", "typedef",
    "using", "constexpr", "unsigned", "auto", "template", "typename",
}


def preprocess(metal_root: Path, defines: list[str]) -> str:
    cmd = ["clang", "-E", "-P", "-x", "c++", "-std=c++17",
           f"-I{metal_root}", f"-I{metal_root / 'Metal'}", "-"]
    cmd[3:3] = [f"-D{d}" for d in defines]
    done = subprocess.run(cmd, input=AMALGAMATION, text=True,
                          capture_output=True, cwd=metal_root)
    if done.returncode != 0:
        sys.exit(f"preprocess failed:\n{done.stderr}")
    return done.stdout


def split_items(text: str) -> list[str]:
    """Split preprocessed source into top-level declarations/definitions."""
    items: list[str] = []
    start = 0
    depth = 0
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                head = text[start:i].lstrip()
                brace = head.find("{")
                before = head[:brace] if brace >= 0 else head
                needs_semicolon = (
                    re.match(r"(typedef\s+)?(struct|enum|union|class)\b", head)
                    is not None or "=" in before
                )
                if not needs_semicolon:
                    items.append(text[start:i + 1])
                    start = i + 1
        elif c == ";" and depth == 0:
            items.append(text[start:i + 1])
            start = i + 1
        i += 1
    tail = text[start:].strip()
    if tail:
        items.append(tail)
    return [item.strip() for item in items if item.strip()]


def item_names(item: str) -> set[str]:
    fc = FC_DECL.fullmatch(item.strip())
    if fc:
        return {fc.group(2)}
    head = re.sub(r"__attribute__\s*\(\(.*?\)\)", "", item.split("{", 1)[0])
    m = re.match(r"(?:typedef\s+)?(?:struct|enum|union|class)\s+([A-Za-z_]\w*)", head)
    names: set[str] = set()
    if m:
        names.add(m.group(1))
        if head.lstrip().startswith("enum"):
            body = item[item.find("{") + 1:item.rfind("}")]
            for entry in body.split(","):
                ident = IDENT.match(entry.strip())
                if ident:
                    names.add(ident.group(0))
        return names
    m = re.match(r"(?:typedef|using)\b.*?([A-Za-z_]\w*)\s*(?:=|;)", head, re.S)
    if m and head.lstrip().startswith(("typedef", "using")):
        if head.lstrip().startswith("using namespace"):
            return set()
        names.add(m.group(1))
        return names
    if "(" in head and ("=" not in head.split("(", 1)[0]):
        name = re.findall(r"([A-Za-z_]\w*)\s*\(", head)
        if name:
            names.add(name[0])
            return names
    # Variable / constant: identifier before '=' or '[' or attribute or ';'.
    decl = re.split(r"=|\[\[|;", head, maxsplit=1)[0]
    decl = decl.split("[", 1)[0]
    idents = IDENT.findall(decl)
    if idents:
        names.add(idents[-1])
    return names


def closure(items: list[str], root: str) -> list[int]:
    defs: dict[str, list[int]] = {}
    for idx, item in enumerate(items):
        for name in item_names(item):
            defs.setdefault(name, []).append(idx)
    if root not in defs:
        sys.exit(f"kernel {root} not found")
    keep: set[int] = set()
    todo = list(defs[root])
    while todo:
        idx = todo.pop()
        if idx in keep:
            continue
        keep.add(idx)
        for token in set(IDENT.findall(items[idx])):
            if token in KEYWORDS:
                continue
            for dep in defs.get(token, ()):
                if dep not in keep:
                    todo.append(dep)
    return sorted(keep)


SWIZZLE = re.compile(r"\.([xyzw]{2,4}|[rgba]{2,4})\b(?!\s*\()")
FLOAT_LIT = re.compile(
    r"(?<![\w.])((?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?|\d+[eE][+-]?\d+)(?![\w.])"
)
FC_DECL = re.compile(
    r"constant\s+(\w+)\s+(\w+)\s*\[\[\s*function_constant\((\d+)\)\s*\]\]\s*;"
)


STRUCT_FIELDS: set[str] = set()


def collect_struct_fields(items: list[str]) -> None:
    """Field names like `grr` look like swizzles; never rewrite those."""
    for item in items:
        if re.match(r"(typedef\s+)?struct\b", item) and "{" in item:
            body = item[item.find("{") + 1:item.rfind("}")]
            for decl in body.split(";"):
                decl = re.sub(r"\[\[[^\]]*\]\]", "", decl).split("[", 1)[0]
                for part in decl.split(","):
                    idents = IDENT.findall(part)
                    if idents:
                        STRUCT_FIELDS.add(idents[-1])


def transform(item: str) -> str:
    fc = FC_DECL.fullmatch(item.strip())
    if fc:
        ctype, name, index = fc.groups()
        return f"static constexpr {ctype} {name} = BH_FC_{index};"
    out = item
    is_function = False
    head = out.split("{", 1)[0]
    if re.match(r"kernel\s+void\b", out):
        out = re.sub(r"^kernel\s+void\b", "BH_FN void", out)
        is_function = True
    elif ("(" in head and "=" not in head.split("(", 1)[0]
          and not re.match(r"(typedef\s+)?(struct|enum|union|class)\b", head)
          and ("{" in out or out.rstrip().endswith(");"))):
        # Function definition or forward declaration (prototype).
        out = re.sub(r"^(?:static\s+)?(?:inline\s+)?(?:static\s+)?", "BH_FN ", out)
        is_function = True
    elif re.match(r"constant\b", out):
        out = re.sub(r"^constant\b", "BH_CONST", out)
    out = re.sub(r"__attribute__\s*\(\(\s*noinline\s*\)\)\s*", "", out)
    if out != item and "__attribute__" in item and "noinline" in item:
        out = re.sub(r"^BH_FN\b", "BH_FN_NOINLINE", out)
    out = re.sub(r"\[\[[^\[\]]*\]\]", "", out)
    out = SWIZZLE.sub(
        lambda m: m.group(0) if m.group(1) in STRUCT_FIELDS
        else f".{m.group(1)}()", out)
    out = FLOAT_LIT.sub(lambda m: m.group(1) + "f", out)
    if is_function:
        # Address spaces: Metal `constant` data is read-only, so it becomes
        # `const` (lets CUDA bind it to __constant__ memory); `device`,
        # `thread` and `threadgroup` carry no meaning here.
        out = re.sub(r"\bconstant\s+(?!const\b)", "const ", out)
        out = re.sub(r"\bconstant\s+", "", out)
        out = re.sub(r"\b(device|thread|threadgroup)\b\s+", "", out)
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--metal-root", type=Path, required=True,
                        help="directory holding integral.metal and Metal/")
    parser.add_argument("--kernel", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("-D", dest="defines", action="append",
                        default=["BH_ENABLE_KERR_REFERENCE_KERNEL=1"])
    args = parser.parse_args()

    text = preprocess(args.metal_root.resolve(), args.defines)
    items = split_items(text)
    keep = closure(items, args.kernel)
    collect_struct_fields(items)
    body = "\n\n".join(transform(items[i]) for i in keep)
    swizzle_writes = re.findall(r"\.\w+\(\)\s*[-+*/]?=(?!=)", body)
    if swizzle_writes:
        sys.exit(f"swizzle assignment needs manual handling: {swizzle_writes[:5]}")
    header = (
        "// GENERATED by tools/cuda_probe/extract_msl.py from the Metal sources.\n"
        f"// kernel: {args.kernel}; items: {len(keep)} of {len(items)}.\n"
        "// Do not edit: regenerate instead.\n"
    )
    args.out.write_text(header + body + "\n", encoding="utf-8")
    print(f"{args.kernel}: kept {len(keep)} of {len(items)} top-level items, "
          f"{body.count(chr(10)) + 1} lines -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
