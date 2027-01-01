# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Read Symbian build files: bld.inf, .mmp and the .mmh files they include.

Shared by the audit tools in symbian/buildtools/audit and the Ninja generator, generate.py.
There are two ways to read an .mmp:
  * parse_mmp, for the audit tools: every #if branch counts, unless Conditions switches it
    off, and unknown keywords are skipped;
  * read_mmp_exact, for a real build: macros are followed as the C preprocessor does, one
    branch of each #if is taken, and anything not understood stops with a BuildFileError.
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
    "CUSTOMER_OS_LAYER_IBY_EXPORT_PATH": "epoc32/rom/include/customer/os/",
    "CUSTOMER_MW_LAYER_IBY_EXPORT_PATH": "epoc32/rom/include/customer/mw/",
    "CUSTOMER_APP_LAYER_IBY_EXPORT_PATH": "epoc32/rom/include/customer/app/",
    "OS_LAYER_LOC_EXPORT_PATH": f"{_INC}/platform/loc/sc/",
    "MW_LAYER_LOC_EXPORT_PATH": f"{_INC}/platform/mw/loc/sc/",
    "APP_LAYER_LOC_EXPORT_PATH": f"{_INC}/platform/app/loc/sc/",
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
    "OS_LAYER_LIBC_SYSTEMINCLUDE": _inc("stdapis", "libc"),  # Symbian's own C library stands in for Open C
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
        self.names: dict[str, list[str]] = defaultdict(list)  # for by_name()

    def add(self, path: str, real: str) -> None:
        if path not in self.exact:
            self.exact[path] = real
            self.folded[path.lower()].append(path)

    def by_name(self, name: str) -> list[str]:
        """The real files with this name, in lower case, anywhere."""
        if not self.names:
            for real in self.exact.values():
                self.names[PurePosixPath(real).name.lower()].append(real)
        return self.names.get(name, [])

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
class Icons:
    """An icon file of S60: a START EXTENSION s60/mifconv block of a bld.inf."""

    target: str  # NAME.mif
    header: str = ""  # NAME.mbg
    folder: str = ""  # where its own pictures are, besides those of S60
    file: str = ""  # the list that names the icons
    words: list[str] = field(default_factory=list)  # or the names themselves


@dataclass
class Skin:
    """A theme of S60: a START EXTENSION skins/skingenerator block of a bld.inf."""

    text: str = ""  # the name of its .txt file
    name: str = ""  # of the files on the device
    uid: str = ""
    folder: str = ""  # with the text and the theme's own pictures


@dataclass
class Exports:
    count: int = 0
    icons: list[Icons] = field(default_factory=list)
    skins: list[Skin] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    mmps: list[str] = field(default_factory=list)  # PRJ_MMPFILES, real paths
    test_mmps: list[str] = field(default_factory=list)  # PRJ_TESTMMPFILES
    absent_mmps: list[str] = field(default_factory=list)  # named in either section, not in the tree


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
    icons: Icons | None = None  # the open START EXTENSION s60/mifconv
    skin: Skin | None = None  # the open START EXTENSION skins/skingenerator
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
            else:
                exports.absent_mmps.append(join(here, name))
            continue
        if section == "PRJ_EXTENSIONS":
            words = line.split()
            keyword, *words = words
            if keyword.upper() == "START" and [word.lower() for word in words] == ["extension", "s60/mifconv"]:
                icons = Icons("")
                exports.icons.append(icons)
            elif keyword.upper() == "START" and [word.lower() for word in words] == ["extension", "skins/skingenerator"]:
                skin = Skin()
                exports.skins.append(skin)
            elif keyword.upper() == "END":
                icons = skin = None
            elif skin and keyword.upper() == "OPTION" and len(words) > 1:
                option, value = words[0].upper(), words[1]
                if option == "AKNSSKINNAME":
                    skin.text = f"{value}.txt"
                elif option == "AKNSSKINREALNAME":
                    skin.name = value.lower()
                elif option == "AKNSSKINUID":
                    skin.uid = value.lower()
                elif option == "AKNSSRCDIR":
                    skin.folder = join(here, value)
            elif icons and keyword.upper() == "OPTION" and len(words) > 1:
                option, value = words[0].upper(), words[1]
                if option == "TARGETFILE":
                    icons.target = PurePosixPath(value.replace("\\", "/")).name.lower()
                elif option == "HEADERFILE":
                    icons.header = value.lower()
                elif option == "SOURCEDIR":
                    icons.folder = join(here, value)
                elif option == "SOURCEFILE":
                    icons.file = find_real(index, join(here, value)) or join(here, value)
                elif option == "SOURCES":
                    icons.words = words[1:]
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
            dest = expand_export_dest(tokens[1].strip()) if len(tokens) == 2 else "epoc32/include/"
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


