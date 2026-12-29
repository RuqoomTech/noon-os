#!/usr/bin/env python3
"""Write a Ninja build for a board from Symbian's own build files (task 1.3b).

Reads the board's bld.inf, the .mmp files it lists and the .mmh files they include, and
writes out/<board>/build.ninja. Anything it does not understand stops it with an error.

Usage, from anywhere:
    py -3 noon/build/generate.py                  # stops if a source is missing
    py -3 noon/build/generate.py --allow-missing  # lists what is missing and goes on
Then, from the repo root:
    ninja -f out/virt/build.ninja                 # everything
    ninja -f out/virt/build.ninja ready           # only the sources that exist
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import shlex
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))

import symbuild  # noqa: E402
from symbuild import BuildFileError  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
KERNEL = "symbian/kernelhwsrv/kernel/eka"  # its bld.inf exports the kernel's headers

DEFINES = ["AARCH64"]  # what the .mmp files test, as MARM and X86 were for ARM and x86

# The options the trial compiles of task 1.2 used, plus -mstrict-align from task 1.1.
# Task 1.4 decides the warnings.
COMMON_FLAGS = [
    "--target=aarch64-none-elf",
    "-mcpu=cortex-a55",  # ADR 0010
    "-ffreestanding",
    "-nostdlibinc",  # never pick up the PC's own headers
    "-mgeneral-regs-only",  # floating-point registers may trap in the kernel
    "-mstrict-align",  # with the MMU off, unaligned accesses fault
    "-O2",
    "-g",
    "-Wall",
    # Symbian's build passed the first three for x86 with GCC, with __X86__ as the fourth.
    "-D__SYMBIAN32__",
    "-D__EPOC32__",
    "-D__GCC32__",
    "-D__AARCH64__",
    "-DNDEBUG",
]
CXX_FLAGS = ["-std=gnu++98", "-fms-extensions", "-fno-exceptions", "-fno-rtti"]
PREINCLUDE = "epoc32/include/gcc.h"  # Symbian's header for GCC, included before every C++ file
RULES = {".cpp": "cxx", ".s": "as"}  # by lower-case extension


@dataclass
class Plan:
    """Everything the Ninja file says. Paths are relative to the repo root."""

    out: str  # e.g. "out/virt"
    libs: list[symbuild.ExactMmp] = field(default_factory=list)
    exports: dict[str, str] = field(default_factory=dict)  # epoc32 path -> source file
    missing_sources: list[str] = field(default_factory=list)
    missing_folders: list[str] = field(default_factory=list)


# --- Reading -------------------------------------------------------------------------
def index_files(root: Path, tops: list[str]) -> symbuild.FileIndex:
    index = symbuild.FileIndex()
    for top in tops:
        if not (root / top).is_dir():
            raise BuildFileError(f"{top}: no such folder")
        for folder, dirs, names in os.walk(root / top):
            dirs.sort()
            for name in sorted(names):
                rel = Path(folder, name).relative_to(root).as_posix()
                index.add(rel, rel)
    return index


def read_bld_inf(root: Path, inf: str, index: symbuild.FileIndex, defines: list[str]) -> symbuild.Exports:
    """Read a bld.inf, adding its exports to the index. A line that names nothing is an error."""
    if symbuild.find_real(index, inf) is None:
        raise BuildFileError(f"{inf}: not found")
    exact = symbuild.Conditions(frozenset(defines), frozenset(), undefined_re="")
    exports = symbuild.Exports()
    symbuild.parse_bld_inf(root, inf, index, exports, set(), cond=exact)
    if exports.skipped:
        raise BuildFileError(f"cannot export: {exports.skipped[0]}")
    if exports.absent_mmps:
        raise BuildFileError(f"{inf}: {exports.absent_mmps[0]} not found")
    return exports


def make_plan(root: Path, board: str, out: str, defines: list[str], kernel: str = KERNEL) -> Plan:
    index = index_files(root, [kernel, board])
    read_bld_inf(root, f"{kernel}/bld.inf", index, defines)
    mmps = read_bld_inf(root, f"{board}/bld.inf", index, defines).mmps
    if not mmps:
        raise BuildFileError(f"{board}/bld.inf: lists no .mmp files")

    plan = Plan(out)
    for path, source in index.exact.items():
        if path.startswith("epoc32/"):
            if len(index.folded[path.lower()]) > 1:  # they would overwrite each other on Windows
                raise BuildFileError(f"exports differ only in letter case: {index.folded[path.lower()]}")
            plan.exports[path] = source
    exported_folders = {str(parent) for path in plan.exports for parent in PurePosixPath(path).parents}

    # The board's folder comes first, so <variant.mmh> is the board's own.
    folders = [board, *symbuild.FALLBACK_SYSTEMINCLUDE]
    for path in mmps:
        mmp = symbuild.read_mmp_exact(root, path, index, defines, folders)
        if mmp.targettype != "klib":
            raise BuildFileError(f"{path}: unsupported TARGETTYPE {mmp.targettype}")
        if mmp.target.lower() in (lib.target.lower() for lib in plan.libs):
            raise BuildFileError(f"{path}: another .mmp already makes {mmp.target}")
        if not mmp.sources:
            raise BuildFileError(f"{path}: no SOURCE files")
        for source in mmp.sources:
            if PurePosixPath(source).suffix.lower() not in RULES:
                raise BuildFileError(f"{path}: no rule to compile {source}")
        plan.libs.append(mmp)
        plan.missing_sources += [s for s in mmp.absent if s not in plan.missing_sources]
        for folder in mmp.user + mmp.system:
            exists = folder in exported_folders if folder.startswith("epoc32/") else (root / folder).is_dir()
            if not exists and folder not in plan.missing_folders:
                plan.missing_folders.append(folder)
    return plan


# --- Writing -------------------------------------------------------------------------
def esc(path: str) -> str:
    """Escape a path for a Ninja build line."""
    return path.replace("$", "$$").replace(" ", "$ ").replace(":", "$:")


def command(*words: str | Path) -> str:
    """Quote words for the host's command line, and for Ninja."""
    text = subprocess.list2cmdline(map(str, words)) if os.name == "nt" else shlex.join(map(str, words))
    return text.replace("$", "$$")


