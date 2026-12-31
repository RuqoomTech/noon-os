#!/usr/bin/env python3
"""Make a program file, which Symbian's loader reads into memory (task 4.6, ADR 0038).

A program in the ROM runs where it is, and rombuild.py gives it its addresses. One from a disk can
be anywhere, so its file also says which addresses in it to correct, and which functions it needs
from other DLLs. The linker finds both when it makes a shared object, and puts them in that file's
dynamic relocations. This tool links the program that way and writes what it learns in Symbian's
format, E32Image, with 64-bit addresses.

One thing is not in the linker's list. Code finds its variables by their distance from itself, and
the loader puts code and data where it likes. So the instructions that hold such a distance (ADRP)
are in the file's list too, with a type of their own.

Usage, from the repo root, after a build:
    py -3 symbian/buildtools/rom/elf2e32.py --programs out/virt t_leave.exe -o t_leave.exe
    py -3 symbian/buildtools/rom/elf2e32.py --list t_leave.exe
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import zlib
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sbsv3"))

import programs  # noqa: E402
from programs import Elf, Known, Program, RomError, align  # noqa: E402
from romformat import E32_HEADER  # noqa: E402

REPO = Path(__file__).resolve().parents[3]

# Where the linker puts code and data. The loader corrects every address, so any place will do;
# Symbian's elf2e32 had the first. The third is for what the linker needs and the file does not.
CODE_BASE, DATA_BASE, SPARE_BASE = 0x8000, 0x1000_0000, 0x2000_0000

# From f32image.h and e32ldr_private.h
SIGNATURE = 0x434F5045  # "EPOC"
CRC_START = 0xC90FDAA2  # KImageCrcInitialiser: in the header's CRC field while the CRC is made
FLAG_DLL, FLAG_ABI, FLAG_ENTRY = 0x1, 0x8, 0x20  # as in the ROM
FLAG_HEADER_V, FLAG_IMPORTS_ELF = 0x0200_0000, 0x1000_0000
CPU_AARCH64 = 0x8000  # ECpuAArch64
NO_HOLES, FULL_BITMAP = 0, 1  # KImageHdr_ExpD_...
CODE_RELOCATION, DATA_RELOCATION = 0x1000, 0x2000  # KTextRelocType, KDataRelocType
ADRP_RELOCATION = 0x4000  # KAdrpRelocType

# Dynamic relocations, from "ELF for the Arm 64-bit Architecture", section 5.7.13
R_ABS64, R_GLOB_DAT, R_JUMP_SLOT, R_RELATIVE = 257, 1025, 1026, 1027
# Static ones that hold a distance, from section 5.7.4 on: PREL64 to PREL16, LDR and ADR
R_DISTANCES = (260, 261, 262, 273, 274)

CODE = (".text", ".plt", ".rodata", ".init_array", ".data.rel.ro", ".got", ".got.plt", ".gcc_except_table",
        ".eh_frame", ".eh_frame_hdr")


def link_script() -> str:
    kept = "\n    ".join(f"{name} 0 : {{ *({name}) }}" + (" :NONE" if name == programs.KEPT[0] else "")
                         for name in programs.KEPT)
    return f"""
