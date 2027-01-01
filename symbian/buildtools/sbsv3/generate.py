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
import zipfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "import"))

import component  # noqa: E402
import symbuild  # noqa: E402
from symbuild import BuildFileError  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
KERNEL = "symbian/kernelhwsrv/kernel/eka"  # its bld.inf exports the kernel's headers
COMPONENTS = "symbian/components.txt"  # the other packages, each with its bld.inf (ADR 0044)
# Other folders whose files a board's bld.inf may name.
MORE_FOLDERS = ("symbian/qemu/graphics", "symbian/qemu/ostesttools", "symbian/qemu/headers", "symbian/qemu/mmaudio",
                "symbian/qemu/apps", "symbian/qemu/stubs", "symbian/kernelhwsrv/halservices/hal",
                "symbian/kernelhwsrv/userlibandfileserver",
                "symbian/kernelhwsrv/kerneltest/e32test", "symbian/kernelhwsrv/kerneltest/e32utils/group",
                "symbian/kernelhwsrv/kerneltest/e32utils/setcap", "symbian/kernelhwsrv/kerneltest/f32test",
                "symbian/kernelhwsrv/bsptemplate/asspandvariant/template_variant/specific")
# The bld.inf files in them whose headers are exported too.
MORE_EXPORTS = ("symbian/qemu/ostesttools/bld.inf", "symbian/qemu/headers/bld.inf",
                "symbian/kernelhwsrv/halservices/hal/bld.inf",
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

# The features of the other packages, from Symbian^3's own list: Symbian_OS_tb102sf.hrh in the package
# deviceplatformrelease. Left out until something needs them: SYMBIAN_BAFL_SYSUTIL,
# SYMBIAN_BUILD_GCE (drawing with OpenWF, ADR 0047), SYMBIAN_UNIVERSAL_INSTALL_FRAMEWORK (installing
# apps), SYMBIAN_CENTREP_SUPPORT_MULTIROFS (several ROMs), SYMBIAN_DISTINCT_LOCALE_MODEL.
PORTED_FEATURES = [
    "EKA2", "__SECURE_DATA__",  # a program starts in its private folder, as programs may not read \sys
    "SYMBIAN_ENABLE_SPLIT_HEADERS", "SYMBIAN_SYSTEM_STATE_MANAGEMENT", "SYMBIAN_SECURE_ECOM", "SYMBIAN_FEATURE_MANAGER",
    "SYMBIAN_CENREPNOTIFIERHANDLER", "SYMBIAN_FONT_METRICS_V2", "SYMBIAN_SUPPORT_LINKED_FONTS", "__UI_FRAMEWORKS_V2__",
    "SYMBIAN_REMOVE_UI_FRAMEWORKS_V1", "SYMBIAN_HIDE_UI_FRAMEWORKS_V1", "SYMBIAN_UIKON_UNIFICATION",
    "SYMBIAN_ALARM_REPEAT_EXTENSIONS", "SYMBIAN_SKIPPED_CALENDAR_ALARMS", "SYMBIAN_SSM_FLEXIBLE_MERGE",
    "SYMBIAN_SSM_GRACEFUL_SHUTDOWN", "SYMBIAN_REMOVE_TRIVIAL_ENCRYPTION", "SYMBIAN_ROM_STATIC_PLUGIN_INFORMATION", "SYMBIAN_PKCS12",
    "SYMBIAN_CAF_V2",  # content that may be protected; the sound headers ask for it
    "SYMBIAN_EGLHEADERS_API_VERSION_1_4",
]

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
# The features of the other packages change some of their headers, so our programs know them too.
OWN_CXX_FLAGS = ["-std=gnu++17", "-fno-sized-deallocation", *(f"-D{name}" for name in PORTED_FEATURES if name != "EKA2"),
                 "-Wextra", "-Werror", "-Wno-overloaded-virtual", "-Wno-comment",  # these: Symbian's headers
                 "-Wno-deprecated-copy-with-user-provided-copy"]
# Symbian's packages outside the kernel's have thousands of harmless warnings, and keep addresses in
# TInt. The memory map makes that safe if the way back to a pointer widens the number with its sign
# (ADR 0046): so only that way back is an error.
PORTED = re.compile(r"symbian/(?!kernelhwsrv/|qemu/)")
PORTED_FLAGS = [*(f"-D{name}" for name in PORTED_FEATURES), "-Wno-everything", "-Werror=int-to-pointer-cast", "-Werror=int-to-void-pointer-cast",
                "-Wuninitialized", "-Wreturn-type", "-Wformat"]
C_FLAGS = ["-x", "c", "-std=gnu99", "-fshort-wchar", "-fno-delete-null-pointer-checks", "-fno-strict-aliasing", "-DGCC4_OR_LATER",
           "-fvisibility=hidden"]
# Symbian's list of what a phone can do. Its build included the list before every file, and so does
# ours for the ported packages.
FEATURE_HEADER = "epoc32/include/bldvariant.hrh"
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
             "plugin": "edll.lib",  # found and loaded by ECom, Symbian's server of plug-ins
             "boot": ""}  # ours: the bootstrap, which Symbian built with a makefile
