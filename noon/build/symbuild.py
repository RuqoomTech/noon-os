# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Read Symbian build files: bld.inf, .mmp and the .mmh files they include.

Shared by the audit tools in noon/tools/audit and, from task 1.3b, the Ninja generator.
The code came from audit.py (task 1.3a). By default every #if branch counts; pass
Conditions to drop the branches a build switches off.
"""

from __future__ import annotations

import re
from collections import defaultdict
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

DEFINE_RE = re.compile(r"^\s*#\s*define\s+(\w+)\s+(.+?)\s*$", re.M)
EXPORT_MACRO_RE = re.compile(r"(\w+)\s*\(\s*([^)]*)\)")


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