# --- Exact reading, for a real build -------------------------------------------------
class BuildFileError(Exception):
    """A build file says something this reader does not understand, or that is wrong."""


@dataclass(frozen=True)
class Line:
    """One line after preprocessing, and where it came from."""

    path: str  # its folder is the base for relative paths; an exported file keeps its epoc32 path
    number: int
    text: str

    def error(self, message: str) -> BuildFileError:
        return BuildFileError(f"{self.path}:{self.number}: {message}")


@dataclass(frozen=True)
class Macro:
    params: tuple[str, ...] | None  # None: used without parentheses
    body: str


def platform_macros() -> dict[str, Macro]:
    """The platform_paths.hrh macros above, as the preprocessor would hold them."""
    macros = {name: Macro(("x",), f"/{root}##x") for name, root in EXPORT_MACROS.items()}
    for name, folders in SYSTEMINCLUDE_MACROS.items():
        macros[name] = Macro(None, " ".join(["SYSTEMINCLUDE", *(f"/{f}" for f in folders)]))
    for name, root in SYSTEMINCLUDE_FUNC_MACROS.items():
        macros[name] = Macro(("x",), f"SYSTEMINCLUDE /{root}##x")
    # bldpublic.hrh there says "LANG sc 01"; 01 is English, and sc already is.
    macros["LANGUAGE_IDS"] = Macro(None, "LANG sc")
    macros["S60_SRC_BITMAP_DIR"] = Macro(None, "/epoc32/s60/bitmaps")  # generate.py puts S60's pictures there
    return macros


MACRO_DEFINE_RE = re.compile(r"(\w+)(?:\(([^)]*)\))?\s*(.*)")
MAX_DEPTH = 50  # nested macros or #includes; more means they refer to themselves


def expand_macros(line: Line, text: str, macros: dict[str, Macro], depth: int = 0) -> str:
    """Expand macros in one line. Arguments cannot contain parentheses or commas."""
    if depth > MAX_DEPTH:
        raise line.error(f"macros nest too deeply: {text}")

    def replace(match: re.Match) -> str:
        name, args = match.group(1), match.group(2)
        macro = macros.get(name)
        if macro is None:
            return match.group(0)
        if macro.params is None:
            return macro.body + (match.group(0)[len(name):] if args is not None else "")
        if args is None:
            return name  # the preprocessor leaves a function macro without "(" alone
        values = [v.strip() for v in args.split(",")] if macro.params else []
        if len(values) != len(macro.params):
            raise line.error(f"{name} takes {len(macro.params)} argument(s): {text}")
        given = dict(zip(macro.params, values))
        body = re.sub(r"\w+", lambda m: given.get(m.group(0), m.group(0)), macro.body)
        return re.sub(r"\s*##\s*", "", body)

    result = re.sub(r"\b([A-Za-z_]\w*)\b(?:\s*\(([^()]*)\))?", replace, text)
    return result if result == text else expand_macros(line, result, macros, depth + 1)


def strip_comments(text: str) -> str:
    """Remove comments, keeping line numbers."""
    return re.sub(r"/\*.*?\*/|//[^\n]*", lambda m: "\n" * m.group(0).count("\n") or " ", text, flags=re.S)


