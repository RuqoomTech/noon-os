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
    py -3 symbian/qemu/baseport/virt/run.py servicetest      # Symbian's own tests of its resource, storage... services
    py -3 symbian/qemu/baseport/virt/run.py drawtest         # Symbian's own tests of its drawing
    py -3 symbian/qemu/baseport/virt/run.py texttest         # Symbian's own tests of its text layout
    py -3 symbian/qemu/baseport/virt/run.py window           # two programs with windows, keys and touches
    py -3 symbian/qemu/baseport/virt/run.py window --picture # saves the picture that it compares with
    py -3 symbian/qemu/baseport/virt/run.py app              # an app starts by its name, draws and takes a touch
    py -3 symbian/qemu/baseport/virt/run.py avkon            # two apps with the S60 look: a menu, a list and a note
    py -3 symbian/qemu/baseport/virt/run.py home             # the services of the home screen: settings, content, database
    py -3 symbian/qemu/baseport/virt/run.py disk             # files on the virtual disk stay after a restart
    py -3 symbian/qemu/baseport/virt/run.py screen           # a program draws, and QEMU's picture is compared
    py -3 symbian/qemu/baseport/virt/run.py input            # keys and touches arrive
    py -3 symbian/qemu/baseport/virt/run.py shell            # Symbian's text shell in a window, for you to use
    py -3 symbian/qemu/baseport/virt/run.py shelltest        # types commands there and reads the screen
    py -3 symbian/qemu/baseport/virt/run.py platsec          # Symbian's test of the ROM's security settings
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
import functools
import json
import re
import subprocess
import struct
import sys
import time
import zlib
from collections.abc import Callable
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
DESK = ["-device", "ramfb", "-device", "virtio-keyboard-device", "-device", "virtio-tablet-device"]
# Symbian's tests measure time. With the PC's clock, a busy PC makes them fail. Here QEMU counts
# instructions instead, 2^4 ns for each, and skips the time when the core sleeps (ADR 0028).
NKTEST_ARGS = ["-icount", "shift=4,sleep=off"]
# They only calculate, and that is faster with the PC's clock.
SLOW_TESTS = ("t_tbma", "t_memcpy", "gditest_linebreak", "bitgditest_font", "bitgditest_scaling",
              "bitgditest_alphablending", "bitgditest_clip", "bitgditest_defect")
# Seconds; every other program gets 10.
TIMEOUTS = {"nktest": 120.0, "e32test": 120.0, "e32ram": 120.0, "f32test": 120.0, "servicetest": 120.0,
            "drawtest": 1500.0, "shelltest": 300.0, "platsec": 60.0, "window": 30.0,
            "app": 60.0, "avkon": 120.0, "home": 90.0, "texttest": 300.0}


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
        "e32ram": "e32ram", "f32test": "f32test", "servicetest": "servicetest", "disk": "f32test",
        "screen": "f32test", "input": "f32test", "shell": "shell", "shelltest": "shell", "platsec": "platsec",
        "drawtest": "drawtest", "window": "window", "app": "app", "avkon": "avkon", "home": "home",
        "texttest": "texttest"}
TEST_LISTS = {"e32test": "e32test.iby", "e32ram": "e32test.iby", "f32test": "f32test.oby",
              "servicetest": "servicetest.oby", "drawtest": "drawtest.oby",
              "texttest": "texttest.oby"}  # the tests in a ROM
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


KEYS = {" ": ("spc", False), "\n": ("ret", False), ".": ("dot", False), "\\": ("backslash", False), "/": ("slash", False),
        "-": ("minus", False), "_": ("minus", True), ":": ("semicolon", True), "*": ("8", True)}
SCREEN_DRIVER = REPO / "symbian/kernelhwsrv/kernel/eka/drivers/edisp/epoc/generic/wd_generic.cpp"


