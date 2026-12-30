#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Count the 64-bit problems in the shared kernel and user-library code (task 1.4b).

Most of this code does not parse for AArch64 yet, so the script works on a copy in
out/lp64/: it changes the copy's headers just enough (PATCHES), generates the list of
system calls with Symbian's own genexec.pl, and then reads every shared .cpp file twice:
  * with Clang, for the problems the compiler warns about (WARNINGS);
  * with clang-query, which searches by type, for those it does not (SILENT).
Each file is read as Symbian's debug and release builds, and common/ as both kernel and
user code. A place counts once, however many files include it. symbian/ is never changed.

Limits: processor-specific code (aarch64/, arm/, x86/, win32/, .cia) is not read. A file that still
has an error is named, and the lines around the error may be missing from the count.
The ARM headers for memory layout stand in for the AArch64 ones that task 1.5 and
Phase 2 will bring, so the memory model's numbers are the least certain.

Needs Perl, for genexec.pl only; Git for Windows has it. The build does not use it.

Usage, from anywhere:
    py -3 symbian/buildtools/audit/lp64.py                         # the tables in lp64-notes.md
    py -3 symbian/buildtools/audit/lp64.py --list half-mask        # every place of one kind
    py -3 symbian/buildtools/audit/lp64.py --sample 40             # evenly spaced warnings to read
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sbsv3"))

import generate  # noqa: E402
from symbuild import BuildFileError  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
EKA = generate.KERNEL
BOARD = "symbian/qemu/baseport/virt"
WORK = "out/lp64"  # rebuilt on every run
EPOC = "epoc32/include"

# Processor, emulator and multiprocessor folders: not shared code.
NOT_SHARED = re.compile(r"/(aarch64|arm|x86|win32|wins|smp)/")

KERNEL_MODE, USER_MODE = "kernel", "user"


@dataclass(frozen=True)
class Part:
    name: str
    folders: tuple[str, ...]
    modes: tuple[str, ...]
    skip: tuple[str, ...] = ()  # files this kernel does not build


PARTS = [
    Part("kernel/", ("kernel",), (KERNEL_MODE,)),
    Part("euser/", ("euser",), (USER_MODE,)),
    Part("common/", ("common",), (KERNEL_MODE, USER_MODE)),
    Part("klib/", ("klib",), (KERNEL_MODE,)),
    Part("memory model", ("memmodel/epoc/flexible", "memmodel/epoc/mmubase"), (KERNEL_MODE,),
         ("memmodel/epoc/mmubase/mmubase.cpp",)),  # only the older models use it (memmodel.mmp)
]
USER_ONLY = {"common/des16.cpp"}  # in euser.mmh, not in ekern.mmp

INCLUDES = [  # below EKA
    "include", "include/kernel", "include/nkern", "include/drivers", "include/memmodel/epoc",
    "include/memmodel/epoc/flexible", "include/memmodel/epoc/mmubase", "kernel", "kernel/zlib",
    "euser", "euser/unicode", "common", "memmodel/epoc/flexible/mmu", "memmodel/epoc/mmubase",
    "include/memmodel/epoc/flexible/arm", "include/kernel/arm", "memmodel/epoc/flexible/arm",
    "memmodel/epoc/flexible/mmu/arm",  # stand-ins for the AArch64 headers
]
EXPORTED = ["", "/platform", "/platform/nkern", "/platform/nkern/aarch64", "/platform/kernel"]

# --- What is counted -----------------------------------------------------------------
WARNINGS = {  # Clang's flag -> what it means here
    "pointer-to-int-cast": "pointer cast to a 32-bit integer",
    "void-pointer-to-int-cast": "TAny* cast to a 32-bit integer",
    "int-to-pointer-cast": "32-bit integer cast to a pointer",
    "int-to-void-pointer-cast": "32-bit integer cast to TAny*",
    "shorten-64-to-32": "64-bit value stored in 32 bits",
}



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


# Kernel structures with a size fixed in the code: name -> bytes allowed.
FIXED_SIZES = {"RMessageK": 128, "SPageTableInfo": 16, "TRomHeader": 512}
SIZE_HEADERS = ["kernel/kern_priv.h", "memmodel.h", "mm.h", "mmu.h"]