def preprocess(
    root: Path, rel: str, index: FileIndex, macros: dict[str, Macro], folders: list[str],
    shown: str | None = None, depth: int = 0,
) -> list[Line]:
    """The lines of rel that a build with these macros sees, with its #includes in place.

    `macros` changes as #define and #undef lines are met. `folders` are searched for
    #include <...>, and for #include "..." after the folder of the including file.
    """
    where = shown or rel
    text = read_text(root / rel)
    if text is None:
        raise BuildFileError(f"{where}: cannot be read as text")
    out: list[Line] = []
    # One frame per open #if: (was the outside active, has a branch been taken, seen #else, line)
    stack: list[tuple[bool, bool, bool, Line]] = []
    active = True
    pending, start = "", 0
    for number, raw in enumerate(strip_comments(text.replace("\r\n", "\n")).split("\n"), 1):
        start = start or number
        # As in join_continued, only a backslash after a space continues the line.
        if re.search(r"[ \t]\\[ \t]*$", raw):
            pending += raw.rstrip()[:-1]
            continue
        line = Line(where, start, (pending + raw).strip())
        pending, start = "", 0
        if not line.text:
            continue
        if not line.text.startswith("#") or line.text.startswith("##"):  # ##NAME## is a name in an .oby file
            if active:
                out.append(Line(where, line.number, expand_macros(line, line.text, macros)))
            continue
        match = re.match(r"#\s*(\w+)\s*(.*)", line.text)
        kind, rest = match.groups() if match else ("", "")

        def test(kind: str) -> bool:
            exact = Conditions(frozenset(macros), frozenset(), undefined_re="")
            value = eval_condition(kind, rest, exact) if rest else None
            if value is None:
                raise line.error(f"cannot decide this condition: {line.text}")
            return value

        if kind in ("if", "ifdef", "ifndef"):
            value = active and test(kind)
            stack.append((active, value, False, line))
            active = value
        elif kind in ("elif", "else", "endif"):
            if not stack:
                raise line.error(f"#{kind} without #if")
            outside, taken, seen_else, opened = stack.pop()
            if kind == "endif":
                active = outside
                continue
            if seen_else:
                raise line.error(f"#{kind} after #else")
            active = outside and not taken and (kind == "else" or test("if"))
            stack.append((outside, taken or active, kind == "else", opened))
        elif not active:
            continue
        elif kind == "define":
            define = MACRO_DEFINE_RE.fullmatch(rest)
            if not define:
                raise line.error(f"cannot read this #define: {line.text}")
            name, params, body = define.groups()
            names = None if params is None else tuple(p.strip() for p in params.split(",") if p.strip())
            macros[name] = Macro(names, body.strip())
        elif kind == "undef":
            macros.pop(rest, None)
        elif kind == "error":
            raise line.error(f"#error {rest}")
        elif kind == "include":
            inc = re.fullmatch(r'([<"])([^>"]+)[>"]', rest)
            if not inc:
                raise line.error(f"cannot read this #include: {line.text}")
            if depth > MAX_DEPTH:
                raise line.error("#includes nest too deeply")
            delim, name = inc.groups()
            places = [join(parent_of(where), name)] if delim == '"' else []
            places += [join(folder, name) for folder in folders]
            for place in places:
                target = find_real(index, place)
                if target:
                    # An exported file is read from its epoc32 copy, so its relative paths
                    # resolve there, not in the source tree.
                    inner = place if place.startswith("epoc32/") else target
                    out += preprocess(root, target, index, macros, folders, inner, depth + 1)
                    break
            else:
                raise line.error(f"{name} not found in: {', '.join(places)}")
        else:
            raise line.error(f"unknown directive: {line.text}")
    if pending:
        raise BuildFileError(f"{where}:{start}: the file ends in a continued line")
    if stack:
        raise stack[-1][3].error("this #if has no #endif")
    return out


@dataclass
class Resource:
    """A resource file: START RESOURCE, or RESOURCE in one line."""

    source: str
    target: str  # without .rsc
    folder: str = ""  # TARGETPATH, without a / at either end; "" if the .mmp file names none
    header: bool = True  # whether it makes an .rsg
    file: bool = True  # False for HEADERONLY
    needs: list[str] = field(default_factory=list)  # headers of others that it includes; for generate.py


@dataclass
class Pictures:
    """An .mbm file: START BITMAP."""

    target: str  # with .mbm
    folder: str = ""
    header: bool = False
    sources: list[tuple[str, str]] = field(default_factory=list)  # depth, as in c24, and .bmp file


@dataclass
class StringTable:
    """A list of fixed words that becomes C++: START STRINGTABLE."""

    source: str  # the .st file

    @property
    def name(self) -> str:
        """That of the .cpp and the .h file made from it."""
        return PurePosixPath(self.source).stem.lower()


