#!/usr/bin/env python3
"""Build a program for QEMU's virt board, run it and check what it prints.

The program must print what is expected and then power the machine off in time.

Usage, from anywhere:
    py -3 symbian/qemu/baseport/virt/run.py kernel           # the full kernel starts, step by step
    py -3 symbian/qemu/baseport/virt/run.py kerneltest       # checks inside the full kernel
    py -3 symbian/qemu/baseport/virt/run.py kernelcrash      # crashes it on purpose
    py -3 symbian/qemu/baseport/virt/run.py e32test          # Symbian's own tests of the user library
    py -3 symbian/qemu/baseport/virt/run.py e32test t_heap   # one of them, with all that it prints
    py -3 symbian/qemu/baseport/virt/run.py e32ram           # the same tests, loaded from files to memory
    py -3 symbian/qemu/baseport/virt/run.py f32test          # Symbian's own tests of the file server and FAT
    py -3 symbian/qemu/baseport/virt/run.py f32test --disk   # the same on QEMU's virtual disk
    py -3 symbian/qemu/baseport/virt/run.py disk             # files on the virtual disk stay after a restart
The nanokernel alone:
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
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
MAP = REPO / "docs/research/nanokernel-map.md"
sys.path[:0] = [str(REPO / "symbian/buildtools/sbsv3"), str(REPO / "symbian/buildtools/rom")]

import generate  # noqa: E402
import mkdisk  # noqa: E402
import rombuild  # noqa: E402

# ADR 0010: a versioned machine keeps the addresses fixed when QEMU is upgraded.
QEMU_ARGS = ["-machine", "virt-11.1", "-cpu", "cortex-a55", "-smp", "1", "-m", "128M"]
# The devices on the virt board's bus must have the form of the specification, not the older one.
MODERN = ["-global", "virtio-mmio.force-legacy=false"]
# Symbian's tests measure time. With the PC's clock, a busy PC makes them fail. Here QEMU counts
# instructions instead, 2^4 ns for each, and skips the time when the core sleeps (ADR 0028).
NKTEST_ARGS = ["-icount", "shift=4,sleep=off"]
# Of e32test: they only calculate, and that is faster with the PC's clock.
SLOW_TESTS = ("t_tbma", "t_memcpy")
TIMEOUTS = {"nktest": 120.0, "e32test": 120.0, "e32ram": 120.0, "f32test": 120.0}  # seconds; every other program gets 10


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


# The same for the full kernel: name, what the report must say, and a function that must be among
# the calls that led to the crash. The same order as in kerneltest/crash.cpp.
KERNEL_CASES = [
    ("CrashKernelFault", ["FAULT: Test 0x0000002a (42)"], "CrashKernelFault()"),
    ("CrashKernelLocked", ["Esr=96000046 Far=50000000", "FAULT: Exception"], "CrashKernelLocked()"),
    ("CrashKernelStack", ["Esr=96000047", "FAULT: Exception"], "Deeper(int)"),
    ("CrashKernelInterrupt", ["Esr=96000046 Far=50000000", "FAULT: Exception"], "InterruptHandler(void*)"),
    ("CrashKernelThread", ["Esr=96000046 Far=50000000", "FAULT: Exception"], "CrashKernelThread()"),
]

# Programs that are a ROM, which rom/<name>.oby describes.
ROMS = {"kernel": "kernel", "kerneltest": "kerneltest", "kernelcrash": "kerneltest", "e32test": "e32test",
        "e32ram": "e32ram", "f32test": "f32test", "disk": "f32test"}
TEST_LISTS = {"e32test": "e32test.iby", "e32ram": "e32test.iby", "f32test": "f32test.oby"}  # the tests in a ROM
IDLE = "Null calling Idle()"  # the kernel's last step, in the debug build
HELLO = "Hello from user mode"  # from user/hello.cpp, the first process


def image(program: str, debug: bool) -> Path:
    out = REPO / "out" / ("virt-debug" if debug else "virt")
    return out / "rom" / f"{ROMS[program]}.elf" if program in ROMS else out / f"_virt_{program}.elf"


def build(elf: Path, debug: bool) -> bool:
    ninja = generate.find_tools(["ninja"])["ninja"]
    out = (elf.parent.parent if elf.parent.name == "rom" else elf.parent).relative_to(REPO).as_posix()
    commands = ([sys.executable, "symbian/buildtools/sbsv3/generate.py", *(["--debug"] if debug else [])],
                [str(ninja), "--quiet", "-f", f"{out}/build.ninja", elf.relative_to(REPO).as_posix()])
    return all(subprocess.run(command, cwd=REPO).returncode == 0 for command in commands)


def run_qemu(elf: Path, timeout: float, case: int | None = None, more: list[str] | None = None,
             until: str | None = None, name: str = "") -> tuple[str, str | None]:
    """Return the serial output and, if QEMU did not end cleanly, the reason. A program that never
    ends is stopped one second after it has printed "until". "name" is for several runs at once."""
    qemu = generate.find_tools(["qemu-system-aarch64"])["qemu-system-aarch64"]
    # The serial port goes to a file, so its output survives a timeout. The name is
    # relative because QEMU treats some characters in paths specially.
    log = elf.with_suffix(f".{name}.log" if name else ".log")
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
    def printed() -> str:
        return log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""

    with subprocess.Popen(command, cwd=elf.parent, stdin=subprocess.DEVNULL) as qemu_process:
        try:
            if until:
                end = time.monotonic() + timeout
                while qemu_process.poll() is None and time.monotonic() < end and until not in printed():
                    time.sleep(0.05)
                timeout = 1 if until in printed() else 0
            code = qemu_process.wait(timeout)
            if code != 0:
                problem = f"QEMU exited with code {code}"
        except subprocess.TimeoutExpired:
            if not until or until not in printed():
                problem = f"the program did not {'say it was ready' if until else 'power off'} in time"
        finally:
            if qemu_process.poll() is None:
                qemu_process.kill()
    return printed(), problem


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


def name_addresses(elf: Path, text: str) -> str:
    """Adds the function to each address of a program in the ROM."""
    symbols = rombuild.symbols_at(elf.with_suffix(""))
    demangler = generate.find_tools(["llvm-cxxfilt"])["llvm-cxxfilt"]

    def name(match: re.Match[str]) -> str:
        found = rombuild.function_at(symbols, int(match[0], 16))
        return f"{match[0]}  {found[0]}, {found[1].removeprefix('sys.bin.')}" if found else match[0]

    named = re.sub(r"(?:0x)?ffffffff[0-9a-f]{8}\b", name, text)
    return subprocess.run([str(demangler)], input=named, capture_output=True, text=True, encoding="utf-8", check=True).stdout


def show(elf: Path, text: str) -> None:
    if elf.parent.name == "rom":
        print("".join(f"  {line}\n" for line in name_addresses(elf, text).split("\n") if line.strip()), end="")
        return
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


def run_kernel_crashes(elf: Path, timeout: float, show_all: bool) -> int:
    failed = 0
    for number, (name, expected, function) in enumerate(KERNEL_CASES):
        text, problem = run_qemu(elf, timeout, more=["-fw_cfg", f"name=opt/noon/crash,string={number}"])
        missing = [part for part in expected if part not in text]
        calls = name_addresses(elf, text.partition("Calls:")[2])
        if not problem and missing:
            problem = f"the report does not say: {'; '.join(missing)}"
        if not problem and f"::{function}" not in calls:
            problem = f"{function} is not among the calls"
        print(f"{'FAIL' if problem else 'PASS'}  {name}" + (f": {problem}" if problem else ""))
        if problem or show_all:
            show(elf, text)
        failed += bool(problem)
    return failed


def disk_args(image: Path) -> list[str]:
    """QEMU's virtual disk, drive C: of Symbian. The image is in the folder of the program."""
    return [*MODERN, "-drive", f"if=none,id=disk,format=raw,file={image.name}", "-device", "virtio-blk-device,drive=disk"]


