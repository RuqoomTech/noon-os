#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Audit a Symbian package for the Noon OS 64-bit port (task 0.3b).

Reports, for one package folder (for example symbian/kernelhwsrv):
  * file counts by type;
  * every #include, resolved the way the Symbian build did it: headers are exported
    by bld.inf into a virtual epoc32/include tree, and each .mmp sets USERINCLUDE and
    SYSTEMINCLUDE folders. Each include is classed as exact, case-only (resolves only
    when letter case is ignored), backslash (uses '\\'), computed (macro) or
    unresolved (probably in another package);
  * RVCT-only constructs (__NAKED__, inline asm, .cia files, armcc keywords);
  * 32-bit address assumptions (TLinAddr/TPhysAddr uses, pointer-to-int casts);
  * files whose license header is missing or is not EPL v1.0.

Letter case is checked against real directory listings, so results are the same on
case-insensitive Windows and case-sensitive Linux.

Usage:
    py -3 symbian/buildtools/audit/audit.py symbian/kernelhwsrv
    py -3 symbian/buildtools/audit/audit.py symbian/kernelhwsrv --markdown out.md
    py -3 symbian/buildtools/audit/audit.py symbian/kernelhwsrv --check docs/research/kernelhwsrv-audit.md
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sbsv3"))

import symbuild  # noqa: E402

SOURCE_EXTS = {".cpp", ".c", ".cia", ".s", ".h", ".inl", ".hrh", ".mmh"}
IGNORED_FILES = {"UPSTREAM.md"}  # Noon OS provenance notes at the package root

# Folder names that tie code to one architecture. Everything else is "generic".
# "emulator" is the 32-bit x86 Windows emulator (WINS/WINSCW); "host" is PC-side tooling.
ARCH_DIRS = {
    "arm": "arm", "bmarm": "arm", "armv5": "arm", "armv7": "arm",
    "x86": "x86", "bx86": "x86", "bx86gcc": "x86", "x86pc": "x86",
    "win32": "emulator", "emul": "emulator", "bwins": "emulator", "swins": "emulator",
    "wins": "emulator", "winscw": "emulator",
    "t_usb_win": "host",
}
ARCHES = ("generic", "arm", "emulator", "x86", "host")
# Ranked lists leave out code the AArch64 port and the x64 emulator will not carry over.
FOCUS_ARCHES = {"generic", "arm", "emulator"}
COMPILED_EXTS = {".cpp", ".c", ".cia", ".s"}

INCLUDE_RE = re.compile(r'^\s*#\s*include\s*(?:([<"])([^>"]+)[>"]|([A-Za-z_]\w*))', re.M)

RVCT_PATTERNS = {
    "naked": re.compile(r"\b__NAKED__\b"),
    # RVCT/GCC: asm("..."), __asm { }; MSVC (emulator): _asm / __asm, often with no brace.
    "asm": re.compile(
        r"\b(?:_asm|__asm|__asm__)\b|\basm\b\s*(?:volatile\b|__volatile__\b)?\s*[({]"
    ),
    "pragma_arm": re.compile(r"#\s*pragma\s+(?:arm|thumb)\b"),
    "armcc_keyword": re.compile(
        r"\b(?:__value_in_regs|__packed|__weak|__swi|__svc|__irq|__smc|__softfp)\b"
    ),
    "armcc_check": re.compile(r"\b(?:__ARMCC_VERSION|__CIA__|__ARMCC__)\b"),
}
ADDR_TYPE_RE = re.compile(r"\b(TLinAddr|TPhysAddr)\b")
PTR_CAST_RE = re.compile(
    r"\(\s*(?:TInt|TUint|TUint32|TInt32|TLinAddr)\s*\)\s*"
    r"(?:this\b|&\s*[A-Za-z_]|[A-Za-z_]\w*[Pp]tr\b)"
    r"|reinterpret_cast\s*<\s*(?:TInt|TUint|TUint32|TInt32|TLinAddr)\s*>"
)
EPL_RE = re.compile(r"Eclipse Public License v1\.0")
COPYRIGHT_RE = re.compile(r"copyright[^\n]{0,80}", re.I)


def arch_of(rel: str) -> str:
    """Architecture a file belongs to, from the first architecture-named folder in its path."""
    for part in rel.lower().split("/")[:-1]:
        if part in ARCH_DIRS:
            return ARCH_DIRS[part]
    return "generic"


