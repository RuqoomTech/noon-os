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
    py -3 noon/tools/audit/audit.py symbian/kernelhwsrv
    py -3 noon/tools/audit/audit.py symbian/kernelhwsrv --markdown out.md
    py -3 noon/tools/audit/audit.py symbian/kernelhwsrv --check docs/research/kernelhwsrv-audit.md
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

# --- Symbian^3 build macros ----------------------------------------------------------
# From platform_paths.hrh in SymbianSource oss.FCL.sf.os.deviceplatformrelease @ b7c8389,
# symbianosbld/cedarutils/platform_paths.hrh (task 0.3c). SYMBIAN_OLD_EXPORT_LOCATION is
# commented out there (line 309), so the "new location" branches apply.
_INC = "epoc32/include"
EXPORT_MACROS = {  # lines 204-274, 726-727 and the MW/APP lines after them
    "OS_LAYER_PUBLIC_EXPORT_PATH": f"{_INC}/",
    "OS_LAYER_PLATFORM_EXPORT_PATH": f"{_INC}/platform/",
    "MW_LAYER_PUBLIC_EXPORT_PATH": f"{_INC}/mw/",
    "MW_LAYER_PLATFORM_EXPORT_PATH": f"{_INC}/platform/mw/",
    "APP_LAYER_PUBLIC_EXPORT_PATH": f"{_INC}/app/",
    "APP_LAYER_PLATFORM_EXPORT_PATH": f"{_INC}/platform/app/",
    "SYMBIAN_OS_LAYER_PUBLIC_EXPORT_PATH": f"{_INC}/",
    "SYMBIAN_OS_LAYER_PLATFORM_EXPORT_PATH": f"{_INC}/platform/",
    "SYMBIAN_MW_LAYER_PUBLIC_EXPORT_PATH": f"{_INC}/mw/",
    "SYMBIAN_MW_LAYER_PLATFORM_EXPORT_PATH": f"{_INC}/platform/mw/",
    "SYMBIAN_APP_LAYER_PUBLIC_EXPORT_PATH": f"{_INC}/app/",
    "SYMBIAN_APP_LAYER_PLATFORM_EXPORT_PATH": f"{_INC}/platform/app/",
    "CORE_OS_LAYER_IBY_EXPORT_PATH": "epoc32/rom/include/core/os/",
    "CORE_MW_LAYER_IBY_EXPORT_PATH": "epoc32/rom/include/core/mw/",
    "CORE_APP_LAYER_IBY_EXPORT_PATH": "epoc32/rom/include/core/app/",
    "CORE_ADAPT_LAYER_IBY_EXPORT_PATH": "epoc32/rom/include/",
    "LANGUAGE_OS_LAYER_IBY_EXPORT_PATH": "epoc32/rom/include/language/os/",
    "LANGUAGE_MW_LAYER_IBY_EXPORT_PATH": "epoc32/rom/include/language/mw/",
    "LANGUAGE_APP_LAYER_IBY_EXPORT_PATH": "epoc32/rom/include/language/app/",
}


def _inc(*folders: str) -> list[str]:
    """epoc32/include folders; "" is epoc32/include itself."""
    return [f"{_INC}/{f}" if f else _INC for f in folders]


