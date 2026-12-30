"""Tests for romformat.py. Run: py -3 -m unittest discover -s symbian/buildtools/rom -v

romformat.py --check compares the layouts with Symbian's header; it needs the built headers.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import romformat as rom  # noqa: E402


class LayoutTest(unittest.TestCase):
    def test_fields_are_aligned_as_the_compiler_does(self) -> None:
        layout = rom.Layout("T", "B iA\n Q iB\n 3H iC\n i iD\n B iE")
        self.assertEqual([(f.name, f.offset, f.size) for f in layout.fields],
                         [("iA", 0, 1), ("iB", 8, 8), ("iC", 16, 6), ("iD", 24, 4), ("iE", 28, 1)])
        self.assertEqual((layout.size, layout.fixed), (32, 29))

    def test_sizes_other_tools_rely_on(self) -> None:
        self.assertEqual(rom.ROM_HEADER.size, rom.ROM_HEADER_SIZE)
        self.assertEqual((rom.ROM_ENTRY.fixed, rom.ROM_DIR.fixed, rom.ROOT_DIRECTORY_LIST.fixed), (18, 8, 8))
        self.assertEqual((rom.DLL_REF_TABLE.fixed, rom.EXCEPTION_SEARCH_TABLE.fixed), (8, 8))

    def test_pack_and_get(self) -> None:
        base = 0xFFFF_FFFF_8000_0000
        data = b"before.." + rom.ROM_HEADER.pack(iRomBase=base, iTime=-2, iTraceMask=list(range(8)), iJump=b"\x01")
        self.assertEqual(len(data), 8 + 512)
        self.assertEqual(rom.ROM_HEADER.get(data, 8, "iRomBase"), base)
        self.assertEqual(rom.ROM_HEADER.get(data, 8, "iTime"), -2)
        self.assertEqual(rom.ROM_HEADER.get(data, 8, "iTraceMask"), list(range(8)))
        self.assertEqual(rom.ROM_HEADER.get(data, 8, "iRomSize"), 0)
        self.assertEqual(data[8], 1)

    def test_mistakes_stop(self) -> None:
        with self.assertRaises(KeyError):
            rom.ROM_HEADER.pack(iRomBse=1)
        with self.assertRaisesRegex(ValueError, "TRomHeader::iRomSize = 4294967296"):
            rom.ROM_HEADER.pack(iRomSize=1 << 32)
        with self.assertRaisesRegex(ValueError, "iTraceMask"):
            rom.ROM_HEADER.pack(iTraceMask=[1, 2])

    def test_reading_clangs_dump(self) -> None:
        dump = ("\n*** Dumping AST Record Layout\n         0 | class TA\n         0 |   TInt iA\n"
                "         4 |   struct SB iS\n         4 |     TUint32 iInner\n         8 |   TUint8[2] iName\n"
                "           | [sizeof=12, dsize=12, align=4,\n"
                "\n*** Dumping AST Record Layout\n         0 | class TAB\n         0 |   TInt iOther\n")
        self.assertEqual(rom.dumped_fields(dump, "TA"), ["iA", "iS", "iName"])
        self.assertEqual(rom.dumped_fields(dump, "TC"), [])


if __name__ == "__main__":
    unittest.main()