DLL_STUBS = "edllstub.lib"  # Dll::Tls() and the like. Symbian's build linked it to every DLL too
USER_TYPES = ("lib", "exe", "dll", "fsy", "textnotifier2", "plugin")  # code that runs in user mode, as does the file server (below)
ROM_BUILDER = tuple(f"symbian/buildtools/rom/{name}.py" for name in ("rombuild", "programs", "elf2e32", "romformat"))
STANDALONE = "standalone"  # ours: a program that runs without the full kernel and a ROM
TARGET_TYPES = (*LIBRARY_TYPES, STANDALONE, *ROM_TYPES)
# Files for a program that Symbian's build made with an extension makefile: where below z/, our tool
# in RESOURCE_TOOLS, and its source.
MADE_DATA = {"charconv.dll": [("resource/charconv/basic.snm", "snm.py", "symbian/textandloc/charconvfw/charconv_fw/tools/basic.txt")],
             "featmgrserver.exe": [("private/10205054/features.dat", "features.py",
                                    "symbian/deviceplatformrelease/foundation_system/sf_config/config/inc/s60_features.xml")]}
RULES = {".cpp": "cxx", ".s": "as", ".c": "cc"}  # by lower-case extension
RESOURCE_TOOLS = "symbian/buildtools/resources"
# A bld.inf can also export into Symbian's own tree. Those files go here, so nothing writes there.
TREE_EXPORTS = "epoc32/tree"
INCLUDES = "includes.json"  # what each file includes, kept from one run to the next
SPELLINGS = "spellings.json"  # headers whose names are written with other capital letters
# S60's own drawings and pictures. An icon list names them; the first place that has one wins.
ICON_PLACES = [f"symbian/uiresources/uigraphics/{name}.zip" for name in
               ("Icons/data/Icons", "Icons/data/A_H", "Bitmaps2/data/Bitmaps2", "Bitmaps2/data/A_H")]
# S60's own compiler of themes, which runs on this PC, and where a theme goes on the device
STRING_TABLES = "epoc32/stringtables"  # where the C++ of string tables is made
SKIN_SOURCES, SKIN_COMPILER = "symbian/uiresources/skins/AknSkins", "tools/AknSkinDescCompiler_NR.exe"
SKIN_FOLDERS = ("private/10207114/import", "resource/skins")
SKIN_FLAGS = ["-std=gnu++98", "-O1", "-w", "-static", "-DRD_ENHANCED_SKINNING", "-DRD_SCALABLE_UI", "-D__SERIES60_52__"]
# Where a resource or picture file goes if its .mmp file does not say. Symbian's build did the same.
PLUGIN_RESOURCES, RESOURCES = "resource/plugins", "resource/apps"


@dataclass
class Plan:
    """Everything the Ninja file says. Paths are relative to the repo root."""

    out: str  # e.g. "out/virt"
    variant: str = "release"  # a key of VARIANT_FLAGS
    script: str = ""  # the board's linker script
    libs: list[symbuild.ExactMmp] = field(default_factory=list)  # and programs
    names: dict[str, str] = field(default_factory=dict)  # .mmp file -> the folder for its objects
    exports: dict[str, str] = field(default_factory=dict)  # epoc32 path -> source file
    icons: list[symbuild.Icons] = field(default_factory=list)
    skins: list[symbuild.Skin] = field(default_factory=list)
    skin_sources: list[str] = field(default_factory=list)  # of the compiler of themes, and its headers
    execs: str = ""  # the list of system calls, if the kernel has one
    hal: dict[str, tuple[str, str]] = field(default_factory=dict)  # settings -> epoc32 path, option
    roms: list[str] = field(default_factory=list)  # .oby files
    rom_parts: list[str] = field(default_factory=list)  # the other files beside them
    spellings: dict[str, str] = field(default_factory=dict)  # a header as a source writes it -> as it is
    missing_sources: list[str] = field(default_factory=list)
    missing_folders: list[str] = field(default_factory=list)


# --- Reading -------------------------------------------------------------------------
def index_files(root: Path, tops: list[str], components: list[component.Component] | None = None) -> symbuild.FileIndex:
    """The files below these folders, and those of components without their tests and documents: a
    component whose tests are built names their folder too."""
    index = symbuild.FileIndex()
    parts = {part.path: part for part in components or []}
    for top in [*tops, *parts]:
        if not (root / top).is_dir():
            raise BuildFileError(f"{top}: no such folder")
        for folder, dirs, names in os.walk(root / top):
            dirs.sort()
            if part := parts.get(top):
                dirs[:] = [] if part.flat else [name for name in dirs if not component.LEFT_OUT.fullmatch(name)]
            for name in sorted(names):
                rel = Path(folder, name).relative_to(root).as_posix()
                index.add(rel, rel)
    return index