def ninja_text(plan: Plan, tools: dict[str, str | Path]) -> str:
    out = plan.out

    def built(folder: str) -> str:
        return f"{out}/{folder}" if folder.startswith("epoc32/") else folder

    lines = [
        "# Written by noon/build/generate.py. Do not edit; run it again. Run Ninja from the repo root.",
        "ninja_required_version = 1.11",
        f"builddir = {esc(out)}",
        "",
        "rule export",
        f"  command = {command(tools['python'], 'noon/build/generate.py', '--copy-exports')} $in",
        "  description = EXPORT headers",
        "  restat = 1",
        "rule cxx",
        f"  command = {command(tools['clang'], *COMMON_FLAGS, *CXX_FLAGS, '-include', f'{out}/{PREINCLUDE}')}"
        " $flags -MMD -MF $out.d -c $in -o $out",
        "  description = CXX $in",
        "  depfile = $out.d",
        "  deps = gcc",
        "rule as",
        f"  command = {command(tools['clang'], *COMMON_FLAGS)} $flags -MMD -MF $out.d -c $in -o $out",
        "  description = AS $in",
        "  depfile = $out.d",
        "  deps = gcc",
        "rule ar",
        f"  command = {command(tools['llvm-ar'], 'rcsD')} $out $in",
        "  description = AR $out",
        "",
        "# Exported headers",
        "build " + " $\n    ".join(esc(f"{out}/{path}") for path in plan.exports)
        + f": export {esc(out)}/exports.txt | $\n    "
        + " $\n    ".join(dict.fromkeys(esc(source) for source in plan.exports.values())),
        "build headers: phony " + " $\n    ".join(esc(f"{out}/{path}") for path in plan.exports),
    ]
    ready: list[str] = []
    for lib in plan.libs:
        name = PurePosixPath(lib.path).stem
        flags = [f"-D{macro}" for macro in lib.macros]
        for folder in lib.user:
            flags += ["-iquote", built(folder)]
        flags += [f"-I{built(folder)}" for folder in lib.system]
        lines += ["", f"# {lib.target}, from {lib.path}", f"{name}_flags = {command(*flags)}"]
        objects = []
        for source in lib.sources:
            obj = f"{out}/obj/{name}/{source}.o"
            objects.append(esc(obj))
            if source not in lib.absent:
                ready.append(esc(obj))
            rule = RULES[PurePosixPath(source).suffix.lower()]
            lines += [f"build {esc(obj)}: {rule} {esc(source)} || headers", f"  flags = ${name}_flags"]
        lines.append(f"build {esc(f'{out}/{lib.target}')}: ar " + " $\n    ".join(objects))
    lines += [
        "",
        "# Every object whose source exists",
        " ".join(["build ready: phony", *ready]),
        "build all: phony " + " ".join(esc(f"{out}/{lib.target}") for lib in plan.libs),
        "default all",
        "",
    ]
    return "\n".join(lines)


