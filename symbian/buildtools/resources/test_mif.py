"""Tests of mif.py. The layout of a .mif file is the one AknIcon reads (AknIconFormatHandler, AknMif)."""

import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mif  # noqa: E402
from test_mbm import bmp  # noqa: E402

DRAWING, PICTURE, MASK = b"<svg/>", bmp([[(255, 0, 0), (0, 0, 0)]]), bmp([[(255, 255, 255), (0, 0, 0)]])


class Mif(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        with zipfile.ZipFile(self.folder / "Icons.zip", "w") as archive:
            archive.writestr("deep/Qgn_one.svg", DRAWING)
            archive.writestr("two.bmp", PICTURE)
            archive.writestr("two_mask_soft.bmp", MASK)

    def convert(self, *words: str) -> tuple[bytes, bytes]:
        return mif.convert(mif.read_list(list(words), "list"), mif.find_files([self.folder / "Icons.zip"]), "list")

    def test_list(self) -> None:
        icons = mif.read_list(["/c8,8", "a\\one.bmp", "-A", "-c4", "two.svg"], "list")
        self.assertEqual(icons, [mif.Icon("one", "c8", "8"), mif.Icon("two", "c4", "", True)])
        for words in (["one"], ["/c7", "one"], ["/c8,4", "one"], ["/c8", "one", "two"], ["/c8"]):
            with self.subTest(words), self.assertRaises(mif.PictureError):
                mif.read_list(words, "list")

    def test_a_drawing(self) -> None:
        made, pictures = self.convert("/c8,8", "qgn_ONE.svg")
        self.assertEqual(pictures, b"")
        self.assertEqual(struct.unpack_from("<4i", made), (0x34232342, 2, 16, 2))
        start, size, *mask = struct.unpack_from("<4i", made, 16)
        self.assertEqual((start, size, mask), (32, 32 + len(DRAWING), [start, size]))
        self.assertEqual(struct.unpack_from("<8i", made, start), (0x34232343, 1, 32, len(DRAWING), 1, 6, 0, 4))
        self.assertEqual(made[start + 32:], DRAWING)

    def test_a_picture_goes_into_the_other_file(self) -> None:
        made, pictures = self.convert("/c8,8", "two.bmp", "/c8", "two.bmp")
        self.assertEqual(struct.unpack_from("<8i", made, 16), (0, 0, -1, 0, -2, 0, -2, 0))  # numbers 0, 1, 2
        self.assertEqual(struct.unpack_from("<i", pictures, struct.unpack_from("<i", pictures, 16)[0]), (3,))
        for words in (["/c8", "none.bmp"], ["/c8,1", "two.bmp"]):  # the picture or its mask is not there
            with self.subTest(words), self.assertRaisesRegex(mif.PictureError, "there is no"):
                self.convert(*words)

    def test_header(self) -> None:
        icons = mif.read_list(["/c8,8", "Qgn_ONE.svg", "/c8", "two.bmp"], "list")
        self.assertEqual(mif.write_header("avkon2.mbg", icons).split("\n", 2)[2],
                         "enum TMifAvkon2\n\t{\n\tEMbmAvkon2Qgn_one = 16384,\n\tEMbmAvkon2Qgn_one_mask = 16385,\n"
                         "\tEMbmAvkon2Two = 16386,\n\tEMbmAvkon2LastElement\n\t};\n")

    def test_own_pictures_come_before_those_of_s60(self) -> None:
        own = self.folder / "own"
        own.mkdir()
        (own / "qgn_one.svg").write_bytes(b"mine")
        found = mif.find_files([own, self.folder / "Icons.zip"])
        self.assertEqual((found["qgn_one.svg"].read_bytes(), found["two.bmp"].read_bytes()), (b"mine", PICTURE))

    def test_command(self) -> None:
        out = self.folder / "made" / "x.mif"
        command = [sys.executable, mif.__file__, "--mif", str(out), "--mbg", str(out.with_suffix(".mbg")),
                   "--from", str(self.folder / "Icons.zip"), "--"]
        self.assertEqual(subprocess.run([*command, "/c8", "two.bmp"]).returncode, 0)
        self.assertGreater(out.with_suffix(".mbm").stat().st_size, 0)
        failed = subprocess.run([*command, "/c8", "gone.bmp"], capture_output=True, text=True)
        self.assertEqual((failed.returncode, failed.stderr.split(":")[0]), (1, "mif"))


if __name__ == "__main__":
    unittest.main()
