#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Find every Symbian package a root package needs (task 0.3c).

Works on the private upstream mirror made by scripts/fetch-upstream.py:
  <upstream>/repos.json        repo metadata ("list")
  <upstream>/meta/<repo>.json  every path and blob size at HEAD ("index")
  <upstream>/<repo>/           a clone: build files only, or all files after "fetch"

All indexed repos are loaded into one file index with one shared virtual epoc32 tree,
as in a real Symbian build, using the bld.inf/.mmp code from audit.py. Then:
  * link walk: from the root package's production .mmp files (PRJ_MMPFILES, not test
    folders), follow LIBRARY/STATICLIBRARY to the .mmp that builds each .lib, and on
    from there. A .lib no indexed .mmp builds is reported as missing.
  * header walk: in fully fetched repos only, follow #include from each reached .mmp's
    sources and map every header to the package that exports it. Generated headers
    (.rsg, .mbg) map to the package whose build makes them.

Limits: DLLs loaded at run time (ECom plugins, LoadLibrary) do not appear in LIBRARY
lines; every #if branch counts.

Usage:
    py -3 noon/tools/audit/deps.py --root oss.FCL.sf.mw.classicui
    py -3 noon/tools/audit/deps.py --root oss.FCL.sf.mw.classicui --markdown out.md --json out.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))

import audit  # noqa: E402

DEFAULT_UPSTREAM = Path(__file__).resolve().parents[3].parent / "noon-private" / "upstream"
PUBLIC_API = "oss.API_REF.Public_API"  # an epoc32/include tree, no build files
TEST_DIRS = {"tsrc", "test", "tests", "testapps", "testapp"}
MBG_RE = re.compile(r"([\w-]+)\.mbg\b", re.I)


class TrackingIndex(audit.FileIndex):
    """A FileIndex that records when two packages export the same virtual path."""

    def __init__(self) -> None:
        super().__init__()
        self.collisions: list[tuple[str, str, str]] = []

    def add(self, path: str, real: str) -> None:
        old = self.exact.get(path)
        if old is not None and old != real and path.startswith("epoc32/"):
            self.collisions.append((path, old, real))
        super().add(path, real)


def repo_of(real: str) -> str:
    return real.split("/", 1)[0]


def is_test_path(rel: str) -> bool:
    return any(part.lower() in TEST_DIRS for part in rel.split("/")[1:-1])


@dataclass
class Package:
    name: str
    layer: str = ""
    url: str = ""
    size_kb: int = 0
    commit: str = ""
    tree_bytes: int = 0
    full: bool = False  # all files checked out, not just build files
    mmps: list[audit.Mmp] = field(default_factory=list)
    test_mmps: int = 0


@dataclass
class Walk:
    root: str
    start: list[str]  # root .mmp TARGETs walked from; empty means all of them
    packages: dict[str, Package]
    needed: dict[str, str]  # repo -> first reason it is needed
    depth: dict[str, int]
    lib_users: dict[str, set[str]]  # .lib -> .mmp files that link it
    missing_libs: dict[str, set[str]]  # .lib no indexed .mmp builds -> its users
    ambiguous_libs: dict[str, set[str]]  # .lib built in several repos -> those repos
    header_edges: dict[str, set[str]]  # repo -> repos whose headers it includes
    headers_public_only: dict[str, set[str]]  # header only in the Public API tree -> includers
    headers_missing: dict[str, set[str]]  # header found nowhere -> includers
    collisions: int
    mmps_reached: int


def is_full_checkout(work: Path) -> bool:
    """True unless git's sparse checkout is on (git may keep it in config.worktree)."""
    if not (work / ".git").is_dir():
        return work.is_dir()  # a plain folder (tests) counts as full
    for name in ("config.worktree", "config"):
        config = work / ".git" / name
        if config.is_file():
            text = config.read_text(encoding="utf-8", errors="replace").lower()
            if re.search(r"sparsecheckout\s*=\s*true", text):
                return False
    return True