# --- Include resolution ------------------------------------------------------------
@dataclass
class IncludeResult:
    kind: str  # exact | case_only | backslash | computed | unresolved
    target: str | None


RANK = {"exact": 0, "case_only": 1, "backslash": 2, "computed": 3, "unresolved": 4}


def resolve_include(
    index: symbuild.FileIndex, including: str, delim: str, name: str, user: list[str], system: list[str]
) -> IncludeResult:
    clean = name.replace("\\", "/")
    here = str(PurePosixPath(including).parent)
    folders = ([here] + user + system) if delim == '"' else (system + user)
    best: tuple[str, str | None] = ("missing", None)
    for base in folders:
        candidate = symbuild.norm(f"{base}/{clean}") if base not in ("", ".") else symbuild.norm(clean)
        kind, real = index.lookup(candidate)
        if kind == "exact":
            best = (kind, real)
            break
        if kind == "case_only" and best[0] == "missing":
            best = (kind, real)
    kind, real = best
    if kind == "missing":
        return IncludeResult("unresolved", None)
    if "\\" in name:
        return IncludeResult("backslash", real)
    return IncludeResult(kind, real)


# --- Audit -------------------------------------------------------------------------
@dataclass
class FileStats:
    rvct: Counter = field(default_factory=Counter)
    addr_uses: int = 0
    ptr_casts: int = 0
    includes: Counter = field(default_factory=Counter)

    def score(self) -> int:
        return 3 * sum(self.rvct.values()) + 2 * self.ptr_casts + self.includes["case_only"] + self.includes["backslash"]


@dataclass
class Report:
    root: str
    ext_counts: Counter
    bld_inf_count: int
    mmp_count: int
    exports: symbuild.Exports
    include_kinds: Counter
    include_examples: dict[str, list[str]]
    unresolved: Counter
    unknown_vars: Counter
    files: dict[str, FileStats]
    no_mmp_context: list[str]
    license_epl: int
    license_other: list[tuple[str, str]]
    license_none: list[str]


def scan_includes(text: str) -> list[tuple[str, str]]:
    found = []
    for match in INCLUDE_RE.finditer(text):
        if match.group(3):
            found.append(("macro", match.group(3)))
        else:
            found.append((match.group(1), match.group(2).strip()))
    return found


def follow_includes(
    index: symbuild.FileIndex,
    text_of,
    start: list[str],
    user: list[str],
    system: list[str],
    best: dict[tuple[str, str], IncludeResult],
) -> set[str]:
    """Follow #include from the start files; keep the best result per (file, include).

    text_of(rel) returns a file's text or None (binary, or not on disk). Returns every
    file reached.
    """
    reached: set[str] = set()
    stack = list(start)
    while stack:
        rel = stack.pop()
        if rel in reached:
            continue
        reached.add(rel)
        text = text_of(rel)
        if text is None:
            continue
        for delim, name in scan_includes(text):
            key = (rel, f"{delim}{name}")
            if delim == "macro":
                best[key] = IncludeResult("computed", None)
                continue
            result = resolve_include(index, rel, delim, name, user, system)
            if key not in best or RANK[result.kind] < RANK[best[key].kind]:
                best[key] = result
            if result.target and result.target not in reached:
                stack.append(result.target)
    return reached