@dataclass(frozen=True)
class Patch:
    path: str  # below EKA, or a glob
    pattern: str
    new: str
    count: int  # how often it must match, so that a changed header is noticed
    why: str
    problem: bool = True  # a 64-bit problem in itself, not only a missing AArch64 part


INT = r"T(?:I|Ui)nt"  # TInt or TUint
PATCHES = [
    Patch("**/*", r"^([^\n\"'/]*operator new(?:\[\])?[ \t]*\([ \t]*)TUint\b"
                  r"(?=[^\n)]*\)[ \t]*(?:__NO_THROW)?[ \t]*;?[ \t]*\r?$)",
          r"\1T_Size", 34, "operator new must take a 64-bit size"),
    Patch("include/e32std.h", rf"^[ \t]*inline TInt Val\({INT} ?&[^\n]*;[^\n]*$", "", 4,
          "TLex::Val: TInt and TInt32 are now the same type"),
    Patch("include/e32std.inl",
          rf"^inline TInt TLex\w*::Val\({INT} ?& ?aVal[^\n]*\n(?:/\*.*?\*/\s*)?\s*\{{[^}}]*\}}", "", 4,
          "TLex::Val: the same, where it is defined"),
    Patch("include/e32hashtab.h",
          rf"^TEMPLATE_SPECIALIZATION class RHashTableBase::Defaults<{INT}32\*?,[^}}]*\}};", "", 4,
          "RHashMap defaults: the same types again"),
    Patch("include/e32hashtab.h", rf"^inline \w+ RHashTableBase::Defaults<{INT}32\*?,[^}}]*\}}", "", 8,
          "RHashMap defaults: the same, where they are defined"),
    Patch("include/e32rom.h", r"^__ASSERT_COMPILE\(sizeof\(TRomHeader\)[^\n]*$", "", 1,
          "TRomHeader holds addresses, so its size changes"),
    Patch("memmodel/epoc/flexible/mmu/mmu.h", r"^__ASSERT_COMPILE\(sizeof\(SPageTableInfo\)[^\n]*$", "", 1,
          "SPageTableInfo holds a pointer, so it outgrows its fixed 16 bytes"),
    Patch("kernel/sipc.cpp", r"^[ \t]*__ASSERT_COMPILE\(KMessageSize >= sizeof\(RMessageK\)\);", "", 1,
          "RMessageK outgrows its fixed 128 bytes"),
    Patch("kernel/sprocess.cpp", r"(iDynamicCode\(8, )(_FOFF\()", r"\1(TInt)\2", 1,
          "RArray: a 64-bit offset fits two constructors equally well"),
    Patch("**/*", r"(ReadExportDir\((?:TAny\* aHandle, )?)TUint32\*", r"\1TLinAddr*", 13,
          "ReadExportDir: declared as a system call with TLinAddr*, defined with TUint32*"),
    Patch("kernel/array_eabi.cpp", r"typedef unsigned size_t;", "typedef unsigned long size_t;", 1,
          "size_t defined as 32-bit, for new[]"),
    Patch("kernel/sbtrace.cpp",
          r"(DummyBTraceHandler\((?:const TUint32,|TUint32,){5})const TUint32", r"\1const T_UintPtr", 1,
          "trace handler: a3 carries an address (ADR 0013)"),
    Patch("euser/us_des.cpp", r"\*\(TInt\*\)aList", "*(TInt*)&aList", 2,
          "text formatting reads the argument list as if it were a 32-bit pointer"),
    Patch("include/cpudefs.h", r"^#ifdef[ \t]+__CPU_AARCH64[^\n]*$",
          r"\g<0>\n#define EXC_TRAP_CTX_SZ 13", 1, "no AArch64 size for a saved exception state", False),
    Patch("include/u32exec.h", r"^#error Unknown CPU[^\n]*$",
          "\n".join(f'#define {kind}EXEC{n}{end}(n) asm("svc 0");' for kind in ("FAST_", "SLOW_", "KFAST_", "KSLOW_")
                    for n in range(5) for end in ("", "_NR")),
          1, "no AArch64 system-call instruction", False),
    Patch("include/kernel/execs.h", r"^#error Unknown CPU[^\n]*$", "", 1,
          "no AArch64 system-call table", False),
    Patch("include/kernel/cache_maintenance.h", r"^#if defined\(__CPU_HAS_CACHE\)", "#if 1", 1,
          "no AArch64 cache maintenance", False),
    Patch("memmodel/epoc/flexible/mmu/arm/xmmu.h", r"\A", '#include "cache_maintenance.h"\n', 1,
          "ARM page-table header standing in for AArch64's", False),
]