def load(upstream: Path) -> tuple[TrackingIndex, dict[str, Package], dict[str, set[str]]]:
    rows = {}
    repos_json = upstream / "repos.json"
    if repos_json.is_file():
        rows = {r["name"]: r for r in json.loads(repos_json.read_text(encoding="utf-8"))}
    index = TrackingIndex()
    packages: dict[str, Package] = {}
    public_paths: list[str] = []
    bld_infs: dict[str, list[str]] = defaultdict(list)
    for meta_path in sorted((upstream / "meta").glob("*.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        name = meta["name"]
        row = rows.get(name, {})
        packages[name] = Package(
            name=name, layer=row.get("layer", ""), url=row.get("url", ""),
            size_kb=row.get("size_kb", 0), commit=meta["commit"], tree_bytes=meta["tree_bytes"],
            full=is_full_checkout(upstream / name),
        )
        for path in sorted(meta["files"]):
            real = f"{name}/{path}"
            index.add(real, real)
            if name == PUBLIC_API and path.lower().startswith("epoc32/"):
                public_paths.append(real)
            elif PurePosixPath(path).name.lower() == "bld.inf":
                bld_infs[name].append(real)

    # Exports, then .mmp files, package by package.
    seen: set[str] = set()
    for name, package in packages.items():
        exports = audit.Exports()
        for inf in bld_infs[name]:
            audit.parse_bld_inf(upstream, inf, index, exports, seen)
        production = [m for m in dict.fromkeys(exports.mmps) if not is_test_path(m)]
        package.test_mmps = len(set(exports.test_mmps)) + len(exports.mmps) - len(production)
        package.mmps = [audit.parse_mmp(upstream, m, index) for m in production]

    # The Public API tree goes in last, so a real export always wins.
    for real in public_paths:
        virtual = real.split("/", 1)[1]
        if virtual not in index.exact:
            index.add(virtual, real)

    # Generated headers: .rsg/.mbg from .mmp START blocks, .mbg named in makefiles.
    generated: dict[str, set[str]] = defaultdict(set)
    for name, package in packages.items():
        for mmp in package.mmps:
            for header in mmp.generated:
                generated[header].add(name)
        work = upstream / name
        if work.is_dir():
            for path in work.rglob("*"):
                if ".git" in path.parts:
                    continue
                if path.suffix.lower() in (".mk", ".inf") and path.is_file():
                    text = audit.read_text(path) or ""
                    for stem in MBG_RE.findall(text):
                        generated[stem.lower() + ".mbg"].add(name)
    return index, packages, generated


LAYER_RANK = {"os": 0, "mw": 1, "adapt": 2, "app": 3}


def choose_provider(linker: str, repos: set[str], needed: dict[str, str], packages: dict[str, Package]) -> str:
    """One package for a .lib that several build: the linking package, else one already
    needed, else the lowest layer (os before mw before adapt reference code before app)."""
    if linker in repos:
        return linker
    already = sorted(r for r in repos if r in needed)
    if already:
        return already[0]
    return min(repos, key=lambda r: (LAYER_RANK.get(packages[r].layer, 9), r))


def walk(upstream: Path, root: str, start: list[str] | None = None) -> Walk:
    """Walk from the root package's production .mmp files, or only those whose TARGET is
    in start (e.g. ["avkon.dll"])."""
    index, packages, generated = load(upstream)
    if root not in packages:
        sys.exit(f"deps: {root} is not indexed under {upstream}")
    roots = packages[root].mmps
    if start:
        wanted = {s.lower() for s in start}
        roots = [m for m in roots if m.target in wanted]
        missing = wanted - {m.target for m in roots}
        if missing:
            sys.exit(f"deps: no production .mmp in {root} builds {', '.join(sorted(missing))}")

    lib_providers: dict[str, list[tuple[str, audit.Mmp]]] = defaultdict(list)
    for name, package in packages.items():
        for mmp in package.mmps:
            lib = mmp.import_lib()
            if lib:
                lib_providers[lib].append((name, mmp))

    needed = {root: "root package"}
    depth = {root: 0}
    lib_users: dict[str, set[str]] = defaultdict(set)
    missing_libs: dict[str, set[str]] = defaultdict(set)
    ambiguous: dict[str, set[str]] = {}
    queue = deque((root, mmp) for mmp in roots)
    done: set[str] = set()
    reached: list[audit.Mmp] = []
    while queue:
        repo, mmp = queue.popleft()
        if mmp.path in done:
            continue
        done.add(mmp.path)
        reached.append(mmp)
        for lib in sorted(mmp.libraries):
            lib_users[lib].add(mmp.path)
            providers = lib_providers.get(lib)
            if not providers:
                missing_libs[lib].add(mmp.path)
                continue
            repos = {p[0] for p in providers}
            if len(repos) > 1:
                ambiguous[lib] = repos
            best_repo = choose_provider(repo, repos, needed, packages)
            chosen = [p for p in providers if p[0] == best_repo]
            for prov_repo, prov_mmp in chosen:
                if prov_repo not in needed:
                    needed[prov_repo] = f"{lib} (linked by {mmp.path})"
                    depth[prov_repo] = depth[repo] + 1
                queue.append((prov_repo, prov_mmp))

    # Header walk, in fully checked-out repos only.
    texts: dict[str, str | None] = {}

    def text_of(rel: str) -> str | None:
        if rel not in texts:
            texts[rel] = audit.read_text(upstream / rel)
        return texts[rel]

    header_edges: dict[str, set[str]] = defaultdict(set)
    public_only: dict[str, set[str]] = defaultdict(set)
    missing_headers: dict[str, set[str]] = defaultdict(set)
    best: dict[tuple[str, str], audit.IncludeResult] = {}
    for mmp in reached:
        repo = repo_of(mmp.path)
        if not packages[repo].full:
            continue
        audit.follow_includes(index, text_of, mmp.sources, mmp.user, mmp.system, best)
    for (includer, inc), result in sorted(best.items()):
        src_repo = repo_of(includer)
        name = inc[1:].replace("\\", "/")
        if result.kind == "computed":
            continue
        if result.target:
            target_repo = repo_of(result.target)
            if target_repo == PUBLIC_API:
                public_only[name].add(includer)
            elif target_repo != src_repo:
                header_edges[src_repo].add(target_repo)
                if target_repo not in needed:
                    needed[target_repo] = f"header {name} (included by {includer})"
                    depth[target_repo] = depth[src_repo] + 1
            continue
        makers = generated.get(PurePosixPath(name).name.lower())
        if makers:
            for maker in sorted(makers - {src_repo}):
                header_edges[src_repo].add(maker)
                if maker not in needed:
                    needed[maker] = f"generated header {name} (included by {includer})"
                    depth[maker] = depth[src_repo] + 1
        else:
            missing_headers[name].add(includer)

    return Walk(
        root=root, start=sorted(start or []), packages=packages, needed=needed, depth=depth, lib_users=dict(lib_users),
        missing_libs=dict(missing_libs), ambiguous_libs=ambiguous, header_edges=dict(header_edges),
        headers_public_only=dict(public_only), headers_missing=dict(missing_headers),
        collisions=len(index.collisions), mmps_reached=len(reached),
    )


# --- Output ------------------------------------------------------------------------------
def mb(n_bytes: float) -> str:
    return f"{n_bytes / 1024 / 1024:.1f}"


def needed_sorted(w: Walk) -> list[str]:
    return sorted(w.needed, key=lambda r: (w.depth[r], r.lower()))


def sizes(w: Walk) -> tuple[int, int]:
    tree = sum(w.packages[r].tree_bytes for r in w.needed)
    github = sum(w.packages[r].size_kb for r in w.needed) * 1024
    return tree, github


def print_summary(w: Walk) -> None:
    tree, github = sizes(w)
    print(f"Dependency walk from {w.root}" + (f" ({', '.join(w.start)})" if w.start else " (all production .mmp)"))
    print(f"  indexed packages {len(w.packages)}; production .mmp reached {w.mmps_reached}")
    print(f"  packages needed  {len(w.needed)}")
    for repo in needed_sorted(w):
        p = w.packages[repo]
        state = "full" if p.full else "index"
        print(f"    {w.depth[repo]}  {repo:<45} {mb(p.tree_bytes):>7} MB  {state:<5}  {w.needed[repo]}")
    print(f"  libraries linked {len(w.lib_users)}; built by no indexed package {len(w.missing_libs)}; "
          f"built in several packages {len(w.ambiguous_libs)}")
    print(f"  headers only in the Public API tree {len(w.headers_public_only)}; found nowhere {len(w.headers_missing)}")
    print(f"  export collisions between packages {w.collisions}")
    print(f"  size of needed packages: {mb(tree)} MB checked out at HEAD; "
          f"{mb(github)} MB on GitHub (with history)")


def markdown(w: Walk, upstream_label: str = "../noon-private/upstream") -> str:
    tree, github = sizes(w)
    out: list[str] = []
    add = out.append
    start = f" --start {' '.join(w.start)}" if w.start else ""
    add(f"## Generated by noon/tools/audit/deps.py --root {w.root}{start}")
    add("")
    add("Walked from " + (", ".join(f"`{t}`" for t in w.start) if w.start
                          else "every production .mmp") + f" in `{w.root}`.")
    add("")
    add(f"Indexed packages: {len(w.packages)} (`os`, `mw`, `adapt` and `app` layers plus the "
        f"Public API tree). Production .mmp files reached by the link walk: {w.mmps_reached}. Export "
        f"collisions between packages: {w.collisions}.")
    add("")
    add("### Packages needed")
    add("")
    add("Depth 0 is the root. The reason is the first link or header that pulled the package in. "
        "Size is the checked-out size at HEAD; GitHub's figure includes history.")
    add("")
    add("| Depth | Package | Layer | Production .mmp | Size (MB) | GitHub (MB) | Reason |")
    add("| --- | --- | --- | --- | --- | --- | --- |")
    for repo in needed_sorted(w):
        p = w.packages[repo]
        link = f"[{repo}]({p.url})" if p.url else f"`{repo}`"
        reason = w.needed[repo].replace("|", "\\|")
        add(f"| {w.depth[repo]} | {link} | {p.layer} | {len(p.mmps)} | {mb(p.tree_bytes)} "
            f"| {p.size_kb / 1024:.1f} | {reason} |")
    add(f"| | **Total** | | | **{mb(tree)}** | **{mb(github)}** | |")
    add("")
    add("### Libraries no indexed package builds")
    add("")
    add("Linked by the walk, but no production .mmp in the indexed packages has that TARGET. "
        "Candidates for binary-only or unreleased components, or for packages outside the "
        "indexed layers.")
    add("")
    if w.missing_libs:
        add("| Library | Linked by (.mmp files) | Example |")
        add("| --- | --- | --- |")
        for lib, users in sorted(w.missing_libs.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            add(f"| `{lib}` | {len(users)} | `{sorted(users)[0]}` |")
    else:
        add("None.")
    add("")
    if w.ambiguous_libs:
        add("Libraries built in more than one package. The walk takes one: the linking package, "
            "else a package already needed, else the lowest layer (os, mw, adapt, app): "
            + "; ".join(f"`{lib}` ({', '.join(sorted(r))})" for lib, r in sorted(w.ambiguous_libs.items())))
        add("")
    add("### Headers")
    add("")
    full = sorted(r for r in w.needed if w.packages[r].full)
    add("Followed only in fully fetched packages: " + (", ".join(f"`{r}`" for r in full) or "none") + ".")
    add("")
    for title, table in (("Only in the Public API tree (header published, source not found)", w.headers_public_only),
                         ("Found nowhere", w.headers_missing)):
        add(f"{title}: {len(table)}")
        add("")
        if table:
            add("| Header | Included by (files) | Example |")
            add("| --- | --- | --- |")
            for name, users in sorted(table.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:60]:
                add(f"| `{name}` | {len(users)} | `{sorted(users)[0]}` |")
            if len(table) > 60:
                add(f"| ... {len(table) - 60} more | | |")
            add("")
    add("### Fetch estimate")
    add("")
    add(f"A shallow fetch of the {len(w.needed)} needed packages checks out {mb(tree)} MB "
        f"(GitHub reports {mb(github)} MB with history). Target folder: `{upstream_label}`.")
    add("")
    return "\n".join(out)


def to_json(w: Walk) -> dict:
    tree, github = sizes(w)
    return {
        "root": w.root,
        "start": w.start,
        "needed": {r: {"depth": w.depth[r], "reason": w.needed[r], "tree_bytes": w.packages[r].tree_bytes,
                       "commit": w.packages[r].commit} for r in needed_sorted(w)},
        "missing_libs": {k: sorted(v) for k, v in sorted(w.missing_libs.items())},
        "ambiguous_libs": {k: sorted(v) for k, v in sorted(w.ambiguous_libs.items())},
        "headers_public_only": {k: sorted(v) for k, v in sorted(w.headers_public_only.items())},
        "headers_missing": {k: sorted(v) for k, v in sorted(w.headers_missing.items())},
        "tree_bytes": tree,
        "github_bytes": github,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--upstream", type=Path, default=DEFAULT_UPSTREAM)
    parser.add_argument("--root", default="oss.FCL.sf.mw.classicui")
    parser.add_argument("--start", nargs="*", default=[], metavar="TARGET",
                        help="walk only from the root .mmp files with these TARGETs, e.g. avkon.dll")
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    if not (args.upstream / "meta").is_dir():
        print(f"deps: no index at {args.upstream}; run scripts/fetch-upstream.py index", file=sys.stderr)
        return 2
    w = walk(args.upstream, args.root, args.start)
    print_summary(w)
    if args.markdown:
        args.markdown.write_text(markdown(w) + "\n", encoding="utf-8", newline="\n")
        print(f"Wrote {args.markdown}")
    if args.json:
        args.json.write_text(json.dumps(to_json(w), indent=1), encoding="utf-8")
        print(f"Wrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
