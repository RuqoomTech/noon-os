#!/usr/bin/env python3
"""Build a program for QEMU's virt board, run it and check what it prints.

The program must print what is expected and then power the machine off in time.

Usage, from anywhere:
    py -3 symbian/qemu/baseport/virt/run.py                  # the demo: two threads take turns
    py -3 symbian/qemu/baseport/virt/run.py --debug          # its debug build
    py -3 symbian/qemu/baseport/virt/run.py selftest         # checks of single functions
    py -3 symbian/qemu/baseport/virt/run.py nktest           # Symbian's own nanokernel tests
    py -3 symbian/qemu/baseport/virt/run.py crash            # crashes on purpose, checks the reports
    py -3 symbian/qemu/baseport/virt/run.py crash --show     # and prints them
    py -3 symbian/qemu/baseport/virt/run.py hello
Without QEMU, on an image that is already built:
    py -3 symbian/qemu/baseport/virt/run.py --stubs          # list the functions not written yet
    py -3 symbian/qemu/baseport/virt/run.py --check-map      # is the map's list of them right?
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
MAP = REPO / "docs/research/nanokernel-map.md"
sys.path.insert(0, str(REPO / "symbian/buildtools/sbsv3"))

import generate  # noqa: E402

# ADR 0010: a versioned machine keeps the addresses fixed when QEMU is upgraded.
QEMU_ARGS = ["-machine", "virt-11.1", "-cpu", "cortex-a55", "-smp", "1", "-m", "128M"]
# Symbian's tests measure time. With the PC's clock, a busy PC makes them fail. Here QEMU counts
# instructions instead, 2^4 ns for each, and skips the time when the core sleeps (ADR 0028).
NKTEST_ARGS = ["-icount", "shift=4,sleep=off"]
TIMEOUTS = {"nktest": 120.0}  # seconds; every other program gets 10


# The deliberate crashes: name, what the report must say, and whether pc lies in the function
# that crashed (after a bad jump, lr does). The same order as in crash/main.cpp, which reads
# its case number from CASE_ADDRESS, a physical address.
CASE_ADDRESS = 0x405FF000
CASES = [
    ("CrashWrite", ["bad memory access, writing, not mapped", "address 0x0000000050000010"], "pc"),
    ("CrashRead", ["bad memory access, reading, not mapped", "address 0x0000000050000020"], "pc"),
    ("CrashUnaligned", ["bad memory access, reading, unaligned"], "pc"),
    ("CrashJump", ["cannot run code there, not mapped", "pc 0x0000000050000000"], "lr"),
    ("CrashJumpUnaligned", ["jump to an unaligned address", "pc 0x0000000050000002"], "lr"),
    ("CrashStack", ["bad memory access, writing, not mapped", "sp 0x0000000050000100"], "pc"),
    ("CrashBreakpoint", ["breakpoint instruction, number 255"], "pc"),
    ("CrashRegisters", ["undefined instruction",
                        *(f"x{n:<3}0x{f'{n:02x}' * 8}" for n in range(31))], "pc"),
    ("CrashInterrupt", ["unexpected interrupt (IRQ)", *(f"x{n}  0x{f'{n + 1:02x}' * 8}" for n in range(4))], "pc"),
    ("CrashNull", ["bad memory access, reading, not mapped", "address 0x0000000000000000"], "pc"),
    ("CrashWriteConstant", ["bad memory access, writing, not permitted"], "pc"),
    ("CrashWriteCode", ["bad memory access, writing, not permitted"], "pc"),
    ("CrashRunData", ["cannot run code there, not permitted"], "lr"),
    ("CrashBottomHalf", ["bad memory access, reading, not mapped", "address 0x0000000040200000"], "pc"),
    ("CrashNoDevice", ["bad memory access, reading, nothing at that address", "address 0xffffffffc6300000"], "pc"),
]


def image(program: str, debug: bool) -> Path:
    return REPO / "out" / ("virt-debug" if debug else "virt") / f"_virt_{program}.elf"


def build(elf: Path, debug: bool) -> bool:
    ninja = generate.find_tools(["ninja"])["ninja"]
    out = elf.parent.relative_to(REPO).as_posix()
    commands = ([sys.executable, "symbian/buildtools/sbsv3/generate.py", *(["--debug"] if debug else [])],
                [str(ninja), "--quiet", "-f", f"{out}/build.ninja", f"{out}/{elf.name}"])
    return all(subprocess.run(command, cwd=REPO).returncode == 0 for command in commands)


def run_qemu(elf: Path, timeout: float, case: int | None = None, more: list[str] | None = None) -> tuple[str, str | None]:
    """Return the serial output and, if QEMU did not end cleanly, the reason."""
    qemu = generate.find_tools(["qemu-system-aarch64"])["qemu-system-aarch64"]
    # The serial port goes to a file, so its output survives a timeout. The name is
    # relative because QEMU treats some characters in paths specially.
    log = elf.with_suffix(".log")
    log.unlink(missing_ok=True)
    command = [
        str(qemu), *QEMU_ARGS, *(more or []),
        "-display", "none", "-monitor", "none", "-nic", "none", "-no-reboot",
        "-serial", f"file:{log.name}",
        "-kernel", elf.name,
    ]  # fmt: skip
    if case is not None:  # QEMU writes the number into memory before the program starts
        command += ["-device", f"loader,addr={CASE_ADDRESS:#x},data={case},data-len=4"]
    problem = None
    try:
        code = subprocess.run(command, cwd=elf.parent, stdin=subprocess.DEVNULL, timeout=timeout).returncode
        if code != 0:
            problem = f"QEMU exited with code {code}"
    except subprocess.TimeoutExpired:
        problem = f"the program did not power off within {timeout:g} seconds"
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    return text, problem


# --- Exceptions ----------------------------------------------------------------------
def places(elf: Path, text: str) -> dict[str, str]:
    """For pc and lr in an exception report: the function, the file and the line."""
    found = {}
    for register, address in re.findall(r"^  (pc|lr) (0x[0-9a-f]{16})$", text, re.M):
        # lr is where the call returns to, so the call itself is the instruction before.
        where = int(address, 16) - (4 if register == "lr" else 0)
        symbolizer = generate.find_tools(["llvm-symbolizer"])["llvm-symbolizer"]
        run = subprocess.run([str(symbolizer), "--obj", str(elf), "--output-style=JSON", "--no-inlines",
                              "--basenames", hex(max(where, 0))],
                             capture_output=True, text=True, encoding="utf-8", check=True)
        symbol = json.loads(run.stdout)[0].get("Symbol") or [{}]
        if symbol[0].get("FunctionName"):
            found[register] = "{FunctionName}, {FileName}:{Line}".format(**symbol[0])
    return found


def show(elf: Path, text: str) -> None:
    where = places(elf, text)
    for line in text.splitlines() or ["(nothing)"]:
        note = where.get(line.split()[0]) if line.startswith("  ") else None
        print(f"  {line}" + (f"  {note}" if note else ""))


def run_crashes(elf: Path, timeout: float, show_all: bool) -> int:
    failed = 0
    for number, (name, expected, register) in enumerate(CASES):
        text, problem = run_qemu(elf, timeout, number)
        missing = [part for part in ["Exception: ", *expected] if part not in text]
        where = places(elf, text).get(register, "")
        if not problem and missing:
            problem = f"the report does not say: {'; '.join(missing[:3])}"
        if not problem and f"{name}(" not in where:
            problem = f"{register} is not in {name}: {where or 'unknown'}"
        print(f"{'FAIL' if problem else 'PASS'}  {name}" + (f": {problem}" if problem else f"  {where}"))
        if problem or show_all:
            show(elf, text)
        failed += bool(problem)
    return failed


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
def check_output(program: str, text: str) -> str | None:
    """What is wrong with the serial output, if anything."""
    lines = text.splitlines()
    if program == "hello":
        return None if "Noon" in lines else '"Noon" was not printed'
    if lines[:1] != ["Noon nanokernel"]:
        return '"Noon nanokernel" was not printed first'
    if program == "selftest":
        return None if re.fullmatch(r"Self-test: [1-9]\d* checks, 0 failed", lines[-1]) else "a check failed"
    if program == "nktest":
        return check_nktest(lines[1:])
    return check_demo(lines[1:])


# What Symbian's tests must say, in this order. "0:" is the number of the core.
NKTEST_PARTS = [
    "Testing Memory Allocator...",
    "Benchmarks...",
    "Testing wait-free pipe...",
    "Testing Fast Semaphores...",
    "Testing all thread priorities without timeslice",
    "Kill an unresumed thread",
    "Testing miscellaneous thread operations",
    "Testing priority, kill and timeslice on one core",
    "Testing DFCs...",
    "DFCTest1",
    "DFCTest2",
    "IDFCTest1",
    "IdleDFCTest2",
    "Testing Fast Mutexes...",
    "Testing non-contention case",
    "Testing mutual exclusion",
    "Testing priority inheritance",
    "Testing Suspend/Kill/Migrate...",
    "Tests Completed",
]


def check_nktest(lines: list[str]) -> str | None:
    """Symbian's tests print a failed check and go on, so the count at the end decides."""
    parts = [line.removeprefix("0:NKTEST: ") for line in lines]
    if [part for part in parts if part in NKTEST_PARTS] != NKTEST_PARTS:
        return "not every test ran to its end"
    return None if re.fullmatch(r"[1-9]\d* checks, 0 failed", parts[-1]) else "a check failed"