SYSTEMINCLUDE_MACROS = {  # whole-line macros, lines 321-483
    "OS_LAYER_SYSTEMINCLUDE": _inc("", "platform", "platform/loc", "platform/loc/sc"),
    "OS_LAYER_SYSTEMINCLUDE_SYMBIAN": _inc("", "platform"),
    "OS_LAYER_KERNEL_SYSTEMINCLUDE": _inc("platform"),
    "MW_LAYER_SYSTEMINCLUDE": _inc(
        "", "mw", "platform/mw", "platform",
        "platform/loc", "platform/mw/loc", "platform/loc/sc", "platform/mw/loc/sc",
    ),
    "MW_LAYER_SYSTEMINCLUDE_SYMBIAN": _inc("", "mw", "platform/mw", "platform"),
    "APP_LAYER_SYSTEMINCLUDE": _inc(
        "", "mw", "platform/mw", "platform", "app", "platform/app",
        "platform/loc", "platform/mw/loc", "platform/app/loc",
        "platform/loc/sc", "platform/mw/loc/sc", "platform/app/loc/sc",
    ),
    "APP_LAYER_SYSTEMINCLUDE_SYMBIAN": _inc("", "mw", "platform/mw", "platform", "app", "platform/app"),
    "OS_LAYER_LIBC_SYSTEMINCLUDE": _inc("stdapis"),
    "OS_LAYER_GLIB_SYSTEMINCLUDE": _inc("stdapis/glib-2.0", "stdapis/glib-2.0/glib", "stdapis/glib-2.0/gobject"),
    "OS_LAYER_SSL_SYSTEMINCLUDE": _inc("stdapis/openssl"),
    "OS_LAYER_STDCPP_SYSTEMINCLUDE": _inc("stdapis/stlport"),
    "OS_LAYER_BOOST_SYSTEMINCLUDE": _inc("stdapis/boost"),
    "OS_LAYER_DBUS_SYSTEMINCLUDE": _inc("stdapis/dbus-1.0", "stdapis/dbus-1.0/dbus"),
    "OS_LAYER_LIBUTILITY_SYSTEMINCLUDE": _inc("platform/stdapis/utility"),
    "OS_LAYER_LIBOIL_SYSTEMINCLUDE": _inc("platform/stdapis/liboil"),
    "MW_LAYER_KHRONOS_SYSTEMINCLUDE": _inc("platform/mw/khronos"),
    "MW_LAYER_GSTREAMER_SYSTEMINCLUDE": _inc("platform/mw/gstreamer"),
    "OS_LAYER_ESTLIB_SYSTEMINCLUDE": _inc("libc"),
    "OS_LAYER_STLPORTV5_SYSTEMINCLUDE": _inc("stdapis/stlportv5"),
    "OS_LAYER_LIBXML2_SYSTEMINCLUDE": _inc("stdapis/libxml2"),
}
# Function-style macros that expand to "SYSTEMINCLUDE <root><argument>" (lines 677-701).
SYSTEMINCLUDE_FUNC_MACROS = {
    "SYMBIAN_BASE_SYSTEMINCLUDE": f"{_INC}/platform/",
    "SYMBIAN_ASSP_SYSTEMINCLUDE": f"{_INC}/platform/assp/",
    "SYMBIAN_INTERNAL_SYSTEMINCLUDE": f"{_INC}/platform/internal/",
    "SYMBIAN_WINS_SYSTEMINCLUDE": f"{_INC}/platform/wins/",
    "SYMBIAN_CONFIG_SYSTEMINCLUDE": f"{_INC}/platform/",
}
DEFAULT_EXPORT_ROOT = "epoc32/include/"
FALLBACK_SYSTEMINCLUDE = ["epoc32/include", "epoc32/include/platform"]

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
DEFINE_RE = re.compile(r"^\s*#\s*define\s+(\w+)\s+(.+?)\s*$", re.M)
EXPORT_MACRO_RE = re.compile(r"(\w+)\s*\(\s*([^)]*)\)")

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


# --- File index --------------------------------------------------------------------
class FileIndex:
    """Real files and the virtual epoc32 tree, with exact- and any-case lookup."""

    def __init__(self) -> None:
        self.exact: dict[str, str] = {}  # posix path as stored -> real relative path
        self.folded: dict[str, list[str]] = defaultdict(list)  # lower-case -> stored paths

    def add(self, path: str, real: str) -> None:
        if path not in self.exact:
            self.exact[path] = real
            self.folded[path.lower()].append(path)

    def lookup(self, path: str) -> tuple[str, str | None]:
        """Return ('exact'|'case_only'|'missing', real path or None)."""
        if path in self.exact:
            return "exact", self.exact[path]
        matches = self.folded.get(path.lower())
        if matches:
            return "case_only", self.exact[matches[0]]
        return "missing", None


