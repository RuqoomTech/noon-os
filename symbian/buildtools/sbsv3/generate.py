#!/usr/bin/env python3
"""Write a Ninja build for a board from Symbian's own build files (tasks 1.3b, 1.4a and 1.5a).

Reads the board's bld.inf, the .mmp files it lists and the .mmh files they include, and
writes out/<board>/build.ninja. Anything it does not understand stops it with an error.

TARGETTYPE klib makes a library of kernel code, and lib one of user code. TARGETTYPE standalone
makes a program of kernel code that runs without a ROM, linked with the board's <board>.ld and with the whole of
each STATICLIBRARY, so that a missing function always shows (ADR 0014).

The other types run in the ROM: exexp is the kernel, var the variant, kext an extension, and
ldd and pdd are drivers; exe and dll are user code (ADR 0036). Ninja links each into one object file, still without addresses.
programs.json says what the .mmp files say about them. The ROM builder places them and makes
a ROM from each .oby file in the board's rom/ folder (ADR 0035).

Usage, from anywhere:
    py -3 symbian/buildtools/sbsv3/generate.py                  # stops if a source is missing
    py -3 symbian/buildtools/sbsv3/generate.py --allow-missing  # lists what is missing and goes on
    py -3 symbian/buildtools/sbsv3/generate.py --debug          # Symbian's debug build, in out/virt-debug/
Then, from the repo root:
    ninja -f out/virt/build.ninja                 # everything
    ninja -f out/virt/build.ninja ready           # only the sources that exist
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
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

REPO = Path(__file__).resolve().parents[3]
KERNEL = "symbian/kernelhwsrv/kernel/eka"  # its bld.inf exports the kernel's headers
# Other folders whose files a board's bld.inf may name.
MORE_FOLDERS = ("symbian/kernelhwsrv/halservices/hal", "symbian/kernelhwsrv/userlibandfileserver",
                "symbian/kernelhwsrv/kerneltest/e32test", "symbian/kernelhwsrv/kerneltest/e32utils/group",
                "symbian/kernelhwsrv/kerneltest/e32utils/setcap", "symbian/kernelhwsrv/kerneltest/f32test",
                "symbian/kernelhwsrv/bsptemplate/asspandvariant/template_variant/specific")
# The bld.inf files in them whose headers are exported too.
MORE_EXPORTS = ("symbian/kernelhwsrv/halservices/hal/bld.inf",
                "symbian/kernelhwsrv/userlibandfileserver/domainmgr/group/bld.inf",
                "symbian/kernelhwsrv/userlibandfileserver/fileserver/group/bld.inf",
                "symbian/kernelhwsrv/userlibandfileserver/fileserver/sfat32/bld.inf",
                "symbian/kernelhwsrv/kerneltest/f32test/group/bld.inf")

# What the .mmp files test. AARCH64 is ours, as MARM and X86 were for ARM and x86. EPOC32 means a
# real device, not the emulator.
DEFINES = ["AARCH64", "EPOC32"]
# Parts of the system that a product chose; Symbian^3 has them. The first is for files over 2 GB, the
# second tells programs which file changed. Known to the .mmp files and the compiler.
FEATURES = ["SYMBIAN_ENABLE_64_BIT_FILE_SERVER_API", "SYMBIAN_F32_ENHANCED_CHANGE_NOTIFICATION"]
DEFINES += FEATURES

KNOWN_WARNINGS = "symbian/buildtools/sbsv3/known-warnings.txt"

COMMON_FLAGS = [
    "--target=aarch64-none-elf",
    "-mcpu=cortex-a55",  # ADR 0010
    "-ffreestanding",
    "-ferror-limit=0",  # list every error of a file
    "-nostdlibinc",  # never pick up the PC's own headers
    "-mstrict-align",  # unaligned accesses fault (ADR 0024)
    "-O2",
    "-g",
    "-Wall",
    # Symbian's build passed these for x86 with GCC, with __X86__ as the fourth.
    "-D__SYMBIAN32__",
    "-D__EPOC32__",
    "-D__GCC32__",
    "-D__AARCH64__",
    "-D_UNICODE",  # Symbian's TDesC, TLex and _L are the 16-bit ones, except in kernel mode
]
# Kernel code leaves the floating-point registers alone: they belong to the thread that runs.
KERNEL_FLAGS = ["-mgeneral-regs-only"]
# A leave is a C++ exception, but only in user mode (ADR 0040). The compiler puts addresses that a
# handler needs in .data; -fdata-sections keeps the program's own variables apart from them.
# -fPIE: user code can be anywhere and finds what other DLLs have through a table, so that the
# loader can correct it (ADR 0038). Only in the ROM does the linker take most of that out again.
USER_CXX_FLAGS = ["-fexceptions", "-fdata-sections", "-fPIE"]
# The debug build adds Symbian's assertions and trace records. The code is optimised the
# same way in both, so that a fault shows up in both.
VARIANT_FLAGS = {"release": ["-DNDEBUG"], "debug": ["-D_DEBUG"]}
CXX_FLAGS = [
    "-std=gnu++98",
    "-fms-extensions",
    "-fcheck-new",  # Symbian's operator new may return NULL: then run no constructor (ADR 0030)
    "-fshort-wchar",  # L"..." holds 16-bit characters: _L and _LIT divide its size by 2
    "-fno-exceptions",
    "-fno-rtti",
    "-fno-threadsafe-statics",  # a function's own objects, as Symbian's compiler made them
    "-fno-delete-null-pointer-checks",  # Symbian code asks whether `this` is NULL
    "-fno-strict-aliasing",  # Symbian code reads and writes objects through other types
    "-DGCC4_OR_LATER",  # gcc.h: EXPORT_C sets the visibility; dllexport is for Windows only
    "-fvisibility=hidden",  # so the ROM builder can tell what a DLL exports
    "-Wno-invalid-offsetof",  # Symbian takes offsets in classes with a base class
    "-Wno-unused-private-field",  # spare fields, kept for compatibility
    f"--warning-suppression-mappings={KNOWN_WARNINGS}",
    # A pointer cut to 32 bits, or a 32-bit number made into a pointer (ADR 0013)
    "-Werror=shorten-64-to-32",
    "-Werror=pointer-to-int-cast",
    "-Werror=void-pointer-to-int-cast",
    "-Werror=int-to-pointer-cast",
    "-Werror=int-to-void-pointer-cast",
]
# Where our own C++ files are: every folder of boards. The later -std wins.
OWN_CODE = ("symbian/qemu/",)
# Symbian has no operator delete that takes a size, which C++14 and later would call.
OWN_CXX_FLAGS = ["-std=gnu++17", "-fno-sized-deallocation", "-Wextra", "-Werror"]
PREINCLUDE = "epoc32/include/gcc.h"  # Symbian's header for GCC, included before every C++ file
# Made by genexec.py from the kernel's list of system calls. Symbian's own build ran genexec.pl as
# an "extension makefile", and put the headers here.
EXEC_LIST = "kernel/execs.txt"
EXEC_HEADERS = {"-e": "epoc32/include/platform/exec_enum.h", "-u": "epoc32/include/platform/exec_user.h",
                "-k": "epoc32/include/platform/kernel/exec_kernel.h"}
# Made by halcfg.py from the settings in a board's folder hal/, for its hal.dll. Symbian's own build
# ran halcfg.pl, and put the two files here.
HAL_HEADER = "symbian/kernelhwsrv/halservices/hal/inc/hal_data.h"
HAL_SOURCES = {"values.hda": ("epoc32/build/generatedcpp/hal/_{}_values.cpp", ""),
               "config.hcf": ("epoc32/build/generatedcpp/hal/_{}_config.cpp", "-x")}
LIBRARY_TYPES = ("klib", "lib")
# Programs that run in the ROM, with the library that holds the entry point. Symbian's build
# added it by itself too, except for the kernel, whose .mmp file names one with FIRSTLIB.
ROM_TYPES = {"exexp": "", "var": "evar.lib", "kext": "eext.lib", "ldd": "edev.lib", "pdd": "edev.lib",
             "kdll": "ekll.lib", "exe": "eexe.lib", "dll": "edll.lib", "fsy": "edll.lib", "textnotifier2": "edll.lib",
             "boot": ""}  # ours: the bootstrap, which Symbian built with a makefile
DLL_STUBS = "edllstub.lib"  # Dll::Tls() and the like. Symbian's build linked it to every DLL too
USER_TYPES = ("lib", "exe", "dll", "fsy", "textnotifier2")  # code that runs in user mode, as does the file server (below)
ROM_BUILDER = tuple(f"symbian/buildtools/rom/{name}.py" for name in ("rombuild", "programs", "elf2e32", "romformat"))
STANDALONE = "standalone"  # ours: a program that runs without the full kernel and a ROM
TARGET_TYPES = (*LIBRARY_TYPES, STANDALONE, *ROM_TYPES)
RULES = {".cpp": "cxx", ".s": "as"}  # by lower-case extension


@dataclass
class Plan:
    """Everything the Ninja file says. Paths are relative to the repo root."""

    out: str  # e.g. "out/virt"
    variant: str = "release"  # a key of VARIANT_FLAGS
    script: str = ""  # the board's linker script
    libs: list[symbuild.ExactMmp] = field(default_factory=list)  # and programs
    exports: dict[str, str] = field(default_factory=dict)  # epoc32 path -> source file
    execs: str = ""  # the list of system calls, if the kernel has one
    hal: dict[str, tuple[str, str]] = field(default_factory=dict)  # settings -> epoc32 path, option
    roms: list[str] = field(default_factory=list)  # .oby files
    rom_parts: list[str] = field(default_factory=list)  # the other files beside them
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


def make_plan(root: Path, board: str, out: str, defines: list[str], kernel: str = KERNEL,
              variant: str = "release") -> Plan:
    index = index_files(root, [kernel, board, *(folder for folder in MORE_FOLDERS if (root / folder).is_dir())])
    read_bld_inf(root, f"{kernel}/bld.inf", index, defines)
    for inf in MORE_EXPORTS:
        if (root / inf).is_file():
            read_bld_inf(root, inf, index, defines)
    hal: dict[str, tuple[str, str]] = {}
    if index.exact.get(f"{board}/hal/values.hda"):
        for name, (path, option) in HAL_SOURCES.items():
            hal[f"{board}/hal/{name}"] = made = (path.format(PurePosixPath(board).name), option)
            index.add(made[0], made[0])  # so that an .mmp can name it
    mmps = read_bld_inf(root, f"{board}/bld.inf", index, defines).mmps
    if not mmps:
        raise BuildFileError(f"{board}/bld.inf: lists no .mmp files")

    plan = Plan(out, variant, f"{board}/{PurePosixPath(board).name}.ld")
    plan.hal = hal
    for path, source in index.exact.items():
        if path.startswith("epoc32/") and path != source:
            if len(index.folded[path.lower()]) > 1:  # they would overwrite each other on Windows
                raise BuildFileError(f"exports differ only in letter case: {index.folded[path.lower()]}")
            plan.exports[path] = source
    if index.exact.get(f"{kernel}/{EXEC_LIST}"):
        plan.execs = f"{kernel}/{EXEC_LIST}"
    exported_folders = {str(parent) for path in plan.exports for parent in PurePosixPath(path).parents}

    # The board's folder comes first, so <variant.mmh> is the board's own.
    # Symbian also looked beside the bld.inf that names an .mmp file; here that is another one.
    folders = [board, *symbuild.FALLBACK_SYSTEMINCLUDE, *(str(PurePosixPath(inf).parent) for inf in MORE_EXPORTS)]
    for path in mmps:
        mmp = symbuild.read_mmp_exact(root, path, index, defines, folders)
        if mmp.targettype not in TARGET_TYPES:
            raise BuildFileError(f"{path}: unsupported TARGETTYPE {mmp.targettype}")
        if mmp.target.lower() in (lib.target.lower() for lib in plan.libs):
            raise BuildFileError(f"{path}: another .mmp already makes {mmp.target}")
        # The name of the .mmp file names the folder for its objects.
        if twin := next((lib.path for lib in plan.libs if PurePosixPath(lib.path).stem == PurePosixPath(path).stem), None):
            raise BuildFileError(f"{path}: {twin} has the same name")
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

    for name in sorted(path.name for path in (root / board / "rom").glob("*") if path.is_file()):
        (plan.roms if name.endswith(".oby") else plan.rom_parts).append(f"{board}/rom/{name}")
    made = {lib.target for lib in plan.libs if lib.targettype in LIBRARY_TYPES}
    for mmp in plan.libs:
        if mmp.targettype == "exexp" and not mmp.first_library:
            mmp.targettype = "exe"  # a program with exports. The kernel names its own first library
        mmp.first_library = mmp.first_library or ROM_TYPES.get(mmp.targettype, "")
        if mmp.first_library and mmp.first_library not in made:
            raise BuildFileError(f"{mmp.path}: no .mmp makes {mmp.first_library}")
        if mmp.first_library == "edll.lib" and DLL_STUBS in made:
            mmp.libraries.append(DLL_STUBS)
        if mmp.targettype in LIBRARY_TYPES and mmp.libraries:
            raise BuildFileError(f"{mmp.path}: a library cannot have a STATICLIBRARY")
        if mmp.targettype in LIBRARY_TYPES and mmp.linker_options:
            raise BuildFileError(f"{mmp.path}: a library cannot have a LINKEROPTION")
        for library in mmp.libraries:
            if library not in made:
                raise BuildFileError(f"{mmp.path}: no .mmp makes {library}")
        if mmp.targettype == STANDALONE and not (root / plan.script).is_file():
            raise BuildFileError(f"{mmp.path}: no linker script {plan.script}")
    return plan


def def_file(root: Path, mmp: symbuild.ExactMmp) -> str:
    """The file that numbers a DLL's functions, or "" if it has none. For the compilers with
    the common ABI, Symbian adds a u to the name, unless the .mmp says NOSTRICTDEF, and puts
    EABI in the place of ~. A DLL whose name has its version has it in this name too."""
    values = mmp.image.get("DEFFILE") or [f"{PurePosixPath(mmp.target).stem}.def"]
    path = PurePosixPath(values[0].replace("\\", "/"))
    folder = "../eabi" if str(path.parent) == "." else str(path.parent).replace("~", "eabi")
    version = re.search(r"\{\w+}(?=\.\w+$)", mmp.target)
    stem = path.stem if version is None or version[0] in path.stem else path.stem + version[0]
    for letter in ("", "u") if "NOSTRICTDEF" in mmp.image else ("u",):
        found = symbuild.join(str(PurePosixPath(mmp.path).parent), f"{folder}/{stem}{letter}{path.suffix}")
        if (root / found).is_file():
            return found
    return ""


def programs_json(root: Path, plan: Plan) -> str:
    """What the ROM builder needs to know about each program, by the name of its file."""
    programs = {}
    for mmp in plan.libs:
        if mmp.targettype in ROM_TYPES:
            facts = {key.lower(): values for key, values in mmp.image.items()
                     if key not in ("DEFFILE", "NOSTRICTDEF")}
            programs[mmp.target] = {"type": mmp.targettype, "libraries": mmp.imports,
                                    "def": def_file(root, mmp), **facts}
    return json.dumps(programs, indent=1) + "\n"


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
    common = COMMON_FLAGS + [f"-D{name}" for name in FEATURES] + VARIANT_FLAGS[plan.variant]

    def built(folder: str) -> str:
        return f"{out}/{folder}" if folder.startswith("epoc32/") else folder

    lines = [
        "# Written by symbian/buildtools/sbsv3/generate.py. Do not edit; run it again. Run Ninja from the repo root.",
        "ninja_required_version = 1.11",
        f"builddir = {esc(out)}",
        "",
        "rule export",
        f"  command = {command(tools['python'], 'symbian/buildtools/sbsv3/generate.py', '--copy-exports')} $in",
        "  description = EXPORT headers",
        "  restat = 1",
        "rule genexec",
        f"  command = {command(tools['python'], 'symbian/buildtools/sbsv3/genexec.py')} -i $in "
        + " ".join(f"{option} {out}/{path}" for option, path in EXEC_HEADERS.items()),
        "  description = GENEXEC $in",
        "  restat = 1",
        "rule halcfg",
        f"  command = {command(tools['python'], 'symbian/buildtools/sbsv3/halcfg.py')} $option {HAL_HEADER} $in $out",
        "  description = HALCFG $in",
        "rule cxx",
        f"  command = {command(tools['clang'], *common, *CXX_FLAGS, '-include', f'{out}/{PREINCLUDE}')}"
        " $flags -MMD -MF $out.d -c $in -o $out",
        "  description = CXX $in",
        "  depfile = $out.d",
        "  deps = gcc",
        "rule as",
        f"  command = {command(tools['clang'], *common)} $flags -MMD -MF $out.d -c $in -o $out",
        "  description = AS $in",
        "  depfile = $out.d",
        "  deps = gcc",
        "rule ar",
        f"  command = {command(tools['llvm-ar'], 'rcsD')} $out $in",
        "  description = AR $out",
        "rule ld",
        f"  command = {command(tools['ld-lld'], '--fatal-warnings', '-T', plan.script)}"
        " $options -o $out $in --whole-archive $libs",
        "  description = LINK $out",
        "rule join",
        f"  command = {command(tools['ld-lld'], '--fatal-warnings', '-r')}"
        " -o $out $in --whole-archive $first --no-whole-archive $libs",
        "  description = JOIN $out",
        "rule rom",
        f"  command = {command(tools['python'], ROM_BUILDER[0], '--linker', tools['ld-lld'], '--programs', out)}"
        " $in -o $out",
        "  description = ROM $out",
        "",
        "# Exported headers",
        "build " + " $\n    ".join(esc(f"{out}/{path}") for path in plan.exports)
        + f": export {esc(out)}/exports.txt | $\n    "
        + " $\n    ".join(dict.fromkeys(esc(source) for source in plan.exports.values())),
    ]
    generated = [esc(f"{out}/{path}") for path in EXEC_HEADERS.values()] if plan.execs else []
    if generated:
        lines.append(f"build {' '.join(generated)}: genexec {esc(plan.execs)} | symbian/buildtools/sbsv3/genexec.py")
    lines += [f"build {esc(built(path))}: halcfg {esc(source)} | {HAL_HEADER} symbian/buildtools/sbsv3/halcfg.py "
              f"{' '.join(esc(other) for other in plan.hal if other != source)}\n  option = {option}"
              for source, (path, option) in plan.hal.items()]
    lines.append("build headers: phony "
                 + " $\n    ".join([*(esc(f"{out}/{path}") for path in plan.exports), *generated]))
    ready: list[str] = []
    for lib in plan.libs:
        name = PurePosixPath(lib.path).stem
        flags = [] if lib.targettype in USER_TYPES else list(KERNEL_FLAGS)
        flags += [f"-D{macro}" for macro in lib.macros]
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
            needs = f" | {KNOWN_WARNINGS}" if rule == "cxx" else ""
            extra = [*(OWN_CXX_FLAGS if source.startswith(OWN_CODE) else []), *lib.options] if rule == "cxx" else []
            if rule == "cxx" and lib.targettype in USER_TYPES:
                extra = [*USER_CXX_FLAGS, *extra]
            own = f" {command(*extra)}" if extra else ""
            lines += [f"build {esc(obj)}: {rule} {esc(built(source))}{needs} || headers", f"  flags = ${name}_flags" + own]
        target = esc(f"{out}/{lib.target}")
        if lib.targettype in ROM_TYPES:
            first = esc(f"{out}/{lib.first_library}") if lib.first_library else ""
            libraries = " ".join(esc(f"{out}/{library}") for library in lib.libraries)
            lines += [f"build {target}: join " + " $\n    ".join(objects) + f" | {first} {libraries}".rstrip(" |"),
                      f"  first = {first}", f"  libs = {libraries}"]
        elif lib.targettype in LIBRARY_TYPES:
            lines.append(f"build {target}: ar " + " $\n    ".join(objects))
        else:
            libraries = " ".join(esc(f"{out}/{library}") for library in lib.libraries)
            lines += [f"build {target}: ld " + " $\n    ".join(objects) + f" | {esc(plan.script)} {libraries}".rstrip(),
                      f"  libs = {libraries}"]
            if lib.linker_options:
                lines.append(f"  options = {command(*lib.linker_options)}")
    roms = [esc(f"{out}/rom/{PurePosixPath(path).stem}.elf") for path in plan.roms]
    if roms:
        programs = [esc(f"{out}/{lib.target}") for lib in plan.libs if lib.targettype in ROM_TYPES]
        lines += ["", "# ROMs"]
        lines += [f"build {rom}: rom {esc(path)} | {esc(out)}/programs.json "
                  + " $\n    ".join([*ROM_BUILDER, *map(esc, plan.rom_parts), *programs])
                  for rom, path in zip(roms, plan.roms)]
    lines += [
        "",
        "# Every object whose source exists",
        " ".join(["build ready: phony", *ready]),
        "build all: phony " + " ".join([*(esc(f"{out}/{lib.target}") for lib in plan.libs), *roms]),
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
    if plan.execs:  # nothing to copy, but epoc32/ may keep them
        exports += "".join(f"\t{plan.out}/{path}\n" for path in EXEC_HEADERS.values())
    exports += "".join(f"\t{plan.out}/{path}\n" for path, _ in plan.hal.values())
    write_if_changed(out / "exports.txt", exports)
    write_if_changed(out / "programs.json", programs_json(root, plan))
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
        if not source:
            continue  # another rule makes it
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
    parser.add_argument("--board", default="symbian/qemu/baseport/virt", help="folder with bld.inf and variant.mmh")
    parser.add_argument("--allow-missing", action="store_true",
                        help="go on when sources or include folders are missing")
    parser.add_argument("--debug", action="store_true", help="write the debug build")
    parser.add_argument("--copy-exports", type=Path, metavar="LIST", help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if args.copy_exports:
            copy_exports(REPO, args.copy_exports)
            return 0
        board = symbuild.norm(args.board)
        out = f"out/{PurePosixPath(board).name}" + ("-debug" if args.debug else "")
        plan = make_plan(REPO, board, out, DEFINES, variant="debug" if args.debug else "release")
        for title, items in (("Missing source files", plan.missing_sources),
                             ("Missing include folders", plan.missing_folders)):
            if items:
                print(f"{title}:")
                for item in items:
                    print(f"  {item}")
        if (plan.missing_sources or plan.missing_folders) and not args.allow_missing:
            raise BuildFileError("files are missing; --allow-missing goes on without them")
        path = write_plan(REPO, plan, find_tools(["clang", "llvm-ar", "ld-lld"]))
    except BuildFileError as err:
        sys.stdout.flush()  # keep the list of missing files above the error
        print(f"FAIL: {err}", file=sys.stderr)
        return 1
    sources = sum(len(lib.sources) for lib in plan.libs)
    print(f"Wrote {path.relative_to(REPO).as_posix()}: {len(plan.libs)} targets, "
          f"{sources} sources, {len(plan.exports)} exported headers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