def audit(root: Path) -> Report:
    root = root.resolve()
    index = symbuild.FileIndex()
    all_files: list[str] = []
    ext_counts: Counter = Counter()
    for dirpath, dirs, names in os.walk(root):
        dirs.sort()
        for name in sorted(names):
            rel = Path(dirpath, name).relative_to(root).as_posix()
            if rel in IGNORED_FILES:
                continue
            all_files.append(rel)
            index.add(rel, rel)
            ext = Path(name).suffix.lower() or "(none)"
            ext_counts["bld.inf" if name.lower() == "bld.inf" else ext] += 1

    exports = symbuild.Exports()
    seen_inf: set[str] = set()
    bld_infs = sorted(f for f in all_files if PurePosixPath(f).name.lower() == "bld.inf")
    for inf in bld_infs:
        symbuild.parse_bld_inf(root, inf, index, exports, seen_inf)

    mmps = [symbuild.parse_mmp(root, f, index) for f in sorted(all_files) if f.lower().endswith(".mmp")]

    texts: dict[str, str | None] = {}

    def text_of(rel: str) -> str | None:
        if rel not in texts:
            path = root / rel
            texts[rel] = symbuild.read_text(path) if path.is_file() else None
        return texts[rel]

    best: dict[tuple[str, str], IncludeResult] = {}
    unknown_vars: Counter = Counter()

    def visit(start: list[str], user: list[str], system: list[str]) -> set[str]:
        return follow_includes(index, text_of, start, user, system, best)

    reached_any: set[str] = set()
    for mmp in mmps:
        unknown_vars.update(mmp.unknown_vars)
        sources = [s for s in mmp.sources if s in index.exact]
        reached_any |= visit(sources, mmp.user, mmp.system)

    leftovers = [
        f for f in all_files if PurePosixPath(f).suffix.lower() in SOURCE_EXTS and f not in reached_any
    ]
    visit(leftovers, [], symbuild.FALLBACK_SYSTEMINCLUDE)

    files: dict[str, FileStats] = defaultdict(FileStats)
    include_kinds: Counter = Counter()
    include_examples: dict[str, list[str]] = defaultdict(list)
    unresolved: Counter = Counter()
    for (rel, inc), result in sorted(best.items()):
        include_kinds[result.kind] += 1
        files[rel].includes[result.kind] += 1
        if result.kind in ("case_only", "backslash", "computed") and len(include_examples[result.kind]) < 15:
            target = f" -> {result.target}" if result.target else ""
            include_examples[result.kind].append(f"{rel}: #include {inc[1:] if inc[0] != 'm' else inc[5:]}{target}")
        if result.kind == "unresolved":
            unresolved[inc[1:].replace("\\", "/")] += 1

    license_epl = 0
    license_other: list[tuple[str, str]] = []
    license_none: list[str] = []
    for rel in all_files:
        text = text_of(rel)
        if text is None:
            continue
        ext = PurePosixPath(rel).suffix.lower()
        if ext in SOURCE_EXTS:
            stats = files[rel]
            for name, pattern in RVCT_PATTERNS.items():
                hits = len(pattern.findall(text))
                if hits:
                    stats.rvct[name] += hits
            if ext == ".cia":
                stats.rvct["cia_file"] += 1
            stats.addr_uses = len(ADDR_TYPE_RE.findall(text))
            stats.ptr_casts = len(PTR_CAST_RE.findall(text))
        head = "\n".join(text.splitlines()[:40])
        if EPL_RE.search(head):
            license_epl += 1
        elif ext in SOURCE_EXTS:
            copyright_line = COPYRIGHT_RE.search(head)
            if copyright_line:
                license_other.append((rel, copyright_line.group(0).strip()))
            else:
                license_none.append(rel)

    return Report(
        root=root.as_posix(),
        ext_counts=ext_counts,
        bld_inf_count=len(bld_infs),
        mmp_count=len(mmps),
        exports=exports,
        include_kinds=include_kinds,
        include_examples=dict(include_examples),
        unresolved=unresolved,
        unknown_vars=unknown_vars,
        files=dict(files),
        no_mmp_context=sorted(f for f in leftovers if PurePosixPath(f).suffix.lower() in COMPILED_EXTS),
        license_epl=license_epl,
        license_other=sorted(license_other),
        license_none=sorted(license_none),
    )


# --- Output ------------------------------------------------------------------------
GENERATED_HEADING = "## Generated by symbian/buildtools/audit/audit.py"


def area_of(rel: str, depth: int = 3) -> str:
    return "/".join(rel.split("/")[:depth])


def totals(report: Report, arches: set[str] | None = None) -> dict[str, int]:
    """Indicator totals, optionally only for files of the given architectures."""
    chosen = [s for rel, s in report.files.items() if arches is None or arch_of(rel) in arches]
    rvct: Counter = Counter()
    addr = casts = 0
    for stats in chosen:
        rvct.update(stats.rvct)
        addr += stats.addr_uses
        casts += stats.ptr_casts
    files_with = lambda key: sum(1 for s in chosen if s.rvct.get(key))  # noqa: E731
    return {
        "naked": rvct["naked"],
        "naked_files": files_with("naked"),
        "asm": rvct["asm"],
        "asm_files": files_with("asm"),
        "cia_files": rvct["cia_file"],
        "pragma_arm": rvct["pragma_arm"],
        "armcc_keyword": rvct["armcc_keyword"],
        "armcc_check": rvct["armcc_check"],
        "addr_uses": addr,
        "addr_files": sum(1 for s in chosen if s.addr_uses),
        "ptr_casts": casts,
        "ptr_cast_files": sum(1 for s in chosen if s.ptr_casts),
    }