def read_bld_inf(root: Path, inf: str, index: symbuild.FileIndex, defines: list[str],
                 partial: bool = False) -> symbuild.Exports:
    """Read a bld.inf, adding its exports to the index. A line that names nothing is an error."""
    if symbuild.find_real(index, inf) is None:
        raise BuildFileError(f"{inf}: not found")
    exact = symbuild.Conditions(frozenset(defines), frozenset(), undefined_re="")
    exports = symbuild.Exports()
    symbuild.parse_bld_inf(root, inf, index, exports, set(), cond=exact)
    if partial:  # a component came without its tests and documents (ADR 0044)
        return exports
    if exports.skipped:
        raise BuildFileError(f"cannot export: {exports.skipped[0]}")
    if exports.absent_mmps:
        raise BuildFileError(f"{inf}: {exports.absent_mmps[0]} not found")
    return exports


def make_plan(root: Path, board: str, out: str, defines: list[str], kernel: str = KERNEL,
              variant: str = "release") -> Plan:
    listed = root / COMPONENTS
    components = component.read_list(listed.read_text(encoding="utf-8")) if listed.is_file() else []
    index = index_files(root, [kernel, board, *(folder for folder in MORE_FOLDERS if (root / folder).is_dir())], components)
    read_bld_inf(root, f"{kernel}/bld.inf", index, defines)
    for inf in MORE_EXPORTS:
        if (root / inf).is_file():
            read_bld_inf(root, inf, index, defines)
    icons: list[symbuild.Icons] = []
    skins: list[symbuild.Skin] = []
    features: dict[str, symbuild.Macro] = {}
    if header := symbuild.find_real(index, FEATURE_HEADER):
        symbuild.preprocess(root, header, index, features, ["epoc32/include"], FEATURE_HEADER)
    for part in components:
        if part.inf:
            found = read_bld_inf(root, f"{part.path}/{part.inf}", index, [*defines, "SBSV2", *PORTED_FEATURES, *features], partial=True)
            icons += found.icons
            skins += [skin for skin in found.skins if symbuild.find_real(index, f"{skin.folder}/{skin.text}")]  # not one in a .zip
    for archive in (path for path in ICON_PLACES if "Bitmaps" in path and (root / path).is_file()):
        for name in zipfile.ZipFile(root / archive).namelist():  # an .mmp file can name them
            index.add(f"epoc32/s60/bitmaps/{name}", f"{archive}/{name}")
    hal: dict[str, tuple[str, str]] = {}
    if index.exact.get(f"{board}/hal/values.hda"):
        for name, (path, option) in HAL_SOURCES.items():
            hal[f"{board}/hal/{name}"] = made = (path.format(PurePosixPath(board).name), option)
            index.add(made[0], made[0])  # so that an .mmp can name it
    listed_here = read_bld_inf(root, f"{board}/bld.inf", index, defines)
    mmps = listed_here.mmps
    icons += listed_here.icons
    if not mmps:
        raise BuildFileError(f"{board}/bld.inf: lists no .mmp files")

    plan = Plan(out, variant, f"{board}/{PurePosixPath(board).name}.ld")
    plan.hal = hal
    plan.icons = list({item.target: item for item in icons}.values())  # one bld.inf may include another
    plan.skins = skins
    plan.skin_sources = [path for path in index.exact if path.startswith((f"{SKIN_SOURCES}/sdcsrc/", f"{SKIN_SOURCES}/sdcinc/"))] if skins else []
    for path, source in index.exact.items():
        if path.startswith("epoc32/include/") and path != source:
            if len(index.folded[path.lower()]) > 1:  # they would overwrite each other on Windows
                raise BuildFileError(f"exports differ only in letter case: {index.folded[path.lower()]}")
            plan.exports[path] = source
        elif path != source and not (root / path).exists() and PORTED.match(source) and not path.startswith("epoc32/"):
            plan.exports[f"{TREE_EXPORTS}/{path}"] = source
    if index.exact.get(f"{kernel}/{EXEC_LIST}"):
        plan.execs = f"{kernel}/{EXEC_LIST}"
    exported_folders = {str(parent) for path in plan.exports for parent in PurePosixPath(path).parents}
    # An .mmp file may say ../Inc for the folder ../inc.
    spelled = {parent for path in {path.rpartition("/")[0] for path in index.exact} for parent in (path, *map(str, PurePosixPath(path).parents))}
    any_case = {folder.lower(): folder for folder in sorted(spelled)}

    # The board's folder comes first, so <variant.mmh> is the board's own.
    # Symbian also looked beside the bld.inf that names an .mmp file; here that is another one.
    folders = [board, *symbuild.FALLBACK_SYSTEMINCLUDE, *(str(PurePosixPath(inf).parent) for inf in MORE_EXPORTS)]
    for path in mmps:
        ported = PORTED.match(path)
        mmp = symbuild.read_mmp_exact(root, path, index, defines + (PORTED_FEATURES if ported else []), folders,
                                      features if ported else None)
        if mmp.targettype not in TARGET_TYPES:
            raise BuildFileError(f"{path}: unsupported TARGETTYPE {mmp.targettype}")
        if mmp.target.lower() in (lib.target.lower() for lib in plan.libs):
            raise BuildFileError(f"{path}: another .mmp already makes {mmp.target}")
        for item in [*mmp.resources, *mmp.pictures]:
            item.folder = item.folder or (PLUGIN_RESOURCES if mmp.targettype == "plugin" else RESOURCES)
        mmp.sources += [f"{STRING_TABLES}/{table.name}.cpp" for table in mmp.tables]
        if not mmp.sources:
            raise BuildFileError(f"{path}: no SOURCE files")
        for source in mmp.sources:
            if PurePosixPath(source).suffix.lower() not in RULES:
                raise BuildFileError(f"{path}: no rule to compile {source}")
        plan.libs.append(mmp)
        for folders_of in (mmp.user, mmp.system):
            folders_of[:] = [folder if folder in spelled else any_case.get(folder.lower(), folder) for folder in folders_of]
            folders_of[:] = [name for folder in folders_of for name in (folder, f"{TREE_EXPORTS}/{folder}")
                             if name == folder or name in exported_folders]
        plan.missing_sources += [s for s in mmp.absent if s not in plan.missing_sources]
        for folder in mmp.user + mmp.system:
            exists = folder in exported_folders if folder.startswith("epoc32/") else (root / folder).is_dir()
            if not exists and folder not in plan.missing_folders and not PORTED.match(path):  # as for `partial`
                plan.missing_folders.append(folder)

    for lib in plan.libs:
        for resource in lib.resources:
            resource.needs = made_headers_in(root, resource.source, index)

    for name in sorted(path.name for path in (root / board / "rom").glob("*") if path.is_file()):
        (plan.roms if name.endswith(".oby") else plan.rom_parts).append(f"{board}/rom/{name}")
    names: set[str] = set()
    for mmp in plan.libs:
        # The .mmp file names the folder for its objects, or its program does, or both.
        stem, target = PurePosixPath(mmp.path).stem, PurePosixPath(mmp.target).stem
        name = next(name for name in (stem, target, f"{stem}-{target}") if name.lower() not in names)
        names.add(name.lower())
        plan.names[mmp.path] = name
    made = {lib.target for lib in plan.libs if lib.targettype in LIBRARY_TYPES}
    for mmp in plan.libs:
        if mmp.targettype == "exexp" and not mmp.first_library:
            mmp.targettype = "exe"  # a program with exports. The kernel names its own first library
        if variant == "debug":
            mmp.imports += [name for name in mmp.debug_imports if name not in mmp.imports]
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
    plan.spellings = spellings(root, index, [*made_headers(plan), *EXEC_HEADERS.values()], root / plan.out / INCLUDES)
    return plan


