#!/usr/bin/env python3
"""The structures of a ROM image and of a program file, as Symbian reads them (tasks 3.8 and
4.6, ADR 0033, ADR 0038).

Symbian defines them in kernel/eka/include/e32rom.h and in the file server's f32image.h. The
build tools fill them in here, on the PC, so both descriptions must agree. --check lays each structure out with the compiler
and compares every field: its name, its offset and its size.

Usage, after the build has copied the headers (ninja -f out/virt/build.ninja headers):
    py -3 symbian/buildtools/rom/romformat.py --check
"""

from __future__ import annotations

import argparse
import re
import struct
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
HEADERS = "out/virt/epoc32/include"  # and platform/, for the headers Symbian kept to itself

ROM_HEADER_SIZE = 0x200  # KRomHeaderSize


@dataclass(frozen=True)
class Field:
    name: str
    code: str  # a struct code, with a count for an array: "I", "8I", "128s"
    offset: int
    size: int


class Layout:
    """A C++ structure on AArch64: each field is aligned to the size of its elements."""

    def __init__(self, name: str, fields: str, tail: int = 0, bases: tuple[str, ...] = ()) -> None:
        """Fields as "code name" lines. A tail is the part of the last array beyond the fixed part.
        Bases are the C++ classes whose fields come first, in their order."""
        self.name, self.bases = name, bases
        self.fields: list[Field] = []
        self.align = 1
        end = 0
        for line in fields.split("\n"):
            if not line.strip():
                continue
            code, field = line.split()
            align = struct.calcsize("<" + code[-1])
            size = struct.calcsize("<" + code)
            offset = -(-end // align) * align
            self.fields.append(Field(field, code, offset, size))
            self.align = max(self.align, align)
            end = offset + size
        self.size = -(-end // self.align) * self.align  # sizeof, in C++
        self.fixed = end - tail  # what comes before the array of variable length
        self._by_name = {field.name: field for field in self.fields}
        assert len(self._by_name) == len(self.fields), name

    def __getitem__(self, name: str) -> Field:
        return self._by_name[name]

    def pack(self, **values: int | bytes | list[int]) -> bytes:
        """The whole structure. A field that is not given is zero; one that does not exist is an error."""
        data = bytearray(self.size)
        for name, value in values.items():
            self.put(data, 0, name, value)
        return bytes(data)

    def put(self, data: bytearray, at: int, name: str, value: int | bytes | list[int]) -> None:
        """Write one field of the structure that starts at data[at]."""
        field = self[name]
        items = value if isinstance(value, list) else [value]
        try:
            packed = struct.pack("<" + field.code, *items)
        except struct.error as error:
            raise ValueError(f"{self.name}::{name} = {value!r}: {error}") from None
        data[at + field.offset:at + field.offset + field.size] = packed

    def get(self, data: bytes, at: int, name: str) -> int | bytes | list[int]:
        field = self[name]
        values = struct.unpack_from("<" + field.code, data, at + field.offset)
        return values[0] if len(values) == 1 else list(values)


# q and Q are 8 bytes, i and I are 4, H is 2, B is 1. Addresses are Q.
ROM_HEADER = Layout("TRomHeader", """
    128s iJump
    Q iRestartVector
    q iTime
    I iTimeHi
    Q iRomBase
    I iRomSize
    Q iRomRootDirectoryList
    Q iKernDataAddress
    Q iKernelLimit
    Q iPrimaryFile
    Q iSecondaryFile
    I iCheckSum
    I iHardware
    q iLanguage
    I iKernelConfigFlags
    Q iRomExceptionSearchTable
    I iRomHeaderSize
    Q iRomSectionHeader
    i iTotalSvDataSize
    Q iVariantFile
    Q iExtensionFile
    Q iRelocInfo
    I iOldTraceMask
    Q iUserDataAddress
    i iTotalUserDataSize
    I iDebugPort
    2H iVersion
    I iCompressionType
    I iCompressedSize
    I iUncompressedSize
    2I iDisabledCapabilities
    8I iTraceMask
    8I iInitialBTraceFilter
    i iInitialBTraceBuffer
    i iInitialBTraceMode
    i iPageableRomStart
    i iPageableRomSize
    i iRomPageIndex
    6H iDemandPagingConfig
    I iCompressedUnpagedStart
    I iUnpagedCompressedSize
    I iUnpagedUncompressedSize
    Q iHcrFileAddress
    14I iSpare
""")

ROOT_DIR_INFO = Layout("TRootDirInfo", """
    I iHardwareVariant
    Q iAddressLin
""")

# The entries follow: iNumRootDirs of them, each a TRootDirInfo.
ROOT_DIRECTORY_LIST = Layout("TRomRootDirectoryList", """
    i iNumRootDirs
    2Q iRootDir
""", tail=16)

# The name follows, in 16-bit characters.
ROM_ENTRY = Layout("TRomEntry", """
    i iSize
    Q iAddressLin
    B iAtt
    B iNameLength
    2B iName
""", tail=2)

# The entries follow, and then a TRomDirSortInfo: two counts and the sorted offsets, all 16-bit.
ROM_DIR = Layout("TRomDir", """
    i iSize
    3Q iEntry
""", tail=24)
ENTRY_OFFSET_UNIT = 4  # TRomDir::SortedEntry multiplies iEntryOffset by it

ROM_IMAGE_HEADER = Layout("TRomImageHeader", """
    I iUid1
    I iUid2
    I iUid3
    I iUidChecksum
    Q iEntryPoint
    Q iCodeAddress
    Q iDataAddress
    i iCodeSize
    i iTextSize
    i iDataSize
    i iBssSize
    i iHeapSizeMin
    i iHeapSizeMax
    i iStackSize
    Q iDllRefTable
    i iExportDirCount
    Q iExportDir
    4I iS
    2H iToolsVersion
    I iFlags
    i iPriority
    Q iDataBssLinearBase
    Q iNextExtension
    I iHardwareVariant
    i iTotalDataSize
    I iModuleVersion
    Q iExceptionDescriptor
""")

# The entries follow: iNumberOfEntries addresses of a TRomImageHeader.
DLL_REF_TABLE = Layout("TDllRefTable", """
    H iFlags
    H iNumberOfEntries
    Q iEntry
""", tail=8)

EXCEPTION_SEARCH_TABLE = Layout("TRomExceptionSearchTable", """
    i iNumEntries
    Q iEntries
""", tail=8)

PAGE_INFO = Layout("SRomPageInfo", """
    I iDataStart
    H iDataSize
    B iCompressionType
    B iPagingAttributes
""")

# The header of a program file: E32ImageHeader, then what the two classes derived from it add.
# iExportDesc has one byte here; the code starts at iCodeOffset, after all of them.
E32_HEADER = Layout("E32ImageHeaderV", """
    I iUid1
    I iUid2
    I iUid3
    I iUidChecksum
    I iSignature
    I iHeaderCrc
    I iModuleVersion
    I iCompressionType
    I iToolsVersion
    I iTimeLo
    I iTimeHi
    I iFlags
    i iCodeSize
    i iDataSize
    i iHeapSizeMin
    i iHeapSizeMax
    i iStackSize
    i iBssSize
    I iEntryPoint
    I iSpare1
    Q iCodeBase
    Q iDataBase
    i iDllRefTableCount
    I iExportDirOffset
    i iExportDirCount
    i iTextSize
    I iCodeOffset
    I iDataOffset
    I iImportOffset
    I iCodeRelocOffset
    I iDataRelocOffset
    H iProcessPriority
    H iCpuIdentifier
    I iUncompressedSize
    4I iS
    I iExceptionDescriptor
    I iSpare2
    H iExportDescSize
    B iExportDescType
    B iExportDesc
""", tail=1, bases=("E32ImageHeader", "E32ImageHeaderComp"))

LAYOUTS = (ROM_HEADER, ROOT_DIR_INFO, ROOT_DIRECTORY_LIST, ROM_ENTRY, ROM_DIR, ROM_IMAGE_HEADER,
           DLL_REF_TABLE, EXCEPTION_SEARCH_TABLE, PAGE_INFO, E32_HEADER)


# --- Comparing with the compiler -------------------------------------------------------
def probe(layouts: tuple[Layout, ...]) -> str:
    """C++ that compiles only if every field has the offset and the size given here."""
    lines = ["#include <e32std.h>", "#include <e32rom.h>", "#include <f32file.h>", "#include <f32image.h>"]
    for layout in layouts:
        lines.append(f'static_assert(sizeof({layout.name}) == {layout.size}, "size of {layout.name}");')
        for field in layout.fields:
            where = f"{layout.name}::{field.name}"
            lines.append(f"static_assert(__builtin_offsetof({layout.name}, {field.name}) == {field.offset}"
                         f' && sizeof({where}) == {field.size}, "{where}");')
    lines.append(f'static_assert(KRomHeaderSize == {ROM_HEADER_SIZE}, "KRomHeaderSize");')
    lines.append(f'static_assert(KRomEntrySize == {ROM_ENTRY.fixed}, "KRomEntrySize");')
    return "\n".join(lines) + "\n"


def dumped_fields(dump: str, name: str) -> list[str]:
    """The names of a structure's own fields, from Clang's -fdump-record-layouts."""
    found = re.search(rf"^ +0 \| (?:class|struct) {name}\n((?: +\d+ \|.*\n)+)", dump, re.MULTILINE)
    if not found:
        return []
    # A field of the structure itself is indented by three; one of a member's type by more.
    return re.findall(r"^ +\d+ \|   \S.*?(\w+)$", found.group(1), re.MULTILINE)


def check() -> int:
    sys.path.insert(0, str(REPO / "symbian/buildtools/sbsv3"))
    import generate

    clang = generate.find_tools(["clang"])["clang"]
    flags = [*generate.COMMON_FLAGS, *generate.VARIANT_FLAGS["release"], *generate.CXX_FLAGS,
             "-std=gnu++17", f"-I{HEADERS}", f"-I{HEADERS}/platform", "-include", f"{HEADERS}/gcc.h"]
    result = subprocess.run([str(clang), *flags, "-Xclang", "-fdump-record-layouts", "-fsyntax-only", "-x", "c++", "-"],
                            input=probe(LAYOUTS), capture_output=True, text=True, cwd=REPO)
    if result.returncode:
        print(result.stderr, file=sys.stderr)
        print("FAIL: Symbian's headers and romformat.py differ", file=sys.stderr)
        return 1
    count = 0
    for layout in LAYOUTS:
        ours = [field.name for field in layout.fields]
        theirs = [name for part in (*layout.bases, layout.name) for name in dumped_fields(result.stdout, part)]
        if theirs != ours:
            print(f"FAIL: {layout.name} has the fields {theirs}, romformat.py has {ours}", file=sys.stderr)
            return 1
        count += len(ours)
    print(f"PASS  {len(LAYOUTS)} structures, {count} fields: Python and C++ agree")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", required=True, help="compare with Symbian's headers")
    parser.parse_args()
    return check()


if __name__ == "__main__":
    sys.exit(main())