class CountError(Exception):
    pass


# --- Making the copy -----------------------------------------------------------------
def apply_patch(eka: Path, patch: Patch) -> None:
    """Change the copy, or stop if the code is not what the patch expects."""
    regex = re.compile(patch.pattern, re.M | re.S)
    total = 0
    for path in sorted(eka.glob(patch.path)):
        if path.suffix.lower() not in (".h", ".inl", ".cpp"):
            continue
        # latin-1 keeps every byte, whatever the file's encoding.
        text, count = regex.subn(patch.new, path.read_bytes().decode("latin-1"))
        if count:
            path.write_bytes(text.encode("latin-1"))
            total += count
    if total != patch.count:
        raise CountError(f"{patch.path}: expected {patch.count} places to patch, found {total} ({patch.why})")


def generate_execs(work: Path, clang: Path) -> None:
    """Run Symbian's genexec.pl, with the pinned Clang as its C preprocessor."""
    perl = shutil.which("perl") or shutil.which("perl", path=r"C:\Program Files\Git\usr\bin")
    if not perl:
        raise CountError("perl not found; genexec.pl needs it")
    folder = work / EKA / "kernel"
    script = (folder / "genexec.pl").read_bytes()
    old = b'"cpp -I- -I. -lang-c++ $drive$opts{input} | "'
    if script.count(old) != 1:
        raise CountError("genexec.pl: its cpp command changed")
    # The three-argument form needs no shell, so paths with spaces are safe.
    command = f"'-|', '{clang.as_posix()}', '-E', '-x', 'c++', $opts{{input}}".encode()
    (folder / "genexec.pl").write_bytes(script.replace(old, command))
    out = work / "gen"
    (out / "kernel").mkdir(parents=True)
    run = subprocess.run(
        [perl, "genexec.pl", "-i", "execs.txt", "-e", (out / "exec_enum.h").as_posix(),
         "-u", (out / "exec_user.h").as_posix(), "-k", (out / "kernel/exec_kernel.h").as_posix()],
        cwd=folder, capture_output=True, text=True)
    if run.returncode or "SLOW_EXEC" not in (out / "exec_user.h").read_text(encoding="latin-1"):
        raise CountError(f"genexec.pl failed: {run.stderr.strip()[:500]}")