def top_files(report: Report, n: int) -> list[tuple[str, FileStats]]:
    ranked = [(rel, s) for rel, s in report.files.items() if s.score() > 0 and arch_of(rel) in FOCUS_ARCHES]
    ranked.sort(key=lambda item: (-item[1].score(), item[0]))
    return ranked[:n]


def top_areas(report: Report, n: int) -> list[tuple[str, int, int, int]]:
    rvct: Counter = Counter()
    casts: Counter = Counter()
    addr: Counter = Counter()
    for rel, stats in report.files.items():
        if arch_of(rel) not in FOCUS_ARCHES:
            continue
        area = area_of(rel)
        rvct[area] += sum(v for k, v in stats.rvct.items() if k != "cia_file")
        casts[area] += stats.ptr_casts
        addr[area] += stats.addr_uses
    areas = sorted(set(rvct) | set(casts), key=lambda a: (-(3 * rvct[a] + 2 * casts[a]), a))
    return [(a, rvct[a], casts[a], addr[a]) for a in areas[:n] if rvct[a] or casts[a]]


def print_summary(report: Report, top: int) -> None:
    t = totals(report)
    k = report.include_kinds
    print(f"Noon OS audit: {report.root}")
    print()
    print("Files")
    for ext in (".cpp", ".h", ".inl", ".cia", ".s", ".c", ".mmp", ".mmh", "bld.inf", ".def"):
        print(f"  {ext:<8} {report.ext_counts.get(ext, 0):>6}")
    print(f"  total    {sum(report.ext_counts.values()):>6}")
    print()
    print("Includes (unique file + #include pairs)")
    for kind in ("exact", "case_only", "backslash", "computed", "unresolved"):
        print(f"  {kind:<11} {k.get(kind, 0):>6}")
    print(f"  exports parsed {report.exports.count}, skipped {len(report.exports.skipped)}; "
          f"unknown .mmp variables {len(report.unknown_vars)}; "
          f"compiled files outside any .mmp {len(report.no_mmp_context)}")
    print()
    print("Compiler-specific code: RVCT and MSVC (all architectures)")
    print(f"  __NAKED__      {t['naked']:>6} in {t['naked_files']} files")
    print(f"  asm statements {t['asm']:>6} in {t['asm_files']} files")
    print(f"  .cia files     {t['cia_files']:>6}")
    print(f"  #pragma arm    {t['pragma_arm']:>6}")
    print(f"  armcc keywords {t['armcc_keyword']:>6}")
    print(f"  armcc checks   {t['armcc_check']:>6}")
    print()
    print("By architecture: naked / asm / .cia / pointer casts / address-type uses")
    for arch in ARCHES:
        a = totals(report, {arch})
        print(f"  {arch:<9} {a['naked']:>6} {a['asm']:>7} {a['cia_files']:>5} {a['ptr_casts']:>6} {a['addr_uses']:>6}")
    print()
    print("32-bit address assumptions (indicators, all architectures)")
    print(f"  TLinAddr/TPhysAddr uses {t['addr_uses']:>6} in {t['addr_files']} files")
    print(f"  pointer->int casts      {t['ptr_casts']:>6} in {t['ptr_cast_files']} files")
    print()
    print("License headers")
    print(f"  EPL v1.0 {report.license_epl}; other copyright {len(report.license_other)}; "
          f"no header (source files) {len(report.license_none)}")
    print()
    print(f"Top {top} files, generic/arm/emulator (score = 3 x RVCT + 2 x casts + case/backslash includes)")
    for rel, stats in top_files(report, top):
        print(f"  {stats.score():>5}  {arch_of(rel):<9} {rel}")