@dataclass
class ExactMmp:
    path: str
    target: str = ""  # as written, e.g. "_virt_nkern.lib"
    targettype: str = ""  # lower case
    sources: list[str] = field(default_factory=list)  # in the order the file names them
    absent: list[str] = field(default_factory=list)  # those of them that are not in the tree
    user: list[str] = field(default_factory=list)  # folders for #include "..."
    system: list[str] = field(default_factory=list)  # folders for #include <...>
    macros: list[str] = field(default_factory=list)  # passed to the compiler
    libraries: list[str] = field(default_factory=list)  # STATICLIBRARY, as written
    imports: list[str] = field(default_factory=list)  # LIBRARY, as written: DLLs it uses
    debug_imports: list[str] = field(default_factory=list)  # DEBUGLIBRARY
    options: list[str] = field(default_factory=list)  # for the C++ compiler, from OPTION CLANG
    linker_options: list[str] = field(default_factory=list)  # from LINKEROPTION CLANG
    first_library: str = ""  # FIRSTLIB: holds the entry point of a program in the ROM
    image: dict[str, list[str]] = field(default_factory=dict)  # what the ROM's header of a program says
    resources: list[Resource] = field(default_factory=list)
    pictures: list[Pictures] = field(default_factory=list)
    tables: list[StringTable] = field(default_factory=list)


# Accepted, with no effect on an AArch64 build.
NO_EFFECT_KEYWORDS = {
    "SMPSAFE",  # says the code is safe on several cores; only the old loader's flag uses it
    "ALWAYS_BUILD_AS_ARM",  # ARM rather than Thumb instructions
    "NOEXPORTLIBRARY",  # no library to link with is made here in any case
    "EXPORTUNFROZEN",  # exports without numbers of its own; every DLL here may have them
    "EPOCALLOWDLLDATA",  # a DLL may have data of its own; the ROM builder allows it
    "STRICTDEPEND",  # how the old build worked out what to compile again
    "UNPAGED",  # keep the program in memory; there is no demand paging yet (Phase 4)
    "UNPAGEDCODE", "UNPAGEDDATA", "PAGED", "PAGEDCODE", "PAGEDDATA",
    "COMPRESSTARGET", "NOCOMPRESSTARGET", "BYTEPAIRCOMPRESSTARGET", "INFLATECOMPRESSTARGET",  # ADR 0045
    "SRCDBG", "DEBUGGABLE", "DEBUGGABLE_UDEBONLY",
    "NOEXPORTLIBRARY",
    "EPOCFIXEDPROCESS",  # data at a fixed address, for a memory model that Noon OS does not have
    "EPOCCALLDLLENTRYPOINTS",  # the default since Symbian 9
}
# The same, with values: where Symbian's build put a copy of the program for its own ROMs, and
# text files for the people who read the source.
NO_EFFECT_WITH_VALUES = {"ROMTARGET", "RAMTARGET", "DOCUMENT",
                         "LANG",  # one language for now; its texts are in the .loc files
                         "BASEADDRESS", "OPTION_REPLACE", "VENDOR",
                         "ARMFPU"}  # the floating-point unit of a 32-bit ARM
# Kept in ExactMmp.image, for the ROM builder.
IMAGE_KEYWORDS = {"UID", "VENDORID", "SECUREID", "CAPABILITY", "EPOCSTACKSIZE", "EPOCHEAPSIZE", "EPOCPROCESSPRIORITY",
                  "DEFFILE", "LINKAS", "NOSTRICTDEF", "VERSION"}
# What may stand in a START RESOURCE, START BITMAP or START STRINGTABLE block.
BLOCK_KEYWORDS = {"RESOURCE": {"HEADER", "HEADERONLY", "TARGET", "TARGETPATH", "LANG", "UID", "DEPENDS"},
                  "BITMAP": {"HEADER", "TARGETPATH", "SOURCEPATH", "SOURCE"},
                  "STRINGTABLE": {"EXPORTPATH", "HEADERONLY"}}  # all tables' headers go to the same folder
