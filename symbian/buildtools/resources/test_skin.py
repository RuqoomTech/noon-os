"""Tests of skin.py: everything around Symbian's compiler of themes, which needs a build of its own."""

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import skin  # noqa: E402

THEME = """// BITMAPPATH=/epoc32/s60/icons/ in a comment.svg
BITMAPPATH /epoc32/s60/icons/Deep
  SCALABLEITEM IID=One BITMAP COLOURDEPTH=c8,8 INPUT=Qgn_ONE.svg
BITMAPPATH own
  BITMAP IID=Two COLOURDEPTH=c8 INPUT=mine.bmp
BITMAPPATH
  BITMAP IID=Three COLOURDEPTH=c8 INPUT=top.bmp
"""


class Skin(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_text_in_both_codings(self) -> None:
        for number, data in enumerate((THEME.encode("latin-1"), b"\xff\xfe" + THEME.encode("utf-16-le"))):
            path = self.folder / f"{number}.txt"
            path.write_bytes(data)
            self.assertEqual(skin.text_of(path).splitlines(), THEME.splitlines())

    def test_only_the_icons_of_s60_are_unpacked(self) -> None:
        wanted = skin.named_icons(THEME)
        self.assertEqual(wanted, {"/epoc32/s60/icons/Deep/Qgn_ONE.svg": "deep/qgn_one.svg"})
        for number, text in enumerate(("first", "second")):  # the first archive that has it wins
            with zipfile.ZipFile(self.folder / f"{number}.zip", "w") as archive:
                archive.writestr("deep/qgn_one.SVG", text)
                archive.writestr("deep/other.svg", "not named")
        skin.unpack({**wanted, "/epoc32/s60/icons/none.svg": "none.svg"}, [self.folder / "0.zip", self.folder / "1.zip"], self.folder)
        made = [path for path in (self.folder / "epoc32").rglob("*") if path.is_file()]
        self.assertEqual(made, [self.folder / "epoc32/s60/icons/Deep/Qgn_ONE.svg"])
        self.assertEqual(made[0].read_text(), "first")

    def test_the_compilers_list(self) -> None:
        for name in ("two.bmp", "two_mask_soft.bmp"):
            (self.folder / name).write_bytes(b"")
        icons, files = skin.read_list("-E\n-c8,8 -A one.svg\n-c8 two.bmp", self.folder)
        self.assertEqual(icons, [skin.Icon(str(self.folder / "one"), "c8", "8", True), skin.Icon(str(self.folder / "two"), "c8", "", False)])
        self.assertEqual(sorted(path.name for path in files.values()), ["one.svg", "two.bmp", "two_mask_soft.bmp"])
        with self.assertRaisesRegex(skin.PictureError, "not a line"):
            skin.read_list("one.svg", self.folder)


if __name__ == "__main__":
    unittest.main()
