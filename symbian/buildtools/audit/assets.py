#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Find what Avkon needs beyond its link-time dependencies (task 0.3c-3a).

Runs the deps.py walk, then looks at what a LIBRARY walk cannot see:
  * run-time plugins: each REComSession::ListImplementationsL/CreateImplementationL
    call in the reached production sources, the interface UID it names (resolved
    through #define, const TUid, TInt and enum definitions), and the ECom registration
    files (.rss with interface_uid) that implement it. An implementation is
    "production" when a production .mmp builds its .rss (START RESOURCE).
    FRAMEWORK_INTERFACES adds interfaces a framework loads through a variable (the
    multimedia framework does), so they still show up.
  * named DLLs: RLibrary::Load of a named constant in reached sources, resolved to
    the file name, and whether a production .mmp builds it.
  * fonts: typeface roles (typeface_mapping XML), font family names in reached
    sources, font files in the needed packages, and fonts named by ROM .iby files.
  * artwork: SVG and bitmap files per needed package, and the build tools that pack
    them (TOOLS): their .mmp files, whether the sources are there, prebuilt binaries.
  * language support (LANGUAGES): locale DLLs, keymaps and translated text for each
    language, Arab-region locale DLLs (ARAB_REGIONS), and mirrored layout files.

Limits: source text is read only in fully fetched packages; plugins in packages with
only build files checked out are counted from their .mmp files, without interface
UIDs. A call site that passes a variable is listed, not resolved.

Usage:
    py -3 symbian/buildtools/audit/assets.py --start avkon.dll ... --stub ... --markdown out.md
    py -3 symbian/buildtools/audit/assets.py --start avkon.dll ... --check docs/research/platform-inventory.md
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sbsv3"))

import deps  # noqa: E402
import symbuild  # noqa: E402

GENERATED_HEADING = deps.GENERATED_PREFIX + "symbian/buildtools/audit/assets.py"

SOURCE_EXTS = {".h", ".hrh", ".hpp", ".inl", ".c", ".cpp", ".rh", ".rss", ".pan"}
FONT_EXTS = {".ttf", ".otf", ".ttc", ".gdr", ".bdf", ".fnt", ".pfr", ".fon"}
IMAGE_EXTS = {".svg": "SVG", ".bmp": "BMP", ".png": "PNG", ".jpg": "JPEG", ".gif": "GIF"}
BUILD_EXTS = {".mk", ".flm", ".meta", ".mmp", ".mmh", ".inf", ".xml", ".pl", ".py", ".bat", ".cmd"}

# Interfaces a framework in the walk loads through a variable, so no call site names
# them: constant name -> the framework that loads them.
FRAMEWORK_INTERFACES = {
    "KMmfUidPluginInterfaceController": "MMF controller framework (audio playback)",
    "KMmfUidPluginInterfaceFormatDecode": "MMF audio file formats (decode)",
    "KMmfUidPluginInterfaceFormatEncode": "MMF audio file formats (encode)",
    "KMmfUidPluginInterfaceCodec": "MMF codecs",
    "KMmfUidPluginInterfaceHwDevice": "MMF hardware devices (DevSound)",
}

# Symbian TLanguage codes to report, and the ISO 3166 codes of the Arab League states
# (the region DLLs are named elocl_region_<code>.mmp).
LANGUAGES = {37: "Arabic", 1: "English"}
ARAB_REGIONS = ("ae", "bh", "dz", "eg", "iq", "jo", "kw", "lb", "ly", "ma", "mr", "om", "ps", "qa",
                "sa", "sd", "so", "sy", "tn", "ye", "dj", "km")
LOCALE_TARGET_RE = re.compile(r"elocl_(lan|col)\.0*(\d+)$")
KEYMAP_RE = re.compile(r"ptikeymappings_(\w+?)_(\d+)\.mmp$")
TRANSLATION_RE = re.compile(r"(?:_|\.)[lro]?0*(\d+)\.(?:loc|rls)$|\.[lr]0*(\d+)$")

# Build tools that turn artwork and layout data into what Avkon loads.
TOOLS = {
    "mifconv": "packs SVG and BMP icons into .mif and .mbm files",
    "svgtbinencode": "encodes SVG icons as binary SVG-T for .mif files",
    "bmconv": "packs BMP files into .mbm files",
    "aknskindesccompiler": "compiles skin descriptions into skin packages",
    "cdlcompiler": "generates CDL interface code (layouts, fonts)",
    "aknlayoutcompiler": "generates layout DLL sources from layout data",
}

ECOM_CALL_RE = re.compile(r"REComSession\s*::\s*(?:ListImplementationsL|CreateImplementationL)\s*\(\s*([^,;]*)")
DECLARATION_RE = re.compile(r"^(const\s+)?T\w+[\s&*]")
CONSTANT_RE = re.compile(r"0x[0-9a-fA-F]+|K[A-Z_0-9]\w*|[A-Z][A-Z0-9_]{2,}")
HEX_RE = re.compile(r"0x[0-9a-fA-F]+")
# NAME 0x.. / NAME = 0x.. / NAME = { 0x.. } / NAME = TUid::Uid(0x..) / NAME(0x..), or
# the same with another constant in place of the number.
DEFINE_RE = re.compile(
    r"^[ \t]*#[ \t]*define[ \t]+(\w+)[ \t]+\(?[ \t]*(?:TUid\s*::\s*Uid\s*\(\s*)?\{?\s*"
    r"(0x[0-9a-fA-F]+|[A-Za-z_]\w*)\b", re.M)
CONST_DEF_RE = re.compile(
    r"\b(K\w+|[A-Z][A-Z0-9_]{2,})\s*(?:=\s*(?:TUid\s*::\s*Uid\s*\(\s*)?\{?\s*|\(\s*)"
    r"(0x[0-9a-fA-F]+|K\w+|[A-Z][A-Z0-9_]{2,})\b")
LIT_RE = re.compile(r'_LIT\s*\(\s*(\w+)\s*,\s*"([^"]*)"\s*\)')
LOAD_RE = re.compile(r"\.\s*Load\s*\(\s*(K\w+|_L\s*\(\s*\"[^\"]*\"\s*\))")
INTERFACE_RE = re.compile(r"\binterface_uid\s*=\s*(\w+)", re.I)
IMPLEMENTATION_RE = re.compile(r"\bimplementation_uid\s*=", re.I)
DISPLAY_RE = re.compile(r'\bdisplay_name\s*=\s*"([^"]*)"', re.I)
TYPEFACE_RE = re.compile(r'<typeface_mapping\s+role="([^"]+)"\s+family="([^"]+)"(?:\s+weight="([^"]+)")?', re.I)
FONT_CONTEXT_RE = re.compile(r"\bTTypeface\b|\bTFontSpec\b|\biTypeface\b|FontProvider")
FAMILY_HINT_RE = re.compile(r"Series 60|S60|\bSans\b|ZDigi|Gothic|\bHei", re.I)
IBY_LINE_RE = re.compile(r"^\s*(?:data|file)\s*=\s*(\S+)\s+\"?([^\s\"]+)", re.I | re.M)


@dataclass
class Implementation:
    rss: str  # real path of the registration file
    count: int  # implementation_uid entries for this interface in the file
    names: list[str]  # display_name values
    mmp: str = ""  # production .mmp that builds the .rss; "" if none does
    state: str = ""  # deps.mmp_state of that .mmp


@dataclass
class Interface:
    key: str  # UID value (lower-case hex), or the constant's name if unresolved
    names: set[str] = field(default_factory=set)  # constant names that give this UID
    callers: list[str] = field(default_factory=list)  # real path:line of each call
    reason: str = ""  # for FRAMEWORK_INTERFACES: who loads it
    implementations: list[Implementation] = field(default_factory=list)

    def production(self) -> list[Implementation]:
        return [i for i in self.implementations if i.mmp]


@dataclass
class Assets:
    walk: deps.Walk
    interfaces: dict[str, Interface]
    variable_calls: list[tuple[str, str]]  # (real path:line, argument)
    unfetched_plugins: dict[str, int]  # repo with only build files -> production plugin .mmp count
    loads: dict[str, dict]  # constant -> {"files": [...], "callers": [...], "built_by": [...]}
    typefaces: list[tuple[str, str, str, str]]  # (xml, role, family, weight)
    families: dict[str, list[str]]  # family name in reached sources -> real path:line
    font_files: list[tuple[str, str]]  # (real path, epoc32 path it is exported to, or "")
    rom_fonts: list[tuple[str, str, list[str]]]  # (iby, font file name, indexed files with that name)
    images: dict[str, Counter]  # repo -> image kind -> production file count
    tools: dict[str, dict]  # tool -> {"mmps": [(path, state)], "binaries": [...], "users": [...]}
    languages: dict[int, dict] = field(default_factory=dict)  # code -> {"locale", "keymaps", "translations"}
    regions: list[tuple[str, str, str]] = field(default_factory=list)  # (.mmp, TARGET, state), Arab states
    region_count: int = 0  # region DLL .mmp files of any country
    mirrored: dict[str, int] = field(default_factory=dict)  # repo -> files named *abrw* (mirrored layouts)
    text_files: int = 0  # production .loc/.rls files in the needed packages


def looks_test(rel: str) -> bool:
    """A test or example path: deps.is_test_path, or a folder named like one."""
    if deps.is_test_path(rel):
        return True
    return any(re.search(r"test|example|^t_|^tfs$|^tef$", part, re.I) for part in rel.split("/")[1:-1])


def text_files(upstream: Path, repo: str, exts: set[str]):
    """(real path, text) of each fetched file in repo with one of exts."""
    work = upstream / repo
    for path in sorted(work.rglob("*")):
        if ".git" in path.parts or path.suffix.lower() not in exts or not path.is_file():
            continue
        text = symbuild.read_text(path)
        if text is not None:
            yield f"{repo}/{path.relative_to(work).as_posix()}", text


def resolve(name: str, defs: dict[str, set[str]], depth: int = 0) -> set[str]:
    """Hex values a constant stands for, following chains of constants."""
    if HEX_RE.fullmatch(name):
        return {name.lower()}
    if depth > 6:
        return set()
    out: set[str] = set()
    for value in defs.get(name, ()):
        if value != name:
            out |= resolve(value, defs, depth + 1)
    return out


def uid_token(arg: str) -> str | None:
    """The constant a REComSession call names, or None for a variable or a declaration."""
    arg = arg.strip()
    if DECLARATION_RE.match(arg):
        return None
    match = re.match(r"TUid\s*::\s*Uid\s*\(\s*(\w+)", arg) or re.match(r"(\w+)\s*\.\s*iUid", arg) \
        or re.fullmatch(r"(\w+)\s*\)?", arg)
    if not match:
        return None
    token = match.group(1)
    return token if CONSTANT_RE.fullmatch(token) else None


def scan(w: deps.Walk, upstream: Path) -> Assets:
    loaded = w.loaded
    assert loaded is not None
    packages = loaded.packages
    fetched = [r for r, p in packages.items() if p.full and (upstream / r).is_dir() and r != deps.PUBLIC_API]

    # One pass over the source text of fetched packages: constant definitions, _LIT
    # strings and ECom registration files.
    defs: dict[str, set[str]] = defaultdict(set)
    lits: dict[str, set[str]] = defaultdict(set)
    rss_texts: dict[str, str] = {}
    for repo in fetched:
        for real, text in text_files(upstream, repo, SOURCE_EXTS):
            for name, value in DEFINE_RE.findall(text):
                defs[name].add(value)
            for name, value in CONST_DEF_RE.findall(text):
                defs[name].add(value)
            if "_LIT" in text:
                for name, value in LIT_RE.findall(text):
                    lits[name].add(value)
            if real.lower().endswith(".rss") and INTERFACE_RE.search(text):
                rss_texts[real] = text

    # Production .mmp of each resource file.
    builder: dict[str, symbuild.Mmp] = {}
    unfetched_plugins: Counter = Counter()
    for repo, package in packages.items():
        for mmp in package.mmps:
            for res in mmp.resources:
                builder.setdefault(res.lower(), mmp)
            if not package.full and mmp.targettype in ("plugin", "plugin3", "ecomiic"):
                unfetched_plugins[repo] += 1

    # Implementations by interface.
    implementations: dict[str, list[Implementation]] = defaultdict(list)
    for real, text in sorted(rss_texts.items()):
        marks = list(INTERFACE_RE.finditer(text))
        for n, mark in enumerate(marks):
            end = marks[n + 1].start() if n + 1 < len(marks) else len(text)
            body = text[mark.end():end]
            values = resolve(mark.group(1), defs) or {mark.group(1)}
            mmp = builder.get(real.lower())
            for key in values:
                implementations[key].append(Implementation(
                    rss=real, count=len(IMPLEMENTATION_RE.findall(body)) or 1,
                    names=DISPLAY_RE.findall(body)[:3],
                    mmp=mmp.path if mmp else "", state=deps.mmp_state(mmp) if mmp else ""))

    # Call sites in reached production sources.
    interfaces: dict[str, Interface] = {}
    variable_calls: list[tuple[str, str]] = []
    load_calls: dict[str, list[str]] = defaultdict(list)
    seen_sources: set[str] = set()
    reached_sources: list[str] = []
    for mmp in w.reached:
        for src in mmp.sources:
            if src not in seen_sources:
                seen_sources.add(src)
                reached_sources.append(src)
    families: dict[str, list[str]] = defaultdict(list)
    for src in sorted(reached_sources):
        text = symbuild.read_text(upstream / src)
        if not text:
            continue
        has_library = "RLibrary" in text
        font_context = bool(FONT_CONTEXT_RE.search(text))
        for match in ECOM_CALL_RE.finditer(text):
            arg = " ".join(match.group(1).split())
            site = f"{src}:{text.count(chr(10), 0, match.start()) + 1}"
            token = uid_token(arg)
            if token is None:
                if not DECLARATION_RE.match(arg):
                    variable_calls.append((site, arg.rstrip(")").strip()))
                continue
            for key in resolve(token, defs) or {token}:
                face = interfaces.setdefault(key, Interface(key))
                face.names.add(token)
                face.callers.append(site)
        for line_no, line in enumerate(text.splitlines(), 1):
            if has_library:
                for token in LOAD_RE.findall(line):
                    load_calls[token].append(f"{src}:{line_no}")
            if font_context:
                for name, value in LIT_RE.findall(line):
                    if FAMILY_HINT_RE.search(value) and not re.search(r"[\\/:.%]", value):
                        families[value].append(f"{src}:{line_no}")
    for name, reason in FRAMEWORK_INTERFACES.items():
        for key in resolve(name, defs) or {name}:
            face = interfaces.setdefault(key, Interface(key))
            face.names.add(name)
            face.reason = reason
    for key, face in interfaces.items():
        face.implementations = sorted(implementations.get(key, []), key=lambda i: i.rss.lower())

    # Named DLLs.
    targets: dict[str, list[str]] = defaultdict(list)
    for repo, package in packages.items():
        for mmp in package.mmps:
            for target in mmp.targets:
                targets[target].append(mmp.path)
    loads: dict[str, dict] = {}
    for token, callers in sorted(load_calls.items()):
        literal = re.match(r'_L\s*\(\s*"([^"]*)"', token)
        files = [literal.group(1)] if literal else sorted(lits.get(token, ()))
        names = sorted({PurePosixPath(f.replace("\\", "/")).name.lower() for f in files})
        built = sorted({m for n in names for m in targets.get(n if "." in n else n + ".dll", [])})
        loads[token] = {"files": files, "callers": callers, "built_by": built}

    # Fonts and artwork, from the needed packages.
    needed = deps.needed_sorted(w)
    exported = {real: virtual for virtual, real in loaded.index.exact.items() if virtual.startswith("epoc32/")}
    typefaces: list[tuple[str, str, str, str]] = []
    rom_fonts: list[tuple[str, str, list[str]]] = []
    font_files: list[tuple[str, str]] = []
    images: dict[str, Counter] = {}
    for repo in needed:
        meta = json.loads((upstream / "meta" / f"{repo}.json").read_text(encoding="utf-8"))
        counts: Counter = Counter()
        for path in sorted(meta["files"]):
            real = f"{repo}/{path}"
            ext = PurePosixPath(path).suffix.lower()
            if ext in FONT_EXTS:
                font_files.append((real, exported.get(real, "")))
            elif ext in IMAGE_EXTS and not looks_test(real):
                counts[IMAGE_EXTS[ext]] += 1
        if counts:
            images[repo] = counts
        if repo not in fetched:
            continue
        for real, text in text_files(upstream, repo, {".xml", ".iby"}):
            if looks_test(real) or "test" in PurePosixPath(real).name.lower():
                continue
            if real.lower().endswith(".xml"):
                typefaces += [(real, role, family, weight) for role, family, weight in TYPEFACE_RE.findall(text)]
                continue
            for source, _target in IBY_LINE_RE.findall(text):
                name = PurePosixPath(source.replace("\\", "/")).name
                if PurePosixPath(name).suffix.lower() in FONT_EXTS:
                    rom_fonts.append((real, name, sorted(loaded.by_name.get(name.lower(), []))))

    # Build tools.
    tools: dict[str, dict] = {}
    users: dict[str, list[str]] = defaultdict(list)
    for repo in needed:
        for real, text in text_files(upstream, repo, BUILD_EXTS):
            if looks_test(real):
                continue
            lower = text.lower()
            for tool in TOOLS:
                if tool in lower and not PurePosixPath(real).name.lower().startswith(tool):
                    users[tool].append(real)
    for tool in TOOLS:
        mmps = []
        for name, reals in sorted(loaded.by_name.items()):
            if name.startswith(tool) and name.endswith(".mmp"):
                for real in sorted(reals):
                    if looks_test(real):
                        continue
                    mmp = symbuild.parse_mmp(upstream, real, loaded.index)
                    mmps.append((real, deps.mmp_state(mmp)))
        binaries = sorted(r for name, reals in loaded.by_name.items()
                          if name.startswith(tool) and name.endswith(".exe") for r in reals)
        tools[tool] = {"mmps": mmps, "binaries": binaries, "users": sorted(users[tool])}

    # Language support.
    languages: dict[int, dict] = {code: {"locale": [], "keymaps": [], "translations": []} for code in LANGUAGES}
    regions: list[tuple[str, str, str]] = []
    region_count = 0
    for repo, package in packages.items():
        for mmp in package.mmps:
            name = PurePosixPath(mmp.path).name.lower()
            if name.startswith("elocl_region_"):
                region_count += 1
                if name.removeprefix("elocl_region_").removesuffix(".mmp") in ARAB_REGIONS:
                    regions.append((mmp.path, mmp.target, deps.mmp_state(mmp)))
            for target in mmp.targets:
                match = LOCALE_TARGET_RE.match(target)
                if match and int(match.group(2)) in languages:
                    languages[int(match.group(2))]["locale"].append((mmp.path, target, deps.mmp_state(mmp)))
    needed_set = set(needed)
    mirrored: Counter = Counter()
    text_count = 0
    for name, reals in sorted(loaded.by_name.items()):
        keymap = KEYMAP_RE.match(name)
        translation = TRANSLATION_RE.search(name)
        for real in sorted(reals):
            if looks_test(real):
                continue
            if keymap and int(keymap.group(2)) in languages:
                languages[int(keymap.group(2))]["keymaps"].append((keymap.group(1).upper(), real))
            if translation and int(translation.group(1) or translation.group(2)) in languages:
                languages[int(translation.group(1) or translation.group(2))]["translations"].append(real)
            if deps.repo_of(real) in needed_set:
                if "abrw" in name:
                    mirrored[deps.repo_of(real)] += 1
                if name.endswith((".loc", ".rls")):
                    text_count += 1

    return Assets(
        walk=w, interfaces=interfaces, variable_calls=variable_calls,
        unfetched_plugins=dict(unfetched_plugins), loads=loads, typefaces=typefaces,
        families=dict(families), font_files=font_files, rom_fonts=rom_fonts, images=images, tools=tools,
        languages=languages, regions=sorted(regions), region_count=region_count,
        mirrored=dict(mirrored), text_files=text_count,
    )


# --- Output ------------------------------------------------------------------------------
def interface_order(a: Assets) -> list[Interface]:
    # The UID comes last: two interfaces may share a name.
    return sorted(a.interfaces.values(), key=lambda f: (bool(f.reason), sorted(f.names)[0].lower(), f.key))


def where(a: Assets, real: str) -> str:
    """'walk' if the package is needed by the walk, else 'outside'."""
    return "walk" if deps.repo_of(real) in a.walk.needed else "outside"


def cite_line(a: Assets, site: str) -> str:
    """A markdown link to path:line."""
    real, _, line = site.rpartition(":")
    repo, _, rest = real.partition("/")
    package = a.walk.packages.get(repo)
    short = rest.rsplit("/", 1)[-1] + ":" + line
    url = package.link(rest) + f"#L{line}" if package and package.url else ""
    return f"[`{short}`]({url})" if url else f"`{short}`"


def cite_folder(a: Assets, real: str) -> str:
    """A markdown link to a folder at its package's indexed commit."""
    repo, _, rest = real.partition("/")
    package = a.walk.packages.get(repo)
    url = f"{package.url}/tree/{package.commit}/{rest}" if package and package.url else ""
    return f"[`{real}`]({url})" if url else f"`{real}`"


def print_summary(a: Assets) -> None:
    faces = interface_order(a)
    print(f"Run-time needs of the walk from {a.walk.root} ({len(a.walk.needed)} packages)")
    print(f"  plugin interfaces {len(faces)}; call sites with a variable UID {len(a.variable_calls)}")
    for f in faces:
        prod = f.production()
        print(f"    {f.key:<12} {', '.join(sorted(f.names)):<45} production {len(prod):>3} "
              f"(outside walk {sum(1 for i in prod if where(a, i.rss) == 'outside')}), "
              f"other {len(f.implementations) - len(prod)}")
    print(f"  named DLL loads {len(a.loads)}")
    print(f"  typeface roles {len(a.typefaces)}; family names in sources {len(a.families)}; "
          f"font files {len(a.font_files)} (exported {sum(1 for _, e in a.font_files if e)}); "
          f"ROM font lines {len(a.rom_fonts)}")
    images = Counter()
    for c in a.images.values():
        images.update(c)
    print("  production images " + ", ".join(f"{k} {v}" for k, v in sorted(images.items())))
    for tool, info in a.tools.items():
        print(f"  tool {tool:<20} mmp {len(info['mmps'])} {[s for _, s in info['mmps']]} "
              f"binaries {len(info['binaries'])} used by {len(info['users'])}")


def markdown(a: Assets) -> str:
    w = a.walk
    out: list[str] = []
    add = out.append
    start = f" --start {' '.join(w.start)}" if w.start else ""
    start += f" --stub {' '.join(w.stubs)}" if w.stubs else ""
    add(f"{GENERATED_HEADING} --root {w.root}{start}")
    add("")
    add("Do not edit this section by hand; rerun the tool. Links point at each package's indexed commit.")
    add("")
    add(f"Same walk as the `deps.py` section with the same arguments: {len(w.needed)} packages, "
        f"{w.mmps_reached} production .mmp files reached.")
    add("")

    faces = interface_order(a)
    add("### Run-time plugin interfaces")
    add("")
    add("Interfaces the reached sources load through ECom, then interfaces the multimedia framework "
        "loads through a variable. **Production** implementations are built by a production .mmp "
        "for a device (START RESOURCE); **outside** means the implementing package is not in the walk; "
        "**other** are registration files no production device .mmp builds: tests, examples, "
        "emulator-only .mmp files, or files a makefile builds.")
    add("")
    add("| Interface | UID | Loaded from | Production | Outside | Other |")
    add("| --- | --- | --- | ---: | ---: | ---: |")
    for f in faces:
        prod = f.production()
        uid = f"`{f.key}`" if HEX_RE.fullmatch(f.key) else "unresolved"
        loaded_from = f.reason or (cite_line(a, f.callers[0]) + (f" +{len(f.callers) - 1}" if len(f.callers) > 1 else ""))
        add(f"| {', '.join(f'`{n}`' for n in sorted(f.names))} | {uid} | {loaded_from} | {len(prod)} | "
            f"{sum(1 for i in prod if where(a, i.rss) == 'outside')} | {len(f.implementations) - len(prod)} |")
    add("")
    add("Production implementations, up to 12 per interface:")
    add("")
    add("| Interface | Registration file | Implementations | Names | .mmp state | Package |")
    add("| --- | --- | ---: | --- | --- | --- |")
    for f in faces:
        prod = f.production()
        label = sorted(f.names)[0]
        if not prod:
            add(f"| `{label}` | none | 0 | | | |")
            continue
        for impl in prod[:12]:
            names = "; ".join(n.replace("|", "/") for n in impl.names)
            add(f"| `{label}` | {deps.cite(w, impl.rss, impl.rss.rsplit('/', 1)[-1])} | {impl.count} | {names} | "
                f"{impl.state} | `{deps.repo_of(impl.rss)}`{' (outside)' if where(a, impl.rss) == 'outside' else ''} |")
        if len(prod) > 12:
            add(f"| `{label}` | and {len(prod) - 12} more | | | | |")
    add("")
    by_file: dict[str, list[str]] = defaultdict(list)
    for site, _arg in a.variable_calls:
        real, _, line = site.rpartition(":")
        by_file[real].append(line)
    add(f"Call sites that pass a variable UID: {len(a.variable_calls)} in {len(by_file)} files "
        "(framework code that takes the UID from its caller, or loads an implementation it listed): "
        + ", ".join(cite_line(a, f"{real}:{lines[0]}") + (f" +{len(lines) - 1}" if len(lines) > 1 else "")
                    for real, lines in by_file.items()) + ".")
    add("")
    if a.unfetched_plugins:
        add("Production plugin .mmp files in packages with only build files checked out (not scanned): "
            + ", ".join(f"`{r}` {n}" for r, n in sorted(a.unfetched_plugins.items())) + ".")
        add("")

    add("### DLLs loaded by name")
    add("")
    add("| Constant | File | Loaded from | Built by |")
    add("| --- | --- | --- | --- |")
    for token, info in a.loads.items():
        files = ", ".join(f"`{f}`" for f in info["files"]) or "unresolved"
        built = ", ".join(deps.cite(w, m, m.rsplit("/", 1)[-1]) for m in info["built_by"]) or "no production .mmp"
        add(f"| `{' '.join(token.split())}` | {files} | {cite_line(a, info['callers'][0])} | {built} |")
    add("")

    add("### Fonts")
    add("")
    add("Typeface roles (`typeface_mapping` in production XML files):")
    add("")
    add("| Family | Roles | Files |")
    add("| --- | --- | --- |")
    roles: dict[str, list[str]] = defaultdict(list)
    xmls: dict[str, list[str]] = defaultdict(list)
    for xml, role, family, weight in a.typefaces:
        role = f"{role} ({weight})" if weight else role
        if role not in roles[family]:
            roles[family].append(role)
        if xml not in xmls[family]:
            xmls[family].append(xml)
    for family in roles:
        add(f"| {family} | {', '.join(roles[family])} | "
            + ", ".join(deps.cite(w, x, x.rsplit('/', 1)[-1].removeprefix('typefaces_s60_').removesuffix('.xml'))
                        for x in xmls[family]) + " |")
    add("")
    add("Font family names in reached sources (`_LIT` strings in files that build font specs):")
    add("")
    add("| Family | Places | First |")
    add("| --- | ---: | --- |")
    for family, sites in sorted(a.families.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        add(f"| {family} | {len(sites)} | {cite_line(a, sites[0])} |")
    add("")
    add(f"Fonts named by ROM `.iby` files ({len(a.rom_fonts)} lines):")
    add("")
    add("| `.iby` | Font file | In the mirror |")
    add("| --- | --- | --- |")
    for iby, name, found in a.rom_fonts:
        there = ", ".join(deps.cite(w, f, f.split("/", 1)[0]) for f in found) or "no"
        add(f"| {deps.cite(w, iby, iby.rsplit('/', 1)[-1])} | `{name}` | {there} |")
    add("")
    exported = [(r, e) for r, e in a.font_files if e]
    add(f"Font files in the needed packages: {len(a.font_files)}, {len(exported)} of them exported "
        "by a bld.inf. By folder:")
    add("")
    add("| Folder | Files | Exported | Test path |")
    add("| --- | ---: | ---: | --- |")
    folders: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for real, exp in a.font_files:
        folders[str(PurePosixPath(real).parent)].append((real, exp))
    for folder, files in sorted(folders.items()):
        add(f"| {cite_folder(a, folder)} | {len(files)} | {sum(1 for _, e in files if e)} | "
            f"{'yes' if looks_test(files[0][0]) else 'no'} |")
    add("")

    add("### Artwork")
    add("")
    add("Image files outside test and example folders, by needed package:")
    add("")
    kinds = sorted({k for c in a.images.values() for k in c})
    add("| Package | " + " | ".join(kinds) + " |")
    add("| --- | " + " | ".join("---:" for _ in kinds) + " |")
    for repo, counts in sorted(a.images.items(), key=lambda kv: -sum(kv[1].values())):
        add(f"| `{repo}` | " + " | ".join(str(counts.get(k, 0)) for k in kinds) + " |")
    add("")
    add("Build tools for artwork and layouts. **Used by**: production build files in the needed "
        "packages that name the tool.")
    add("")
    add("| Tool | Does | .mmp (state) | Prebuilt | Used by |")
    add("| --- | --- | --- | --- | --- |")
    for tool, info in a.tools.items():
        mmps = ", ".join(f"{deps.cite(w, m, m.split('/', 1)[0].replace('oss.FCL.sf.', ''))} ({s})"
                         for m, s in info["mmps"]) or "none"
        binaries = ", ".join(deps.cite(w, b, b.rsplit("/", 1)[-1]) for b in info["binaries"]) or "none"
        used = f"{len(info['users'])}" + (f", e.g. {deps.cite(w, info['users'][0], info['users'][0].rsplit('/', 1)[-1])}"
                                          if info["users"] else "")
        add(f"| `{tool}` | {TOOLS[tool]} | {mmps} | {binaries} | {used} |")
    add("")
    out.extend(language_markdown(a))
    return "\n".join(out) + "\n"


def language_markdown(a: Assets) -> list[str]:
    w = a.walk
    out = ["### Language support", ""]
    out.append("Production .mmp files and files outside test folders, in every indexed package. "
               "Language codes are Symbian `TLanguage` values.")
    out.append("")
    out.append("| Language | Locale DLLs (state) | Keymaps by keyboard type | Translated text files |")
    out.append("| --- | --- | --- | --- |")
    for code, name in LANGUAGES.items():
        info = a.languages.get(code, {"locale": [], "keymaps": [], "translations": []})
        locale = ", ".join(f"{deps.cite(w, m, t)} ({s})" for m, t, s in info["locale"]) or "none"
        kinds = Counter(k for k, _ in info["keymaps"])
        keymaps = ", ".join(f"{k} {n}" for k, n in sorted(kinds.items())) or "none"
        texts = ", ".join(deps.cite(w, f, f.rsplit("/", 1)[-1]) for f in info["translations"][:6])
        texts = f"{len(info['translations'])}" + (f": {texts}" if texts else "")
        out.append(f"| {name} ({code}) | {locale} | {keymaps} | {texts} |")
    out.append("")
    out.append(f"Region DLLs: {a.region_count} in all; for Arab League states: "
               + (", ".join(f"{deps.cite(w, m, t)} ({s})" for m, t, s in a.regions) or "none") + ".")
    out.append("")
    out.append(f"Text files (`.loc`, `.rls`) outside test folders in the needed packages: {a.text_files}. "
               "Mirrored (`abrw`) layout files in the needed packages: "
               + (", ".join(f"`{r}` {n}" for r, n in sorted(a.mirrored.items())) or "none") + ".")
    return out


def to_json(a: Assets) -> dict:
    return {
        "interfaces": {f.key: {"names": sorted(f.names), "callers": f.callers, "reason": f.reason,
                               "implementations": [vars(i) for i in f.implementations]}
                       for f in interface_order(a)},
        "variable_calls": a.variable_calls,
        "loads": a.loads,
        "typefaces": a.typefaces,
        "families": a.families,
        "font_files": a.font_files,
        "rom_fonts": a.rom_fonts,
        "images": {r: dict(c) for r, c in a.images.items()},
        "tools": a.tools,
        "languages": a.languages,
        "regions": a.regions,
        "mirrored": a.mirrored,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--upstream", type=Path, default=deps.DEFAULT_UPSTREAM)
    parser.add_argument("--root", default="oss.FCL.sf.mw.classicui")
    parser.add_argument("--start", nargs="*", default=[], metavar="TARGET")
    parser.add_argument("--stub", nargs="*", default=[], metavar="LIB")
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--check", type=Path, metavar="REPORT",
                        help="fail if REPORT's section for this walk differs from a fresh run")
    args = parser.parse_args()
    if not (args.upstream / "meta").is_dir():
        print(f"assets: no index at {args.upstream}; run scripts/fetch-upstream.py index", file=sys.stderr)
        return 2
    a = scan(deps.walk(args.upstream, args.root, args.start, args.stub), args.upstream)
    print_summary(a)
    section = markdown(a).rstrip("\n") + "\n"
    if args.markdown:
        args.markdown.write_text(section, encoding="utf-8", newline="\n")
        print(f"Wrote {args.markdown}")
    if args.json:
        args.json.write_text(json.dumps(to_json(a), indent=1), encoding="utf-8")
        print(f"Wrote {args.json}")
    if args.check:
        current = deps.report_section(args.check.read_text(encoding="utf-8"), section.splitlines()[0])
        if current != section:
            print(f"\nassets: {args.check} is out of date for this walk; regenerate its section", file=sys.stderr)
            return 1
        print(f"\n{args.check}: section is up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