@functools.cache
def font() -> dict[bytes, str]:
    """The letters of Symbian's text screen: 8 x 10 pixels, 255 where the letter is."""
    source = SCREEN_DRIVER.read_text(encoding="latin-1").partition("::Font[256][10]")[2]
    shapes = re.findall(r"\{((?:0x\w\w,){9}0x\w\w)\}", source)
    if len(shapes) != 256:
        raise RuntimeError(f"{SCREEN_DRIVER.name}: {len(shapes)} letters, not 256")
    result = {}
    for code, shape in enumerate(shapes):
        lines = [int(value, 16) for value in shape.split(",")]
        cell = bytes(255 if line >> 7 - x & 1 else 0 for line in lines for x in range(8))
        if 32 <= code < 127 or cell not in result:
            result[cell] = chr(code) if 32 <= code < 127 else "#"
    return result


class Machine:
    """A machine that this script types on and looks at, over QEMU's QMP. Use it in a "with"."""

    def __init__(self, elf: Path, more: list[str], name: str) -> None:
        self.elf = elf
        self.log = elf.with_suffix(f".{name}.log")
        self.log.unlink(missing_ok=True)
        self.command = [
            str(generate.find_tools(["qemu-system-aarch64"])["qemu-system-aarch64"]), *QEMU_ARGS,
            *([] if MODERN[1] in more else MODERN), *DESK, *more,
            "-display", "none", "-qmp", "stdio", "-nic", "none", "-no-reboot",
            "-serial", f"file:{self.log.name}", "-kernel", elf.name,
        ]  # fmt: skip

    def __enter__(self) -> Machine:
        self.process = subprocess.Popen(self.command, cwd=self.elf.parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        text=True, encoding="utf-8")
        self.process.stdout.readline()          # QEMU's greeting
        self.do("qmp_capabilities")
        return self

    def __exit__(self, *_: object) -> None:
        if self.process.poll() is None:
            self.process.kill()
        self.process.communicate()

    def do(self, command: str, **arguments: object) -> None:
        self.process.stdin.write(json.dumps({"execute": command, "arguments": arguments}) + "\n")
        self.process.stdin.flush()
        while line := self.process.stdout.readline():
            answer = json.loads(line)
            if "error" in answer:
                raise RuntimeError(f"QEMU: {answer['error']['desc']}")
            if "return" in answer:
                return
        raise RuntimeError("QEMU ended")

    def printed(self) -> str:
        return self.log.read_text(encoding="utf-8", errors="replace") if self.log.is_file() else ""

    def wait_until(self, done: Callable[[], bool], timeout: float) -> bool:
        end = time.monotonic() + timeout
        while not done():
            if time.monotonic() > end or self.process.poll() is not None:
                return done()
            time.sleep(0.05)
        return True

    def wait_for(self, text: str, timeout: float) -> bool:
        return self.wait_until(lambda: text in self.printed(), timeout)

    def send(self, *events: dict[str, object]) -> None:
        self.do("input-send-event", events=list(events))

    def key(self, name: str) -> None:
        """Presses a key and lets it go. The names are those of QEMU's QKeyCode."""
        for down in (True, False):
            self.send({"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": name}}})

    def type(self, text: str) -> None:
        """Types on a keyboard of the United States."""
        for character in text:
            name, shift = KEYS.get(character, (character.lower(), character.isupper()))
            if shift:
                self.send({"type": "key", "data": {"down": True, "key": {"type": "qcode", "data": "shift"}}})
            self.key(name)
            if shift:
                self.send({"type": "key", "data": {"down": False, "key": {"type": "qcode", "data": "shift"}}})

    def read(self) -> str:
        """The text on the screen, by the shapes of Symbian's letters."""
        width, height, pixels = self.picture(self.elf.with_name(f"{self.log.stem}.ppm"))
        red = pixels[::3]                       # white letters on blue
        lines = []
        for y in range(0, height - 9, 10):
            cells = (b"".join(red[(y + i) * width + x:(y + i) * width + x + 8] for i in range(10)) for x in range(0, width - 7, 8))
            lines.append("".join(font().get(cell, "?") for cell in cells).rstrip())
        return "\n".join(lines)

    def wait_to_read(self, pattern: str, timeout: float) -> bool:
        end = time.monotonic() + timeout
        while not re.search(pattern, self.read(), re.M):
            if time.monotonic() > end or self.process.poll() is not None:
                return False
            time.sleep(0.2)
        return True

    def picture(self, image: Path) -> tuple[int, int, bytes]:
        """The screen: width, height, and red, green and blue of each pixel."""
        self.do("screendump", filename=image.name)
        head, size, _, pixels = image.read_bytes().split(b"\n", 3)
        width, height = map(int, size.split())
        if head != b"P6" or len(pixels) != width * height * 3:
            raise RuntimeError("QEMU wrote no picture")
        return width, height, pixels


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


