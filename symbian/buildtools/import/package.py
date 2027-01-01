#!/usr/bin/env python3
"""Put whole packages of Symbian into symbian/, one commit for each (ADR 0050).

The packages come from bare Git repositories in the mirror, each with one complete commit under the
name refs/heads/up. A file that is here already is left alone, so changes to it stay. Files are
taken as Git objects, so they are the same bytes as Symbian's.

The commits go onto a branch of their own; nothing in the working copy or on the current branch
changes. Usage, from anywhere:
    py -3 symbian/buildtools/import/package.py --list            # say what would come, with sizes
    py -3 symbian/buildtools/import/package.py --branch import   # make the commits
    ... --mirror D:/Work/noon-private/rcl3-mirror --line RCL_3   # from Symbian^3's release line, which
                                                                 # goes into symbian/rcl3/ (ADR 0053)
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
MIRROR = Path("D:/Work/noon-private/full")
GITHUB_LIMIT = 100 * 1024 * 1024  # GitHub refuses a larger file
SPECIAL = {"oss.API_REF.Public_API": "publicapi", "oss.FCL.sftools.dev.build": "devbuild"}
# Files marked "confidential and proprietary information", which a public repo cannot take back.
CLOSED = {f"symbian/adaptation/beagleboard/omap3530/beagle_drivers/{name}/": "Cypress's driver, marked as confidential"
          for name in ("wb", "medwb")}
NOTICE = "also contains confidential"  # "... information which may not be disclosed to others"


class PackageError(Exception):
    pass


@dataclass
class Package:
    source: Path  # the bare repository
    folder: str  # below the repo's root
    new: list[tuple[str, str, str, int]] = field(default_factory=list)  # mode, object, path, size
    here: int = 0  # files that the repo had already
    left_out: list[str] = field(default_factory=list)  # with the reason

    @property
    def name(self) -> str:
        return self.source.name.removesuffix(".git")


def folder_of(name: str, line: str = "") -> str:
    """Where a package goes. Those for one kind of hardware have a folder of their own: one of them
    is called Qemu, which on Windows is the same name as our symbian/qemu. So have those of the
    release line, as the same package is here from the main line."""
    if name in SPECIAL:
        return f"symbian/{SPECIAL[name]}"
    found = re.fullmatch(r"oss\.FCL\.sf\.(app|mw|os|adapt)\.([\w.]+)", name)
    if not found:
        raise PackageError(f"{name}: no rule for its folder")
    return f"symbian/{line.lower().replace('_', '') + '/' if line else ''}{'adaptation/' if found[1] == 'adapt' else ''}{found[2]}"


def choose(package: Package, files: list[tuple[str, str, str, int]], have: set[str],
           closed: set[str] = frozenset()) -> None:
    """Sort the files of a package: new, here already, or left out. `have` holds the paths of the
    repo in small letters, as Windows takes two names that differ only in their letters for one.
    `closed` holds the files of the package with the notice that they are confidential."""
    came = set()
    for mode, thing, path, size in files:
        target = f"{package.folder}/{path}"
        if target.lower() in came:
            package.left_out.append(f"{path}: on Windows the same name as another file")
        elif target.lower() in have:
            package.here += 1
        elif reason := next((CLOSED[top] for top in CLOSED if target.startswith(top)), ""):
            package.left_out.append(f"{path}: {reason}")
        elif path in closed:
            package.left_out.append(f"{path}: its own header says that it is confidential")
        elif mode == "160000":
            package.left_out.append(f"{path}: a link to another repository")
        elif size > GITHUB_LIMIT:
            package.left_out.append(f"{path}: {size / 1e6:.0f} MB, more than GitHub takes")
        else:
            package.new.append((mode, thing, target, size))
            came.add(target.lower())


def git(folder: Path, *words: str, data: bytes | None = None, index: str | None = None) -> bytes:
    env = os.environ | ({"GIT_INDEX_FILE": index} if index else {})
    done = subprocess.run(["git", "-C", str(folder), *words], input=data, stdout=subprocess.PIPE, env=env)
    if done.returncode:
        raise PackageError(f"git {words[0]} failed in {folder}")
    return done.stdout


def files_of(source: Path) -> list[tuple[str, str, str, int]]:
    files = []
    for line in git(source, "ls-tree", "-r", "-l", "-z", "up").decode("utf-8").split("\0"):
        if line:
            facts, path = line.split("\t", 1)
            mode, _, thing, size = facts.split()
            files.append((mode, thing, path, 0 if size == "-" else int(size)))
    return files


def with_notice(source: Path) -> set[str]:
    """The files of a package whose text says that they are confidential."""
    done = subprocess.run(["git", "-C", str(source), "grep", "-lIz", NOTICE, "up"], stdout=subprocess.PIPE)
    return {name.removeprefix("up:") for name in done.stdout.decode("utf-8").split("\0") if name}


def upstream_text(package: Package, line: str = "") -> str:
    commit, date = git(package.source, "log", "-1", "--format=%H %cI", "up").decode().split()
    left = "".join(f"- `{line.split(': ')[0]}`: {line.split(': ', 1)[1]}\n" for line in package.left_out)
    return f"""<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# {package.folder.removeprefix("symbian/")} — upstream record