def arch_of(rel: str) -> str:
    """Architecture a file belongs to, from the first architecture-named folder in its path."""
    for part in rel.lower().split("/")[:-1]:
        if part in ARCH_DIRS:
            return ARCH_DIRS[part]
    return "generic"


def norm(path: str) -> str:
    """Normalise to a posix path without '.' / '..' parts (may start with '..')."""
    parts: list[str] = []
    for part in path.replace("\\", "/").split("/"):
        if part in ("", "."):
            continue
        if part == ".." and parts and parts[-1] != "..":
            parts.pop()
        else:
            parts.append(part)
    return "/".join(parts)


def read_text(path: Path) -> str | None:
    """File text, or None for a binary file or one not on disk (sparse checkouts)."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:8192]:
        return None
    return data.decode("latin-1")


# --- bld.inf exports ---------------------------------------------------------------
@dataclass
class Exports:
    count: int = 0
    skipped: list[str] = field(default_factory=list)
    mmps: list[str] = field(default_factory=list)  # PRJ_MMPFILES, real paths
    test_mmps: list[str] = field(default_factory=list)  # PRJ_TESTMMPFILES


# Lines in PRJ_MMPFILES that name a makefile or an extension, not an .mmp.
MMP_SECTION_KEYWORDS = {"MAKEFILE", "GNUMAKEFILE", "NMAKEFILE", "START", "END", "OPTION"}


def expand_export_dest(dest: str) -> str | None:
    """Turn a bld.inf export destination into a virtual path (ends with '/' if a folder)."""
    match = EXPORT_MACRO_RE.search(dest)
    if match:
        root = EXPORT_MACROS.get(match.group(1))
        return None if root is None else root + match.group(2).strip()
    dest = dest.replace("\\", "/")
    if dest.startswith("/"):
        return dest.lstrip("/")
    if re.match(r"^[A-Za-z]:", dest) or dest.startswith("|"):
        return None
    return DEFAULT_EXPORT_ROOT + dest


def find_real(index: FileIndex, rel: str) -> str | None:
    """Real file for a package-relative path, ignoring letter case (as the old build did)."""
    _kind, real = index.lookup(norm(rel))
    return real


def parent_of(rel: str) -> str:
    parent = str(PurePosixPath(rel).parent)
    return "" if parent == "." else parent


def join(base: str, rel: str) -> str:
    return norm(f"{base}/{rel}" if base else rel)


DEFINE_LINE_RE = re.compile(r"#\s*define\s+(\w+)(\(\s*(\w+)\s*\))?\s*(.*)")


def expand_local_macros(line: str, defines: dict[str, tuple[str | None, str]]) -> str:
    """Expand macros a bld.inf #defines itself, e.g. CORETOOLKIT_EXPORT_FOLDER(P) ../P."""
    for name, (param, body) in defines.items():
        if name not in line:
            continue
        if param is None:
            line = re.sub(rf"\b{name}\b", lambda _m: body, line)
        else:
            line = re.sub(
                rf"\b{name}\s*\(\s*([^)]*?)\s*\)",
                lambda m: re.sub(r"\s*##\s*", "",re.sub(rf"\b{param}\b", lambda _a: m.group(1), body)),
                line,
            )
    return line