def run_screen(elf: Path, timeout: float) -> str | None:
    """What is wrong with the picture that user/t_screen.cpp draws, if anything."""
    width, height = 720, 1600
    expected = bytes(value for y in range(height) for x in range(width)
                     for value in (x & 0xFF, y & 0xFF, (x >> 8) << 4 | y >> 8))
    image = elf.with_name("screen.ppm")
    with Machine(elf, ["-fw_cfg", "name=opt/noon/test,string=t_screen"], "screen") as machine:
        if not machine.wait_for("Ready", timeout):
            return "the program did not draw"
        got = machine.picture(image)
    image.unlink()
    if got[:2] != (width, height):
        return f"the picture has {got[0]} x {got[1]} pixels"
    wrong = sum(got[2][i:i + 3] != expected[i:i + 3] for i in range(0, len(expected), 3)) if got[2] != expected else 0
    return f"{wrong} pixels are wrong" if wrong else None


def write_png(path: Path, width: int, height: int, pixels: bytes) -> None:
    def part(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    lines = b"".join(b"\0" + pixels[at:at + width * 3] for at in range(0, len(pixels), width * 3))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                     + part(b"IDAT", zlib.compress(lines, 9)) + part(b"IEND", b""))


def read_png(path: Path) -> tuple[int, int, bytes]:
    """A picture of write_png."""
    data = path.read_bytes()
    width, height = struct.unpack_from(">II", data, 16)
    size = struct.unpack_from(">I", data, 33)[0]
    lines = zlib.decompress(data[41:41 + size])
    return width, height, b"".join(lines[at + 1:at + 1 + width * 3] for at in range(0, len(lines), width * 3 + 1))


def at(x: int, y: int) -> list[dict[str, object]]:
    """A place on the touch screen. QEMU's positions go from 0 to 32767."""
    return [{"type": "abs", "data": {"axis": axis, "value": value}} for axis, value in (("x", x), ("y", y))]


def button(down: bool) -> dict[str, object]:
    return {"type": "btn", "data": {"down": down, "button": "left"}}


WINDOW_PICTURE = HERE / "window.png"
# What user/t_window.cpp prints: keys go to the window in front, a touch to the window at that place,
# which comes to the front. The window server starts the program, as it starts the shell of a phone.
WINDOW_EVENTS = """
Front: key 97
Front: touch at 40, 80
Front: up at 40, 80
Back: touch at 50, 1500
Back: up at 50, 1500
Back: key 98
Back: touch at 150, 500
Back: up at 150, 500
Back: key 27
Back: gone
Front: key 99
Front: key 27
"""