def make_copy(root: Path, work: Path, clang: Path) -> dict[str, str]:
    """Fill the work folder. Returns {exported header: source}."""
    if work.exists():
        shutil.rmtree(work)
    for folder in (EKA, BOARD, *generate.MORE_FOLDERS):
        shutil.copytree(root / folder, work / folder)
    for patch in PATCHES:
        apply_patch(work / EKA, patch)
    generate_execs(work, clang)
    plan = generate.make_plan(work, BOARD, ".", generate.DEFINES)
    for path, source in plan.exports.items():
        (work / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(work / source, work / path)
    return plan.exports


# --- Reading the code ----------------------------------------------------------------
@dataclass
class Found:
    """What one run of a tool said about one file."""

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
        elif level == "warning" and (flag := re.search(r"\[-W([\w-]+)\]$", message)):
            found.places.add((flag[1], path, int(line), int(column)))
        elif level == "note" and (bound := re.fullmatch(r'"([\w-]+)" binds here', message)):
            found.places.add((bound[1], path, int(line), int(column)))
    return found


def flags_for(mode: str, debug: bool) -> list[str]:
    drop = {"-O2", "-g", "-Wall"}
    keep = [f for f in generate.COMMON_FLAGS + generate.CXX_FLAGS
            if f not in drop and not f.startswith(("-Werror", "-Wno", "--warning-suppression"))]
    flags = [*keep, "-ferror-limit=0", "-D_UNICODE", "-Wno-everything", *(f"-W{flag}" for flag in WARNINGS)]
    flags += ["-D_DEBUG"] if debug else ["-DNDEBUG"]
    if mode == KERNEL_MODE:
        flags += ["-D__KERNEL_MODE__", "-D__IN_KERNEL__", "-D__MEMMODEL_FLEXIBLE__", "-D__DEMAND_PAGING__"]
    return flags


def include_flags() -> list[str]:
    flags = ["-include", f"{EPOC}/gcc.h"]
    for folder in INCLUDES:
        flags += ["-iquote", f"{EKA}/{folder}"]
    flags += ["-Igen"]
    flags += [f"-I{EPOC}{folder}" for folder in EXPORTED]
    return flags + [f"-I{EKA}/{folder}" for folder in INCLUDES]


def warnings_in(clang: Path, work: Path, source: str, flags: list[str]) -> Found:
    run = subprocess.run([clang, *flags, "-fsyntax-only", source], cwd=work, capture_output=True,
                         text=True, errors="replace")
    return parse_output(run.stderr, work)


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


def write_queries(work: Path) -> None:
    names = ", ".join(f'"{name}"' for name in high_constants(work)) or '"-"'
    text = "".join(f"match {matcher}\n" for _, matcher in SILENT.values()).replace("HIGH_CONSTANTS", names)
    (work / "queries.txt").write_text(f"set bind-root false\nset output diag\n{text}", encoding="utf-8")


def silent_in(query: Path, work: Path, source: str, flags: list[str]) -> Found:
    run = subprocess.run([query, "-f", "queries.txt", source, "--", *flags], cwd=work, capture_output=True,
                         text=True, errors="replace")
    if "Error parsing" in run.stdout or len(re.findall(r"^\d+ match(?:es)?\.$", run.stdout, re.M)) != len(SILENT):
        raise CountError(f"clang-query, {source}: {(run.stdout + run.stderr).strip()[:800]}")
    found = parse_output(run.stdout, work)
    found.errors = parse_output(run.stderr, work).errors
    return found


def sizes_of(clang: Path, work: Path, names: list[str], headers: list[str], flags: list[str]) -> dict[str, int]:
    """Ask Clang for sizes without running anything: it names them in errors about an undefined template."""
    lines = [f'#include "{header}"' for header in headers] + ["template<int> struct NoonSizeOf;"]
    lines += [f"NoonSizeOf<(int)sizeof({name})> gNoonSize{n};" for n, name in enumerate(names)]
    (work / "sizes.cpp").write_text("\n".join(lines) + "\n", encoding="utf-8")
    errors = warnings_in(clang, work, "sizes.cpp", flags).errors
    found = [int(m[1]) for error in errors if (m := re.search(r"undefined template 'NoonSizeOf<(\d+)>'", error))]
    if len(found) != len(names) or len(errors) != len(names):
        raise CountError(f"cannot read structure sizes: {errors[:3]}")
    return dict(zip(names, found))


@dataclass
class Counts:
    files: dict[str, list[str]] = field(default_factory=dict)  # part -> its files
    lines: dict[str, int] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)  # file -> its first error
    places: dict[str, set[tuple[str, int, int]]] = field(default_factory=lambda: defaultdict(set))

    sizes: dict[str, int] = field(default_factory=dict)

    def part_of(self, path: str) -> str:
        for part, files in self.files.items():
            if path in files:
                return part
        return "headers"


def shared_files(eka: Path, part: Part) -> list[str]:
    found = []
    for folder in part.folders:
        for path in (eka / folder).rglob("*.cpp"):
            name = path.relative_to(eka).as_posix()
            if not NOT_SHARED.search("/" + name) and name not in part.skip:
                found.append(name)
    return sorted(set(found))


def count(root: Path, work: Path, tools: dict[str, str | Path], jobs: int) -> Counts:
    clang = Path(tools["clang"]).resolve()
    query = clang.with_name("clang-query" + clang.suffix)
    if not query.is_file():
        raise CountError(f"{query} not found; it comes with LLVM's tools")
    counts = Counts()
    exports = make_copy(root, work, clang)
    write_queries(work)
    includes = include_flags()
    counts.sizes = sizes_of(clang, work, list(FIXED_SIZES), SIZE_HEADERS, flags_for(KERNEL_MODE, False) + includes)

    runs = []
    for part in PARTS:
        counts.files[part.name] = shared_files(work / EKA, part)
        counts.lines[part.name] = sum((work / EKA / f).read_bytes().count(b"\n") for f in counts.files[part.name])
        for name in counts.files[part.name]:
            for mode in part.modes:
                if mode == KERNEL_MODE and name in USER_ONLY:
                    continue
                for debug in (True, False):
                    flags = flags_for(mode, debug) + includes
                    runs.append((name, warnings_in, clang, flags))
                    runs.append((name, silent_in, query, flags))
    with ThreadPoolExecutor(jobs) as pool:
        results = pool.map(lambda run: (run[0], run[1](run[2], work, f"{EKA}/{run[0]}", run[3])), runs)
        for name, found in results:
            if found.errors:
                counts.errors.setdefault(name, found.errors[0])
            for kind, path, line, column in found.places:
                # A header is reached where it lies and where it is exported: use one name.
                path = exports.get(path, path).removeprefix(EKA + "/")
                if NOT_SHARED.search("/" + path):
                    continue  # a stand-in header
                counts.places[kind].add((path, line, column))
    return counts


