#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Find 64-bit mistakes that compile without a warning, in every Symbian file of the build.

The compiler refuses a pointer in 32 bits (ADR 0013). It says nothing about the kinds in SILENT
below, so this script asks clang-query, which searches by type. It reads the debug build, whose
.cpp files and options it takes from Ninja. A place counts once, however many files include it.

Until task 3.15 the full kernel did not compile, and this script counted its problems in a
patched copy (task 1.4b). docs/research/lp64-notes.md has those numbers.

Usage, from anywhere, after `generate.py --debug` and `ninja -f out/virt-debug/build.ninja headers`:
    py -3 symbian/buildtools/audit/lp64.py                         # how many of each kind
    py -3 symbian/buildtools/audit/lp64.py --list late-widening    # every place of one kind
    py -3 symbian/buildtools/audit/lp64.py --check                 # fails if REVIEWED misses a place
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sbsv3"))

import generate  # noqa: E402
from symbuild import BuildFileError  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
EKA = generate.KERNEL
OUT = "out/virt-debug"

# Processor folders: their constants say nothing about shared code.
NOT_SHARED = re.compile(r"/(aarch64|arm|x86|win32|wins|smp)/")

# --- What is searched for ------------------------------------------------------------
def _type(*names: str) -> str:
    return "hasCanonicalType(anyOf(" + ", ".join(f'asString("{name}")' for name in names) + "))"


_UINT32 = 'hasType(hasCanonicalType(asString("unsigned int")))'
_INT32 = f'hasType({_type("int", "unsigned int")})'
_LONG = f'hasType({_type("long", "unsigned long")})'
# A 32-bit result (%s) that the compiler widens to 64 bits. Only "long", the size of an
# address: 64-bit "long long" sums are as they were on 32-bit systems.
_WIDENED = f'implicitCastExpr(hasCastKind("CK_IntegralCast"), {_LONG}, hasSourceExpression(%s))'
# anyOf(pointerType(), asString(...)) compiles but never matches a pointer, so say hasType twice.
_WIDE = f"anyOf(hasType(pointerType()), {_LONG})"
_TO_WIDE = f'anyOf(hasType(pointsTo(pointerType())), hasType(pointsTo({_type("long", "unsigned long")})))'
_TO_INT32 = f'hasType(pointsTo({_type("int", "unsigned int", "volatile int", "volatile unsigned int")}))'
_TIMES_4 = (
    'binaryOperator(anyOf('
    'allOf(hasOperatorName("<<"), hasRHS(ignoringParenImpCasts(integerLiteral(equals(2))))), '
    'allOf(hasOperatorName("*"), hasEitherOperand(ignoringParenImpCasts(integerLiteral(equals(4)))))))')


SILENT = {  # name -> (what it means, clang-query matcher that binds the name)
    "half-mask": (
        "64-bit value masked with an unsigned 32-bit ~mask: the top half becomes zero",
        'binaryOperator(hasAnyOperatorName("&", "&="), hasEitherOperand('
        + _WIDENED % (
            f'anyOf(ignoringParens(expr({_UINT32}, anyOf(unaryOperator(hasOperatorName("~")), integerLiteral()))), '
            'ignoringParenImpCasts(declRefExpr(unless(hasType(hasCanonicalType(asString("int")))), '
            'to(namedDecl(hasAnyName(HIGH_CONSTANTS))))))')
        + ')).bind("half-mask")'),
    "half-view": (
        "pointer or 64-bit value read or written through a 32-bit pointer or reference",
        f'cStyleCastExpr(anyOf(allOf({_TO_INT32}, hasSourceExpression({_TO_WIDE})), '
        f'allOf(hasCastKind("CK_LValueBitCast"), {_INT32}, hasSourceExpression({_WIDE})))).bind("half-view")'),
    "late-widening": (
        "32-bit shift or multiplication whose result is then used as 64 bits: it can overflow first",
        _WIDENED % f'ignoringParens(binaryOperator(hasAnyOperatorName("<<", "*"), {_INT32}).bind("late-widening"))'),
    "unsigned-offset": (
        "pointer moved by an unsigned 32-bit difference: a negative one now moves it 4 GB forward",
        'binaryOperator(hasAnyOperatorName("+", "-", "+=", "-="), hasType(pointerType()), hasRHS(ignoringParenImpCasts('
        f'expr({_UINT32}, anyOf(binaryOperator(hasOperatorName("-")), unaryOperator(hasOperatorName("-")))'
        ')))).bind("unsigned-offset")'),
    "four-byte-size": (
        "byte count for a copy or allocation written as n<<2 or n*4",
        'callExpr(callee(functionDecl(matchesName('
        '"(Alloc|Copy|Move|Fill|memcpy|memmove|memclr|memset|wordmove|umem)"))), '
        f'hasAnyArgument(anyOf(ignoringParenImpCasts({_TIMES_4}), hasDescendant({_TIMES_4})))).bind("four-byte-size")'),
    "short-trace": (
        "address passed to a printf-style call, whose %x formats print only 32 bits",
        f'callExpr(callee(functionDecl(isVariadic())), hasAnyArgument({_LONG})).bind("short-trace")'),
    "file-layout": (
        "address or pointer field in a structure that is stored in a ROM or executable file",
        f'fieldDecl({_WIDE}, hasParent(cxxRecordDecl(matchesName("::(TRom|E32Image|SRom)")))).bind("file-layout")'),
}

