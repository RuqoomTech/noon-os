"""Tests of mbm.py. The expected bytes come from Symbian's own bmconv (ADR 0045)."""

import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mbm  # noqa: E402

COLOURS = [(0, 0, 0), (255, 255, 255), (128, 128, 128), (255, 0, 0), (18, 200, 99), (192, 192, 192)]


def bmp(rows: list[list[tuple[int, int, int]]], bits: int = 24) -> bytes:
    """A .bmp file. With 8 bits, the red of each colour is its number in a palette of grays."""
    data = b""
    for row in reversed(rows):
        line = b"".join(bytes(reversed(c)) if bits == 24 else bytes([c[0]]) for c in row)
        data += line.ljust((len(line) + 3) // 4 * 4, b"\0")
    colours = b"".join(bytes((n, n, n, 0)) for n in range(256)) if bits == 8 else b""
    start = 54 + len(colours)
    return (struct.pack("<2sIHHI", b"BM", start + len(data), 0, 0, start)
            + struct.pack("<IiiHHIIiiII", 40, len(rows[0]), len(rows), 1, bits, 0, len(data), 2835, 2835, 0, 0)
            + colours + data)


class Mbm(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "Six_colours.bmp"
        self.path.write_bytes(bmp([COLOURS[:3], COLOURS[3:]]))

    def pixels(self, mode: str) -> str:
        return mbm.picture(self.path, mode)[40:].hex(" ", 4)

    def test_every_depth(self) -> None:
        self.assertEqual(self.pixels("1"), "faffffff feffffff")
        self.assertEqual(self.pixels("2"), "dcffffff e8ffffff")
        self.assertEqual(self.pixels("4"), "f0f7ffff 83fbffff")
        self.assertEqual(self.pixels("8"), "00ff7fff 3f8dbbff")
        self.assertEqual(self.pixels("c4"), "f0f1ffff d5feffff")
        self.assertEqual(self.pixels("c8"), "00ff70ff 056091ff")
        self.assertEqual(self.pixels("c12"), "0000ff0f 7707ffff 000fc601 bb0bffff")
        self.assertEqual(self.pixels("c16"), "0000ffff ef7bffff 00f84c16 d7bdffff")
        self.assertEqual(self.pixels("c24"), "000000ff ffff7f7f 7fffffff 0000ff63 c812bbbb bbffffff")
        self.assertEqual(self.pixels("c32"), "00000000 ffffff00 7f7f7f00 0000ff00 63c81200 bbbbbb00")

    def test_file(self) -> None:
        self.assertEqual(mbm.write_mbm([mbm.picture(self.path, "c8"), mbm.picture(self.path, "1")]),
                         bytes.fromhex(
                             "37000010420000100000000039643947740000003000000028000000030000000200000005000000"
                             "030000000800000001000000000000000000000000ff70ff056091ff300000002800000003000000"
                             "02000000050000000300000001000000000000000000000000000000fafffffffeffffff02000000"
                             "1400000044000000"
                         ))

    def test_alpha(self) -> None:
        with self.assertRaises(OSError):
            mbm.picture(self.path, "c32a")
        other = self.path.with_name("Six_colours-alpha.bmp")
        other.write_bytes(bmp([[(n, n, n) for n in (1, 2, 3)], [(n, n, n) for n in (4, 5, 6)]], 8))
        self.assertEqual(self.pixels("c32a"), "00000001 ffffff02 7f7f7f03 0000ff04 63c81205 bbbbbb06")

    def test_a_picture_in_a_zip_file(self) -> None:
        archive = self.path.with_name("Bitmaps.zip")
        with zipfile.ZipFile(archive, "w") as made:
            made.write(self.path, "in/six.bmp")
        self.assertEqual(mbm.picture(mbm.file_at(f"{archive}\\in/six.bmp"), "c8"), mbm.picture(self.path, "c8"))
        self.assertEqual(mbm.file_at("a/six.bmp"), Path("a/six.bmp"))

    def test_header(self) -> None:
        self.assertEqual(mbm.write_mbg("avkon.mbm", ["a/qgn_Note.bmp", "b\\X.bmp"]).split("\n", 2)[2],
                         "enum TMbmAvkon\n\t{\n\tEMbmAvkonQgn_note,\n\tEMbmAvkonX\n\t};\n")

    def test_mistakes(self) -> None:
        for mode in ("c1", "24", "c5", "c24a", "x"):
            with self.subTest(mode), self.assertRaises(mbm.PictureError):
                mbm.picture(self.path, mode)
        self.path.write_bytes(self.path.read_bytes()[:-9])
        with self.assertRaises(mbm.PictureError):
            mbm.picture(self.path, "c24")


if __name__ == "__main__":
    unittest.main()
