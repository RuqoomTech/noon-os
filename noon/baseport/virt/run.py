#!/usr/bin/env python3
"""Build a program for QEMU's virt board, run it and check what it prints (tasks 1.1, 1.5a).

The program must print what is expected and then power the machine off in time.

Usage, from anywhere:
    py -3 noon/baseport/virt/run.py                  # the nanokernel
    py -3 noon/baseport/virt/run.py --debug          # its debug build
    py -3 noon/baseport/virt/run.py selftest         # checks of single functions
    py -3 noon/baseport/virt/run.py hello
Without QEMU, on an image that is already built:
    py -3 noon/baseport/virt/run.py --stubs          # list the functions not written yet
    py -3 noon/baseport/virt/run.py --check-map      # is the map's list of them right?
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
MAP = REPO / "docs/research/nanokernel-map.md"
sys.path.insert(0, str(REPO / "noon/build"))

import generate  # noqa: E402

# ADR 0010: a versioned machine keeps the addresses fixed when QEMU is upgraded.
QEMU_ARGS = ["-machine", "virt-11.1", "-cpu", "cortex-a55", "-smp", "1", "-m", "128M"]


def image(program: str, debug: bool) -> Path:
    return REPO / "out" / ("virt-debug" if debug else "virt") / f"_virt_{program}.elf"


def build(elf: Path, debug: bool) -> bool:
    ninja = generate.find_tools(["ninja"])["ninja"]
    out = elf.parent.relative_to(REPO).as_posix()
    commands = ([sys.executable, "noon/build/generate.py", *(["--debug"] if debug else [])],
                [str(ninja), "--quiet", "-f", f"{out}/build.ninja", f"{out}/{elf.name}"])
    return all(subprocess.run(command, cwd=REPO).returncode == 0 for command in commands)


def run_qemu(elf: Path, timeout: float) -> tuple[str, str | None]:
    """Return the serial output and, if QEMU did not end cleanly, the reason."""
    qemu = generate.find_tools(["qemu-system-aarch64"])["qemu-system-aarch64"]
    # The serial port goes to a file, so its output survives a timeout. The name is
    # relative because QEMU treats some characters in paths specially.
    log = elf.with_suffix(".log")
    log.unlink(missing_ok=True)
    command = [
        str(qemu), *QEMU_ARGS,
        "-display", "none", "-monitor", "none", "-nic", "none", "-no-reboot",
        "-serial", f"file:{log.name}",
        "-kernel", elf.name,
    ]  # fmt: skip
    problem = None
    try:
        code = subprocess.run(command, cwd=elf.parent, stdin=subprocess.DEVNULL, timeout=timeout).returncode
        if code != 0:
            problem = f"QEMU exited with code {code}"
    except subprocess.TimeoutExpired:
        problem = f"the program did not power off within {timeout:g} seconds"
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    return text, problem


# --- Stubs (ADR 0014) ----------------------------------------------------------------
def bare_name(function: str) -> str:
    """'TAny *memclr(TAny *, unsigned int)' -> 'memclr'"""
    return re.split(r"[ *&]", function.split("(", 1)[0])[-1]


def stubs_in(elf: Path) -> list[str]:
    """The functions between the linker script's __stubs_start and __stubs_end."""
    readobj = generate.find_tools(["llvm-readobj"])["llvm-readobj"]
    run = subprocess.run([str(readobj), "--symbols", "--demangle", "--elf-output-style=JSON", str(elf)],
                         capture_output=True, text=True, encoding="utf-8", check=True)
    symbols = [entry["Symbol"] for entry in json.loads(run.stdout)[0]["Symbols"]]
    address = {symbol["Name"]["Name"]: symbol["Value"] for symbol in symbols}
    start, end = address["__stubs_start"], address["__stubs_end"]
    return sorted(bare_name(symbol["Name"]["Name"]) for symbol in symbols
                  if symbol["Type"]["Name"] == "Function" and start <= symbol["Value"] < end)


def stubs_in_map(text: str) -> list[str]:
    """The first column of the table under the map's heading "Stubs"."""
    section = re.search(r"^## Stubs\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not section:
        sys.exit(f"FAIL: {MAP.name} has no section named Stubs")
    return sorted(re.findall(r"^\| `([^`]+)` \|", section[1], re.M))


def check_map(stubs: list[str]) -> str | None:
    listed = stubs_in_map(MAP.read_text(encoding="utf-8"))
    if listed == stubs:
        return None
    missing, extra = sorted(set(stubs) - set(listed)), sorted(set(listed) - set(stubs))
    return (f"the Stubs table in {MAP.relative_to(REPO).as_posix()} is wrong. "
            f"Missing: {', '.join(missing) or 'none'}. Not stubs: {', '.join(extra) or 'none'}")


# --- Command line --------------------------------------------------------------------
def check_output(program: str, text: str, stubs: list[str]) -> str | None:
    """What is wrong with the serial output, if anything."""
    lines = text.splitlines()
    if program == "hello":
        return None if "Noon" in lines else '"Noon" was not printed'
    if lines[:1] != ["Noon nanokernel"]:
        return '"Noon nanokernel" was not printed first'
    if program == "selftest":
        return None if re.fullmatch(r"Self-test: [1-9]\d* checks, 0 failed", lines[-1]) else "a check failed"
    if not lines[-1].startswith("Stub: ") or bare_name(lines[-1].removeprefix("Stub: ")) not in stubs:
        return "it did not stop at a stub"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("program", nargs="?", choices=["nanokernel", "selftest", "hello"], default="nanokernel")
    parser.add_argument("--debug", action="store_true", help="the debug build")
    parser.add_argument("--stubs", action="store_true", help="list the stubs in the built image")
    parser.add_argument("--check-map", action="store_true", help="compare the stubs with the map")
    parser.add_argument("--timeout", type=float, default=10, help="seconds (default: 10)")
    args = parser.parse_args()

    elf = image(args.program, args.debug)
    if args.stubs or args.check_map:
        if not elf.is_file():
            sys.exit(f"FAIL: {elf.relative_to(REPO).as_posix()} is not built")
        stubs = stubs_in(elf)
        if args.stubs:
            print("\n".join(stubs))
        problem = check_map(stubs) if args.check_map else None
        if args.check_map and not problem:
            print(f"{elf.relative_to(REPO).as_posix()}: the map lists its {len(stubs)} stubs")
    else:
        if not build(elf, args.debug):
            sys.exit("FAIL: build failed")
        text, problem = run_qemu(elf, args.timeout)
        print("Serial output:")
        for line in text.splitlines() or ["(nothing)"]:
            print(f"  {line}")
        problem = problem or check_output(args.program, text, stubs_in(elf))
        if not problem:
            print("PASS")
    if problem:
        print(f"FAIL: {problem}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