A whole Symbian^3 package, copied byte for byte by `symbian/buildtools/import/package.py`
({"ADR 0053" if line else "ADR 0050"}). Changes of Noon OS are marked `NOON:` in each file; `git log` shows them.

| Field | Value |
| --- | --- |
| Repository | https://github.com/SymbianSource/{package.name} |
{f"| Branch | `BRANCH_{line}` |{chr(10)}" if line else ""}| Commit | `{commit}` |
| Commit date | {date} |
| License | As each file's own header says; for most, the Eclipse Public License v1.0 |
""" + (f"\nLeft out:\n\n{left}" if left else "")


def commit_all(packages: list[Package], branch: str, line: str = "") -> None:
    parent = git(REPO, "rev-parse", "HEAD").decode().strip()
    with tempfile.TemporaryDirectory() as folder:
        index = str(Path(folder) / "index")
        git(REPO, "read-tree", "HEAD", index=index)
        for package in packages:
            things = "".join(f"{thing}\n" for _, thing, _, _ in package.new).encode()
            pack = git(package.source, "pack-objects", "--stdout", "-q", data=things)
            git(REPO, "index-pack", "--stdin", data=pack)
            text = upstream_text(package, line).encode()
            record = git(REPO, "hash-object", "-w", "--stdin", data=text).decode().strip()
            lines = [f"{mode} {thing}\t{path}\0" for mode, thing, path, _ in package.new]
            lines.append(f"100644 {record}\t{package.folder}/UPSTREAM.md\0")
            git(REPO, "update-index", "--add", "-z", "--index-info", data="".join(lines).encode(), index=index)
            tree = git(REPO, "write-tree", index=index).decode().strip()
            title = f"feat: import {'' if line else 'all of '}Symbian's {package.folder.removeprefix('symbian/')}\n"
            parent = git(REPO, "commit-tree", tree, "-p", parent, "-F", "-", data=title.encode()).decode().strip()
    git(REPO, "update-ref", f"refs/heads/{branch}", parent)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list", action="store_true", help="make nothing")
    parser.add_argument("--branch", help="the branch for the commits")
    parser.add_argument("--mirror", type=Path, default=MIRROR)
    parser.add_argument("--line", default="", help="the line of Symbian that the mirror holds, if not the main one")
    args = parser.parse_args()
    if not args.list and not args.branch:
        parser.error("needs --list or --branch")
    try:
        have = {path.lower() for path in git(REPO, "ls-files", "-z", "symbian").decode("utf-8").split("\0")}
        packages = []
        for source in sorted(args.mirror.glob("oss.*.git")):
            name = source.name.removesuffix(".git")
            files = files_of(source)
            if files:
                package = Package(source, folder_of(name, args.line))
                choose(package, files, have, with_notice(source) if args.line else set())
                print(f"{package.folder}: {len(package.new)} new, {sum(f[3] for f in package.new) / 1e6:.1f} MB; "
                      f"{package.here} here already")
                print("".join(f"    left out: {line}\n" for line in package.left_out), end="")
                if package.new:
                    packages.append(package)
        print(f"{len(packages)} packages, {sum(len(p.new) for p in packages)} files, "
              f"{sum(f[3] for p in packages for f in p.new) / 1e9:.2f} GB")
        if args.branch:
            commit_all(packages, args.branch, args.line)
    except PackageError as err:
        print(f"FAIL: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
