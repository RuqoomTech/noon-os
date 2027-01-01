"""Programs as the build leaves them, one object file each, for the tools that finish them:
rombuild.py puts them in a ROM, and elf2e32.py makes a file of one."""

from __future__ import annotations

import re
import struct
import subprocess
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

EXCEPTION_DESCRIPTOR = "Symbian$$CPP$$Exception$$Descriptor"  # in Symbian's entry points
ENTRY_POINTS = ("_E32Startup_Body", "_E32Startup", "_E32Dll", "_start")

KDLL_UID, KEXE_UID = 0x10000079, 0x1000007A  # KDynamicLibraryUidValue, KExecutableImageUidValue
# The second UID, if the .mmp file does not say it or says 0: KLogicalDeviceDriverUidValue and
# KPhysicalDeviceDriverUidValue of e32uid.h, KFileSystemUidValue of f32fsys.h. The loader and the
# file server refuse a driver or a file system without it.
SECOND_UIDS = {"ldd": 0x100000AF, "pdd": 0x100039D0, "fsy": 0x100039DF, "textnotifier2": 0x101FE38B}
PLUGIN_EXPORT = "_Z24ImplementationGroupProxyRi"
CAPABILITIES = """TCB CommDD PowerMgmt MultimediaDD ReadDeviceData WriteDeviceData DRM TrustedUI ProtServ DiskAdmin
    NetworkControl AllFiles SwEvent NetworkServices LocalServices ReadUserData WriteUserData Location SurroundingsDD
    UserEnvironment""".split()  # TCapability, in this order


def one_segment_elf(data: bytes, address: int) -> bytes:
    """An ELF file that puts data at this address in RAM and starts at its first byte."""
    head = struct.pack("<16sHHIQQQIHHHHHH", b"\x7fELF\x02\x01\x01", 2, 183, 1, address, 64, 0, 0, 64, 56, 1, 0, 0, 0)
    segment = struct.pack("<IIQQQQQQ", 1, 7, 0x1000, address, address, len(data), len(data), 0x1000)
    return (head + segment).ljust(0x1000, b"\0") + data


class RomError(Exception):
    """The ROM or the file cannot be made; the message says why."""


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
        self._data, self._heads, self._text = data, heads, text
        for h in heads:
            if h[1] != 2:  # SHT_SYMTAB
                continue
            for offset in range(h[4], h[4] + h[5], 24):
                name, info, other, section, value, length = struct.unpack_from("<IBBHQQ", data, offset)
                self.symbols.append(Symbol(text(h[6], name), value, length, section, info & 15, info >> 4, not other & 3))

    def relocations(self, for_loader: bool) -> list[tuple[int, int, str, int]]:
        """Place, type, symbol and addend. Either what a shared object leaves to its loader, or what
        the linker did and was told to note down (--emit-relocs), except in the debug sections."""
        found = []
        for h in self._heads:
            if h[1] != 4 or bool(h[2] & 2) != for_loader:  # SHT_RELA; SHF_ALLOC: it is in memory
                continue
            if not for_loader and not self._heads[h[7]][2] & 2:
                continue
            table = self._heads[h[6]]
            for offset in range(h[4], h[4] + h[5], 24):
                place, info, addend = struct.unpack_from("<QQq", self._data, offset)
                name, = struct.unpack_from("<I", self._data, table[4] + 24 * (info >> 32)) if info >> 32 else (0,)
                found.append((place, info & 0xFFFFFFFF, self._text(table[6], name) if name else "", addend))
        return found

    def address(self, name: str) -> int | None:
        """Where a function or variable is. A hidden one is local after the last link, and a
        static one of another file may have its name; but the ones a program exports are not
        static, and one that is not hidden wins."""
        found = [s for s in self.symbols if s.name == name and s.section]
        return max(found, key=lambda s: s.bind).value if found else None

    def section(self, name: str) -> Section:
        return next((s for s in self.sections if s.name == name), Section(name, 0, 0, b"", 1))