def parse_bld_inf(
    root: Path, inf: str, index: FileIndex, exports: Exports, seen: set[str],
    defines: dict[str, tuple[str | None, str]] | None = None,
    cond: Conditions | None = None,
) -> None:
    """Read a bld.inf's exports and .mmp lists into the index and exports.

    Macros the file #defines are expanded, keeping the first definition of each (every
    #if branch counts, unless cond decides it) and never overriding the
    platform_paths.hrh macros.
    """
    if inf in seen:
        return
    seen.add(inf)
    defines = {} if defines is None else defines
    text = select_branches(join_continued(read_text(root / inf) or ""), cond)
    here = parent_of(inf)
    section = ""
    platforms: list[str] = []
    for raw in text.splitlines():
        line = raw.split("//", 1)[0].strip()
        if not line:
            continue
        inc = re.match(r'#\s*include\s*"([^"]+)"', line)
        if inc:
            target = find_real(index, join(here, inc.group(1)))
            if target:
                parse_bld_inf(root, target, index, exports, seen, defines, cond)
            continue
        define = DEFINE_LINE_RE.match(line)
        if define:
            name, _params, param, body = define.groups()
            if name not in defines and name not in EXPORT_MACROS and body:
                defines[name] = (param, body.strip())
            continue
        if line.startswith("#"):
            continue
        if defines:
            line = expand_local_macros(line, defines)
        if line.upper().startswith("PRJ_"):
            section, *rest = line.split()
            section = section.upper()
            if section == "PRJ_PLATFORMS":
                platforms += [p.lower() for p in rest]
            continue
        if section == "PRJ_PLATFORMS":
            platforms += [p.lower() for p in line.split()]
            continue
        if section in ("PRJ_MMPFILES", "PRJ_TESTMMPFILES"):
            if cond and platforms and set(platforms) <= cond.other_platforms:
                continue  # e.g. "PRJ_PLATFORMS winscw": emulator only
            first = line.split()[0]
            if first.upper() in MMP_SECTION_KEYWORDS or first.upper() == "TIDY":
                continue
            name = first if first.lower().endswith(".mmp") else first + ".mmp"
            real = find_real(index, join(here, name))
            if real:
                (exports.mmps if section == "PRJ_MMPFILES" else exports.test_mmps).append(real)
            continue
        if section not in ("PRJ_EXPORTS", "PRJ_TESTEXPORTS") or line.startswith(":"):
            continue
        tokens = line.split(None, 1)
        src = find_real(index, join(here, tokens[0])) if tokens else None
        if len(tokens) == 2 and tokens[1].strip().startswith("|"):
            # '|' exports into the source tree, relative to this bld.inf.
            dest: str | None = join(here, tokens[1].strip()[1:].replace("\\", "/"))
            dest = dest + "/" if tokens[1].strip().endswith(("/", "\\")) else dest
        else:
            dest = expand_export_dest(tokens[1].strip()) if len(tokens) == 2 else None
        if src is None or dest is None:
            exports.skipped.append(f"{inf}: {line}")
            continue
        # The exported copy is named as the bld.inf line spells it.
        name = PurePosixPath(norm(tokens[0])).name
        virtual = norm(dest + name) if dest.endswith("/") else norm(dest)
        index.add(virtual, src)
        exports.count += 1


# --- .mmp parsing ------------------------------------------------------------------
@dataclass
class Mmp:
    path: str
    sources: list[str] = field(default_factory=list)
    user: list[str] = field(default_factory=list)  # real relative folders
    system: list[str] = field(default_factory=list)  # real or virtual folders
    unknown_vars: set[str] = field(default_factory=set)
    target: str = ""  # TARGET, lower case, e.g. "avkon.dll"
    targettype: str = ""  # TARGETTYPE, lower case, e.g. "dll"
    libraries: set[str] = field(default_factory=set)  # LIBRARY/STATICLIBRARY, lower case
    generated: set[str] = field(default_factory=set)  # .rsg/.mbg headers this .mmp makes
    absent: list[str] = field(default_factory=list)  # SOURCE files not in the tree
    targets: list[str] = field(default_factory=list)  # every TARGET, one per #if branch
    resources: list[str] = field(default_factory=list)  # START RESOURCE files found in the tree

    def import_lib(self) -> str:
        """The .lib name other .mmp files use to link against this one."""
        if not self.target:
            return ""
        return PurePosixPath(self.target).stem + ".lib"

    def import_libs(self) -> list[str]:
        """import_lib() for every TARGET the file names."""
        return list(dict.fromkeys(PurePosixPath(t).stem + ".lib" for t in self.targets))