PHDRS {{ code PT_LOAD; data PT_LOAD; spare PT_LOAD; }}      /* or the gaps between them are in the file */
SECTIONS {{
    . = {CODE_BASE:#x};
    .text : {{ *(.text .text.*) }} :code
    .plt : {{ *(.plt) }}
    .rodata : {{ *(.rodata .rodata.*) }}
{programs.INIT_ARRAY}
    .data.rel.ro : ALIGN(8) {{ *(.data.rel.ro .data.rel.ro.*) }}
    .got : {{ *(.got) }}
    .got.plt : {{ *(.got.plt) }}
{programs.EXCEPTION_TABLES}
    . = {DATA_BASE:#x};
    .data : {{ *(.data.*) }} :data
    .bss : ALIGN(16) {{ *(.bss .bss.*) *(COMMON) }}
    . = {SPARE_BASE:#x};
    .dynamic : {{ *(.dynamic) }} :spare
    .dynsym : {{ *(.dynsym) }}
    .dynstr : {{ *(.dynstr) }}
    .hash : {{ *(.hash) }}
    .rela.dyn : {{ *(.rela.dyn) }}
    .rela.plt : {{ *(.rela.plt) }}
    {kept}
    /DISCARD/ : {{ *(.comment) *(.note*) *(.ARM.*) *(.llvm_addrsig) }}
}}
"""


def header_crc(header: bytes) -> int:
    """Mem::Crc32 from zero: the usual CRC-32, without its inversions."""
    return zlib.crc32(header, 0xFFFFFFFF) ^ 0xFFFFFFFF


def relocation_section(offsets: dict[int, int]) -> bytes:
    """An E32RelocSection: for each page, the places in it that hold an address. The offsets are
    from the start of the code or the data, each with its type."""
    if not offsets:
        return b""
    blocks = b""
    for page in sorted({offset & ~0xFFF for offset in offsets}):
        entries = [kind | offset & 0xFFF for offset, kind in sorted(offsets.items()) if offset & ~0xFFF == page]
        entries += [0] * (len(entries) % 2)  # a block is a multiple of 4 bytes
        blocks += struct.pack(f"<II{len(entries)}H", page, 8 + 2 * len(entries), *entries)
    return struct.pack("<ii", len(blocks), len(offsets)) + blocks


def import_section(imports: dict[str, list[int]]) -> bytes:
    """An E32ImportSection: for each DLL its name, and the places in the code that want an address
    from it."""
    if not imports:
        return b""
    names_at = 4 + sum(8 + 4 * len(places) for places in imports.values())
    blocks = names = b""
    for name, places in imports.items():
        blocks += struct.pack(f"<Ii{len(places)}I", names_at + len(names), len(places), *sorted(places))
        names += name.encode("ascii") + b"\0"
    body = blocks + names
    size = align(4 + len(body), 4)
    return struct.pack("<i", size) + body.ljust(size - 4, b"\0")


def import_name(program: Program) -> str:
    """How a file names a DLL that it needs: with the version and the third UID it was linked to."""
    path = PurePosixPath(program.facts.get("linkas", [program.name])[0])
    stem = path.stem.partition("{")[0]
    return f"{stem}{{{programs.version(program.facts):08x}}}[{programs.uids(program)[2]:08x}]{path.suffix}"


def convert(program: Program, elf: Elf) -> bytes:
    """The file, from the shared object. The program's `uses` have their exports by number."""
    code = bytearray(programs.code_of(elf, CODE))
    data = bytearray(elf.section(".data").data)
    bss = programs.data_size(elf) - len(data)
    ordinals: dict[str, tuple[Program, int]] = {}
    for used in reversed(program.uses):  # the first library that has it wins
        ordinals |= {name: (used, number) for number, name in enumerate(used.exports, 1) if name}

    # The addresses in the program
    relocations: dict[str, dict[int, int]] = {"code": {}, "data": {}}
    imports: dict[str, list[int]] = {}

    def kind_of(address: int) -> int:
        """Whether an address is of code or of data. It may be just past the end of either."""
        if CODE_BASE <= address <= CODE_BASE + len(code):
            return CODE_RELOCATION
        if DATA_BASE <= address <= DATA_BASE + len(data) + bss:
            return DATA_RELOCATION
        raise RomError(f"{program.name}: an address outside the program: {address:#x}")

    for place, kind, symbol, addend in elf.relocations(for_loader=True):
        in_code = place < DATA_BASE
        part, offset, name = (code, place - CODE_BASE, "code") if in_code else (data, place - DATA_BASE, "data")
        if offset % 8:
            raise RomError(f"{program.name}: an address that is not at a multiple of 8, in the {name} at {offset:#x}")
        if kind == R_RELATIVE:
            value = addend
            relocations[name][offset] = kind_of(value)
        elif kind in (R_ABS64, R_GLOB_DAT, R_JUMP_SLOT):
            if symbol not in ordinals:
                raise RomError(f"{program.name}: missing: {symbol}")
            if not in_code:  # the loader corrects imports in the code only, as Symbian's does
                raise RomError(f"{program.name}: a variable that starts with the address of {symbol}, from another DLL:"
                               " make it const")
            used, number = ordinals[symbol]
            if not 0 <= addend < 1 << 48:
                raise RomError(f"{program.name}: {symbol} with the offset {addend}")
            value = addend << 16 | number
            imports.setdefault(import_name(used), []).append(offset)
        else:
            raise RomError(f"{program.name}: the linker left a relocation of type {kind}")
        struct.pack_into("<Q", part, offset, value)

    # The instructions that hold a distance to the data. Below the middle an address is of code
    middle = (CODE_BASE + DATA_BASE) // 2
    for place, kind, symbol, addend in elf.relocations(for_loader=False):
        if not CODE_BASE <= place < CODE_BASE + len(code):
            continue
        offset = place - CODE_BASE
        if kind in R_DISTANCES and (at := elf.address(symbol)) is not None and at >= middle:
            raise RomError(f"{program.name}: {symbol} is data, and the code at {offset:#x} holds its distance")
        word, = struct.unpack_from("<I", code, offset & ~3)
        if offset % 4 == 0 and word & 0x9F00_0000 == 0x9000_0000 and adrp_target(word, place) >= middle:
            if any(s.address <= place < s.address + s.size for name in (".text", ".plt") if (s := elf.section(name))):
                relocations["code"][offset] = ADRP_RELOCATION

    # What it exports. A gap leads to the entry point, and the loader refuses to use it.
    at = {s.name: s.value for s in sorted(elf.symbols, key=lambda s: s.bind) if s.section}
    code += bytes(align(len(code), 8) - len(code))
    text_size, exports_at = len(code), len(code)
    for name in program.exports:
        address = at.get(name, elf.entry)
        relocations["code"][len(code)] = kind_of(address)
        code += struct.pack("<Q", address)
    present = [name in at for name in program.exports]
    holes = b"" if all(present) else sum(1 << i for i, there in enumerate(present) if there).to_bytes(
        (len(present) + 7) // 8, "little")

    header_size = align(E32_HEADER.fixed + len(holes), 4)
    body = bytearray(code)

    def add(part: bytes) -> int:
        """Where in the file a part begins, or 0 if there is none."""
        if not part:
            return 0
        body.extend(bytes(align(len(body), 8) - len(body)))
        body.extend(part)
        return header_size + len(body) - len(part)

    places = {"iDataOffset": add(bytes(data)), "iImportOffset": add(import_section(imports)),
              "iCodeRelocOffset": add(relocation_section(relocations["code"])),
              "iDataRelocOffset": add(relocation_section(relocations["data"]))}
    facts, ids = program.facts, programs.uids(program)
    descriptor = at.get(programs.EXCEPTION_DESCRIPTOR)
    header = bytearray(E32_HEADER.pack(
        iUid1=ids[0], iUid2=ids[1], iUid3=ids[2], iUidChecksum=programs.uid_checksum(ids), iSignature=SIGNATURE,
        iHeaderCrc=CRC_START, iModuleVersion=programs.version(facts), iToolsVersion=3,
        iFlags=FLAG_ABI | FLAG_ENTRY | FLAG_HEADER_V | FLAG_IMPORTS_ELF | (0 if program.executable else FLAG_DLL),
        iCodeSize=len(code), iDataSize=len(data), iBssSize=bss, iTextSize=text_size, **programs.memory(facts),
        iEntryPoint=elf.entry - CODE_BASE, iCodeBase=CODE_BASE, iDataBase=DATA_BASE, iDllRefTableCount=len(imports),
        iExportDirOffset=header_size + exports_at if program.exports else 0, iExportDirCount=len(program.exports),
        iCodeOffset=header_size, iProcessPriority=programs.priority(facts), iCpuIdentifier=CPU_AARCH64,
        iUncompressedSize=len(body), iS=programs.security(program),
        iExceptionDescriptor=descriptor - CODE_BASE | 1 if descriptor else 0, iExportDescSize=len(holes),
        iExportDescType=FULL_BITMAP if holes else NO_HOLES, **places)[:E32_HEADER.fixed] + holes)
    header += bytes(header_size - len(header))
    E32_HEADER.put(header, 0, "iHeaderCrc", header_crc(header))
    return bytes(header + body)


def adrp_target(word: int, place: int) -> int:
    """The page that an ADRP instruction gives the address of."""
    pages = (word >> 5 & 0x7FFFF) << 2 | word >> 29 & 3
    return (place & ~0xFFF) + ((pages ^ 1 << 20) - (1 << 20) << 12)


def make(program: Program, linker: str, out: Path) -> bytes:
    """Link a program for a file, and convert it. `out` is the .elf file, for its symbols."""
    if program.facts["type"] not in ("exe", "dll", "fsy", "plugin", "textnotifier2"):
        raise RomError(f"{program.name}: only a user program can be a file, not {program.facts['type']}")
    elf = programs.link(linker, program, link_script(), out, "-shared", "-Bsymbolic", "-z", "notext",
                        "--hash-style=sysv", "--emit-relocs")
    return convert(program, elf)


# --- Reading a file back -------------------------------------------------------------
def load(image: bytes, code_at: int, data_at: int, exports: dict[str, list[int]]) -> tuple[bytes, bytes]:
    """The code and data of a program as the loader leaves them in memory. For each DLL, `exports`
    has its addresses by number, from 1. It checks what the loader checks of the tables."""
    head = {field.name: E32_HEADER.get(image, 0, field.name) for field in E32_HEADER.fields}
    start = head["iCodeOffset"]
    header = bytearray(image[:start])
    E32_HEADER.put(header, 0, "iHeaderCrc", CRC_START)
    if head["iHeaderCrc"] != header_crc(header) or start + head["iUncompressedSize"] != len(image):
        raise ValueError("damaged")
    code = bytearray(image[start:start + head["iCodeSize"]])
    data = bytearray(image[head["iDataOffset"]:head["iDataOffset"] + head["iDataSize"]]) + bytes(head["iBssSize"])
    for part, at in ((code, head["iCodeRelocOffset"]), (data, head["iDataRelocOffset"])):
        if not at:
            continue
        size, left = struct.unpack_from("<ii", image, at)
        block, end = at + 8, at + 8 + size
        while block < end:
            page, length = struct.unpack_from("<II", image, block)
            for entry in struct.unpack_from(f"<{(length - 8) // 2}H", image, block + 8):
                if entry & 0xF000 == ADRP_RELOCATION:
                    word, = struct.unpack_from("<I", part, page + (entry & 0xFFF))
                    pages = (data_at - head["iDataBase"] - code_at + head["iCodeBase"]) >> 12
                    imm = (word >> 5 & 0x7FFFF) << 2 | word >> 29 & 3
                    imm = imm + pages & 0x1F_FFFF
                    struct.pack_into("<I", part, page + (entry & 0xFFF),
                                     word & 0x9F00_001F | (imm & 3) << 29 | imm >> 2 << 5)
                    left -= 1
                elif entry:
                    move = code_at - head["iCodeBase"] if entry >> 12 == 1 else data_at - head["iDataBase"]
                    value, = struct.unpack_from("<Q", part, page + (entry & 0xFFF))
                    struct.pack_into("<Q", part, page + (entry & 0xFFF), value + move)
                    left -= 1
            block += length
        if left:
            raise ValueError("the number of relocations is wrong")
    for name, places in imports_of(image):
        for place in places:
            value, = struct.unpack_from("<Q", code, place)
            struct.pack_into("<Q", code, place, exports[name][(value & 0xFFFF) - 1] + (value >> 16))
    return bytes(code), bytes(data)


def imports_of(image: bytes) -> list[tuple[str, tuple[int, ...]]]:
    """The DLLs that a program needs, each with the places in the code for its addresses."""
    start = at = E32_HEADER.get(image, 0, "iImportOffset")
    found = []
    at += 4
    for _ in range(E32_HEADER.get(image, 0, "iDllRefTableCount")):
        name_at, count = struct.unpack_from("<Ii", image, at)
        name = image[start + name_at:image.index(b"\0", start + name_at)].decode()
        found.append((name, struct.unpack_from(f"<{count}I", image, at + 8)))
        at += 8 + 4 * count
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("program", help="the name of a program, or of a file to list")
    parser.add_argument("-o", dest="output", type=Path)
    parser.add_argument("--linker", default="")
    parser.add_argument("--programs", type=Path, help="folder with programs.json and the programs")
    parser.add_argument("--list", action="store_true", help="print what is in a file")
    args = parser.parse_args()
    if args.list:
        image = Path(args.program).read_bytes()
        for field in E32_HEADER.fields:
            value = E32_HEADER.get(image, 0, field.name)
            print(f"{field.name:24}{[hex(v) for v in value] if isinstance(value, list) else hex(value)}")
        for name, places in imports_of(image):
            print(f"{name}: {len(places)} imports")
        return 0
    if not args.programs or not args.output:
        parser.error("to make a file it needs --programs and -o")
    try:
        known = Known(json.loads((args.programs / "programs.json").read_text(encoding="utf-8")), args.programs, REPO)
        linker = args.linker
        if not linker:
            import generate

            linker = str(generate.find_tools(["ld-lld"])["ld-lld"])
        args.output.write_bytes(make(known.with_exports(args.program), linker, args.output.with_suffix(".elf")))
    except RomError as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
