#!/usr/bin/env python3
"""Copy components of Symbian from the mirror into symbian/ (ADR 0044).

symbian/components.txt lists them. A component is copied byte for byte from the commit in the
mirror, without its tests and documents, and UPSTREAM.md in its package says where it is from. A
component that is here already is left alone, so changes to it stay. A name that ends in /* stands
for the files of that folder without its subfolders.

Usage, from anywhere:
    py -3 symbian/buildtools/import/component.py             # copy what is missing
    py -3 symbian/buildtools/import/component.py --list      # say what is missing, with sizes
"""

from __future__ import annotations

import argparse
import io
import re
import subprocess
import sys
import tarfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

REPO = Path(__file__).resolve().parents[3]
LIST = "symbian/components.txt"
MIRROR = Path("D:/Work/noon-private/upstream")
# Folders inside a component that stay behind, unless components.txt names one itself.
LEFT_OUT = re.compile(
    r"(test\w*|\w*tests?|tsrc|t_\w+|test_\w+|testexecute|unittest\w*|doc|docs|documentation|docu|design|engineering|profiling|"
    r"bwins|bmarm|bx86|winscw|wins_switching|nga|tools_\w+|examples?|internal|cis|tef|multirofs|pcctool\w*)", re.I)


class ComponentError(Exception):
    pass


@dataclass(frozen=True)
class Component:
    package: str
    folder: str
    inf: str  # "" if it exports nothing
    flat: bool = False  # without its subfolders

    @property
    def path(self) -> str:
        return f"symbian/{self.package}/{self.folder}"

    @property
    def name(self) -> str:
        return f"{self.folder}/*" if self.flat else self.folder

    def is_here(self, repo: Path) -> bool:
        folder = repo / self.path
        return folder.is_dir() and (not self.flat or any(path.is_file() for path in folder.iterdir()))


def read_list(text: str) -> list[Component]:
    components = []
    for number, line in enumerate(text.splitlines(), 1):
        words = line.split("#", 1)[0].split()
        if not words:
            continue
        if len(words) != 3:
            raise ComponentError(f"{LIST}:{number}: needs a package, a component and a bld.inf")
        folder = words[1].strip("/")
        components.append(Component(words[0], folder.removesuffix("/*"), "" if words[2] == "-" else words[2],
                                    folder.endswith("/*")))
    return components


def left_out(path: str, component: Component) -> bool:
    """Whether a file of a component stays in the mirror."""
    inside = PurePosixPath(path).relative_to(component.folder).parts[:-1]
    return component.flat and bool(inside) or any(LEFT_OUT.fullmatch(part) for part in inside)


def mirror_of(package: str, mirror: Path) -> Path:
    found = [path for path in mirror.glob(f"oss.FCL.sf.*.{package}") if path.is_dir()]
    if len(found) != 1:
        raise ComponentError(f"{package}: {len(found)} packages in {mirror} have this name")
    return found[0]


def git(folder: Path, *words: str) -> bytes:
    done = subprocess.run(["git", "-c", "core.autocrlf=false", "-C", str(folder), *words], stdout=subprocess.PIPE)
    if done.returncode:
        raise ComponentError(f"git {words[0]} failed in {folder}")
    return done.stdout


def files_of(component: Component, source: Path) -> list[tuple[str, int]]:
    """The files to copy, with their sizes."""
    files = []
    for line in git(source, "ls-tree", "-r", "-l", "-z", "HEAD", f"{component.folder}/").decode("utf-8").split("\0"):
        if line:
            facts, path = line.split("\t", 1)
            if not left_out(path, component):
                files.append((path, int(facts.split()[3])))
    if not files:
        raise ComponentError(f"{component.path}: the mirror has no such folder (letter case counts)")
    if component.inf and f"{component.folder}/{component.inf}" not in (path for path, _ in files):
        raise ComponentError(f"{component.path}: has no {component.inf}")
    return files


def copy(component: Component, source: Path, files: list[tuple[str, int]], target: Path) -> None:
    wanted = {path for path, _ in files}
    data = git(source, "archive", "HEAD", component.folder)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive:
            if member.isfile() and member.name in wanted:
                path = target / member.name
                path.parent.mkdir(parents=True, exist_ok=True)
                content = archive.extractfile(member)
                assert content
                path.write_bytes(content.read())


def upstream_text(package: str, source: Path, components: list[Component]) -> str:
    commit, date = git(source, "log", "-1", "--format=%H %cI").decode().split()
    branch = git(source, "rev-parse", "--abbrev-ref", "HEAD").decode().strip()
    rows = "\n".join(f"- `{component.name}`" for component in components)
    return f"""<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# {package} — upstream record

Parts of a Symbian^3 package, copied byte for byte by `symbian/buildtools/import/component.py`
(ADR 0044). Changes of Noon OS are marked `NOON:` in each file; `git log` shows them.

| Field | Value |
| --- | --- |
| Repository | https://github.com/SymbianSource/{source.name} |
| Branch | `{branch}` |
| Commit | `{commit}` |
| Commit date | {date} |
| License | Eclipse Public License v1.0, or as a file's own header says |

Components, without their tests and documents:

{rows}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list", action="store_true", help="copy nothing")
    parser.add_argument("--mirror", type=Path, default=MIRROR)
    args = parser.parse_args()
    try:
        components = read_list((REPO / LIST).read_text(encoding="utf-8"))
        new = [component for component in components if not component.is_here(REPO)]
        for component in new:
            source = mirror_of(component.package, args.mirror)
            files = files_of(component, source)
            size = sum(length for _, length in files) / 1e6
            print(f"{component.path}: {len(files)} files, {size:.1f} MB")
            if not args.list:
                copy(component, source, files, REPO / "symbian" / component.package)
        if not args.list:
            for package in dict.fromkeys(component.package for component in new):
                mine = [component for component in components if component.package == package]
                (REPO / "symbian" / package / "UPSTREAM.md").write_text(
                    upstream_text(package, mirror_of(package, args.mirror), mine), encoding="utf-8", newline="\n")
    except ComponentError as err:
        print(f"FAIL: {err}", file=sys.stderr)
        return 1
    print(f"{len(new)} of {len(components)} components were missing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
