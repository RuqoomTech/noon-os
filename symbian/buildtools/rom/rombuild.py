#!/usr/bin/env python3
"""Make a ROM from a description in Symbian's .oby format (tasks 3.17 to 3.19, ADR 0035).

A ROM is one image: a header, the bootstrap, the programs and a list of files. Its programs run
where they are, so this tool also gives them their addresses. The build joins each program into
one object file and writes programs.json, with what the .mmp files say about them. For each
program this tool then:

1. links it once, to learn its sizes and where its functions are;
2. gives it a place in the ROM, and its data a place in memory;
3. links it again, with the addresses of the functions it uses from other programs.

It writes the ROM as an .elf file, which QEMU can load, and beside it one .elf file for each
program, with its symbols.

Usage, from the repo root (Ninja does this):
    py -3 symbian/buildtools/rom/rombuild.py --linker ld.lld --programs out/virt INPUT.oby -o OUTPUT.elf
"""

from __future__ import annotations

import argparse
import bisect
import datetime
import json
import re
import struct
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sbsv3"))

import romformat as rom  # noqa: E402
import symbuild  # noqa: E402

REPO = Path(__file__).resolve().parents[3]

# From e32rom.h
FLAG_PRIMARY, FLAG_VARIANT, FLAG_EXTENSION, FLAG_DEVICE = 1 << 31, 1 << 30, 1 << 29, 1 << 28
FLAG_SECONDARY = 1 << 27
FLAG_DATA, FLAG_DATA_INIT, FLAG_DATA_PRESENT = 1 << 26, 1 << 25, 1 << 24
FLAG_DLL = 1
FLAG_ABI = 0x08  # KRomImageABI_EABI: the common C++ ABI
FLAG_ENTRY = 0x20  # KRomImageEpt_Eka2: how the program is entered
FLAG_CODE_UNPAGED, FLAG_DATA_UNPAGED = 0x100, 0x1000
KINDS = {"primary": FLAG_PRIMARY, "variant": FLAG_VARIANT, "extension": FLAG_EXTENSION, "device": FLAG_DEVICE,
         "secondary": FLAG_SECONDARY, "file": 0}
KERNEL_KINDS = ("primary", "variant", "extension", "device")
ALL_HARDWARE = 0x01000000  # for every variant (THardwareVariant)
EXCEPTION_DESCRIPTOR = "Symbian$$CPP$$Exception$$Descriptor"  # in Symbian's entry points
ENTRY_POINTS = ("_E32Startup_Body", "_E32Startup", "_E32Dll", "_start")

# Attributes of a file, from f32file.h
ATT_READ_ONLY, ATT_DIR, ATT_XIP = 0x01, 0x10, 0x80
KDLL_UID, KEXE_UID = 0x10000079, 0x1000007A  # KDynamicLibraryUidValue, KExecutableImageUidValue
# The second UID, if the .mmp file does not say it: KLogicalDeviceDriverUidValue and
# KPhysicalDeviceDriverUidValue of e32uid.h. The loader refuses a driver without it.
SECOND_UIDS = {"ldd": 0x100000AF, "pdd": 0x100039D0}
CAPABILITIES = """TCB CommDD PowerMgmt MultimediaDD ReadDeviceData WriteDeviceData DRM TrustedUI ProtServ DiskAdmin
    NetworkControl AllFiles SwEvent NetworkServices LocalServices ReadUserData WriteUserData Location SurroundingsDD
    UserEnvironment""".split()  # TCapability, in this order


class RomError(Exception):
    """The ROM cannot be made; the message says why."""