def made_headers_in(root: Path, source: str, index: symbuild.FileIndex) -> list[str]:
    """The .rsg and .mbg files that a resource file includes, itself or through another file. Ninja
    must know them before it reads the file for the first time."""
    found: dict[str, None] = {}
    todo, seen = [source], {source}
    while todo:
        text = symbuild.read_text(root / todo.pop()) or ""
        for name in re.findall(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]', text, re.M):
            name = PurePosixPath(name.replace("\\", "/")).name.lower()
            if name.endswith((".rsg", ".mbg")):
                found[name] = None  # Symbian wrote some by hand, such as eikon.rsg, which includes others
            for path in index.by_name(name):
                if path not in seen:
                    seen.add(path)
                    todo.append(path)
    return list(found)


OLD_LISTS = {"bmarm", "bwins", "bwinscw", "bx86"}


def spelled(root: Path, path: str) -> str:
    """The path of a file in the letter case that it has, or "" if it is not there. Windows finds
    EABI/AVKONU.def as eabi/AVKONu.def too, Linux does not."""
    found: list[str] = []
    for part in PurePosixPath(path).parts:
        try:
            names = os.listdir(root.joinpath(*found))
        except OSError:
            return ""
        name = part if part in names else next((name for name in sorted(names) if name.lower() == part.lower()), "")
        if not name:
            return ""
        found.append(name)
    return "/".join(found) if root.joinpath(*found).is_file() else ""


