#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Check the Noon OS host toolchain against tools.toml (ADR 0005).

For every tool: find it, print its version and location, compare with the pin,
and warn when other copies on PATH could shadow it. Then build a tiny AArch64
program with the exact flags the kernel uses, to prove the toolchain works.

Usage:
    py -3 scripts/env-check.py              # this PC (profile "local")
    python3 scripts/env-check.py --profile ci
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

if sys.version_info < (3, 11):
    print("env-check: Python 3.11 or newer is required (tomllib).", file=sys.stderr)
    sys.exit(2)

import tomllib  # noqa: E402  (needs the version check above)

REPO = Path(__file__).resolve().parent.parent
IS_WINDOWS = os.name == "nt"
DEFAULT_PATTERN = r"(\d+\.\d+(?:\.\d+)?)"
MIN_PYTHON = (3, 11)

# Smallest useful AArch64 program: read CurrentEL, then wait forever.
SMOKE_ASM = """\
    .text
    .globl _start
_start:
    mrs     x0, CurrentEL       // exception level, bits [3:2]
1:  wfe                         // sleep until an event
    b       1b                  // and keep sleeping
"""
SMOKE_BIN_SIZE = 12  # three 4-byte instructions

# Place the code at 0x80000 with a linker script, as the kernel will. (lld rejects
# -Ttext below its default image base.)
SMOKE_LDS = """\
ENTRY(_start)
SECTIONS
{
    . = 0x80000;
    .text : { *(.text*) }
}
"""


@dataclass
class Found:
    name: str
    ok: bool
    version: str | None
    path: Path | None
    want: str
    note: str = ""
    shadows: list[Path] = field(default_factory=list)


def version_tuple(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def version_matches(found: str, expect: str, match: str) -> bool:
    f, e = version_tuple(found), version_tuple(expect)
    if match == "exact":
        return f == e
    if match == "minor":
        return f[:2] == e[:2]
    if match == "major":
        return f[:1] == e[:1]
    if match == "min":
        width = max(len(f), len(e))
        return f + (0,) * (width - len(f)) >= e + (0,) * (width - len(e))
    raise ValueError(f"unknown match kind: {match}")


def executable_names(command: str) -> list[str]:
    if not IS_WINDOWS:
        return [command]
    exts = os.environ.get("PATHEXT", ".EXE;.BAT;.CMD").lower().split(";")
    return [command + ext for ext in exts if ext] + [command]


def same_file_key(path: Path) -> str:
    text = str(path.resolve())
    return text.lower() if IS_WINDOWS else text


def find_in_dirs(command: str, dirs: list[str]) -> list[Path]:
    """Every match for `command` in `dirs`, in order, without duplicates."""
    hits: list[Path] = []
    seen: set[str] = set()
    for directory in dirs:
        if not directory:
            continue
        for name in executable_names(command):
            candidate = Path(directory) / name
            if candidate.is_file():
                key = same_file_key(candidate)
                if key not in seen:
                    seen.add(key)
                    hits.append(candidate)
                break
    return hits


def locate(spec: dict, extra_dirs: list[str]) -> tuple[Path | None, list[Path]]:
    """Return (chosen executable, other copies on PATH that it could be confused with)."""
    command = spec["command"]
    preferred: list[Path] = []
    if spec.get("venv"):
        venv_bin = REPO / ".venv" / ("Scripts" if IS_WINDOWS else "bin")
        preferred += find_in_dirs(command, [str(venv_bin)])
    if IS_WINDOWS and spec.get("windows_path"):
        fixed = Path(spec["windows_path"])
        preferred += [fixed] if fixed.is_file() else []
    on_path = find_in_dirs(command, os.environ.get("PATH", "").split(os.pathsep))
    extra = find_in_dirs(command, extra_dirs)

    candidates = preferred + on_path + extra
    if not candidates:
        return None, []
    chosen = candidates[0]
    shadows = [p for p in on_path if same_file_key(p) != same_file_key(chosen)]
    return chosen, shadows


def run(cmd: list[str | Path], timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(part) for part in cmd],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=timeout,
    )


def read_version(path: Path, spec: dict) -> str | None:
    try:
        proc = run([path, *spec.get("args", ["--version"])], timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(spec.get("pattern", DEFAULT_PATTERN), proc.stdout + proc.stderr)
    return match.group(1) if match else None


def check_tool(name: str, spec: dict, extra_dirs: list[str]) -> Found:
    want = f"{spec['expect']} ({spec['match']})"
    path, shadows = locate(spec, extra_dirs)
    if path is None:
        return Found(name, False, None, None, want, "not found")
    version = read_version(path, spec)
    if version is None:
        return Found(name, False, None, path, want, "version not readable", shadows)
    ok = version_matches(version, spec["expect"], spec["match"])
    return Found(name, ok, version, path, want, "" if ok else "wrong version", shadows)


def check_python() -> Found:
    version = ".".join(str(n) for n in sys.version_info[:3])
    ok = sys.version_info[:2] >= MIN_PYTHON
    want = f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]} (min)"
    return Found("python", ok, version, Path(sys.executable), want, "" if ok else "too old")