# Places of the kinds that are nearly always a mistake, read one by one and found right:
# (kind, file) -> how many. The other kinds have too many harmless places to list.
CHECKED = ("half-mask", "half-view", "unsigned-offset", "four-byte-size")
REVIEWED: dict[tuple[str, str], int] = {
    ("half-view", "include/drivers/locmedia.h"): 3,  # small numbers, written and read in the same half
    ("four-byte-size", "euser/us_exec.cpp"): 1,  # four characters of two bytes each
    ("four-byte-size", "kernel/sha256.cpp"): 1,  # 32-bit words
    ("four-byte-size", "kernel/srandombuff.cpp"): 2,  # 32-bit words
    ("half-mask", "include/kernel/kern_priv.h"): 1,  # only asks whether the rest is zero
    ("half-mask", "kernel/skernel.cpp"): 1,  # the lowest bits
    ("half-mask", "kernel/sproperty.cpp"): 1,  # the lowest bit
    ("half-mask", "memmodel/epoc/flexible/mmu/mpager.cpp"): 1,  # an offset in a page
    ("unsigned-offset", "common/heap_hybrid.cpp"): 1,  # at least a page
    ("unsigned-offset", "kernel/sbtrace.cpp"): 1,  # never negative
}


class ReadError(Exception):
    pass


# --- Reading the code ----------------------------------------------------------------
@dataclass
class Found:
    """What one run of clang-query said about one file."""

    errors: list[str] = field(default_factory=list)
    places: set[tuple[str, str, int, int]] = field(default_factory=set)  # kind, path, line, column


LINE = re.compile(r"^(.+?):(\d+):(\d+): (fatal error|error|warning|note): (.*)$", re.M)


def parse_output(text: str, work: Path) -> Found:
    found = Found()
    # The tools may print the folder as given (on Windows perhaps a short name, RUNNER~1) or in full.
    prefixes = {folder.as_posix().lower() + "/" for folder in (work.absolute(), work.resolve())}
    for path, line, column, level, message in LINE.findall(text):
        path = os.path.normpath(path).replace("\\", "/")
        for prefix in prefixes:
            if path.lower().startswith(prefix):
                path = path[len(prefix):]
                break
        if "error" in level:
            found.errors.append(f"{path}:{line}: {message}")
        elif level == "note" and (bound := re.fullmatch(r'"([\w-]+)" binds here', message)):
            found.places.add((bound[1], path, int(line), int(column)))
    return found


# A named 32-bit constant with its top bit set, such as EPointerMask=0xfffffffc or KMask=~7u.
HIGH_CONSTANT = re.compile(
    r"\b([A-Za-z_]\w*)\s*=\s*[(\s]*(?:T\w+\s*\)\s*\(?\s*)?(?:0x[89a-fA-F][0-9a-fA-F]{7}[uUlL]*\b|~)")


def high_constants(work: Path) -> list[str]:
    """Names to look for behind a mask: found by value, since their types do not tell them apart."""
    names: set[str] = set()
    for path in work.rglob("*"):
        if path.suffix.lower() in (".h", ".inl", ".cpp") and not NOT_SHARED.search(path.as_posix()):
            names.update(HIGH_CONSTANT.findall(path.read_bytes().decode("latin-1")))
    return sorted(names)