def touch(machine: Machine, x: int, y: int) -> None:
    """Touches the screen and lets go. The driver makes x of 32767 into x * 719 / 32767."""
    machine.send(*at(-(-x * 32767 // 719), -(-y * 32767 // 1599)), button(True))
    machine.send(button(False))


def compare_picture(machine: Machine, right: Path, save: bool) -> str | None:
    """Compares the screen with the right picture, or saves it as the right one."""
    image = machine.elf.with_name(f"{right.stem}.ppm")
    got = machine.picture(image)
    image.unlink()
    if save:
        write_png(right, *got)
    if right.is_file() and got == read_png(right):
        return None
    write_png(image.with_suffix(".png"), *got)
    return f"{image.with_suffix('.png').relative_to(REPO).as_posix()} differs from {right.name}"


def run_window(elf: Path, timeout: float, save: bool) -> str | None:
    """Two programs with a window each: the picture, and where keys and touches go."""
    with Machine(elf, [], "window") as machine:
        if not machine.wait_for("Ready", timeout):
            return "the program did not start"
        if problem := compare_picture(machine, WINDOW_PICTURE, save):
            return problem
        machine.key("a")
        touch(machine, 150, 500)
        machine.wait_for("Front: up", timeout)  # the two programs may print in any order
        touch(machine, 50, 1500)
        machine.wait_for("Back: up", timeout)
        machine.key("b")
        touch(machine, 150, 500)                         # the same place again
        machine.key("esc")
        if not machine.wait_for("Back: gone", timeout):
            return "the escape key did not close the window that came to the front"
        machine.key("c")
        machine.key("esc")
        machine.wait_for("Front: key 27", timeout)
        # The window server starts its first program again when that ends.
        again = machine.wait_until(lambda: machine.printed().count("Ready") == 2, timeout)
        lines = [line.strip() for line in machine.printed().split("Ready")[1].splitlines() if line.strip()]
    expected = WINDOW_EVENTS.split("\n")[1:-1]
    if [line for line in lines if line.startswith(("Front", "Back"))] != expected:
        return f"it printed {lines}, not {expected}"
    return None if again else "the window server did not start the program again"


# What user/t_app.cpp and apps/hello/hello.cpp print.
APP_PICTURE = HERE / "app.png"
APP_LINES = """
System state normal
View server started
App server started
App e0000101 "Hello": Z:\\sys\\bin\\hello.exe
App 101f7ae7 "eshell": Z:\\sys\\bin\\eshell.exe
Hello: on the screen
Hello: touch at 360, 1000
App ended: 0 Kill 0
"""


def run_app(elf: Path, timeout: float, save: bool) -> str | None:
    """Starts an app by its name: which apps there are, the picture, a touch, and its end."""
    disk = elf.with_name("app.img")
    mkdisk.make(disk, 40, [])              # the settings server keeps its files on drive C:
    with Machine(elf, disk_args(disk), "app") as machine:
        if not machine.wait_for("Hello: on the screen", timeout):
            return "the app did not start"
        if problem := compare_picture(machine, APP_PICTURE, save):
            return problem
        touch(machine, 360, 1000)
        if not machine.wait_for("Hello: touch", timeout):
            return "the touch did not reach the app"
        machine.key("esc")
        if not machine.wait_for("App ended", timeout):
            return "the escape key did not end the app"
        lines = [line.strip() for line in machine.printed().splitlines()]
    expected = APP_LINES.split("\n")[1:-1]
    got = [line for line in lines if line.startswith(("System", "View", "App", "Hello", "t_app", "Thread"))][:len(expected)]
    return None if got == expected else f"it printed {got}, not {expected}"


# Two of S60's own test apps, which user/t_avkon.cpp starts one after the other. For each picture: its
# name, what is done before it, and how many seconds later it is saved with --picture.
AVKON_MENU, AVKON_RIGHT = (60, 615), (300, 615)            # the two softkeys
AVKON_STEPS = (("app", (), 20.0), ("menu", (AVKON_MENU, "down"), 2.0), ("list", ("ret", "ret"), 3.0),
               ("second", (AVKON_RIGHT,), 8.0), ("note", (AVKON_MENU, "down", "ret", "ret"), 1.0))
AVKON_CLOCK = (250, 22, 345, 50)                           # left, top, right and bottom: not compared


def without(box: tuple[int, int, int, int], picture: tuple[int, int, bytes]) -> tuple[int, int, bytes]:
    """The picture with a part of it in black."""
    width, height, pixels = picture
    left, top, right, bottom = box
    rows = bytearray(pixels)
    for y in range(top, bottom):
        rows[(y * width + left) * 3:(y * width + right) * 3] = bytes((right - left) * 3)
    return width, height, bytes(rows)


def run_avkon(elf: Path, timeout: float, save: bool) -> str | None:
    """Apps with the S60 look: title, softkeys, menu, list and note, each compared with a picture."""
    disk = elf.with_name("avkon.img")
    mkdisk.make(disk, 64, [])
    image = elf.with_name("avkon-screen.ppm")
    with Machine(elf, disk_args(disk), "avkon") as machine:
        for name, actions, seconds in AVKON_STEPS:
            for action in actions:
                machine.key(action) if isinstance(action, str) else touch(machine, *action)
                time.sleep(0.7)                            # a person is not faster
            right = HERE / f"avkon-{name}.png"
            if save:
                time.sleep(seconds)
                write_png(right, *without(AVKON_CLOCK, machine.picture(image)))
                continue
            expected = read_png(right)
            end = time.monotonic() + timeout
            while (got := without(AVKON_CLOCK, machine.picture(image))) != expected:
                if time.monotonic() > end or machine.process.poll() is not None:
                    write_png(elf.with_name(right.name), *got)
                    return f"{elf.with_name(right.name).relative_to(REPO).as_posix()} differs from {right.name}"
                time.sleep(0.3)
        printed = machine.printed()
    return None if "Closed bctestlist.exe: 0" in printed else "the first app did not end well"


HOME_LINES = """Home: the framework has the service: 0
Home: it gives its interface: 0
Home: an item is added: 0
Home: the items are listed: 0
Home: the item has its text: 0
Home: the theme server starts: 0
Home: it has no home screen: 0
Home: done""".splitlines()


def run_home(elf: Path, timeout: float) -> str | None:
    """The services of the home screen, which user/t_home.cpp uses."""
    disk = elf.with_name("home.img")
    mkdisk.make(disk, 64, [])
    with Machine(elf, disk_args(disk), "home") as machine:
        machine.wait_until(lambda: "Home: done" in machine.printed() or "t_home:" in machine.printed(), timeout)
        got = [line.strip() for line in machine.printed().splitlines() if line.startswith(("Home:", "t_home"))]
    return None if got == HOME_LINES else f"it printed {got}, not {HOME_LINES}"


def run_input(elf: Path, timeout: float) -> str | None:
    """Sends keys and touches, and compares what user/t_input.cpp prints."""
    with Machine(elf, ["-fw_cfg", "name=opt/noon/test,string=t_input"], "input") as machine:
        if not machine.wait_for("Ready", timeout):
            return "the program did not start"
        for key in ("a", "7", "ret", "shift", "f1"):
            machine.key(key)
        machine.send(*at(100, 100))             # nobody touches the screen yet
        machine.send(*at(0, 0), button(True))
        machine.send(*at(32767, 32767))
        machine.send(*at(16384, 16384))
        machine.send(button(False))
        for _ in range(100):                    # more than the driver has room for at once
            machine.key("b")
        machine.key("esc")
        machine.wait_for("Program t_input", timeout)
        lines = [line.strip() for line in machine.printed().partition("Ready")[2].splitlines()]
    keys = [ord("A"), ord("7"), 0x03, 0x12, 0x60]       # e32keys.h
    expected = [f"Key {key} {way}" for key in keys for way in ("down", "up")]
    expected += ["Touch at 0, 0", "Move to 719, 1599", "Move to 359, 799", "Up at 359, 799"]
    expected += [f"Key {key} {way}" for key in [ord("B")] * 100 + [4] for way in ("down", "up")]
    got = [line for line in lines if re.match(r"Key|Touch|Move|Up", line)]
    if got != expected:
        place = next((i for i, pair in enumerate(zip(got, expected)) if pair[0] != pair[1]), min(len(got), len(expected)))
        return f"event {place + 1} of {len(expected)} is {(got[place:] or ['missing'])[0]!r}, not {(expected[place:] or ['none'])[0]!r}"
    return None if re.search(r"^Program t_input: it ended well", "\n".join(lines), re.M) else "it did not end well"


def run_shell(elf: Path) -> int:
    """Symbian's text shell in a window. Its drive C: is kept from one time to the next."""
    disk = elf.with_name("shell.img")
    if not disk.is_file():
        mkdisk.make(disk, 64, [mkdisk.Node("Hello.txt", b"Welcome to Noon OS.\r\n")])
    lines = ["-fw_cfg", "name=opt/noon/lines,string=960"]  # as many as a PC's screen has room for
    print(f"Drive C: is {disk.relative_to(REPO).as_posix()}. Close the window to end.")
    command = [str(generate.find_tools(["qemu-system-aarch64"])["qemu-system-aarch64"]), *QEMU_ARGS, *disk_args(disk), *DESK, *lines,
               "-display", "gtk", "-serial", "stdio", "-monitor", "none", "-nic", "none", "-no-reboot",
               "-kernel", str(elf)]  # fmt: skip
    return subprocess.run(command, cwd=elf.parent).returncode


def test_in_shell(elf: Path, name: str, timeout: float) -> str | None:
    """Type the name of one of Symbian's tests, and see what it says at its end."""
    disk = elf.with_name(f"{name}.img")
    mkdisk.make(disk, 40, [])
    with Machine(elf, disk_args(disk), name) as machine:
        problem = None if machine.wait_to_read(r"^#?C:\\>", timeout) else "the shell does not start"
        if not problem:
            machine.type(f"{name}\n")
            end = time.monotonic() + timeout
            # A program that ends without its last line is dead: the shell says so
            while not (found := re.search(r"RTEST: (SUCCESS|FAILURE)|RTEST: Checkpoint-fail", machine.printed())):
                if time.monotonic() > end or machine.process.poll() is not None or "Exit type" in machine.read():
                    break
                time.sleep(0.5)
            if not found or found[1] != "SUCCESS":
                problem = machine.printed().strip()[-1500:] or "it says nothing"
        if problem:
            problem += "\n" + re.sub(r"\n(?:#? *#?\n)+", "\n", machine.read())
    disk.unlink()
    return problem


def run_shell_tests(elf: Path, timeout: float, only: list[str]) -> int:
    listing = (Path(__file__).parent / "rom/shell.oby").read_text(encoding="utf-8")
    names = only or ["commands", *re.findall(r"^\w+=\s+(\w+)\.exe.*// test$", listing, re.M)]
    failed = 0
    with ThreadPoolExecutor(3) as pool:
        for name, problem in zip(names, pool.map(
                lambda name: try_shell(elf, timeout) if name == "commands" else test_in_shell(elf, name, timeout), names)):
            print(f"{'FAIL' if problem else 'PASS'}  {name}" + (f": {problem}" if problem else ""), flush=True)
            failed += bool(problem)
    return 1 if failed else 0


def try_shell(elf: Path, timeout: float) -> str | None:
    """Commands in Symbian's shell, and what the screen and the disk say."""
    disk = elf.with_name("shelltest.img")
    mkdisk.make(disk, 40, [mkdisk.Node("Hello.txt", b"This is from the PC.\r\n")])
    with Machine(elf, disk_args(disk), "commands") as machine:
        for command, answer in ((None, r"^#?C:\\>"), ("dir", r"Directory of C:\\[\s\S]*Hello\.txt"),
                                ("type hello.txt", "This is from the PC"), ("copy hello.txt copied.txt", "copied"),
                                ("dir z:\\sys\\bin", "euser.dll")):
            if command:
                machine.type(command + "\n")
            if not machine.wait_to_read(answer, timeout):
                print(re.sub(r"\n\n+", "\n", machine.read()))
                return f"{command or 'the start'}: the screen does not say {answer!r}"
        machine.do("quit")
        machine.process.wait(10)
    files = mkdisk.Disk(disk).files()
    disk.unlink()
    return None if files.get("copied.txt") == b"This is from the PC.\r\n" else "the PC does not find the copied file"


def script_problem(text: str) -> str | None:
    """What a script of Symbian's test framework says: the numbers in its summary."""
    counts = dict(re.findall(r">([A-Z]+) = (\d+)<", text.rpartition("SUMMARY:")[2]))
    bad = [f"{name} = {count}" for name, count in counts.items() if name != "PASS" and count != "0"]
    return ", ".join(bad) or (None if int(counts.get("PASS", 0)) else "no step passed")


def run_tests(elf: Path, timeout: float, only: list[str], disk: bool = False) -> int:
    """Symbian's own tests, each on its own machine and four at once."""
    listing = (HERE / "rom" / TEST_LISTS[elf.stem]).read_text(encoding="utf-8")
    unfit = "helper|waits for|needs a disk" + ("" if elf.stem == "e32ram" else "|from a file")
    scripts = elf.stem in ("drawtest", "texttest")             # their tests are scripts of testexecute.exe
    pattern = r"^data=.*\\(\w+)\.script\s+// test$" if scripts else (
        rf"^(?:##TEST##|file|data)=\s+([bt]_\w+)\.exe\s+sys\\bin(?!.*// (?:{unfit}))")
    names = list(only) or re.findall(pattern, listing, re.M)
    names.sort(key=lambda name: name not in SLOW_TESTS)         # they decide how long it all takes

    def run(name: str) -> tuple[str, str, str | None]:
        command = rf"testexecute z:\{elf.stem}\{name}.script" if scripts else name
        more = [*([] if scripts or name in SLOW_TESTS else NKTEST_ARGS), "-fw_cfg", f"name=opt/noon/test,string={command}"]
        if scripts:
            more += [*([] if disk else MODERN), *DESK]
        if disk:
            image = elf.with_name(f"{name}.img")
            mkdisk.make(image, 40, [])
            more += disk_args(image)
        text, problem = run_qemu(elf, timeout, more=more, name=name)
        if disk:
            image.unlink()
        ended = re.search(rf"^Program {command.split()[0]}: (.*?)\s*\Z", text, re.M)
        if not problem and not (ended and re.fullmatch(r"it ended well, \d+ ms", ended[1])):
            problem = ended[1] if ended else "it did not end"
        if not problem and scripts:
            problem = script_problem(text)
        return name, text, problem

    failed = 0
    with ThreadPoolExecutor(4) as pool:
        for name, text, problem in pool.map(run, names):
            print(f"{'FAIL' if problem else 'PASS'}  {name}" + (f": {problem}" if problem else ""), flush=True)
            if problem or only:
                show(elf, text if only else "\n".join(text.splitlines()[-(20 if scripts else 6):]))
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
    parser.add_argument("test", nargs="*", help="with e32test, e32ram, f32test and shelltest: run only these")
    parser.add_argument("--debug", action="store_true", help="the debug build")
    parser.add_argument("--disk", action="store_true", help="with f32test: drive C: is QEMU's virtual disk")
    parser.add_argument("--picture", action="store_true", help="with window and app: save the picture as the right one")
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
        if args.program == "shell":
            return run_shell(elf)
        if args.program in ("shelltest", "platsec"):
            return run_shell_tests(elf, timeout, args.test or (["t_platsecconfig"] if args.program == "platsec" else []))
        checks = {"screen": run_screen, "input": run_input, "home": run_home, "window": functools.partial(run_window, save=args.picture),
                  "app": functools.partial(run_app, save=args.picture),
                  "avkon": functools.partial(run_avkon, save=args.picture)}
        if args.program in checks:
            problem = checks[args.program](elf, timeout)
            print(f"FAIL: {problem}" if problem else "PASS")
            if problem or args.show:
                show(elf, elf.with_suffix(f".{args.program}.log").read_text(encoding="utf-8", errors="replace"))
            return 1 if problem else 0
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