def def_file(root: Path, mmp: symbuild.ExactMmp, exports: dict[str, str]) -> str:
    """The file that numbers a DLL's functions, or "" if it has none. For the compilers with
    the common ABI, Symbian adds a u to the name, unless the .mmp says NOSTRICTDEF, and puts
    EABI in the place of ~. A DLL whose name has its version has it in this name too. The file
    can be one that a package exports. Lists for Symbian's compilers before that ABI do not count."""
    values = mmp.image.get("DEFFILE") or [f"{PurePosixPath(mmp.target).stem}.def"]
    path = PurePosixPath(values[0].replace("\\", "/"))
    folder = "../eabi" if str(path.parent) == "." else str(path.parent).replace("~", "eabi")
    version = re.search(r"\{\w+}(?=\.\w+$)", mmp.target)
    stem = path.stem if version is None or version[0] in path.stem else path.stem + version[0]
    for letter in ("", "u") if "NOSTRICTDEF" in mmp.image else ("u",):
        name = f"{folder}/{stem}{letter}{path.suffix}"
        found = exports.get(name[1:], "") if name.startswith("/") else symbuild.join(str(PurePosixPath(mmp.path).parent), name)
        if (found := spelled(root, found)) and PurePosixPath(found).parent.name.lower() not in OLD_LISTS:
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
                                    "def": def_file(root, mmp, plan.exports), "resources": made_files([mmp]), **facts}
    return json.dumps(programs, indent=1) + "\n"


# --- Writing -------------------------------------------------------------------------
def esc(path: str) -> str:
    """Escape a path for a Ninja build line."""
    return path.replace("$", "$$").replace(" ", "$ ").replace(":", "$:")


def command(*words: str | Path) -> str:
    """Quote words for the host's command line, and for Ninja."""
    text = subprocess.list2cmdline(map(str, words)) if os.name == "nt" else shlex.join(map(str, words))
    return text.replace("$", "$$")


def made_headers(plan: Plan) -> list[str]:
    """The .rsg and .mbg files that a build makes, and the headers of string tables, as epoc32 paths."""
    names = [f"{resource.target}.rsg" for lib in plan.libs for resource in lib.resources if resource.header]
    names += [f"{PurePosixPath(item.target).stem}.mbg" for lib in plan.libs for item in lib.pictures if item.header]
    names += [icons.header for icons in plan.icons if icons.header]
    names += [f"{table.name}.h" for lib in plan.libs for table in lib.tables]
    return [f"epoc32/include/{name.lower()}" for name in dict.fromkeys(names)]


def made_files(mmps: list[ExactMmp]) -> list[str]:
    """The .rsc and .mbm files, below z/ in the build's folder."""
    names = [f"{resource.folder}/{resource.target.lower()}.rsc" for mmp in mmps for resource in mmp.resources if resource.file]
    names += [f"{item.folder}/{PurePosixPath(item.target).stem.lower()}.mbm" for mmp in mmps for item in mmp.pictures]
    names += [path for mmp in mmps for path, _, _ in MADE_DATA.get(mmp.target, [])]
    return list(dict.fromkeys(names))


def icon_files(plan: Plan) -> list[str]:
    """The .mif files and the .mbm files beside them, below z/ too."""
    return [*(f"{RESOURCES}/{PurePosixPath(icons.target).stem}{end}" for icons in plan.icons for end in (".mif", ".mbm")),
            *(path for skin in plan.skins for path in skin_files(skin))]


def skin_files(skin: symbuild.Skin) -> list[str]:
    """The files of a theme, below z/: what it is made of, its drawings and its pictures."""
    text, pictures = (f"{folder}/{skin.uid}/{skin.name}" for folder in SKIN_FOLDERS)
    return [f"{text}.skn", f"{pictures}.mif", f"{pictures}.mbm"]


