#!/usr/bin/env python3
"""Build the hello program, run it in QEMU and check what it prints (task 1.1).

Succeeds only if the program prints "Noon" and then powers the machine off in time.

Usage:
    py -3 noon/baseport/virt/hello/run.py
"""

from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
import tomllib
from pathlib import Path
from types import ModuleType

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
OUT = REPO / "out" / "virt" / "hello"

# ADR 0010: a versioned machine keeps the addresses fixed when QEMU is upgraded.
QEMU_ARGS = ["-machine", "virt-11.1", "-cpu", "cortex-a55", "-smp", "1", "-m", "128M"]

COMPILE_FLAGS = [
    "--target=aarch64-none-elf",
    "-mcpu=cortex-a55",
    "-ffreestanding",
    "-mgeneral-regs-only",  # floating-point registers may trap this early
    "-mstrict-align",  # with the MMU off, unaligned accesses fault
    "-O2",
    "-g",
    "-Wall",
    "-Wextra",
    "-Werror",
]
CXX_FLAGS = ["-std=c++17", "-fno-exceptions", "-fno-rtti"]


def load_env_check() -> ModuleType:
    """Import scripts/env-check.py, which knows how to find the pinned tools."""
    spec = importlib.util.spec_from_file_location("env_check", REPO / "scripts" / "env-check.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


def find_tools(names: list[str]) -> dict[str, Path]:
    env_check = load_env_check()
    config = tomllib.loads((REPO / "tools.toml").read_text(encoding="utf-8"))
    key = "windows_extra_dirs" if env_check.IS_WINDOWS else "linux_extra_dirs"
    tools: dict[str, Path] = {}
    for name in names:
        path, _ = env_check.locate(config["tools"][name], config["search"][key])
        if path is None:
            sys.exit(f"FAIL: {name} not found; run scripts/env-check.py")
        tools[name] = path
    return tools


def build(tools: dict[str, Path]) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    clang = tools["clang"]
    elf = OUT / "hello.elf"
    start, main_obj = OUT / "start.o", OUT / "main.o"
    commands: list[list[str | Path]] = [
        [clang, *COMPILE_FLAGS, "-c", HERE / "start.S", "-o", start],
        [clang, *COMPILE_FLAGS, *CXX_FLAGS, "-c", HERE / "main.cpp", "-o", main_obj],
        [tools["ld-lld"], "--fatal-warnings", "-T", HERE / "hello.ld", "-o", elf, start, main_obj],
    ]
    for command in commands:
        if subprocess.run([str(part) for part in command]).returncode != 0:
            sys.exit("FAIL: build failed")
    print(f"Built {elf.relative_to(REPO).as_posix()}")
    return elf


def run_qemu(qemu: Path, elf: Path, timeout: float) -> tuple[str, str | None]:
    """Return the serial output and, if QEMU did not end cleanly, the reason."""
    # The serial port goes to a file, so its output survives a timeout. The name is
    # relative because QEMU treats some characters in paths specially.
    log = OUT / "serial.log"
    log.unlink(missing_ok=True)
    command = [
        str(qemu), *QEMU_ARGS,
        "-display", "none", "-monitor", "none", "-nic", "none", "-no-reboot",
        "-serial", f"file:{log.name}",
        "-kernel", str(elf),
    ]  # fmt: skip
    problem = None
    try:
        code = subprocess.run(
            command, cwd=OUT, stdin=subprocess.DEVNULL, timeout=timeout
        ).returncode
        if code != 0:
            problem = f"QEMU exited with code {code}"
    except subprocess.TimeoutExpired:
        problem = f"the program did not power off within {timeout:g} seconds"
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    return text, problem


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--timeout", type=float, default=10, help="seconds (default: 10)")
    args = parser.parse_args()

    tools = find_tools(["clang", "ld-lld", "qemu-system-aarch64"])
    elf = build(tools)
    text, problem = run_qemu(tools["qemu-system-aarch64"], elf, args.timeout)

    print("Serial output:")
    for line in text.splitlines() or ["(nothing)"]:
        print(f"  {line}")

    if problem is None and "Noon" not in text.splitlines():
        problem = '"Noon" was not printed'
    if problem:
        print(f"FAIL: {problem}")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