def print_result(item: Found) -> None:
    status = "ok  " if item.ok else "FAIL"
    version = item.version or "-"
    location = str(item.path) if item.path else "-"
    note = f"  <- {item.note}" if item.note else ""
    print(f"  [{status}] {item.name:<20} {version:<9} want {item.want:<16} {location}{note}")
    for other in item.shadows:
        print(f"         {'':<20} also on PATH: {other}")


def smoke_test(tools: dict[str, Path]) -> bool:
    """Assemble, link and inspect a tiny bare-metal AArch64 program."""
    needed = ["clang", "ld-lld", "llvm-readobj", "llvm-objcopy"]
    missing = [name for name in needed if name not in tools]
    if missing:
        print(f"  [FAIL] skipped: missing {', '.join(missing)}")
        return False

    with tempfile.TemporaryDirectory(prefix="noon-smoke-") as tmp:
        work = Path(tmp)
        src, lds = work / "smoke.S", work / "smoke.ld"
        elf, raw = work / "smoke.elf", work / "smoke.bin"
        src.write_text(SMOKE_ASM, encoding="ascii")
        lds.write_text(SMOKE_LDS, encoding="ascii")

        steps: list[tuple[str, list[str | Path]]] = [
            (
                "compile + link (aarch64-none-elf, freestanding, ld.lld)",
                [
                    tools["clang"],
                    "--target=aarch64-none-elf",
                    "-ffreestanding",
                    "-nostdlib",
                    f"--ld-path={tools['ld-lld']}",
                    f"-Wl,-T,{lds}",
                    "-o",
                    elf,
                    src,
                ],
            ),
            ("objcopy to raw binary", [tools["llvm-objcopy"], "-O", "binary", elf, raw]),
        ]
        for label, cmd in steps:
            proc = run(cmd)
            if proc.returncode != 0:
                print(f"  [FAIL] {label}")
                print("         " + (proc.stderr or proc.stdout).strip().replace("\n", "\n         "))
                return False
            print(f"  [ok  ] {label}")

        header = run([tools["llvm-readobj"], "--file-headers", elf]).stdout
        fmt = re.search(r"Format:\s*(\S+)", header)
        machine = re.search(r"Machine:\s*(\w+)", header)
        fmt_text = fmt.group(1) if fmt else "?"
        machine_text = machine.group(1) if machine else "?"
        is_a64 = fmt_text == "elf64-littleaarch64" and machine_text == "EM_AARCH64"
        entry = re.search(r"Entry:\s*(0x[0-9A-Fa-f]+)", header)
        entry_ok = entry is not None and int(entry.group(1), 16) == 0x80000
        print(
            f"  [{'ok  ' if is_a64 else 'FAIL'}] ELF is {fmt_text} / {machine_text}"
            " (want elf64-littleaarch64 / EM_AARCH64)"
        )
        entry_text = entry.group(1) if entry else "?"
        print(f"  [{'ok  ' if entry_ok else 'FAIL'}] entry point is {entry_text} (want 0x80000)")
        is_a64 = is_a64 and entry_ok

        size = raw.stat().st_size
        size_ok = size == SMOKE_BIN_SIZE
        print(f"  [{'ok  ' if size_ok else 'FAIL'}] raw image is {size} bytes (want {SMOKE_BIN_SIZE})")
        return is_a64 and size_ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--profile", choices=["local", "ci"], default="local")
    parser.add_argument("--no-smoke", action="store_true", help="skip the AArch64 build test")
    args = parser.parse_args()

    config = tomllib.loads((REPO / "tools.toml").read_text(encoding="utf-8"))
    search = config.get("search", {})
    extra_dirs = [
        os.path.expandvars(directory)
        for directory in search.get("windows_extra_dirs" if IS_WINDOWS else "linux_extra_dirs", [])
    ]

    host = "Windows" if IS_WINDOWS else sys.platform
    print(f"Noon OS env-check  profile={args.profile}  host={host}")
    print()
    print("Tools")
    results = [check_python()]
    for name, spec in config["tools"].items():
        if args.profile in spec.get("profiles", []):
            results.append(check_tool(name, spec, extra_dirs))
    for item in results:
        print_result(item)

    failed = [item.name for item in results if not item.ok]
    smoke_ok = True
    if not args.no_smoke:
        print()
        print("Smoke test")
        found = {item.name: item.path for item in results if item.ok and item.path}
        smoke_ok = smoke_test(found)

    print()
    if failed or not smoke_ok:
        problems = failed + ([] if smoke_ok else ["smoke test"])
        print(f"FAILED: {', '.join(problems)}")
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