def resource_lines(plan: Plan, built: Callable[[str], str], clang: str | Path) -> list[str]:
    """How the resources and pictures are made. On the device they are in the same folder as in z/ here."""
    lines: list[str] = []
    headers = {PurePosixPath(path).name: path for path in made_headers(plan)}
    tools = " ".join(f"{RESOURCE_TOOLS}/{name}.py" for name in ("rcomp", "mbm"))
    ported_flags = [*(f"-D{name}" for name in PORTED_FEATURES), "-include", f"{plan.out}/{FEATURE_HEADER}"]
    seen: dict[str, str] = {}  # what is made, and from which file
    for lib in plan.libs:
        for path, tool, source in MADE_DATA.get(lib.target, []):
            lines += [f"build {esc(f'{plan.out}/z/{path}')}: data {esc(source)} | {RESOURCE_TOOLS}/{tool}", f"  tool = {tool}"]
            if tool == "features.py":
                lists = [item for item in plan.exports if re.fullmatch(r"epoc32/include/(variant/)?\w+\.hrh", item)]
                lines[-2] += "".join(f" {esc(f'{plan.out}/{item}')}" for item in lists)
                lines += [f"  flags = {command('--clang', clang, '--header', f'{plan.out}/{FEATURE_HEADER}', '--', '-I', f'{plan.out}/epoc32/include')}"]
        flags = [*(["-ivfsoverlay", f"{plan.out}/{SPELLINGS}"] if plan.spellings else []), "-DLANGUAGE_SC", "-DLANGUAGE_sc", *(f"-D{name}" for name in DEFINES),
                 *(ported_flags if PORTED.match(lib.path) else []), *(f"-D{macro}" for macro in lib.macros)]
        for folder in [*lib.user, *lib.system]:
            flags += ["-I", built(folder)]
        for resource in lib.resources:
            outputs = {"--rsc": f"{plan.out}/z/{resource.folder}/{resource.target.lower()}.rsc"} if resource.file else {}
            if resource.header:
                outputs["--rsg"] = f"{plan.out}/{headers[f'{resource.target.lower()}.rsg']}"
            if all(seen.get(path) == resource.source for path in outputs.values()):
                continue  # programs may share a file
            if clash := seen.keys() & set(outputs.values()):
                raise BuildFileError(f"{lib.path}: two resources make {min(clash)}")
            seen |= dict.fromkeys(outputs.values(), resource.source)
            needs = [f"{plan.out}/{headers[name]}" for name in resource.needs if name in headers]
            lines += [f"build {' '.join(map(esc, outputs.values()))}: rcomp {esc(resource.source)} | {tools} "
                      f"{' '.join(map(esc, needs))} || exports",
                      f"  made = {command(*(word for pair in outputs.items() for word in pair))}",
                      f"  depfile = {next(iter(outputs.values()))}.d",
                      f"  flags = {command('-I', str(PurePosixPath(resource.source).parent), *flags)}"]
        for item in lib.pictures:
            stem = PurePosixPath(item.target).stem.lower()
            outputs = {"--mbm": f"{plan.out}/z/{item.folder}/{stem}.mbm"}
            if item.header:
                outputs["--mbg"] = f"{plan.out}/{headers[f'{stem}.mbg']}"
            lines += [f"build {' '.join(map(esc, outputs.values()))}: mbm | {tools} "
                      + " ".join(dict.fromkeys(esc(re.sub(r"(?<=\.zip)/.*", "", path)) for _, path in item.sources)),
                      f"  made = {command(*(word for pair in outputs.items() for word in pair))}",
                      f"  name = {item.target}",
                      f"  pictures = {command(*(f'{depth}:{path}' for depth, path in item.sources))}"]
        for table in lib.tables:
            outputs = {"--cpp": f"{plan.out}/{STRING_TABLES}/{table.name}.cpp", "--header": f"{plan.out}/{headers[f'{table.name}.h']}"}
            if seen.get(outputs["--cpp"]) == table.source:
                continue
            if outputs["--cpp"] in seen:
                raise BuildFileError(f"{lib.path}: two string tables make {outputs['--cpp']}")
            seen[outputs["--cpp"]] = table.source
            lines += [f"build {' '.join(map(esc, outputs.values()))}: strings {esc(table.source)} | {RESOURCE_TOOLS}/stringtable.py",
                      f"  made = {command(*(word for pair in outputs.items() for word in pair))}"]
    for icons in plan.icons:
        stem = PurePosixPath(icons.target).stem
        outputs = {"--mif": f"{plan.out}/z/{RESOURCES}/{stem}.mif"}
        if icons.header:
            outputs["--mbg"] = f"{plan.out}/{headers[icons.header]}"
        places = [*([icons.folder] if icons.folder else []), *ICON_PLACES]
        made = [*outputs.values(), f"{plan.out}/z/{RESOURCES}/{stem}.mbm"]
        lines += [f"build {' '.join(map(esc, made))}: mif | {tools} {RESOURCE_TOOLS}/mif.py "
                  + " ".join(map(esc, [*ICON_PLACES, *([icons.file] if icons.file else [])])),
                  f"  made = {command(*(word for pair in outputs.items() for word in pair))}",
                  f"  name = {icons.target}",
                  f"  icons = {command(*(word for place in places for word in ('--from', place)), '--', *(icons.words or [icons.file]))}"]
    for skin in plan.skins:
        skn, mif, mbm = (f"{plan.out}/z/{path}" for path in skin_files(skin))
        theme = f"{skin.folder}/{skin.text}"
        archives = [path for path in ICON_PLACES if "Icons" in path]
        lines += [f"build {' '.join(map(esc, [skn, mif, mbm]))}: skin {esc(theme)} | {esc(f'{plan.out}/{SKIN_COMPILER}')} {tools} "
                  f"{RESOURCE_TOOLS}/mif.py {RESOURCE_TOOLS}/skin.py " + " ".join(map(esc, archives)),
                  f"  name = {skin.name}",
                  f"  flags = {command('--skn', skn, '--mif', mif, *(word for path in archives for word in ('--icons', path)))}"]
    if plan.skins:
        sources, others = ([esc(path) for path in plan.skin_sources if path.endswith(".cpp") == is_source] for is_source in (True, False))
        lines += [f"build {esc(f'{plan.out}/{SKIN_COMPILER}')}: hostcxx {' '.join(sources)} | {' '.join(others)} || exports",
                  f"  flags = {command(*SKIN_FLAGS, '-I', f'{SKIN_SOURCES}/sdcinc', '-I', f'{plan.out}/epoc32/include/mw')}"]
    return lines