def align(value: int, step: int) -> int:
    return -(-value // step) * step


# --- ELF files -----------------------------------------------------------------------
@dataclass
class Symbol:
    name: str
    value: int
    size: int
    section: int  # 0: not defined here
    kind: int  # 0 none, 1 object, 2 function
    bind: int  # 0 local, 1 global, 2 weak
    visible: bool


@dataclass
class Section:
    name: str
    address: int
    size: int
    data: bytes  # empty for .bss
    align: int


class Elf:
    """The sections and symbols of a 64-bit little-endian ELF file."""

    def __init__(self, data: bytes) -> None:
        if data[:6] != b"\x7fELF\x02\x01":
            raise RomError("not a 64-bit ELF file")
        self.entry, = struct.unpack_from("<Q", data, 24)
        at, = struct.unpack_from("<Q", data, 40)
        size, count, names = struct.unpack_from("<3H", data, 58)
        heads = [struct.unpack_from("<IIQQQQIIQQ", data, at + size * i) for i in range(count)]

        def text(table: int, offset: int) -> str:
            start = heads[table][4] + offset
            return data[start:data.index(b"\0", start)].decode()

        self.sections = [Section(text(names, h[0]), h[3], h[5], b"" if h[1] == 8 else data[h[4]:h[4] + h[5]], h[8])
                         for h in heads]
        self.symbols: list[Symbol] = []
        for h in heads:
            if h[1] != 2:  # SHT_SYMTAB
                continue
            for offset in range(h[4], h[4] + h[5], 24):
                name, info, other, section, value, length = struct.unpack_from("<IBBHQQ", data, offset)
                self.symbols.append(Symbol(text(h[6], name), value, length, section, info & 15, info >> 4, not other & 3))

    def address(self, name: str) -> int | None:
        """Where a function or variable is. A hidden one is local after the last link, and a
        static one of another file may have its name; but the ones a program exports are not
        static, and one that is not hidden wins."""
        found = [s for s in self.symbols if s.name == name and s.section]
        return max(found, key=lambda s: s.bind).value if found else None

    def section(self, name: str) -> Section:
        return next((s for s in self.sections if s.name == name), Section(name, 0, 0, b"", 1))


def one_segment_elf(data: bytes, address: int) -> bytes:
    """An ELF file that puts data at this address in RAM and starts at its first byte."""
    head = struct.pack("<16sHHIQQQIHHHHHH", b"\x7fELF\x02\x01\x01", 2, 183, 1, address, 64, 0, 0, 64, 56, 1, 0, 0, 0)
    segment = struct.pack("<IIQQQQQQ", 1, 7, 0x1000, address, address, len(data), len(data), 0x1000)
    return (head + segment).ljust(0x1000, b"\0") + data


# --- The description -----------------------------------------------------------------
@dataclass
class File:
    kind: str  # a key of KINDS, or "data"
    source: str
    target: str  # its path in the ROM, with backslashes
    hardware: int
    where: symbuild.Line


@dataclass
class Description:
    """What an .oby file asks for."""

    values: dict[str, int] = field(default_factory=dict)
    version: tuple[int, int, int] = (0, 0, 0)  # as in 5.03(100)
    time: datetime.datetime = datetime.datetime(2010, 1, 1)
    boot: str = ""
    trace: list[int] = field(default_factory=lambda: [0] * 8)
    config: int = 0
    files: list[File] = field(default_factory=list)


NUMBERS = {"romlinearbase", "romsize", "romalign", "kerneldataaddress", "kernelheapmin", "kernelheapmax",
           "dataaddress", "defaultstackreserve", "debugport",
           "romloadaddress"}  # ours: where the bootstrap finds the ROM, in physical memory
CONFIG_BITS = {"platsecenforcement": 1, "platsecdiagnostics": 2, "platsecprocessisolation": 3,
               "platsecenforcesysbin": 4}  # TKernelConfigFlags


def read_description(root: Path, rel: str) -> Description:
    """Read an .oby file, and the .iby files it includes from its own folder."""
    index = symbuild.FileIndex()
    folder = str(PurePosixPath(rel).parent)
    for path in (root / folder).iterdir():
        index.add(f"{folder}/{path.name}", f"{folder}/{path.name}")
    result = Description()
    names: dict[str, str] = {}
    for line in symbuild.preprocess(root, rel, index, {}, [folder]):
        text = re.sub(r"##(\w+)##", lambda match: names.get(match[1], match[0]), line.text)
        if re.match(r"rem\b", text, re.I):
            continue
        if match := re.match(r"define\s+(\w+)\s+(.*)", text, re.I):
            names[match[1]] = match[2]
            continue
        match = re.fullmatch(r"(\w+)(?:\[(\w+)\])?(?:\s*=\s*|\s+)(.*)", text)
        if not match:
            raise line.error(f"cannot read: {text}")
        keyword, hardware, rest = match[1].lower(), match[2], match[3].strip()
        words = rest.split()

        def number(value: str) -> int:
            try:
                return int(value, 0)
            except ValueError:
                raise line.error(f"{keyword}: not a number: {value}") from None

        if keyword in KINDS or keyword == "data":
            if len(words) != 2:
                raise line.error(f"{keyword} needs a file and its path in the ROM: {text}")
            result.files.append(File(keyword, words[0].replace("\\", "/"), words[1].replace("/", "\\").strip("\\"),
                                     number(hardware) if hardware else ALL_HARDWARE, line))
        elif keyword in NUMBERS and len(words) == 1:
            result.values[keyword] = number(rest)
        elif keyword == "version" and (found := re.fullmatch(r"(\d+)\.(\d+)(?:\((\d+)\))?", rest)):
            result.version = (int(found[1]), int(found[2]), int(found[3] or 0))
        elif keyword == "time":
            try:
                result.time = datetime.datetime.strptime(rest, "%d/%m/%Y %H:%M:%S")
            except ValueError:
                raise line.error(f"time is day/month/year hours:minutes:seconds, not {rest}") from None
        elif keyword == "bootbinary" and len(words) == 1:
            result.boot = words[0].replace("\\", "/")
        elif keyword == "kerneltrace" and 1 <= len(words) <= 8:
            masks = [number(word) for word in reversed(words)]  # the last one has bits 0 to 31
            result.trace = masks + [0] * (8 - len(masks))
        elif keyword in CONFIG_BITS and rest.lower() in ("on", "off"):
            bit = 1 << CONFIG_BITS[keyword]
            result.config = result.config | bit if rest.lower() == "on" else result.config & ~bit
        else:
            raise line.error(f"unsupported: {text}")
    for name in ("romlinearbase", "romloadaddress", "kerneldataaddress"):
        if name not in result.values:
            raise RomError(f"{rel}: no {name}")
    return result


# --- Programs ------------------------------------------------------------------------
@dataclass(eq=False)
class Program:
    name: str  # of its file
    facts: dict
    object: Path
    file: File | None = None  # None for the bootstrap
    elf: Elf | None = None
    header: int = 0  # addresses, in the ROM and in memory
    code: int = 0
    data: int = 0
    exports: list[str | None] = field(default_factory=list)  # by number, from 1; None is a gap
    uses: list[Program] = field(default_factory=list)

    @property
    def kernel(self) -> bool:
        return self.file is None or self.file.kind in KERNEL_KINDS

    @property
    def executable(self) -> bool:
        return self.facts["type"] in ("exexp", "exe")

    @staticmethod
    def with_all(programs: list[Program]) -> list[Program]:
        """These programs, those they load, and so on."""
        found: list[Program] = []
        waiting = list(programs)
        while waiting:
            program = waiting.pop()
            if program not in found:
                found.append(program)
                waiting += program.loads
        return found

    @property
    def loads(self) -> list[Program]:
        """What must be loaded with it. The kernel, the variant and the extensions are always there."""
        return [used for used in self.uses if used.file.kind not in ("primary", "variant", "extension")]


# Not part of the ROM. The .elf file keeps them, so that an address can be turned into a name.
KEPT = [f".debug_{name}" for name in ("abbrev", "addr", "aranges", "frame", "info", "line", "line_str", "loclists",
                                      "rnglists", "str", "str_offsets")] + [".symtab", ".strtab", ".shstrtab"]


def link_script(program: Program, imports: dict[str, int]) -> str:
    """Code, then constants, at one address; data, then .bss, at another."""
    lines = [f'"{name}" = {address:#x};' for name, address in sorted(imports.items())]
    kept = "\n    ".join(f"{name} 0 : {{ *({name}) }}" for name in KEPT)
    # What an exception needs, only in user programs: the compiler's tables, and addresses that it
    # put in .data because it cannot know that they never change.
    tables = "" if program.kernel else """    .gcc_except_table : ALIGN(8) { *(.data .data.DW.ref.*) *(.gcc_except_table .gcc_except_table.*) }
    .eh_frame : { *(.eh_frame) }
    .eh_frame_hdr : { *(.eh_frame_hdr) }
    __code_start = ADDR(.text);
    __exception_index_start = ADDR(.eh_frame_hdr);
    __exception_index_end = ADDR(.eh_frame_hdr) + SIZEOF(.eh_frame_hdr);
    __code_end = .;
"""
    unwanted = "*(.comment) *(.note*) *(.ARM.*) *(.llvm_addrsig)" + (" *(.eh_frame*)" if program.kernel else "")
    return "\n".join(lines) + f"""
SECTIONS {{
    . = {program.code:#x};
    .text : {{ *(.text .text.*) }}
    .rodata : {{ *(.rodata .rodata.*) }}
    .init_array : ALIGN(8) {{
        __init_array_start = .;
        KEEP(*(SORT_BY_INIT_PRIORITY(.init_array.*)))
        KEEP(*(.init_array))
        __init_array_end = .;
    }}
{tables}    . = {program.data:#x};
    .data : {{ {"*(.data)" if program.kernel else ""} *(.data.*) }}
    .bss : ALIGN(16) {{ *(.bss .bss.*) *(COMMON) }}
    {kept}
    /DISCARD/ : {{ {unwanted} }}
}}
"""


def link(linker: str, program: Program, imports: dict[str, int], out: Path) -> Elf:
    script = out.with_suffix(".ld")
    script.write_text(link_script(program, imports), encoding="utf-8", newline="\n")
    elf = Elf(program.object.read_bytes())
    defined = {s.name for s in elf.symbols if s.section and s.bind}
    if not program.kernel:  # .data goes into the ROM's code there, see link_script
        for symbol in elf.symbols:
            if symbol.kind == 1 and 0 < symbol.section < len(elf.sections) and elf.sections[symbol.section].name == ".data":
                raise RomError(f"{program.name}: {symbol.name} is in .data: compile with -fdata-sections")
    entry = next((name for name in ENTRY_POINTS if name in defined), None)
    if entry is None:
        raise RomError(f"{program.name}: no entry point: none of {', '.join(ENTRY_POINTS)}")
    run = subprocess.run([linker, "--fatal-warnings", "--orphan-handling=error", "-z", "max-page-size=4096",
                          "--eh-frame-hdr", "-e", entry, "-T", str(script), "-o", str(out), str(program.object)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    if run.returncode:
        raise RomError(f"{program.name}: {run.stderr.strip()}")
    return Elf(out.read_bytes())


def loose(name: str) -> str:
    """A C++ name with long made int. A .def file has the 32-bit name of a function; here some
    of its parameters became as wide as an address, and that changes one letter each (ADR 0033)."""
    if not name.startswith("_Z"):
        return name
    out, at = [], 2
    while at < len(name):
        if match := re.match(r"\d+", name[at:]):  # the length of an identifier, then the identifier
            end = at + len(match[0]) + int(match[0])
            out.append(name[at:end])
            at = end
        else:
            out.append({"m": "j", "l": "i"}.get(name[at], name[at]))
            at += 1
    return "_Z" + "".join(out)


def read_def(text: str) -> dict[int, str]:
    """The functions of a DLL by number, from its .def file. An ABSENT one is left out."""
    found = {}
    for line in text.splitlines():
        match = re.match(r"\s*(\S+)\s*@\s*(\d+)\s*(.*)", line.split(";")[0])
        if match and "ABSENT" not in match[3].split():
            found[int(match[2])] = match[1].split("=")[0]
    return found


def number_exports(symbols: list[Symbol], numbers: dict[int, str]) -> list[str | None]:
    """The names of the functions a program exports, in the order of their numbers.

    Those are the ones marked EXPORT_C, the ones its .def file names, and the tables of its
    classes, which a class derived from one of them needs. What the .def file does not have
    comes after its last number, in the order of the names."""
    defined = {s.name: s for s in symbols if s.section and s.bind}
    by_loose: dict[str, list[str]] = {}
    for name in defined:
        by_loose.setdefault(loose(name), []).append(name)
    result: list[str | None] = [None] * max(numbers, default=0)
    for number, name in numbers.items():
        candidates = [name] if name in defined else by_loose.get(loose(name), [])
        if len(candidates) == 1:
            result[number - 1] = candidates[0]
    taken = set(result)
    return result + sorted(name for name, s in defined.items()
                           if name not in taken and (s.visible or name.startswith("_ZTV")))


def undefined(symbols: list[Symbol]) -> list[str]:
    """What a program needs from others. The linker and its script supply seven symbols."""
    return [s.name for s in symbols if s.name and not s.section and s.bind == 1
            and s.name not in ("__dso_handle", "__init_array_start", "__init_array_end",
                               "__exception_index_start", "__exception_index_end", "__code_start", "__code_end")]


def capability_words(values: list[str]) -> list[int]:
    """The two words of a CAPABILITY line, such as "all -tcb"."""
    bits = 0
    known = {name.lower(): 1 << number for number, name in enumerate(CAPABILITIES)}
    everything = (1 << len(CAPABILITIES)) - 1
    for value in values:
        name = value.lower().lstrip("+-")
        if name == "none":
            continue
        if name != "all" and name not in known:
            raise RomError(f"no capability is called {value}")
        change = everything if name == "all" else known[name]
        bits = bits & ~change if value.startswith("-") else bits | change
    return [bits, 0]


PRIORITIES = {"low": 150, "background": 250, "foreground": 350, "high": 450, "windowserver": 650,
              "fileserver": 750, "realtimeserver": 850, "supervisor": 950}  # TProcessPriority


def priority(facts: dict) -> int:
    word = facts.get("epocprocesspriority", ["foreground"])[0].lower()
    if word not in PRIORITIES and not word.isdigit():
        raise RomError(f"no process priority is called {word}")
    return PRIORITIES.get(word) or int(word)


def uid_checksum(uids: list[int]) -> int:
    """TCheckedUid: a CRC of the odd bytes and one of the even bytes."""
    data = struct.pack("<3I", *uids)

    def crc(part: bytes) -> int:
        value = 0
        for byte in part:
            value ^= byte << 8
            for _ in range(8):
                value = (value << 1 ^ (0x1021 if value & 0x8000 else 0)) & 0xFFFF
        return value

    return crc(data[1::2]) << 16 | crc(data[::2])


# --- The ROM -------------------------------------------------------------------------
class Builder:
    def __init__(self, description: Description, programs: dict[str, dict], folder: Path, linker: str, out: Path,
                 root: Path = REPO) -> None:
        self.description, self.linker, self.out, self.root = description, linker, out, root
        self.elf_folder = out.parent / out.stem
        self.base = description.values["romlinearbase"]
        self.step = max(description.values.get("romalign", 16), 16)
        self.image = bytearray(rom.ROM_HEADER_SIZE)
        self.folder = folder
        self.known = programs
        self.programs: list[Program] = []
        self.entries: dict[str, int] = {}  # address of the TRomEntry by path, in small letters

    # Places in the ROM
    def put(self, data: bytes, step: int = 8) -> int:
        """Append data, and return its address."""
        self.image += bytes(align(len(self.image), step) - len(self.image))
        address = self.base + len(self.image)
        self.image += data
        return address

    def program(self, source: str, file: File | None) -> Program:
        name = PurePosixPath(source).name
        if name not in self.known:
            raise RomError(f"{source}: no .mmp file makes it")
        return Program(name, self.known[name], self.folder / name, file)

    def link(self, program: Program, imports: dict[str, int]) -> Elf:
        name = program.file.target.replace("\\", ".") if program.file else program.name
        path = self.elf_folder / f"{name}.elf"
        path.parent.mkdir(parents=True, exist_ok=True)
        return link(self.linker, program, imports, path)

    def boot(self) -> None:
        """The bootstrap comes right after the header. It runs before the MMU is on, so it is
        linked at its physical address. The first instruction of the ROM jumps to it."""
        if not self.description.boot:
            return
        program = self.program(self.description.boot, None)
        physical = self.description.values["romloadaddress"]
        program.code = physical + len(self.image)
        program.data = align(program.code, 1 << 20) + (1 << 20)
        elf = self.link(program, {})
        if elf.section(".data").size or elf.section(".bss").size or elf.section(".init_array").size:
            raise RomError(f"{program.name}: the bootstrap cannot have variables: it runs in the ROM")
        start = elf.entry
        self.put(code_of(elf), 16)
        rom.ROM_HEADER.put(self.image, 0, "iJump", struct.pack("<I", 0x14000000 | (start - physical) >> 2).ljust(128, b"\0"))

    def add_programs(self) -> None:
        """Link everything once, to learn the sizes and what each program exports."""
        for file in self.description.files:
            if file.kind != "data":
                self.programs.append(self.program(file.source, file))
        targets = [file.target.lower() for file in self.description.files]
        if twice := {target for target in targets if targets.count(target) > 1}:
            raise RomError(f"twice in the ROM: {', '.join(sorted(twice))}")
        if sum(program.file.kind == "primary" for program in self.programs) != 1:
            raise RomError("a ROM needs one primary file, the kernel")
        by_name: dict[str, Program] = {}
        for program in self.programs:
            for name in (program.name, *program.facts.get("linkas", [])):
                by_name[PurePosixPath(name).stem.lower()] = program
        for program in self.programs:
            program.code, program.data = self.base, self.description.values["kerneldataaddress"]
            symbols = Elf(program.object.read_bytes()).symbols
            program.elf = self.link(program, dict.fromkeys(undefined(symbols), program.code))
            path = program.facts["def"]
            numbers = read_def((self.root / path).read_text(encoding="latin-1")) if path else {}
            program.exports = number_exports(symbols, numbers)
            for library in program.facts["libraries"]:
                used = by_name.get(PurePosixPath(library).stem.lower())
                if not used:
                    raise RomError(f"{program.name}: {library} is not in this ROM")
                program.uses.append(used)

    def place(self) -> None:
        """Give every program its addresses. The kernel's data comes first in kernel memory,
        then that of the variant, the extensions and the drivers."""
        at = self.base + len(self.image)
        data = self.description.values["kerneldataaddress"]
        for program in sorted(self.programs, key=lambda p: p.file.kind != "primary"):
            if not program.kernel:
                continue
            program.data = align(data, data_align(program.elf))
            data = align(program.data + data_size(program.elf), 64)
        self.kernel_data = data - self.description.values["kerneldataaddress"]
        # In a program's own memory: its data comes first, that of the DLLs last. Every DLL has a
        # place of its own, whether a program uses it or not.
        end = USER_DATA_END
        for program in self.programs:
            if program.kernel or not data_size(program.elf):
                continue
            if program.executable:
                program.data = USER_DATA_START
            else:
                end = program.data = (end - data_size(program.elf)) // PAGE_SIZE * PAGE_SIZE
        self.user_data = USER_DATA_END - end
        for program in self.programs:
            # The code comes right after the header: what looks for exception tables counts on it
            program.code = align(align(at, self.step) + rom.ROM_IMAGE_HEADER.size, code_align(program.elf))
            program.header = program.code - rom.ROM_IMAGE_HEADER.size
            at = program.code + code_size(program.elf)
            at = align(at, 16) + len(program.elf.section(".data").data)
            at = align(at, 8) + 8 * len(program.exports)
            if program.loads:
                at = align(at, 8) + rom.DLL_REF_TABLE.fixed + 8 * len(program.loads)

    def address_of(self, program: Program, name: str) -> int:
        """Where a function or a variable will be, from the first link."""
        value = program.elf.address(name)
        text, data = program.elf.section(".text").address, self.description.values["kerneldataaddress"]
        if data <= value <= data + data_size(program.elf):
            return value - data + program.data
        return value - text + program.code

    def imports_of(self, program: Program) -> dict[str, int]:
        found, missing = {}, []
        for name in sorted(undefined(Elf(program.object.read_bytes()).symbols)):
            owner = next((used for used in program.uses if name in used.exports), None)
            if owner:
                found[name] = self.address_of(owner, name)
            else:
                hidden = next((used.name for used in program.uses
                               if used.elf.address(name) is not None), None)
                missing.append(f"  {name}" + (f", which {hidden} does not export" if hidden else ""))
        if missing:
            raise RomError(f"{program.name}: missing functions:\n" + "\n".join(missing))
        return found

    def write_program(self, program: Program, imports: dict[str, int]) -> None:
        first = program.elf
        elf = self.link(program, imports)
        if (code_size(elf), data_size(elf)) != (code_size(first), data_size(first)):
            raise RomError(f"{program.name}: the two links differ in size")
        at = {s.name: s.value for s in sorted(elf.symbols, key=lambda s: s.bind) if s.section}
        entry = elf.entry
        file, facts = program.file, program.facts
        exe = program.executable
        uids = [int(value, 0) for value in facts.get("uid", [])] or [SECOND_UIDS.get(facts["type"], 0)]
        uids = [KEXE_UID if exe else KDLL_UID, *uids, 0, 0][:3]
        flags = (KINDS[file.kind] | FLAG_ABI | FLAG_ENTRY | FLAG_CODE_UNPAGED | FLAG_DATA_UNPAGED
                 | (0 if exe else FLAG_DLL))
        if data_size(elf):
            flags |= FLAG_DATA_PRESENT | (0 if file.kind in ("primary", "variant", "extension") else FLAG_DATA)
        if not program.kernel and any(data_size(used.elf) for used in program.with_all(program.loads)):
            flags |= FLAG_DATA_PRESENT | FLAG_DATA_INIT  # the kernel gives them their data
        if not program.kernel and not exe and data_size(elf):
            flags |= FLAG_DATA_INIT
        self.image += bytes(program.header - self.base - len(self.image))
        header = self.put(bytes(rom.ROM_IMAGE_HEADER.size))
        code = self.put(code_of(elf), code_align(elf))
        data = self.put(elf.section(".data").data, 16)
        table = self.put(b"".join(struct.pack("<Q", at.get(name, entry)) for name in program.exports))
        references = 0
        if program.loads:
            references = self.put(rom.DLL_REF_TABLE.pack(iNumberOfEntries=len(program.loads))[:rom.DLL_REF_TABLE.fixed]
                                  + b"".join(struct.pack("<Q", dll.header) for dll in program.loads))
        if (header, code, elf.section(".text").address) != (program.header, program.code, program.code) or (
                data_size(elf) and data_start(elf) != program.data):
            raise RomError(f"{program.name}: it is not where it should be")
        primary = file.kind == "primary"
        heap = [int(value, 0) for value in facts.get("epocheapsize", ["0x1000", "0x100000"])]
        secure = int(facts["secureid"][0], 0) if "secureid" in facts else uids[2]
        values = self.description.values
        self.image[header - self.base:header - self.base + rom.ROM_IMAGE_HEADER.size] = rom.ROM_IMAGE_HEADER.pack(
            iUid1=uids[0], iUid2=uids[1], iUid3=uids[2], iUidChecksum=uid_checksum(uids), iEntryPoint=entry,
            iCodeAddress=code, iDataAddress=data, iCodeSize=code_size(elf), iTextSize=elf.section(".text").size,
            iDataSize=len(elf.section(".data").data), iBssSize=data_size(elf) - len(elf.section(".data").data),
            iHeapSizeMin=values.get("kernelheapmin", 0) if primary else heap[0],
            iHeapSizeMax=values.get("kernelheapmax", 0) if primary else heap[1],
            iStackSize=int(facts.get("epocstacksize", ["0x2000"])[0], 0), iDllRefTable=references,
            iExportDirCount=len(program.exports), iExportDir=table if program.exports else 0,
            iS=[secure, int(facts.get("vendorid", ["0"])[0], 0), *capability_words(facts.get("capability", []))],
            iToolsVersion=[3, 0], iFlags=flags, iPriority=priority(facts), iDataBssLinearBase=program.data if data_size(elf) else 0,
            iExceptionDescriptor=0 if program.kernel else at.get(EXCEPTION_DESCRIPTOR, 0),
            iHardwareVariant=file.hardware, iTotalDataSize=data_size(elf), iModuleVersion=0x000A0000)
        self.sizes[file.target.lower()] = self.base + len(self.image) - header

    def write_files(self) -> None:
        """The programs and the other files, then the folders that list them."""
        self.sizes: dict[str, int] = {}
        found: dict[str, tuple[str, int, int]] = {}  # path in small letters -> path, address, attributes
        imports = [self.imports_of(program) for program in self.programs]
        for program, addresses in zip(self.programs, imports):
            self.write_program(program, addresses)
            found[program.file.target.lower()] = (program.file.target, program.header, ATT_READ_ONLY | ATT_XIP)
        for file in self.description.files:
            if file.kind == "data":
                path = self.root / file.source
                if not path.is_file():
                    raise file.where.error(f"{file.source}: no such file")
                data = path.read_bytes()
                self.sizes[file.target.lower()] = len(data)
                found[file.target.lower()] = (file.target, self.put(data, 16), ATT_READ_ONLY)
        self.root_dir = self.write_folder("", found)

    def write_folder(self, folder: str, files: dict[str, tuple[str, int, int]]) -> int:
        """Write a TRomDir after the folders inside it, and return its address."""
        prefix = f"{folder}\\" if folder else ""
        members: dict[str, tuple[str, int, int, int]] = {}  # by name in small letters
        for path, address, attributes in files.values():
            if not path.lower().startswith(prefix.lower()):
                continue
            name, _, deeper = path[len(prefix):].partition("\\")
            if not deeper:
                members[name.lower()] = (name, self.sizes[path.lower()], address, attributes)
            elif name.lower() not in members:
                inner = self.write_folder(prefix + name, files)
                members[name.lower()] = (name, 0, inner, ATT_DIR | ATT_READ_ONLY)
        body, offsets = b"", {}
        for key, (name, size, address, attributes) in members.items():
            text = name.encode("utf-16-le")
            entry = bytearray(rom.ROM_ENTRY.size)
            for name_, value in (("iSize", size), ("iAddressLin", address), ("iAtt", attributes),
                                 ("iNameLength", len(text) // 2)):
                rom.ROM_ENTRY.put(entry, 0, name_, value)
            offsets[key] = len(body)
            body += (bytes(entry[:rom.ROM_ENTRY.fixed]) + text).ljust(align(rom.ROM_ENTRY.fixed + len(text), 8), b"\0")
        # The file server searches by halves, and turns A to Z into small letters: _ comes first
        order = sorted(members, key=lambda key: (not members[key][3] & ATT_DIR, key.encode("utf-16-be")))
        folders = sum(1 for key in members if members[key][3] & ATT_DIR)
        offset = [offsets[key] // rom.ENTRY_OFFSET_UNIT for key in order]
        if max(offset, default=0) > 0xFFFF:
            raise RomError(f"\\{folder}: too many files")
        address = self.put(struct.pack("<iI", len(body), 0) + body
                           + struct.pack(f"<{len(offset) + 2}H", folders, len(members) - folders, *offset))
        for key, (name, _, _, _) in members.items():
            self.entries[(prefix + name).lower()] = address + rom.ROM_DIR.fixed + offsets[key]
        return address

    def finish(self) -> bytes:
        """Chain the variant and the extensions, and fill in the header."""
        kinds: dict[str, list[Program]] = {kind: [] for kind in KINDS}
        for program in self.programs:
            kinds[program.file.kind].append(program)

        def entry(program: Program) -> int:
            return self.entries[program.file.target.lower()]

        for kind in ("variant", "extension"):
            for program, following in zip(kinds[kind], kinds[kind][1:]):
                rom.ROM_IMAGE_HEADER.put(self.image, program.header - self.base, "iNextExtension", entry(following))
        # The programs that an exception can go through, by address, and the end of the last one
        tables = sorted((program for program in self.programs if rom.ROM_IMAGE_HEADER.get(
            self.image, program.header - self.base, "iExceptionDescriptor")), key=lambda program: program.code)
        search = self.put(struct.pack(f"<iI{len(tables) + 1}Q", len(tables), 0, *(program.code for program in tables),
                                      tables[-1].code + code_size(tables[-1].elf))) if tables else 0
        roots = self.put(struct.pack("<iI", 1, 0) + rom.ROOT_DIR_INFO.pack(iHardwareVariant=ALL_HARDWARE,
                                                                          iAddressLin=self.root_dir))
        self.put(b"", 16)
        self.image += bytes(align(len(self.image), 4096) - len(self.image))
        values = self.description.values
        size = values.get("romsize", 0)
        if size and len(self.image) > size:
            raise RomError(f"the ROM has {len(self.image):#x} bytes and romsize is {size:#x}")
        # Microseconds since the start of the year 0, which has 366 days
        major, minor, number = self.description.version
        days = self.description.time.toordinal() - 1 + 366
        clock = self.description.time.hour * 3600 + self.description.time.minute * 60 + self.description.time.second
        for name, value in {
            "iTime": (days * 86400 + clock) * 1_000_000, "iRomBase": self.base, "iRomSize": size or len(self.image),
            "iRomRootDirectoryList": roots, "iRomExceptionSearchTable": search, "iKernDataAddress": values["kerneldataaddress"],
            "iPrimaryFile": entry(kinds["primary"][0]),
            "iSecondaryFile": entry(kinds["secondary"][0]) if kinds["secondary"] else 0,
            "iHardware": 0, "iLanguage": 1 << 1, "iKernelConfigFlags": self.description.config,
            "iRomHeaderSize": rom.ROM_HEADER_SIZE, "iTotalSvDataSize": self.kernel_data,
            "iVariantFile": entry(kinds["variant"][0]) if kinds["variant"] else 0,
            "iExtensionFile": entry(kinds["extension"][0]) if kinds["extension"] else 0,
            "iUserDataAddress": USER_DATA_END, "iTotalUserDataSize": self.user_data, "iDebugPort": values.get("debugport", 0),
            "iVersion": [major | minor << 8, number],
            "iUncompressedSize": len(self.image), "iTraceMask": self.description.trace,
        }.items():
            rom.ROM_HEADER.put(self.image, 0, name, value)
        return bytes(self.image)

    def build(self) -> bytes:
        for old in [*self.elf_folder.glob("*.elf"), *self.elf_folder.glob("*.ld")]:
            old.unlink()  # of a program that is no longer in the ROM
        self.boot()
        self.add_programs()
        self.place()
        self.write_files()
        return self.finish()


# KUserLocalDataBase and KUserLocalDataEnd in mmboot.h; the kernel checks that they agree
USER_DATA_START, USER_DATA_END = 0x00400000, 0x7F000000
PAGE_SIZE = 4096


CODE_SECTIONS = (".text", ".rodata", ".init_array", ".gcc_except_table", ".eh_frame", ".eh_frame_hdr")


def code_of(elf: Elf) -> bytes:
    """Code and constants, with the gaps between them."""
    start = elf.section(".text").address
    out = bytearray(code_size(elf))
    for name in CODE_SECTIONS:
        section = elf.section(name)
        if section.size:
            out[section.address - start:section.address - start + section.size] = section.data
    return bytes(out)


def code_align(elf: Elf) -> int:
    """The largest step that a part of the code needs. The kernel's vector table needs 2 KB."""
    return max(16, *(elf.section(name).align for name in CODE_SECTIONS))


def data_align(elf: Elf) -> int:
    return max(16, elf.section(".data").align, elf.section(".bss").align)


def code_size(elf: Elf) -> int:
    start = elf.section(".text").address
    ends = [s.address + s.size for name in CODE_SECTIONS if (s := elf.section(name)).size]
    return max(ends, default=start) - start


def data_size(elf: Elf) -> int:
    parts = [s for name in (".data", ".bss") if (s := elf.section(name)).size]
    return max(s.address + s.size for s in parts) - data_start(elf) if parts else 0


def data_start(elf: Elf) -> int:
    """.data is empty in a program that has only .bss, and then has no address of its own."""
    data = elf.section(".data")
    return data.address if data.size else elf.section(".bss").address & ~15


# --- Reading a ROM back --------------------------------------------------------------
def list_rom(image: bytes) -> list[str]:
    """What a ROM says about itself, for people and for the tests."""
    get, base = rom.ROM_HEADER.get, rom.ROM_HEADER.get(image, 0, "iRomBase")
    lines = [f"ROM at {base:#x}, {len(image):#x} bytes, kernel data {get(image, 0, 'iTotalSvDataSize'):#x} bytes"]

    def show(address: int, path: str) -> None:
        at = address - base
        size, = struct.unpack_from("<i", image, at)
        counts = at + rom.ROM_DIR.fixed + size
        folders, files = struct.unpack_from("<2H", image, counts)
        for number, offset in enumerate(struct.unpack_from(f"<{folders + files}H", image, counts + 4)):
            where = at + rom.ROM_DIR.fixed + offset * rom.ENTRY_OFFSET_UNIT
            length = rom.ROM_ENTRY.get(image, where, "iNameLength")
            name = image[where + rom.ROM_ENTRY.fixed:where + rom.ROM_ENTRY.fixed + 2 * length].decode("utf-16-le")
            target = rom.ROM_ENTRY.get(image, where, "iAddressLin")
            if number < folders:
                show(target, f"{path}{name}\\")
                continue
            line = f"  {path}{name}  {target:#x}, {rom.ROM_ENTRY.get(image, where, 'iSize')} bytes"
            if rom.ROM_ENTRY.get(image, where, "iAtt") & ATT_XIP:
                head = {f.name: rom.ROM_IMAGE_HEADER.get(image, target - base, f.name) for f in rom.ROM_IMAGE_HEADER.fields}
                line += (f": code {head['iCodeSize']}, data {head['iDataSize']}, bss {head['iBssSize']},"
                         f" {head['iExportDirCount']} exports, enters at {head['iEntryPoint']:#x}")
            lines.append(line)

    roots = get(image, 0, "iRomRootDirectoryList") - base
    show(rom.ROOT_DIR_INFO.get(image, roots + rom.ROOT_DIRECTORY_LIST.fixed, "iAddressLin"), "\\")
    return lines


def symbols_at(folder: Path) -> list[tuple[int, int, str, str]]:
    """Every function of the programs in a ROM: start, end, name, program. For run.py."""
    found = []
    for path in sorted(folder.glob("*.elf")):
        for s in Elf(path.read_bytes()).symbols:
            if s.section and s.kind == 2:
                found.append((s.value, s.value + s.size, s.name, path.name.removesuffix(".elf")))
    return sorted(found)


def function_at(symbols: list[tuple[int, int, str, str]], address: int) -> tuple[str, str] | None:
    at = bisect.bisect_right(symbols, (address, 1 << 64, "", "")) - 1
    return symbols[at][2:] if at >= 0 and symbols[at][0] <= address < symbols[at][1] else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", help="the .oby file, relative to the repo root")
    parser.add_argument("-o", dest="output", type=Path, required=True)
    parser.add_argument("--linker", required=True)
    parser.add_argument("--programs", type=Path, required=True, help="folder with programs.json and the programs")
    parser.add_argument("--list", action="store_true", help="print what is in the ROM")
    args = parser.parse_args()
    try:
        description = read_description(REPO, symbuild.norm(args.input))
        programs = json.loads((args.programs / "programs.json").read_text(encoding="utf-8"))
        image = Builder(description, programs, args.programs, args.linker, args.output).build()
    except (RomError, symbuild.BuildFileError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(one_segment_elf(image, description.values["romloadaddress"]))
    if args.list:
        print("\n".join(list_rom(image)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
