# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Tests for fontcheck.py. Run: py -3 -m unittest discover -s symbian/buildtools/audit -v"""

from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import deps  # noqa: E402
import fontcheck  # noqa: E402

SHAPE_SOURCE = """
LOCAL_D const TUint16 TheArabicShapeTable[] =
	{
	0x621, 0x621, 0x621,			// 621
	0xfe82, 0x622, 0x622,			// 622
	0xfefc, 0xfefb, 0xfefb,			// 644 + 627
	0xfb51, 0x0671, 0x0671,			// 671
	};
const TUint16 Other[] = { 0xfe90 };
"""


def cmap_format4(ranges: list[tuple[int, int]]) -> bytes:
    segments = ranges + [(0xFFFF, 0xFFFF)]
    n = len(segments)
    body = struct.pack(f">{n}H", *(b for _, b in segments)) + b"\0\0"
    body += struct.pack(f">{n}H", *(a for a, _ in segments))
    body += struct.pack(f">{n}h", *([1] * n)) + struct.pack(f">{n}H", *([0] * n))
    header = struct.pack(">HHHHHHH", 4, 14 + len(body), 0, 2 * n, 0, 0, 0)
    return header + body


def cmap_format12(ranges: list[tuple[int, int]]) -> bytes:
    groups = b"".join(struct.pack(">III", a, b, 1) for a, b in ranges)
    return struct.pack(">HHIII", 12, 0, 16 + len(groups), 0, len(ranges)) + groups


def make_font(subtable: bytes, platform: tuple[int, int], extra: tuple[str, ...] = ()) -> bytes:
    """A TrueType file with a cmap holding one subtable, plus empty tables in extra."""
    cmap = struct.pack(">HHHHI", 0, 1, platform[0], platform[1], 12) + subtable
    tables = [("cmap", cmap)] + [(tag, b"\0\0\0\0") for tag in extra]
    offset = 12 + 16 * len(tables)
    directory, blobs = b"", b""
    for tag, blob in tables:
        directory += struct.pack(">4sIII", tag.encode(), 0, offset + len(blobs), len(blob))
        blobs += blob
    return struct.pack(">IHHHH", 0x00010000, len(tables), 0, 0, 0) + directory + blobs


class FontCheckTest(unittest.TestCase):
    def test_presentation_forms_from_the_table_only(self) -> None:
        self.assertEqual(fontcheck.presentation_forms(SHAPE_SOURCE), [0xFB51, 0xFE82, 0xFEFB, 0xFEFC])

    def test_format4(self) -> None:
        font = make_font(cmap_format4([(0x20, 0x7E), (0xFE82, 0xFE82)]), (3, 1))
        self.assertEqual(fontcheck.read_cmap(font), set(range(0x20, 0x7F)) | {0xFE82})

    def test_format12_is_preferred(self) -> None:
        font = make_font(cmap_format12([(0x600, 0x6FF), (0x1F600, 0x1F600)]), (3, 10))
        self.assertEqual(len(fontcheck.read_cmap(font)), 257)

    def test_report_and_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Arabic-Regular.ttf"
            path.write_bytes(make_font(cmap_format4([(0x600, 0x6FF), (0xFE82, 0xFE82), (0xFEFB, 0xFEFC)]),
                                       (3, 1), ("GSUB",)))
            needed = fontcheck.presentation_forms(SHAPE_SOURCE)
            report = fontcheck.check_font(path, needed)
        self.assertEqual(report.ranges["Arabic"], 256)
        self.assertEqual(report.ranges["Basic Latin"], 0)
        self.assertEqual(report.missing, [0xFB51])
        self.assertEqual(report.tables, {"GSUB"})
        section = fontcheck.markdown([report], needed, "fonts/test")
        self.assertTrue(section.startswith(fontcheck.GENERATED_HEADING))
        self.assertIn("| `Arabic-Regular.ttf` | 0 | 0 | 256 | 10 | 10 | 3 | GSUB |", section)
        self.assertIn("missing U+FB51", section)
        self.assertEqual(deps.report_section("# R\n\n" + section, fontcheck.GENERATED_HEADING), section)


if __name__ == "__main__":
    unittest.main()