INCLUDE = re.compile(rb'^[ \t]*#[ \t]*include[ \t]*[<"]([^>"\r\n]+)[>"]', re.M)
INCLUDERS = {".h", ".hpp", ".hrh", ".inl", ".rh", ".mmh", ".rss", ".rls", ".ra", ".cpp", ".cia", ".c", ".s", ".hxx", ".bm", ".hbm"}


def included_names(root: Path, files: list[str], known: Path) -> set[str]:
    """What the files include. Opening thousands of files is slow on Windows, so the file `known`
    keeps what each one had, for as long as its date and size are the same."""
    try:
        before = json.loads(known.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        before = {}
    now = {}
    for path in files:
        if PurePosixPath(path).suffix.lower() not in INCLUDERS:
            continue
        try:
            stat = (root / path).stat()
        except OSError:
            continue
        entry = before.get(path)
        if not entry or entry[:2] != [stat.st_mtime_ns, stat.st_size]:
            names = {name.decode("latin-1") for name in INCLUDE.findall((root / path).read_bytes())}
            entry = [stat.st_mtime_ns, stat.st_size, sorted(names)]
        now[path] = entry
    if now != before:
        known.parent.mkdir(parents=True, exist_ok=True)
        known.write_text(json.dumps(now), encoding="utf-8")
    return {name for entry in now.values() for name in entry[2]}


def spellings(root: Path, index: symbuild.FileIndex, made: list[str], known: Path) -> dict[str, str]:
    """Symbian was built where OpenSystemTrace.h and opensystemtrace.h are one file, and its sources
    write such names as they like. This finds the names that differ from the file's only in their
    letters, so that they work on Linux too."""
    written = included_names(root, sorted(set(index.exact.values())), known)
    files: dict[str, list[str]] = {}
    for path in [*index.exact, *made]:
        files.setdefault(PurePosixPath(path).name.lower(), []).append(path)
    found = {}
    for word in written:
        name = re.sub(r"^(\.\.?/)+", "", word.replace("\\", "/"))
        for path in files.get(PurePosixPath(name).name.lower(), []):
            top, tail = path[:-len(name)], path[-len(name):]
            if tail != name and tail.lower() == name.lower() and top.endswith("/") and top + name not in index.exact:
                found[top + name] = path
    return dict(sorted(found.items()))


def spellings_json(plan: Plan) -> str:
    """The same for Clang, as a "virtual file system overlay"."""
    folders: dict[str, list[dict[str, str]]] = {}
    for name, real in plan.spellings.items():
        name, real = (f"{plan.out}/{path}" if path.startswith("epoc32/") else path for path in (name, real))
        folder, _, last = name.rpartition("/")
        folders.setdefault(folder, []).append({"name": last, "type": "file", "external-contents": real})
    roots = [{"name": folder, "type": "directory", "contents": files} for folder, files in folders.items()]
    return json.dumps({"version": 0, "case-sensitive": "true", "root-relative": "cwd", "use-external-names": True,
                       "fallthrough": True, "roots": roots}, indent=0) + "\n"


def ninja_text(plan: Plan, tools: dict[str, str | Path]) -> str:
    out = plan.out
    common = COMMON_FLAGS + [f"-D{name}" for name in FEATURES] + VARIANT_FLAGS[plan.variant]
    common += ["-ivfsoverlay", f"{out}/{SPELLINGS}"] if plan.spellings else []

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
        "rule cc",
        f"  command = {command(tools['clang'], *common, *C_FLAGS, '-include', f'{out}/{PREINCLUDE}')}"
        " $flags -MMD -MF $out.d -c $in -o $out",
        "  description = CC $in",
        "  depfile = $out.d",
        "  deps = gcc",
        "rule rcomp",
        f"  command = {command(tools['python'], f'{RESOURCE_TOOLS}/rcomp.py', '--clang', tools['clang'])}"
        " $in $made --depfile $depfile -- $flags",
        "  description = RCOMP $in",
        "  depfile = $depfile",
        "  deps = gcc",
        "  restat = 1",
        "rule mbm",
        f"  command = {command(tools['python'], f'{RESOURCE_TOOLS}/mbm.py')} $made $pictures",
        "  description = MBM $name",
        "  restat = 1",
        "rule mif",
        f"  command = {command(tools['python'], f'{RESOURCE_TOOLS}/mif.py')} $made $icons",
        "  description = MIF $name",
        "  restat = 1",
        *(["rule hostcxx",
           f"  command = {command(tools['g++'])} $flags $in -o $out",
           "  description = HOSTCXX $out",
           "rule skin",
           f"  command = {command(tools['python'], f'{RESOURCE_TOOLS}/skin.py', '--compiler', f'{out}/{SKIN_COMPILER}')} $flags $in",
           "  description = SKIN $name"] if plan.skins else []),
        "rule strings",
        f"  command = {command(tools['python'], f'{RESOURCE_TOOLS}/stringtable.py')} $in $made",
        "  description = STRINGTABLE $in",
        "rule data",
        f"  command = {command(tools['python'])} {RESOURCE_TOOLS}/$tool $in $out $flags",
        "  description = DATA $out",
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
    lines.append("build exports: phony "
                 + " $\n    ".join([*(esc(f"{out}/{path}") for path in plan.exports), *generated]))
    lines += resource_lines(plan, built, tools["clang"])
    lines.append("build headers: phony exports " + " ".join(esc(f"{out}/{path}") for path in made_headers(plan)))
    ready: list[str] = []
    for lib in plan.libs:
        name = plan.names.get(lib.path) or PurePosixPath(lib.path).stem
        flags = [] if lib.targettype in USER_TYPES else list(KERNEL_FLAGS)
        if PORTED.match(lib.path):  # Symbian's build said this to every program
            flags.append("-D__EXE__" if lib.targettype == "exe" else "-D__DLL__")
        flags += [f"-D{macro}" for macro in lib.macros]
        for folder in lib.user:
            flags += ["-iquote", built(folder)]
            if PORTED.match(lib.path):  # Symbian's compilers found these for #include <...> too, if nowhere else
                flags += ["-idirafter", built(folder)]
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
            extra = [*(OWN_CXX_FLAGS if source.startswith(OWN_CODE) else []), *lib.options] if rule != "as" else []
            if rule != "as" and (PORTED.match(source) or source.startswith(STRING_TABLES)):
                extra = [*PORTED_FLAGS, *(["-include", f"{out}/{FEATURE_HEADER}"] if FEATURE_HEADER in plan.exports else []),
                         *extra]
            if rule != "as" and lib.targettype in USER_TYPES:
                extra = [*(USER_CXX_FLAGS if rule == "cxx" else USER_CXX_FLAGS[1:]), *extra]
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
        programs += [esc(f"{out}/z/{path}") for path in [*made_files(plan.libs), *icon_files(plan)]]
        lines += ["", "# ROMs"]
        lines += [f"build {rom}: rom {esc(path)} | {esc(out)}/programs.json "
                  + " $\n    ".join([*ROM_BUILDER, *map(esc, plan.rom_parts), *programs])
                  for rom, path in zip(roms, plan.roms)]
    lines += [
        "",
        "# Every object whose source exists",
        " ".join(["build ready: phony", *ready]),
        "build all: phony " + " ".join([*(esc(f"{out}/{path}") for path in [*(lib.target for lib in plan.libs),
                                                                              *(f"z/{path}" for path in [*made_files(plan.libs), *icon_files(plan)])]),
                                        *roms]),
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
    exports += "".join(f"\t{plan.out}/{path}\n" for path in [*(path for path, _ in plan.hal.values()), *made_headers(plan),
                                                     *(f"{STRING_TABLES}/{table.name}.cpp" for lib in plan.libs for table in lib.tables)])
    write_if_changed(out / "exports.txt", exports)
    write_if_changed(out / "programs.json", programs_json(root, plan))
    write_if_changed(out / SPELLINGS, spellings_json(plan))
    steps = ninja_text(plan, tools)
    before = (out / "build.ninja").read_text(encoding="utf-8") if (out / "build.ninja").is_file() else ""
    if write_if_changed(out / "build.ninja", steps):
        # llvm-ar adds to an existing library, so one whose source list shrank would keep
        # the old object.
        same = set(before.split("\nbuild "))
        for step in steps.split("\nbuild "):
            if ": ar " in step and step not in same:
                (root / step.split(": ar ")[0].replace("$ ", " ").replace("$:", ":")).unlink(missing_ok=True)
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
        path = write_plan(REPO, plan, find_tools(["clang", "llvm-ar", "ld-lld", *(["g++"] if plan.skins else [])]))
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