# --- Programs ------------------------------------------------------------------------
@dataclass(eq=False)
class Program:
    name: str  # of its file
    facts: dict
    object: Path
    kernel: bool = False  # whether it is part of the kernel
    file: object = None  # its line in the .oby file; None for the bootstrap
    elf: Elf | None = None
    header: int = 0  # addresses, in the ROM and in memory
    code: int = 0
    data: int = 0
    exports: list[str | None] = field(default_factory=list)  # by number, from 1; None is a gap
    uses: list[Program] = field(default_factory=list)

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


# Parts of the linker scripts.
INIT_ARRAY = """    .init_array : ALIGN(8) {
        __init_array_start = .;
        KEEP(*(SORT_BY_INIT_PRIORITY(.init_array.*)))
        KEEP(*(.init_array))
        __init_array_end = .;
    }"""
# What an exception needs, only in user programs: the compiler's tables, and addresses that it
# put in .data because it cannot know that they never change.
EXCEPTION_TABLES = """    .gcc_except_table : ALIGN(8) { *(.data .data.DW.ref.*) *(.gcc_except_table .gcc_except_table.*) }
    .eh_frame : { *(.eh_frame) }
    .eh_frame_hdr : { *(.eh_frame_hdr) }
    __code_start = ADDR(.text);
    __exception_index_start = ADDR(.eh_frame_hdr);
    __exception_index_end = ADDR(.eh_frame_hdr) + SIZEOF(.eh_frame_hdr);
    __code_end = .;"""