def write_queries(code: Path, work: Path) -> None:
    names = ", ".join(f'"{name}"' for name in high_constants(code)) or '"-"'
    text = "".join(f"match {matcher}\n" for _, matcher in SILENT.values()).replace("HIGH_CONSTANTS", names)
    (work / "queries.txt").write_text(f"set bind-root false\nset output diag\n{text}", encoding="utf-8")


def silent_in(query: Path, work: Path, queries: Path, source: str, database: Path) -> Found:
    run = subprocess.run([query, "-p", database, "-f", queries, source], cwd=work, capture_output=True,
                         text=True, errors="replace")
    if run.returncode:
        raise ReadError(f"clang-query, {source}: {(run.stdout + run.stderr).strip()[:800]}")
    found = parse_output(run.stdout, work)
    found.errors = parse_output(run.stderr, work).errors
    return found


def query_tool() -> Path:
    clang = Path(generate.find_tools(["clang"])["clang"]).resolve()
    query = clang.with_name("clang-query" + clang.suffix)
    if not query.is_file():
        raise ReadError(f"{query} not found; it comes with LLVM's tools")
    return query


def commands(root: Path) -> list[dict[str, str]]:
    """How Ninja compiles each of Symbian's .cpp files, as clang-query's compile_commands.json wants it."""
    ninja = generate.find_tools(["ninja"])["ninja"]
    run = subprocess.run([ninja, "-f", f"{OUT}/build.ninja", "-t", "compdb", "cxx"], cwd=root,
                         capture_output=True, text=True)
    if run.returncode:
        raise ReadError(run.stderr.strip())
    return [entry for entry in json.loads(run.stdout) if entry["file"].startswith(EKA)]


def source_names(root: Path) -> dict[str, str]:
    """{exported header: the file it was copied from}, to name a header where it lies."""
    names = {}
    for line in (root / OUT / "exports.txt").read_text(encoding="utf-8").splitlines():
        source, _, copy = line.partition("\t")
        names[os.path.normpath(copy).replace("\\", "/")] = source
    return names


def read_build(root: Path, jobs: int) -> set[tuple[str, str, int, int]]:
    query = query_tool()
    entries = commands(root)
    names = source_names(root)
    places = set()
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work / "compile_commands.json").write_text(json.dumps(entries), encoding="utf-8")
        write_queries(root / EKA, work)
        with ThreadPoolExecutor(jobs) as pool:
            files = sorted({entry["file"] for entry in entries})
            for found in pool.map(lambda file: silent_in(query, root, work / "queries.txt", file, work), files):
                if found.errors:
                    raise ReadError(found.errors[0])
                for kind, path, line, column in found.places:
                    places.add((kind, names.get(path, path).removeprefix(EKA + "/"), line, column))
    return places


def check(places: set[tuple[str, str, int, int]]) -> list[str]:
    """Places that REVIEWED does not have, and entries of REVIEWED that no longer fit."""
    counts = Counter((kind, path) for kind, path, _, _ in places if kind in CHECKED)
    return [f"{kind}, {path}: {counts[kind, path]} places, reviewed {REVIEWED.get((kind, path), 0)}"
            for kind, path in sorted(counts.keys() | REVIEWED.keys())
            if counts[kind, path] != REVIEWED.get((kind, path), 0)]


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--list", metavar="KIND", choices=SILENT, help="print every place of one kind")
    parser.add_argument("--check", action="store_true", help="fail if a place was not reviewed")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) * 2 // 3))
    args = parser.parse_args()
    try:
        places = read_build(REPO, args.jobs)
    except (ReadError, BuildFileError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    if args.list:
        for _, path, line, _ in sorted(place for place in places if place[0] == args.list):
            print(f"{path}:{line}: {(REPO / EKA / path).read_bytes().decode('latin-1').splitlines()[line - 1].strip()}")
        return 0
    counts = Counter(place[0] for place in places)
    for kind, (meaning, _) in SILENT.items():
        print(f"{counts[kind]:5}  {kind:16} {meaning}")
    problems = check(places) if args.check else []
    for problem in problems:
        print(f"FAIL: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