# --- Reporting -----------------------------------------------------------------------
def tables(counts: Counts) -> str:
    columns = [part.name for part in PARTS] + ["headers"]
    out = ["| Part | Files | Lines | Read without errors |", "| --- | --- | --- | --- |"]
    for part, files in counts.files.items():
        clean = sum(name not in counts.errors for name in files)
        out.append(f"| {part} | {len(files)} | {counts.lines[part]} | {clean} |")
    for title, kinds in (("The compiler warns", WARNINGS),
                         ("The compiler says nothing", {k: v[0] for k, v in SILENT.items()})):
        out += ["", f"| {title} | " + " | ".join(columns) + " | Total |", "| --- " * (len(columns) + 2) + "|"]
        total: Counter[str] = Counter()
        for kind in kinds:
            row = Counter(counts.part_of(path) for path, _, _ in counts.places[kind])
            total += row
            out.append(f"| `{kind}` | " + " | ".join(str(row[c]) for c in columns) + f" | {sum(row.values())} |")
        out.append("| **All** | " + " | ".join(str(total[c]) for c in columns) + f" | {sum(total.values())} |")
    warned = {(path, line) for kind in WARNINGS for path, line, _ in counts.places[kind]}
    out += ["", f"The compiler's warnings are on {len(warned)} lines of {len({path for path, _ in warned})} files."]
    out += ["", "| Changed in the copy so that it parses | Places | 64-bit problem |", "| --- | --- | --- |"]
    out += [f"| {p.why} | {p.count} | {'yes' if p.problem else 'no'} |" for p in PATCHES]
    out += ["", "| Structure | Bytes allowed | Bytes on AArch64 |", "| --- | --- | --- |"]
    out += [f"| {name} | {allowed} | {counts.sizes[name]} |" for name, allowed in FIXED_SIZES.items()]
    out += ["", "Not read completely:", ""]
    out += [f"- `{name}`: {error}" for name, error in sorted(counts.errors.items())] or ["- none"]
    return "\n".join(out)


def source_line(root: Path, path: str, line: int) -> str:
    lines = (root / EKA / path).read_bytes().decode("latin-1").splitlines()
    return lines[line - 1].strip() if line <= len(lines) else ""


def listing(work: Path, places: list[tuple[str, str, int, int]]) -> str:
    return "\n".join(f"{kind}  {path}:{line}  {source_line(work, path, line)[:150]}"
                     for kind, path, line, _ in places)


def spread(places: list[tuple[str, str, int, int]], size: int) -> list[tuple[str, str, int, int]]:
    """Evenly spaced places, so the same sample comes out every time."""
    if size >= len(places):
        return places
    return [places[i * len(places) // size] for i in range(size)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list", metavar="KIND", choices=[*WARNINGS, *SILENT], help="print every place of one kind")
    parser.add_argument("--sample", metavar="N", type=int, help="print N evenly spaced warnings")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    args = parser.parse_args()
    try:
        work = REPO / WORK
        counts = count(REPO, work, generate.find_tools(["clang"]), args.jobs)
        if args.list:
            print(listing(work, sorted((args.list, *place) for place in counts.places[args.list])))
        elif args.sample:
            places = sorted((path, line, column, kind)
                            for kind in WARNINGS for path, line, column in counts.places[kind])
            print(listing(work, spread([(k, p, l, c) for p, l, c, k in places], args.sample)))
        else:
            print(tables(counts))
    except (CountError, BuildFileError) as err:
        print(f"FAIL: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