def check_demo(lines: list[str]) -> str | None:
    """The two threads must take turns five times each, by semaphore and by timer. The core
    must then sleep between ticks."""
    turns = [1, 2] * 5
    if lines[:11] != ["By semaphore:", *(f"  Thread {n}" for n in turns)]:
        return "the threads did not take turns by semaphore"
    timed = [re.fullmatch(r"  Thread (\d), (\d+) ms", line) for line in lines[12:22]]
    if lines[11:12] != ["By timer:"] or [int(m[1]) for m in timed if m] != turns:
        return "the threads did not take turns by timer"
    # A timeslice is 20 ms. The last line is an exception: thread 1 has finished by then.
    times = [int(m[2]) for m in timed if m][:9]
    # Counted from the start, because on a busy PC a line can be late, but never early.
    if any(time < 19 * number for number, time in enumerate(times, 1)):
        return "a thread did not get its whole timeslice"
    idle = re.fullmatch(r"Idle for (\d+) ms, woken (\d+) times", (lines[22:23] or [""])[0])
    if not idle or not 0 < int(idle[2]) <= int(idle[1]) + 5:
        return "the core did not sleep between ticks"
    return None if lines[23:] == ["Done"] else '"Done" was not printed last'


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("program", nargs="?", choices=["nanokernel", "selftest", "nktest", "crash", "hello"], default="nanokernel")
    parser.add_argument("--debug", action="store_true", help="the debug build")
    parser.add_argument("--stubs", action="store_true", help="list the stubs in the built image")
    parser.add_argument("--check-map", action="store_true", help="compare the stubs with the map")
    parser.add_argument("--show", action="store_true", help="with crash and nktest: print everything")
    parser.add_argument("--timeout", type=float, help="seconds (default: 10, nktest: 120)")
    args = parser.parse_args()
    timeout = args.timeout or TIMEOUTS.get(args.program, 10)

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
        if args.program == "crash":
            return 1 if run_crashes(elf, timeout, args.show) else 0
        text, problem = run_qemu(elf, timeout, more=NKTEST_ARGS if args.program == "nktest" else None)
        problem = problem or check_output(args.program, text)
        print("Serial output:")
        if args.program == "nktest" and not problem and not args.show:
            lines = [line.removeprefix("0:NKTEST: ") for line in text.splitlines()]
            text = "\n".join([*(line for line in lines if line in NKTEST_PARTS), lines[-1]])
        show(elf, text)
        if not problem:
            print("PASS")
    if problem:
        print(f"FAIL: {problem}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