LIBRARY_KEYWORDS = {"LIBRARY", "DEBUGLIBRARY", "STATICLIBRARY", "LIBRARY_DEBUG"}


def mmp_text_with_includes(
    root: Path, rel: str, index: FileIndex, seen: set[str], shown: str | None = None
) -> str:
    """The .mmp text with its #include'd .mmh files inlined.

    A quoted include is looked up next to the including file first; both forms then try
    the exported epoc32/include tree (kern_ext.mmh, for example, is used that way).
    Every #if branch is kept: the audit does not run the preprocessor.

    Each inlined file is wrapped in FILE_MARK lines, like the preprocessor's line
    markers, because Raptor resolves a relative path against the file it is written in
    (WebKit's common.mmpi depends on this).
    """
    if rel in seen:
        return ""
    seen.add(rel)
    text = read_text(root / rel) or ""
    out = []
    for line in text.splitlines():
        inc = re.match(r'\s*#\s*include\s*([<"])([^>"]+)[>"]', line)
        if not inc:
            out.append(line)
            continue
        delim, name = inc.groups()
        candidates = [join(parent_of(rel), name)] if delim == '"' else []
        candidates += [norm(f"{base}/{name}") for base in FALLBACK_SYSTEMINCLUDE]
        for candidate in candidates:
            target = find_real(index, candidate)
            if target:
                where = candidate if candidate.startswith("epoc32/") else target
                inner = mmp_text_with_includes(root, target, index, seen, where)
                if inner:
                    # An exported .mmh is read from its epoc32 copy, so its relative
                    # paths resolve there, not in the source tree.
                    out += [FILE_MARK + where, inner, FILE_MARK + (shown or rel)]
                break
    return "\n".join(out)


FILE_MARK = "#@file "  # starts with '#', so code that skips directives skips it too


def join_continued(text: str) -> str:
    """Join lines that end in a backslash, as the preprocessor does (libc's stdio.mmpi
    lists its SOURCE files that way). Only a backslash after a space counts: a path
    such as \\epoc32\\include\\ also ends in one."""
    return re.sub(r"[ \t]\\[ \t]*\r?\n", " ", text)


@dataclass(frozen=True)
class Conditions:
    """Macro values for #if branches in build files. Names in `defined` are on, names in
    `undefined` or matching `undefined_re` are off, and any other condition is unknown,
    which keeps every branch."""

    defined: frozenset[str]
    undefined: frozenset[str]
    undefined_re: str = r"(?!)"
    # A bld.inf whose PRJ_PLATFORMS are all in this set builds nothing for us.
    other_platforms: frozenset[str] = frozenset()

    def value(self, name: str) -> bool | None:
        if name in self.defined:
            return True
        if name in self.undefined or re.search(self.undefined_re, name):
            return False
        return None


CONDITION_RE = re.compile(r"#\s*(ifdef|ifndef|if|elif|else|endif)\b(.*)")


def eval_condition(kind: str, rest: str, cond: Conditions) -> bool | None:
    """True, False, or None when the condition depends on an unknown macro or is not a
    plain defined()/!/&&/|| expression."""
    rest = rest.split("//", 1)[0].split("/*", 1)[0].strip()
    if kind in ("ifdef", "ifndef"):
        value = cond.value(rest.split()[0]) if rest else None
        return value if value is None or kind == "ifdef" else not value
    unknown = False

    def known(match: re.Match) -> str:
        nonlocal unknown
        value = cond.value(match.group(1) or match.group(2))
        unknown = unknown or value is None
        return " 1 " if value else " 0 "

    expr = re.sub(r"\bdefined\s*\(\s*(\w+)\s*\)|\bdefined\s+(\w+)", known, rest)
    expr = expr.replace("&&", " and ").replace("||", " or ")
    expr = re.sub(r"!(?!=)", " not ", expr)
    tokens = re.findall(r"\w+|\S", expr)
    if unknown or not tokens or any(t not in ("0", "1", "and", "or", "not", "(", ")") for t in tokens):
        return None
    try:
        return bool(eval(" ".join(tokens), {"__builtins__": {}}))  # only 0/1/and/or/not/()
    except SyntaxError:
        return None