def markdown(report: Report, top: int) -> str:
    t = totals(report)
    k = report.include_kinds
    out: list[str] = []
    add = out.append
    add(GENERATED_HEADING)
    add("")
    add("Do not edit this section by hand; rerun the tool.")
    add("")
    add("### Files")
    add("")
    add("| Type | Count |")
    add("| --- | --- |")
    for ext, count in report.ext_counts.most_common(16):
        add(f"| `{ext}` | {count} |")
    add(f"| total | {sum(report.ext_counts.values())} |")
    add("")
    add("### Includes")
    add("")
    add("Unique (file, `#include`) pairs, best result over every .mmp that reaches the file.")
    add("")
    add("| Result | Count | Meaning |")
    add("| --- | --- | --- |")
    meanings = {
        "exact": "resolves with matching letter case",
        "case_only": "resolves only if letter case is ignored: builds on Windows, fails on Linux",
        "backslash": "resolves, but the path uses `\\`: fails on Linux",
        "computed": "file name comes from a macro; not resolved",
        "unresolved": "not in this package (another package, or the baseport)",
    }
    for kind in ("exact", "case_only", "backslash", "computed", "unresolved"):
        add(f"| {kind} | {k.get(kind, 0)} | {meanings[kind]} |")
    add("")
    add(f"bld.inf exports parsed: {report.exports.count}; skipped: {len(report.exports.skipped)}. "
        f".mmp files: {report.mmp_count}. Compiled files outside any .mmp: {len(report.no_mmp_context)} "
        "(their includes are resolved against the exported headers only).")
    add("")
    for kind in ("case_only", "backslash", "computed"):
        examples = report.include_examples.get(kind, [])
        if examples:
            add(f"Examples, {kind} (first {len(examples)}):")
            add("")
            add("```")
            out.extend(examples)
            add("```")
            add("")
    add("Most-included unresolved headers (top 40):")
    add("")
    add("| Header | Files |")
    add("| --- | --- |")
    for name, count in report.unresolved.most_common(40):
        add(f"| `{name}` | {count} |")
    add("")
    if report.unknown_vars:
        add("Unknown .mmp include variables (defined outside this package): "
            + ", ".join(f"`{v}`" for v in sorted(report.unknown_vars)))
        add("")
    if report.no_mmp_context:
        folders = Counter(area_of(f, 4) for f in report.no_mmp_context)
        add("Compiled files outside any .mmp, by folder: "
            + ", ".join(f"`{d}` {n}" for d, n in folders.most_common(12)))
        add("")
    add("### Compiler-specific code (RVCT, plus MSVC in the emulator)")
    add("")
    add("All architectures. An `asm` statement is roughly one hand-written instruction "
        "(a `.cia` function body has one `asm(\"...\")` per line).")
    add("")
    add("| Construct | Occurrences | Files |")
    add("| --- | --- | --- |")
    add(f"| `__NAKED__` | {t['naked']} | {t['naked_files']} |")
    add(f"| `asm` / `__asm` statements | {t['asm']} | {t['asm_files']} |")
    add(f"| `.cia` files | {t['cia_files']} | {t['cia_files']} |")
    add(f"| `#pragma arm` / `thumb` | {t['pragma_arm']} | |")
    add(f"| armcc keywords (`__value_in_regs`, `__packed`, `__swi`, ...) | {t['armcc_keyword']} | |")
    add(f"| armcc checks (`__ARMCC_VERSION`, `__CIA__`) | {t['armcc_check']} | |")
    add("")
    add("### By architecture")
    add("")
    add("Architecture comes from folder names (`arm`, `bmarm`; `x86`, `bx86`; `win32`, `emul`, `bwins`). "
        "`emulator` is the 32-bit x86 Windows emulator; `x86` is the PC baseport; `host` is PC-side tooling.")
    add("")
    add("| Architecture | Files | `__NAKED__` | `asm` statements | `.cia` files | Pointer casts | Address-type uses |")
    add("| --- | --- | --- | --- | --- | --- | --- |")
    for arch in ARCHES:
        a = totals(report, {arch})
        n = sum(1 for rel in report.files if arch_of(rel) == arch)
        add(f"| {arch} | {n} | {a['naked']} | {a['asm']} | {a['cia_files']} | {a['ptr_casts']} | {a['addr_uses']} |")
    add("")
    add("### 32-bit address assumptions (pattern indicators, not exact)")
    add("")
    add("| Indicator | Occurrences | Files |")
    add("| --- | --- | --- |")
    add(f"| `TLinAddr` / `TPhysAddr` uses | {t['addr_uses']} | {t['addr_files']} |")
    add(f"| pointer-to-int casts (`(TInt)this`, `(TUint32)&x`, `reinterpret_cast<TInt>`, ...) "
        f"| {t['ptr_casts']} | {t['ptr_cast_files']} |")
    add("")
    add("### Areas (folder depth 3; generic, arm and emulator code)")
    add("")
    add("| Area | RVCT constructs | Pointer casts | Address-type uses |")
    add("| --- | --- | --- | --- |")
    for area, rvct, casts, addr in top_areas(report, 20):
        add(f"| `{area}` | {rvct} | {casts} | {addr} |")
    add("")
    add(f"### Top {top} problem files (generic, arm and emulator code)")
    add("")
    add("Score = 3 x RVCT constructs + 2 x pointer casts + case-only/backslash includes.")
    add("")
    add("| Score | Arch | File | naked | asm | cia | casts | addr | case/backslash |")
    add("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for rel, s in top_files(report, top):
        add(f"| {s.score()} | {arch_of(rel)} | `{rel}` | {s.rvct['naked']} | {s.rvct['asm']} | {s.rvct['cia_file']} "
            f"| {s.ptr_casts} | {s.addr_uses} | {s.includes['case_only'] + s.includes['backslash']} |")
    add("")
    add("### License headers")
    add("")
    add(f"EPL v1.0 header (first 40 lines): {report.license_epl} files. "
        f"Source files with another copyright: {len(report.license_other)}. "
        f"Source files with no header: {len(report.license_none)}.")
    add("")
    if report.license_other:
        add("Other copyright:")
        add("")
        add("```")
        out.extend(f"{rel}: {line}" for rel, line in report.license_other)
        add("```")
        add("")
    if report.license_none:
        add("No header:")
        add("")
        add("```")
        out.extend(report.license_none)
        add("```")
        add("")
    add("### Build macros")
    add("")
    add("Export and include-folder macros come from `platform_paths.hrh` in SymbianSource "
        "`oss.FCL.sf.os.deviceplatformrelease` @ `b7c8389`, "
        "`symbianosbld/cedarutils/platform_paths.hrh` (checked in task 0.3c). The table is in "
        "`symbian/buildtools/sbsv3/symbuild.py`. The ones this report depends on most:")
    add("")
    for name in ("SYMBIAN_OS_LAYER_PUBLIC_EXPORT_PATH", "SYMBIAN_OS_LAYER_PLATFORM_EXPORT_PATH"):
        add(f"- `{name}(x)` -> `{symbuild.EXPORT_MACROS[name]}x`")
    add("- `OS_LAYER_SYSTEMINCLUDE_SYMBIAN` -> "
        + ", ".join(f"`{v}`" for v in symbuild.SYSTEMINCLUDE_MACROS["OS_LAYER_SYSTEMINCLUDE_SYMBIAN"]))
    add(f"- `SYMBIAN_BASE_SYSTEMINCLUDE(x)` -> `{symbuild.SYSTEMINCLUDE_FUNC_MACROS['SYMBIAN_BASE_SYSTEMINCLUDE']}x`")
    add("")
    add("The audit does not run the preprocessor: every `#if` branch in a .mmp counts, so "
        "ARM, x86 and emulator include folders are all searched.")
    add("")
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("package", type=Path, help="package folder, e.g. symbian/kernelhwsrv")
    parser.add_argument("--markdown", type=Path, help="write the generated report section here")
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument(
        "--check",
        type=Path,
        metavar="REPORT",
        help="fail if the generated section of this report (from its '## Generated by' "
        "heading to the end) differs from a fresh run",
    )
    args = parser.parse_args()
    if not args.package.is_dir():
        print(f"audit: not a folder: {args.package}", file=sys.stderr)
        return 2
    report = audit(args.package)
    print_summary(report, args.top)
    generated = markdown(report, args.top) + "\n"
    if args.markdown:
        args.markdown.write_text(generated, encoding="utf-8", newline="\n")
        print(f"\nWrote {args.markdown}")
    if args.check:
        text = args.check.read_text(encoding="utf-8")
        start = text.find(GENERATED_HEADING)
        if start < 0 or text[start:] != generated:
            print(f"\naudit: {args.check} is out of date; regenerate its generated section", file=sys.stderr)
            return 1
        print(f"\n{args.check}: generated section is up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
