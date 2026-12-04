#!/usr/bin/env python3
"""Extract Metal entry points or helpers and their transitive dependencies.

The renderer's Metal shaders are the source of truth.  This tool does not
re-implement any physics: it preprocesses the same amalgamation Xcode builds,
keeps only the top-level items the chosen kernel reaches, and applies purely
syntactic MSL -> C++ rewrites (address-space qualifiers, attributes, swizzles,
float literals).  The result compiles against msl_shim.h on the CPU (clang++/
g++) or on NVIDIA GPUs (nvcc), so a port can be checked against Metal output
before any GPU is rented. For Metal-only compilation, --format metal
keeps the original MSL syntax and function constants.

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

def unit_source(unit: Path) -> str:
    """The Metal translation unit Xcode compiles, minus the Metal stdlib
    include (msl_shim.h provides those names)."""
    lines = unit.read_text(encoding="utf-8").splitlines()
    keep = [line for line in lines
            if line.strip() not in ("#include <metal_stdlib>", "using namespace metal;")]
    return "\n".join(keep) + "\n"

IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
KEYWORDS = {
    "if", "else", "for", "while", "do", "return", "break", "continue",
    "switch", "case", "default", "struct", "static", "inline", "const",
    "constant", "device", "thread", "threadgroup", "kernel", "void", "bool",
    "int", "uint", "float", "true", "false", "sizeof", "enum", "typedef",
    "using", "constexpr", "unsigned", "auto", "template", "typename",
}


def preprocess(metal_root: Path, unit: Path, defines: list[str]) -> str:
    cmd = ["clang", "-E", "-P", "-x", "c++", "-std=c++17",
           f"-I{metal_root}", f"-I{metal_root / 'Metal'}", "-"]
    cmd[3:3] = [f"-D{d}" for d in defines]
    done = subprocess.run(cmd, input=unit_source(unit), text=True,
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
    sampler_decl = SAMPLER_DECL.fullmatch(item.strip())
    if sampler_decl:
        return {sampler_decl.group(1)}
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


def closure(items: list[str], roots: list[str]) -> list[int]:
    defs: dict[str, list[int]] = {}
    for idx, item in enumerate(items):
        for name in item_names(item):
            defs.setdefault(name, []).append(idx)
    todo: list[int] = []
    for root in roots:
        if root not in defs:
            sys.exit(f"root symbol {root} not found")
        todo.extend(defs[root])
    keep: set[int] = set()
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


SWIZZLE_NAME = re.compile(r"[xyzw]{2,4}|[rgba]{2,4}")
# Struct fields whose names look like swizzles (KerrInvMetric::grr, ...).
# Every `.name` access is rewritten to `.name()`, so such fields are renamed
# to `name_f` and the struct gains `name()` accessors returning references.
SWIZZLE_FIELDS: set[str] = set()


def struct_swizzle_fields(item: str) -> list[tuple[str, str]]:
    """(type, name) of swizzle-named fields declared in a struct item."""
    if not (re.match(r"(typedef\s+)?struct\b", item) and "{" in item):
        return []
    body = item[item.find("{") + 1:item.rfind("}")]
    found = []
    for decl in body.split(";"):
        decl = re.sub(r"\[\[[^\]]*\]\]", "", decl).strip()
        m = re.fullmatch(r"([A-Za-z_][\w:<>, ]*?)\s+([A-Za-z_]\w*)", decl)
        if m and SWIZZLE_NAME.fullmatch(m.group(2)):
            found.append((m.group(1).strip(), m.group(2)))
    return found


def collect_struct_fields(items: list[str]) -> None:
    for item in items:
        for _, name in struct_swizzle_fields(item):
            SWIZZLE_FIELDS.add(name)


def rename_swizzle_fields(item: str) -> str:
    fields = struct_swizzle_fields(item)
    if not fields:
        return item
    out = item
    accessors = []
    for ctype, name in fields:
        out = re.sub(rf"(\b{re.escape(ctype)}\s+){name}\s*;", rf"\g<1>{name}_f;", out, count=1)
        accessors.append(f"    BH_HD {ctype}& {name}() {{ return {name}_f; }}\n"
                         f"    BH_HD const {ctype}& {name}() const {{ return {name}_f; }}")
    close = out.rfind("}")
    return out[:close] + "\n".join(accessors) + "\n" + out[close:]


SAMPLER_DECL = re.compile(r"constexpr\s+sampler\s+(\w+)\s*\(.*\)\s*;", re.S)
SWIZZLE_WRITE = re.compile(
    r"^(\s*)([\w.\[\]()]+?)\.([xyzw]{2,4}|[rgba]{2,4})\(\)\s*(=|\+=|-=|\*=|/=)(?!=)\s*(.*);\s*$")


def rewrite_swizzle_writes(text: str) -> str:
    """`v.yzw = e;` -> per-component stores (the shim's swizzles are values)."""
    out = []
    for line in text.split("\n"):
        m = SWIZZLE_WRITE.match(line)
        if not m or m.group(3) in SWIZZLE_FIELDS:
            # Field accessors return references; plain assignment works.
            out.append(line)
            continue
        indent, target, sw, op, expr = m.groups()
        value = f"({expr})" if op == "=" else f"{target}.{sw}() {op[0]} ({expr})"
        lane = {"r": "x", "g": "y", "b": "z", "a": "w"}
        stores = " ".join(f"{target}.{lane.get(c, c)} = bh_sw_.{'xyzw'[k]};"
                          for k, c in enumerate(sw))
        out.append(f"{indent}{{ auto bh_sw_ = {value}; {stores} }}")
    return "\n".join(out)


def transform(item: str) -> str:
    fc = FC_DECL.fullmatch(item.strip())
    if fc:
        ctype, name, index = fc.groups()
        return f"static constexpr {ctype} {name} = BH_FC_{index};"
    sampler_decl = SAMPLER_DECL.fullmatch(item.strip())
    if sampler_decl:
        # Program-scope Metal samplers become macros naming an inert sampler.
        return f"#define {sampler_decl.group(1)} sampler()"
    out = re.sub(r"__attribute__\s*\(\(\s*always_inline\s*\)\)\s*", "", item)
    is_function = False
    head = out.split("{", 1)[0]
    if re.match(r"kernel\s+void\b", out):
        out = re.sub(r"^kernel\s+void\b", "BH_FN void", out)
        is_function = True
    elif (not head.lstrip().startswith("constexpr")
          and "(" in head and "=" not in head.split("(", 1)[0]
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
    out = rename_swizzle_fields(out)
    out = SWIZZLE.sub(lambda m: f".{m.group(1)}()", out)
    out = FLOAT_LIT.sub(lambda m: m.group(1) + "f", out)
    if is_function:
        out = rewrite_swizzle_writes(out)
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
    parser.add_argument("--unit", default="integral.metal",
                        help="translation unit under --metal-root (integral.metal "
                             "or compose_only.metal)")
    parser.add_argument("--kernel", "--symbol", required=True, action="append",
                        help="root kernel or named helper (repeatable)")
    parser.add_argument("--format", choices=("cpp", "metal"), default="cpp",
                        help="portable C++ header or standalone MSL translation unit")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("-D", dest="defines", action="append",
                        default=["BH_ENABLE_KERR_REFERENCE_KERNEL=1"])
    args = parser.parse_args()

    root = args.metal_root.resolve()
    text = preprocess(root, root / args.unit, args.defines)
    items = split_items(text)
    keep = closure(items, args.kernel)
    if args.format == "metal":
        body = "#include <metal_stdlib>\nusing namespace metal;\n\n"
        body += "\n\n".join(items[i] for i in keep)
    else:
        collect_struct_fields(items)
        body = "\n\n".join(transform(items[i]) for i in keep)
        swizzle_writes = [
            w for w in re.findall(r"\.([xyzw]{2,4}|[rgba]{2,4})\(\)\s*[-+*/]?=(?!=)", body)
            if w not in SWIZZLE_FIELDS
        ]
        if swizzle_writes:
            sys.exit(f"unrewritten swizzle assignment: {swizzle_writes[:5]}")
    header = (
        "// GENERATED by tools/cuda_probe/extract_msl.py from the Metal sources.\n"
        f"// unit: {args.unit}; format: {args.format}; roots: {', '.join(args.kernel)}; items: {len(keep)} of {len(items)}.\n"
        "// Do not edit: regenerate instead.\n"
    )
    args.out.write_text(header + body + "\n", encoding="utf-8")
    print(f"{', '.join(args.kernel)}: kept {len(keep)} of {len(items)} top-level items, "
          f"{body.count(chr(10)) + 1} lines -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