def select_branches(text: str, cond: Conditions | None) -> str:
    """Drop the lines of #if branches that cond decides are off; with cond None, or for
    a condition it cannot decide, every branch is kept. FILE_MARK lines always stay."""
    if cond is None:
        return text
    out: list[str] = []
    stack: list[dict] = []
    active = True
    for line in text.splitlines():
        match = CONDITION_RE.match(line.strip())
        if not match:
            if active or line.startswith(FILE_MARK):
                out.append(line)
            continue
        kind, rest = match.groups()
        if kind in ("ifdef", "ifndef", "if"):
            value = eval_condition(kind, rest, cond)
            stack.append({"parent": active, "taken": value is True})
            active = active and value is not False
        elif not stack:
            continue  # unbalanced directive: ignore it
        elif kind == "elif":
            frame = stack[-1]
            value = None if frame["taken"] else eval_condition("if", rest, cond)
            active = frame["parent"] and not frame["taken"] and value is not False
            frame["taken"] = frame["taken"] or value is True
        elif kind == "else":
            active = stack[-1]["parent"] and not stack[-1]["taken"]
        else:
            active = stack.pop()["parent"]
    return "\n".join(out)


def parse_mmp(root: Path, rel: str, index: FileIndex, cond: Conditions | None = None) -> Mmp:
    """Parse an .mmp. With cond, #if branches it decides are off are skipped; without
    it (the audit), every branch counts."""
    text = select_branches(join_continued(mmp_text_with_includes(root, rel, index, set())), cond)
    defines ={name: value.strip() for name, value in DEFINE_RE.findall(text)}
    mmp = Mmp(rel)
    base = parent_of(rel)  # folder of the file the current line comes from
    source_dir = base
    block: tuple[str, str] | None = None  # inside START <kind> <name> ... END
    block_header = False

    def folder(value: str) -> str:
        value = value.replace("\\", "/")
        if value.startswith("/"):
            return norm(value)  # virtual epoc32 path
        return join(base, value)

    for raw in text.splitlines():
        if raw.startswith(FILE_MARK):
            base = parent_of(raw[len(FILE_MARK):])
            continue
        line = raw.split("//", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        for name in SYSTEMINCLUDE_MACROS:
            if re.fullmatch(name, line):
                mmp.system.extend(SYSTEMINCLUDE_MACROS[name])
        call = re.fullmatch(r"(\w+)\s*\(\s*([^)]*?)\s*\)", line)
        if call and call.group(1) in SYSTEMINCLUDE_FUNC_MACROS:
            mmp.system.append(norm(SYSTEMINCLUDE_FUNC_MACROS[call.group(1)] + call.group(2)))
            continue
        keyword, *values = line.split()  # .mmp files mix spaces and tabs
        keyword = keyword.upper()
        if keyword == "START" and values:
            block = (values[0].upper(), values[1] if len(values) > 1 else "")
            block_header = False
            if block[0] == "RESOURCE" and block[1]:
                real = find_real(index, join(source_dir, block[1]))
                if real and real not in mmp.resources:
                    mmp.resources.append(real)
            continue
        if block:
            if keyword == "HEADER":
                block_header = True
            elif keyword == "TARGET" and values:  # renames the .rsc and its .rsg
                block = (block[0], values[0])
            elif keyword == "END":
                kind, name = block
                if block_header and name:
                    ext = {"RESOURCE": ".rsg", "BITMAP": ".mbg"}.get(kind)
                    if ext:
                        mmp.generated.add(PurePosixPath(name.replace("\\", "/")).stem.lower() + ext)
                block = None
            continue
        # Every TARGET counts, since #if branches are kept: PlatformEnv.mmp names
        # platformenv_ms.dll in one branch and platformenv.dll in the other.
        if keyword == "TARGET" and values:
            mmp.targets.append(values[0].lower())
            mmp.target = mmp.target or values[0].lower()
        elif keyword == "TARGETTYPE" and values:
            mmp.targettype = mmp.targettype or values[0].lower()
        elif keyword in LIBRARY_KEYWORDS:
            mmp.libraries.update(v.lower() for v in values)
        elif keyword == "SOURCEPATH" and values:
            source_dir = join(base, values[0])
        elif keyword == "SOURCE":
            for value in values:
                real = find_real(index, join(source_dir, value))
                if real:
                    mmp.sources.append(real)
                else:
                    mmp.absent.append(join(source_dir, value))
        elif keyword in ("USERINCLUDE", "SYSTEMINCLUDE"):
            for value in values:
                if re.fullmatch(r"[A-Za-z_]\w*", value) and not value.lower().endswith((".h", ".hrh")):
                    if value in defines:
                        value = defines[value].strip('"')
                    elif value in SYSTEMINCLUDE_MACROS:
                        mmp.system.extend(SYSTEMINCLUDE_MACROS[value])
                        continue
                    else:
                        mmp.unknown_vars.add(value)
                        continue
                (mmp.user if keyword == "USERINCLUDE" else mmp.system).append(folder(value))
    return mmp


# --- Include resolution ------------------------------------------------------------
@dataclass
class IncludeResult:
    kind: str  # exact | case_only | backslash | computed | unresolved
    target: str | None


RANK = {"exact": 0, "case_only": 1, "backslash": 2, "computed": 3, "unresolved": 4}


def resolve_include(
    index: FileIndex, including: str, delim: str, name: str, user: list[str], system: list[str]
) -> IncludeResult:
    clean = name.replace("\\", "/")
    here = str(PurePosixPath(including).parent)
    folders = ([here] + user + system) if delim == '"' else (system + user)
    best: tuple[str, str | None] = ("missing", None)
    for base in folders:
        candidate = norm(f"{base}/{clean}") if base not in ("", ".") else norm(clean)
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
    exports: Exports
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
    index: FileIndex,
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
    index = FileIndex()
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

    exports = Exports()
    seen_inf: set[str] = set()
    bld_infs = sorted(f for f in all_files if PurePosixPath(f).name.lower() == "bld.inf")
    for inf in bld_infs:
        parse_bld_inf(root, inf, index, exports, seen_inf)

    mmps = [parse_mmp(root, f, index) for f in sorted(all_files) if f.lower().endswith(".mmp")]

    texts: dict[str, str | None] = {}

    def text_of(rel: str) -> str | None:
        if rel not in texts:
            path = root / rel
            texts[rel] = read_text(path) if path.is_file() else None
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
    visit(leftovers, [], FALLBACK_SYSTEMINCLUDE)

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
GENERATED_HEADING = "## Generated by noon/tools/audit/audit.py"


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
        "`audit.py`. The ones this report depends on most:")
    add("")
    for name in ("SYMBIAN_OS_LAYER_PUBLIC_EXPORT_PATH", "SYMBIAN_OS_LAYER_PLATFORM_EXPORT_PATH"):
        add(f"- `{name}(x)` -> `{EXPORT_MACROS[name]}x`")
    add("- `OS_LAYER_SYSTEMINCLUDE_SYMBIAN` -> "
        + ", ".join(f"`{v}`" for v in SYSTEMINCLUDE_MACROS["OS_LAYER_SYSTEMINCLUDE_SYMBIAN"]))
    add(f"- `SYMBIAN_BASE_SYSTEMINCLUDE(x)` -> `{SYSTEMINCLUDE_FUNC_MACROS['SYMBIAN_BASE_SYSTEMINCLUDE']}x`")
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
