"""Tests for mkdisk.py. Run: py -3 -m unittest discover -s symbian/buildtools/rom -v"""

from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mkdisk  # noqa: E402

FILES = {
    "README.TXT": b"short",
    "A long name.with dots.txt": b"x" * 513,
    "A long name.with dots.html": b"",
    "Exactly 13.ch": b"13",
    "نون.txt": "نون".encode(),
    "Folder/Inner folder/big.bin": bytes(i % 251 for i in range(200_000)),
    **{f"Many/File number {i}.txt": str(i).encode() for i in range(300)},
}


class DiskTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.image = self.root / "disk.img"

    def make(self, files: dict[str, bytes], size: int = 40) -> None:
        folder = self.root / "files"
        folder.mkdir(exist_ok=True)
        for name, data in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(data)
        mkdisk.make(self.image, size, mkdisk.tree(folder))

    def test_what_goes_in_comes_out(self) -> None:
        self.make(FILES)
        self.assertEqual(self.image.stat().st_size, 40 << 20)
        self.assertEqual(mkdisk.Disk(self.image).files(), FILES)
        first = self.image.read_bytes()
        self.make({})
        self.assertEqual(self.image.read_bytes(), first)

    def test_an_empty_disk(self) -> None:
        self.make({})
        disk = mkdisk.Disk(self.image)
        self.assertEqual((disk.files(), disk.bits, disk.start), ({}, 32, 1 << 20))

    def test_both_tables_and_the_free_count(self) -> None:
        self.make(FILES)
        disk = mkdisk.Disk(self.image)
        size = struct.unpack_from("<I", disk.data, disk.start + 36)[0] * mkdisk.SECTOR
        self.assertEqual(disk.data[disk.table:disk.table + size], disk.data[disk.table + size:disk.table + 2 * size])
        free, following = struct.unpack_from("<II", disk.data, disk.start + mkdisk.SECTOR + 488)
        empty = [cluster for cluster in range(2, disk.count + 2) if disk.next(cluster) == 0]
        self.assertEqual((free, following), (len(empty), empty[0]))

    def test_short_names(self) -> None:
        taken: set[bytes] = set()
        for name, short in (("AUTOEXEC.BAT", b"AUTOEXECBAT"), ("autoexec.bat", b"AUTOEX~1BAT"),
                            ("autoexec.batch", b"AUTOEX~2BAT"), ("NONE", b"NONE       "), ("a b+c", b"AB_C~1     "),
                            (".profile", b"PROFIL~1   "), ("نون.txt", b"___~1   TXT")):
            with self.subTest(name=name):
                self.assertEqual(mkdisk.short_name(name, taken), short)

    def test_what_does_not_fit(self) -> None:
        for size, files in ((10, {}), (40, {"big": bytes(40 << 20)})):
            with self.subTest(size=size), self.assertRaisesRegex(SystemExit, "FAIL"):
                self.make(files, size)


if __name__ == "__main__":
    unittest.main()