def link(linker: str, program: Program, script: str, out: Path, *options: str) -> Elf:
    path = out.with_suffix(".ld")
    path.write_text(script, encoding="utf-8", newline="\n")
    elf = Elf(program.object.read_bytes())
    defined = {s.name for s in elf.symbols if s.section and s.bind}
    if not program.kernel:  # .data goes with the code there, see EXCEPTION_TABLES
        for symbol in elf.symbols:
            if symbol.kind == 1 and 0 < symbol.section < len(elf.sections) and elf.sections[symbol.section].name == ".data":
                raise RomError(f"{program.name}: {symbol.name} is in .data: compile with -fdata-sections")
    entry = next((name for name in ENTRY_POINTS if name in defined), None)
    if entry is None:
        raise RomError(f"{program.name}: no entry point: none of {', '.join(ENTRY_POINTS)}")
    run = subprocess.run([linker, "--fatal-warnings", "--orphan-handling=error", "-z", "max-page-size=4096",
                          "--eh-frame-hdr", *options, "-e", entry, "-T", str(path), "-o", str(out), str(program.object)],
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
    comes after its last number, in the order of the names. The entry points in eexe.lib and
    edll.lib (_E32Startup, _E32Dll) are no exports: the ROM and the loader know them."""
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
                           if name not in taken and not name.startswith("_E32")
                           and (s.visible or name.startswith("_ZTV")))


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


def uids(program: Program) -> list[int]:
    second, third = [*(int(value, 0) for value in program.facts.get("uid", [])), 0, 0][:2]
    return [KEXE_UID if program.executable else KDLL_UID, second or SECOND_UIDS.get(program.facts["type"], 0), third]


def version(facts: dict) -> int:
    """The major number in the upper 16 bits. Symbian's build gave 10.0 to every program for this
    kind of compiler that did not ask for another."""
    major, minor = facts.get("version", ["10.0"])[0].split(".")
    return int(major) << 16 | int(minor)


def memory(facts: dict) -> dict[str, int]:
    """The sizes of a program's heap and stack, by their names in both kinds of header."""
    low, high = (int(value, 0) for value in facts.get("epocheapsize", ["0x1000", "0x100000"]))
    return {"iHeapSizeMin": low, "iHeapSizeMax": high, "iStackSize": int(facts.get("epocstacksize", ["0x2000"])[0], 0)}


def security(program: Program) -> list[int]:
    """SSecurityInfo: the secure ID, the vendor's, and the capabilities."""
    facts = program.facts
    secure = int(facts["secureid"][0], 0) if "secureid" in facts else uids(program)[2]
    return [secure, int(facts.get("vendorid", ["0"])[0], 0), *capability_words(facts.get("capability", []))]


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


class Known:
    """Every program of the build, from programs.json."""

    def __init__(self, facts: dict[str, dict], folder: Path, root: Path) -> None:
        self.facts, self.folder, self.root = facts, folder, root
        self._whole: dict[str, Program] = {}

    def program(self, name: str, kernel: bool = False, file: object = None) -> Program:
        if name not in self.facts:
            raise RomError(f"{name}: no .mmp file makes it")
        return Program(name, self.facts[name], self.folder / name, kernel, file)

    def number(self, program: Program) -> None:
        """Find out what a program exports."""
        path = program.facts["def"]
        numbers = read_def((self.root / path).read_text(encoding="latin-1")) if path else {}
        if program.facts["type"] == "plugin":  # ECom calls it by its number; Symbian's build had one .def for all of them
            numbers = {1: PLUGIN_EXPORT}
        program.exports = number_exports(Elf(program.object.read_bytes()).symbols, numbers)

    def with_exports(self, name: str) -> Program:
        """A program that is not in the ROM, and those it uses, each with its exports."""
        libraries = by_library([self.program(other) for other in self.facts])

        def whole(program: Program) -> Program:
            if program.name not in self._whole:
                self._whole[program.name] = program
                self.number(program)
            return self._whole[program.name]

        program = whole(self.program(name))
        program.uses = [whole(find_library(program, library, libraries)) for library in program.facts["libraries"]]
        return program


def by_library(programs: list[Program]) -> dict[str, Program]:
    """Programs by the names that a LIBRARY line can have for them, without the ending. Of two with
    one name, such as AknSkinSrv.exe and AknSkinSrv.dll, it is the DLL."""
    return {PurePosixPath(name).stem.lower(): program for own in (False, True)
            for program in sorted(programs, key=lambda program: not program.executable)
            for name in ([program.name] if own else program.facts.get("linkas", []))}


def find_library(program: Program, library: str, libraries: dict[str, Program]) -> Program:
    found = libraries.get(PurePosixPath(library).stem.lower())
    if not found:
        raise RomError(f"{program.name}: {library} is not in this ROM")
    return found


# --- Sizes and places ----------------------------------------------------------------
CODE_SECTIONS = (".text", ".rodata", ".init_array", ".data.rel.ro", ".got", ".gcc_except_table", ".eh_frame", ".eh_frame_hdr")


def code_of(elf: Elf, sections: tuple[str, ...] = CODE_SECTIONS) -> bytes:
    """Code and constants, with the gaps between them."""
    start = elf.section(".text").address
    out = bytearray(code_size(elf, sections))
    for name in sections:
        section = elf.section(name)
        if section.size:
            out[section.address - start:section.address - start + section.size] = section.data
    return bytes(out)


def code_align(elf: Elf) -> int:
    """The largest step that a part of the code needs. The kernel's vector table needs 2 KB."""
    return max(16, *(elf.section(name).align for name in CODE_SECTIONS))


def data_align(elf: Elf) -> int:
    return max(16, elf.section(".data").align, elf.section(".bss").align)


def code_size(elf: Elf, sections: tuple[str, ...] = CODE_SECTIONS) -> int:
    start = elf.section(".text").address
    ends = [s.address + s.size for name in sections if (s := elf.section(name)).size]
    return max(ends, default=start) - start


def data_size(elf: Elf) -> int:
    parts = [s for name in (".data", ".bss") if (s := elf.section(name)).size]
    return max(s.address + s.size for s in parts) - data_start(elf) if parts else 0


def data_start(elf: Elf) -> int:
    """.data is empty in a program that has only .bss, and then has no address of its own."""
    data = elf.section(".data")
    return data.address if data.size else elf.section(".bss").address & ~15