# START blocks for another compiler or system, skipped whole.
OTHER_COMPILER_BLOCKS = {"ARMCC", "WINS", "WINSCW", "MARM"}
# Compilers whose OPTION lines are skipped.
OTHER_COMPILERS = {"ARMCC", "ARMASM", "GCC", "GCCE", "CW", "MSVC"}


def version_number(line: Line, text: str) -> int:
    """A program's version as one number: 1.1 is 0x00010001."""
    match = re.fullmatch(r"(\d+)\.(\d+)", text)
    if not match or int(match[1]) > 0x7FFF or int(match[2]) > 0x7FFF:
        raise line.error(f"not a version: {text}")
    return int(match[1]) << 16 | int(match[2])


def read_mmp_exact(
    root: Path, rel: str, index: FileIndex, defines: list[str], folders: list[str],
    features: dict[str, Macro] | None = None,
) -> ExactMmp:
    """Read an .mmp for one build. `defines` are the macros the build sets, such as MARM, and
    `features` those of a header that comes before every file."""
    macros = platform_macros() | (features or {})
    macros.update({name: Macro(None, "") for name in defines})
    mmp = ExactMmp(rel)
    source_dir = parent_of(rel)
    skipping: Line | None = None  # the START line of a skipped block
    block: Resource | Pictures | StringTable | None = None  # the open START RESOURCE, BITMAP or STRINGTABLE
    block_path = ""  # SOURCEPATH inside a START BITMAP
    target_path = ""

    def folder(line: Line, value: str) -> str:
        value = value.strip('"').replace("\\", "/")
        return norm(value) if value.startswith("/") else join(parent_of(line.path), value)

    def add(items: list[str], value: str) -> None:
        if value not in items:
            items.append(value)

    def file(line: Line, folder_name: str, value: str) -> str:
        """A file that must be there, in the letter case that it has."""
        wanted = join(folder_name, value.strip('"').replace("\\", "/"))
        real = find_real(index, wanted)
        if real is None:
            raise line.error(f"{wanted} not found")
        return real

    def path_on_device(value: str) -> str:
        return re.sub(r"^[A-Za-z]:", "", value.strip('"').replace("\\", "/")).strip("/").lower()

    for line in preprocess(root, rel, index, macros, folders):
        word, *values = line.text.split()
        keyword = word.upper()
        if block is not None and not skipping:
            kind = {Resource: "RESOURCE", Pictures: "BITMAP", StringTable: "STRINGTABLE"}[type(block)]
            if keyword == "END":
                block = None
            elif keyword not in BLOCK_KEYWORDS[kind]:
                raise line.error(f"unsupported keyword in START {kind}: {line.text}")
            elif isinstance(block, StringTable):
                pass
            elif keyword in ("HEADER", "HEADERONLY"):
                block.header = True
                if isinstance(block, Resource) and keyword == "HEADERONLY":
                    block.file = False
            elif not values:
                raise line.error(f"{keyword} needs a value")
            elif keyword == "TARGETPATH":
                block.folder = path_on_device(values[0])
            elif keyword == "TARGET" and isinstance(block, Resource):
                block.target = PurePosixPath(values[0].strip('"')).stem
            elif keyword == "SOURCEPATH":
                block_path = folder(line, values[0])
            elif keyword == "SOURCE" and isinstance(block, Pictures):
                depths = values[0].lower().split(",")  # the pictures, and their masks if there are two
                block.sources += [(depths[number % len(depths)], file(line, block_path, value))
                                  for number, value in enumerate(values[1:])]
            continue
        if skipping:
            if keyword == "END":
                skipping = None
            continue
        if keyword == "START":
            if len(values) > 1 and values[0].upper() == "RESOURCE":
                real = file(line, source_dir, values[1])
                block = Resource(real, PurePosixPath(real).stem, target_path, header=False)
                mmp.resources.append(block)
                continue
            if len(values) > 1 and values[0].upper() == "BITMAP":
                block, block_path = Pictures(values[1], target_path), source_dir
                mmp.pictures.append(block)
                continue
            if len(values) > 1 and values[0].upper() == "STRINGTABLE":
                block = StringTable(file(line, source_dir, values[1]))
                mmp.tables.append(block)
                continue
            if not values or values[0].upper() not in OTHER_COMPILER_BLOCKS:
                raise line.error(f"unsupported block: {line.text}")
            skipping = line
            continue
        if (keyword in NO_EFFECT_KEYWORDS and not values) or keyword in NO_EFFECT_WITH_VALUES:
            continue
        if keyword not in ("MACRO", "TARGET", "TARGETTYPE", "TARGETPATH", "RESOURCE", "SYSTEMRESOURCE", "DEBUGLIBRARY", "SOURCEPATH", "SOURCE",
                           "USERINCLUDE", "SYSTEMINCLUDE", "STATICLIBRARY", "LIBRARY", "OPTION", "LINKEROPTION",
                           "FIRSTLIB", *IMAGE_KEYWORDS):
            raise line.error(f"unsupported keyword: {line.text}")
        if not values and keyword not in ("NOSTRICTDEF", "MACRO"):  # a MACRO that a header has defined already, as nothing
            raise line.error(f"{keyword} needs a value")
        if keyword in ("TARGET", "TARGETTYPE", "SOURCEPATH", "FIRSTLIB") and len(values) > 1:
            raise line.error(f"{keyword} takes one value: {line.text}")
        if keyword == "TARGETPATH":
            target_path = path_on_device(values[0])
        elif keyword in ("RESOURCE", "SYSTEMRESOURCE"):
            for value in values:
                real = file(line, source_dir, value)
                mmp.resources.append(Resource(real, PurePosixPath(real).stem, target_path))
        elif keyword == "MACRO":
            for value in values:
                add(mmp.macros, value)
        elif keyword in ("OPTION", "LINKEROPTION"):
            if values[0].upper() in OTHER_COMPILERS:
                continue
            if values[0].upper() != "CLANG" or len(values) < 2:
                raise line.error(f"{keyword} needs CLANG and an option: {line.text}")
            (mmp.options if keyword == "OPTION" else mmp.linker_options).extend(values[1:])
        elif keyword == "STATICLIBRARY":
            for value in values:
                add(mmp.libraries, value)
        elif keyword in ("LIBRARY", "DEBUGLIBRARY"):  # the second only for the debug build
            for value in values:
                add(mmp.imports if keyword == "LIBRARY" else mmp.debug_imports, re.sub(r"\{(\d+\.\d+)\}", lambda m: f"{{{version_number(line, m[1]):08x}}}", value))
        elif keyword in IMAGE_KEYWORDS:
            if keyword in mmp.image:
                raise line.error(f"a second {keyword}: {line.text}")
            mmp.image[keyword] = values
            if keyword == "VERSION":
                version = version_number(line, values[0])
        elif keyword == "FIRSTLIB":
            mmp.first_library = values[0]
        elif keyword == "TARGET":
            if mmp.target:
                raise line.error(f"a second TARGET, after {mmp.target}")
            mmp.target = values[0]
        elif keyword == "TARGETTYPE":
            if mmp.targettype:
                raise line.error(f"a second TARGETTYPE, after {mmp.targettype}")
            kind = values[0].lower()
            # Built alike: ECom tells its two by their UID. ani, an animation for the window server, is a DLL whose
            # .mmp file gives the UID of that type.
            mmp.targettype = {"plugin3": "plugin", "ani": "dll"}.get(kind, kind)
        elif keyword == "SOURCEPATH":
            source_dir = folder(line, values[0])
        elif keyword == "SOURCE":
            for value in values:
                wanted = join(source_dir, value)
                real = find_real(index, wanted)
                if (real or wanted) in mmp.sources:
                    raise line.error(f"{value} is named twice")
                mmp.sources.append(real or wanted)
                if real is None:
                    mmp.absent.append(wanted)
        else:
            for value in values:
                add(mmp.user if keyword == "USERINCLUDE" else mmp.system, folder(line, value))
    if skipping or block is not None:
        raise (skipping or line).error("a START has no END")
    for keyword, value in (("TARGET", mmp.target), ("TARGETTYPE", mmp.targettype)):
        if not value:
            raise BuildFileError(f"{rel}: no {keyword}")
    if "EXPLICIT" in (value.upper() for value in mmp.image.get("VERSION", [])):
        # Several versions side by side: the file's name has the number, as in t_ver1{00010001}.dll
        stem, dot, ending = mmp.target.rpartition(".")
        mmp.target = f"{stem}{{{version:08x}}}{dot}{ending}"
    return mmp