def run_disk(elf: Path, timeout: float, show_all: bool) -> int:
    """Files go to Symbian and back, and are still there after a restart."""
    def big(start: int) -> bytes:  # as in user/t_disk.cpp
        return bytes((i * 7 + (i >> 8) + start) & 0xFF for i in range(200_000))

    expected = {"From the PC/A big file.bin": big(0), "From the PC/\u0646\u0648\u0646.txt": "\u0646\u0648\u0646".encode()}
    nodes = [mkdisk.Node("From the PC", children=[mkdisk.Node(name.partition("/")[2], data) for name, data in expected.items()])]
    image = elf.with_name("disk.img")
    mkdisk.make(image, 40, nodes)
    for start in range(1, 4):
        text, problem = run_qemu(elf, timeout, more=[*disk_args(image), "-fw_cfg", "name=opt/noon/test,string=t_disk"])
        if not problem and not re.search(rf"^Start {start}\s+[1-9]\d* checks, 0 failed\s+Program t_disk: it ended well", text, re.M):
            problem = "a check failed"
        expected |= {"starts.txt": str(start).encode(), f"From Symbian/Start number {start}.bin": big(start)}
        files = mkdisk.Disk(image).files()
        if not problem and files != expected:
            wrong = sorted(name for name in files.keys() | expected.keys() if files.get(name) != expected.get(name))
            problem = f"the PC reads something else: {', '.join(wrong)}"
        print(f"{'FAIL' if problem else 'PASS'}  Start {start}" + (f": {problem}" if problem else ""))
        if problem or show_all:
            show(elf, text)
        if problem:
            return 1
    image.unlink()
    return 0


