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
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sbsv3"))

import romformat as rom  # noqa: E402
import symbuild  # noqa: E402
from programs import (EXCEPTION_DESCRIPTOR, EXCEPTION_TABLES, INIT_ARRAY, KEPT, Elf, Known, Program,  # noqa: E402
                      RomError, align, by_library, capability_words, code_align, code_of, code_size, data_align,
                      data_size, data_start, find_library, link, memory, one_segment_elf, priority, security, uid_checksum, uids,
                      undefined, version)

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

# Attributes of a file, from f32file.h
ATT_READ_ONLY, ATT_DIR, ATT_XIP = 0x01, 0x10, 0x80


# --- Files that change on their way into the ROM -------------------------------------
def utf_16(data: bytes) -> bytes:
    """Ours: Symbian's programs read text as UTF-16 with a mark."""
    return "\ufeff".encode("utf-16-le") + data.decode("utf-8").encode("utf-16-le")


def wider_pictures(data: bytes) -> bytes:
    """A picture file in Symbian's layout for a ROM (KMultiBitmapRomImageUid, fbsdefs.h). Its entries are objects
    of CBitwiseBitmap (bitmap.h): 68 bytes for a 32-bit system, which left out the last member. Here it is 80.
    The pictures may follow the texts of a resource file."""
    begin = data.find(struct.pack("<I", 0x10000041))
    if begin < 0 or begin % 8:
        raise RomError("a bitmap must be a picture file in the layout for a ROM")
    before, data = data[:begin], data[begin:]
    uid, count = struct.unpack_from("<Ii", data)
    offsets = [*struct.unpack_from(f"<{count}i", data, 8), len(data)]
    out = bytearray(-(-(8 + 4 * count) // 8) * 8)
    struct.pack_into("<Ii", out, 0, uid, count)
    for number, (start, end) in enumerate(zip(offsets, offsets[1:])):
        struct.pack_into("<i", out, 8 + 4 * number, len(out))
        class_id, settings, heap, pile, *rest = struct.unpack_from("<17i", data, start)
        if heap or pile or rest[-1] != 68:
            raise RomError(f"picture {number} is not one for a ROM")
        rest[-1] = 80  # where the pixels start
        out += struct.pack("<2i2q14i", class_id, settings, heap, pile, *rest, 0)
        out += data[start + 68:end].ljust(-(-(end - start - 68) // 8) * 8, b"\0")
    return before + bytes(out)


def settings(path: Path) -> bytes:
    """A file of S60's settings, .crml, as the central repository reads them."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "resources"))
    import crml

    return crml.read(path)


CONVERTED = {"text": lambda path: utf_16(path.read_bytes()), "bitmap": lambda path: wider_pictures(path.read_bytes()), "settings": settings}


# --- The description -----------------------------------------------------------------
@dataclass
class File:
    kind: str  # a key of KINDS, a key of CONVERTED, "data", or "resource" for what the build made below z/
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
    disabled: list[int] = field(default_factory=lambda: [0, 0])  # capabilities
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

        if keyword in KINDS or keyword in CONVERTED or keyword == "data":
            if len(words) != 2:
                raise line.error(f"{keyword} needs a file and its path in the ROM: {text}")
            result.files.append(File(keyword, words[0].replace("\\", "/"), words[1].replace("/", "\\").strip("\\"),
                                     number(hardware) if hardware else ALL_HARDWARE, line))
        elif keyword == "resource" and len(words) in (1, 2):  # one that no program of the ROM brings with it
            path = words[0].replace("\\", "/").strip("/")
            result.files.append(File(keyword, path, words[-1].replace("/", "\\").strip("\\"), ALL_HARDWARE, line))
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
        elif keyword == "platsecdisabledcaps":  # those the kernel does not ask for
            result.disabled = capability_words(re.findall(r"[+-]?\w+", rest))
        else:
            raise line.error(f"unsupported: {text}")
    for name in ("romlinearbase", "romloadaddress", "kerneldataaddress"):
        if name not in result.values:
            raise RomError(f"{rel}: no {name}")
    return result


def link_script(program: Program, imports: dict[str, int]) -> str:
    """Code, then constants, at one address; data, then .bss, at another."""
    lines = [f'"{name}" = {address:#x};' for name, address in sorted(imports.items())]
    kept = "\n    ".join(f"{name} 0 : {{ *({name}) }}" for name in KEPT)
    tables = "" if program.kernel else f"""    .data.rel.ro : ALIGN(8) {{ *(.data.rel.ro .data.rel.ro.*) }}
    .got : {{ *(.got) }}
{EXCEPTION_TABLES}"""
    unwanted = "*(.comment) *(.note*) *(.ARM.*) *(.llvm_addrsig)" + (" *(.eh_frame*)" if program.kernel else "")
    return "\n".join(lines) + f"""
SECTIONS {{
    . = {program.code:#x};
    .text : {{ *(.text .text.*) }}
    .rodata : {{ *(.rodata .rodata.*) }}
{INIT_ARRAY}
{tables}
    . = {program.data:#x};
    .data : {{ {"*(.data)" if program.kernel else ""} *(.data.*) }}
    .bss : ALIGN(16) {{ *(.bss .bss.*) *(COMMON) }}
    {kept}
    /DISCARD/ : {{ {unwanted} }}
}}
"""


# --- The ROM -------------------------------------------------------------------------
class Builder:
    def __init__(self, description: Description, facts: dict[str, dict], folder: Path, linker: str, out: Path,
                 root: Path = REPO) -> None:
        self.description, self.linker, self.out, self.root = description, linker, out, root
        self.elf_folder = out.parent / out.stem
        self.base = description.values["romlinearbase"]
        self.step = max(description.values.get("romalign", 16), 16)
        self.image = bytearray(rom.ROM_HEADER_SIZE)
        self.known = Known(facts, folder, root)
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
        return self.known.program(PurePosixPath(source).name, file is None or file.kind in KERNEL_KINDS, file)

    def link(self, program: Program, imports: dict[str, int]) -> Elf:
        name = program.file.target.replace("\\", ".") if program.file else program.name
        path = self.elf_folder / f"{name}.elf"
        path.parent.mkdir(parents=True, exist_ok=True)
        return link(self.linker, program, link_script(program, imports), path)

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
        for file in list(self.description.files):
            if file.kind in KINDS:
                self.programs.append(self.program(file.source, file))
                self.description.files += [File("resource", path, path.replace("/", "\\"), ALL_HARDWARE, file.where)
                                           for path in self.programs[-1].facts.get("resources", [])]
        made = {file.target.lower(): file for file in self.description.files if file.kind == "resource"}  # once each
        self.description.files = [file for file in self.description.files if file.kind != "resource"] + list(made.values())
        targets = [file.target.lower() for file in self.description.files]
        if twice := {target for target in targets if targets.count(target) > 1}:
            raise RomError(f"twice in the ROM: {', '.join(sorted(twice))}")
        if sum(program.file.kind == "primary" for program in self.programs) != 1:
            raise RomError("a ROM needs one primary file, the kernel")
        libraries = by_library(self.programs)
        for program in self.programs:
            program.code, program.data = self.base, self.description.values["kerneldataaddress"]
            symbols = Elf(program.object.read_bytes()).symbols
            program.elf = self.link(program, dict.fromkeys(undefined(symbols), program.code))
            self.known.number(program)
            program.uses = [find_library(program, library, libraries) for library in program.facts["libraries"]]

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
                # The kernel gives data the smallest block of 1, 2, 4... pages that holds it, and no
                # two programs may share one (RVirtualAllocator::AdjustRegion).
                block = PAGE_SIZE
                while block < data_size(program.elf):
                    block *= 2
                end = program.data = (end - block) // block * block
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
        ids = uids(program)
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
        sizes = memory(facts)
        if primary:
            values = self.description.values
            sizes |= {"iHeapSizeMin": values.get("kernelheapmin", 0), "iHeapSizeMax": values.get("kernelheapmax", 0)}
        self.image[header - self.base:header - self.base + rom.ROM_IMAGE_HEADER.size] = rom.ROM_IMAGE_HEADER.pack(
            iUid1=ids[0], iUid2=ids[1], iUid3=ids[2], iUidChecksum=uid_checksum(ids), iEntryPoint=entry,
            iCodeAddress=code, iDataAddress=data, iCodeSize=code_size(elf), iTextSize=elf.section(".text").size,
            iDataSize=len(elf.section(".data").data), iBssSize=data_size(elf) - len(elf.section(".data").data),
            **sizes, iDllRefTable=references,
            iExportDirCount=len(program.exports), iExportDir=table if program.exports else 0,
            iS=security(program),
            iToolsVersion=[3, 0], iFlags=flags, iPriority=priority(facts), iDataBssLinearBase=program.data if data_size(elf) else 0,
            iExceptionDescriptor=0 if program.kernel else at.get(EXCEPTION_DESCRIPTOR, 0),
            iHardwareVariant=file.hardware, iTotalDataSize=data_size(elf), iModuleVersion=version(facts))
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
            if file.kind not in KINDS:
                path = self.known.folder / "z" / file.source if file.kind == "resource" else self.root / file.source
                if file.kind == "data" and file.source in self.known.facts:  # a program that the loader copies to RAM
                    import elf2e32

                    data = elf2e32.make(self.known.with_exports(file.source), self.linker,
                                        self.elf_folder / f"ram.{file.target.replace(chr(92), '.')}.elf")
                elif path.is_file():
                    data = CONVERTED[file.kind](path) if file.kind in CONVERTED else path.read_bytes()
                else:
                    raise file.where.error(f"{file.source}: no such file")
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
        # Microseconds since the start of the year 0, which has 366 days. Up to 1600, Symbian has a
        # leap year every four years (us_time.cpp), which gives 12 days more than Python counts.
        major, minor, number = self.description.version
        days = self.description.time.toordinal() - 1 + 366 + 12
        clock = self.description.time.hour * 3600 + self.description.time.minute * 60 + self.description.time.second
        for name, value in {
            "iTime": (days * 86400 + clock) * 1_000_000, "iRomBase": self.base, "iRomSize": size or len(self.image),
            "iRomRootDirectoryList": roots, "iRomExceptionSearchTable": search, "iKernDataAddress": values["kerneldataaddress"],
            "iPrimaryFile": entry(kinds["primary"][0]),
            "iSecondaryFile": entry(kinds["secondary"][0]) if kinds["secondary"] else 0,
            "iHardware": 0, "iLanguage": 1 << 1, "iKernelConfigFlags": self.description.config,
            "iDisabledCapabilities": self.description.disabled,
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