def write_if_changed(path: Path, text: str) -> bool:
    data = text.encode("utf-8")
    if path.is_file() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return True


def write_plan(root: Path, plan: Plan, tools: dict[str, str | Path]) -> Path:
    out = root / plan.out
    exports = "".join(f"{source}\t{plan.out}/{path}\n" for path, source in plan.exports.items())
    write_if_changed(out / "exports.txt", exports)
    if write_if_changed(out / "build.ninja", ninja_text(plan, tools)):
        # llvm-ar adds to an existing library, so one whose source list shrank would keep
        # the old object.
        for lib in plan.libs:
            (out / lib.target).unlink(missing_ok=True)
    return out / "build.ninja"


def copy_exports(root: Path, listing: Path) -> None:
    """Make epoc32/ beside the listing match it. Run by Ninja's export rule."""
    top = listing.resolve().parent / "epoc32"
    wanted: set[Path] = set()
    for line in listing.read_text(encoding="utf-8").splitlines():
        source, target = line.split("\t")
        path = (root / target).resolve()
        if not path.is_relative_to(top):
            raise BuildFileError(f"{listing}: {target} is outside {top}")
        wanted.add(path)
        # An unchanged header keeps its time, so nothing that includes it is rebuilt.
        if not path.is_file() or path.read_bytes() != (root / source).read_bytes():
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / source, path)
    for path in top.rglob("*"):
        if path.is_file() and path.resolve() not in wanted:
            path.unlink()  # no longer exported


# --- Command line --------------------------------------------------------------------
def find_tools(names: list[str]) -> dict[str, str | Path]:
    """Find the tools pinned in tools.toml, as scripts/env-check.py does."""
    spec = importlib.util.spec_from_file_location("env_check", REPO / "scripts" / "env-check.py")
    assert spec and spec.loader
    env_check = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = env_check  # dataclasses look their module up here
    spec.loader.exec_module(env_check)
    config = tomllib.loads((REPO / "tools.toml").read_text(encoding="utf-8"))
    extra = config["search"]["windows_extra_dirs" if env_check.IS_WINDOWS else "linux_extra_dirs"]
    tools: dict[str, str | Path] = {"python": sys.executable}
    for name in names:
        path, _ = env_check.locate(config["tools"][name], extra)
        if path is None:
            raise BuildFileError(f"{name} not found; run scripts/env-check.py")
        tools[name] = path
    return tools


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--board", default="noon/baseport/virt", help="folder with bld.inf and variant.mmh")
    parser.add_argument("--allow-missing", action="store_true",
                        help="go on when sources or include folders are missing")
    parser.add_argument("--copy-exports", type=Path, metavar="LIST", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if args.copy_exports:
            copy_exports(REPO, args.copy_exports)
            return 0
        board = symbuild.norm(args.board)
        plan = make_plan(REPO, board, f"out/{PurePosixPath(board).name}", DEFINES)
        for title, items in (("Missing source files", plan.missing_sources),
                             ("Missing include folders", plan.missing_folders)):
            if items:
                print(f"{title}:")
                for item in items:
                    print(f"  {item}")
        if (plan.missing_sources or plan.missing_folders) and not args.allow_missing:
            raise BuildFileError("files are missing; --allow-missing goes on without them")
        path = write_plan(REPO, plan, find_tools(["clang", "llvm-ar"]))
    except BuildFileError as err:
        sys.stdout.flush()  # keep the list of missing files above the error
        print(f"FAIL: {err}", file=sys.stderr)
        return 1
    sources = sum(len(lib.sources) for lib in plan.libs)
    print(f"Wrote {path.relative_to(REPO).as_posix()}: {len(plan.libs)} libraries, "
          f"{sources} sources, {len(plan.exports)} exported headers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