def run_tests(elf: Path, timeout: float, only: list[str], disk: bool = False) -> int:
    """Symbian's own tests, each on its own machine and four at once."""
    listing = (HERE / "rom" / TEST_LISTS[elf.stem]).read_text(encoding="utf-8")
    unfit = "helper|waits for|needs a disk" + ("" if elf.stem == "e32ram" else "|from a file")
    names = list(only) or re.findall(rf"^(?:##TEST##|file|data)=\s+([bt]_\w+)\.exe\s+sys\\bin(?!.*// (?:{unfit}))", listing, re.M)
    names.sort(key=lambda name: name not in SLOW_TESTS)         # they decide how long it all takes

    def run(name: str) -> tuple[str, str, str | None]:
        more = [*([] if name in SLOW_TESTS else NKTEST_ARGS), "-fw_cfg", f"name=opt/noon/test,string={name}"]
        if disk:
            image = elf.with_name(f"{name}.img")
            mkdisk.make(image, 40, [])
            more += disk_args(image)
        text, problem = run_qemu(elf, timeout, more=more, name=name)
        if disk:
            image.unlink()
        ended = re.search(rf"^Program {name}: (.*?)\s*\Z", text, re.M)
        if not problem and not (ended and re.fullmatch(r"it ended well, \d+ ms", ended[1])):
            problem = ended[1] if ended else "it did not end"
        return name, text, problem

    failed = 0
    with ThreadPoolExecutor(4) as pool:
        for name, text, problem in pool.map(run, names):
            print(f"{'FAIL' if problem else 'PASS'}  {name}" + (f": {problem}" if problem else ""), flush=True)
            if problem or only:
                show(elf, text if only else "\n".join(text.splitlines()[-6:]))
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
    if program == "kernel":
        if "FAULT" in text or IDLE not in text:
            return "the kernel stopped"
        return None if HELLO in text else "the first process printed nothing"
    if program == "kerneltest":
        passed = lines and re.fullmatch(r"Kernel test: [1-9]\d* checks, 0 failed", lines[-1].strip())
        return None if passed else "a check failed, or the kernel stopped"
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
    parser.add_argument("program", nargs="?", default="nanokernel",
                        choices=["nanokernel", "selftest", "nktest", "crash", "hello", *ROMS])
    parser.add_argument("test", nargs="*", help="with e32test, e32ram and f32test: run only these")
    parser.add_argument("--debug", action="store_true", help="the debug build")
    parser.add_argument("--disk", action="store_true", help="with f32test: drive C: is QEMU's virtual disk")
    parser.add_argument("--stubs", action="store_true", help="list the stubs in the built image")
    parser.add_argument("--check-map", action="store_true", help="compare the stubs with the map")
    parser.add_argument("--show", action="store_true", help="print everything")
    parser.add_argument("--timeout", type=float, help="seconds (default: 10, the test suites: 120)")
    args = parser.parse_args()
    timeout = args.timeout or TIMEOUTS.get(args.program, 10)

    # Only the debug build of the kernel prints the steps of its start-up.
    args.debug = args.debug or args.program == "kernel"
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
        if args.program in TEST_LISTS:
            return 1 if run_tests(elf, timeout, args.test, args.disk) else 0
        if args.program == "disk":
            return 1 if run_disk(elf, timeout, args.show) else 0
        if args.program == "kernelcrash":
            return 1 if run_kernel_crashes(elf, timeout, args.show) else 0
        text, problem = run_qemu(elf, timeout, more=NKTEST_ARGS if args.program == "nktest" else None,
                                 until=IDLE if args.program == "kernel" else None)
        problem = problem or check_output(args.program, text)
        print("Serial output:")
        if args.program == "nktest" and not problem and not args.show:
            lines = [line.removeprefix("0:NKTEST: ") for line in text.splitlines()]
            text = "\n".join([*(line for line in lines if line in NKTEST_PARTS), lines[-1]])
        if args.program == "kernel" and not problem and not args.show:  # it lists every page
            text = "\n".join(line for line in text.splitlines() if not re.match(r"Addr: |\s*$", line))
        show(elf, text)
        if not problem:
            print("PASS")
    if problem:
        print(f"FAIL: {problem}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
