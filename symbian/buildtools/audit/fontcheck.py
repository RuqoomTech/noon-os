#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Check which characters replacement fonts cover (task 0.3c-3b).

Symbian^3 GDI shapes Arabic itself: GlyphSelector_Arabic swaps each letter for its
Unicode presentation form (U+FB50-FDFF, U+FE70-FEFF), using the table in
os.textandloc fontservices/textbase/sgdi/FontArabic.cpp. A font works with that code
only if its cmap maps every presentation form the table names. This tool reads each
TrueType file's cmap (formats 4 and 12) and reports, per font:
  * coverage of fixed ranges (RANGES): Latin, the Arabic block, digits;
  * how many of the presentation forms GDI uses it maps, and which are missing;
  * whether it has OpenType layout tables (GSUB, GPOS, GDEF).

Ranges are counted as code points present out of the range size, so the result does
not depend on the Unicode database of the Python that runs it.

Usage:
    py -3 symbian/buildtools/audit/fontcheck.py --markdown out.md
    py -3 symbian/buildtools/audit/fontcheck.py --check docs/research/platform-inventory.md
"""

from __future__ import annotations

import argparse
import re
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import deps  # noqa: E402

PRIVATE = Path(__file__).resolve().parents[3].parent / "noon-private"
DEFAULT_FONTS = PRIVATE / "fonts"
DEFAULT_SHAPE_TABLE = (PRIVATE / "upstream" / "oss.FCL.sf.os.textandloc" / "fontservices" / "textbase"
                       / "sgdi" / "FontArabic.cpp")
GENERATED_HEADING = deps.GENERATED_PREFIX + "symbian/buildtools/audit/fontcheck.py"

RANGES = {
    "Basic Latin": (0x0020, 0x007E),
    "Latin-1": (0x00A0, 0x00FF),
    "Arabic": (0x0600, 0x06FF),
    "Arabic-Indic digits": (0x0660, 0x0669),
    "Eastern digits": (0x06F0, 0x06F9),
}
LAYOUT_TABLES = ("GDEF", "GSUB", "GPOS")
PRESENTATION_FORMS = ((0xFB50, 0xFDFF), (0xFE70, 0xFEFF))


@dataclass
class FontReport:
    path: Path
    tables: set[str]
    ranges: dict[str, int]  # range name -> code points present
    missing: list[int] = field(default_factory=list)  # presentation forms GDI uses, not mapped


def table_directory(data: bytes) -> dict[str, tuple[int, int]]:
    """Tag -> (offset, length) from a TrueType/OpenType offset table."""
    count = struct.unpack(">H", data[4:6])[0]
    out = {}
    for i in range(count):
        tag, _checksum, offset, length = struct.unpack(">4sIII", data[12 + 16 * i:28 + 16 * i])
        out[tag.decode("latin-1")] = (offset, length)
    return out


def read_cmap(data: bytes) -> set[int]:
    """Code points the font maps, from its best Unicode cmap subtable."""
    tables = table_directory(data)
    if "cmap" not in tables:
        return set()
    base = tables["cmap"][0]
    count = struct.unpack(">H", data[base + 2:base + 4])[0]
    subtables = {}
    for i in range(count):
        platform, encoding, offset = struct.unpack(">HHI", data[base + 4 + 8 * i:base + 12 + 8 * i])
        subtables[(platform, encoding)] = base + offset
    for key in ((3, 10), (0, 4), (0, 6), (3, 1), (0, 3)):
        if key not in subtables:
            continue
        start = subtables[key]
        fmt = struct.unpack(">H", data[start:start + 2])[0]
        mapped: set[int] = set()
        if fmt == 12:
            groups = struct.unpack(">I", data[start + 12:start + 16])[0]
            for g in range(groups):
                first, last, _glyph = struct.unpack(">III", data[start + 16 + 12 * g:start + 28 + 12 * g])
                mapped.update(range(first, last + 1))
            return mapped
        if fmt == 4:
            segments = struct.unpack(">H", data[start + 6:start + 8])[0] // 2
            ends = struct.unpack(f">{segments}H", data[start + 14:start + 14 + 2 * segments])
            starts = struct.unpack(f">{segments}H", data[start + 16 + 2 * segments:start + 16 + 4 * segments])
            for first, last in zip(starts, ends):
                if first != 0xFFFF:
                    mapped.update(range(first, last + 1))
            return mapped
    return set()


def presentation_forms(source: str) -> list[int]:
    """The presentation forms named in FontArabic.cpp's TheArabicShapeTable."""
    start = source.find("TheArabicShapeTable[]")
    if start < 0:
        return []
    body = source[start:]
    body = body[body.index("{") + 1:body.index("};")]
    body = re.sub(r"//[^\n]*", "", body)  # the comments name base letters, not forms
    values = {int(h, 16) for h in re.findall(r"0x([0-9a-fA-F]+)", body)}
    return sorted(v for v in values if any(lo <= v <= hi for lo, hi in PRESENTATION_FORMS))


def check_font(path: Path, needed: list[int]) -> FontReport:
    data = path.read_bytes()
    mapped = read_cmap(data)
    return FontReport(
        path=path,
        tables={t for t in table_directory(data) if t in LAYOUT_TABLES},
        ranges={name: sum(1 for c in range(lo, hi + 1) if c in mapped) for name, (lo, hi) in RANGES.items()},
        missing=[c for c in needed if c not in mapped],
    )


def markdown(reports: list[FontReport], needed: list[int], fonts_label: str) -> str:
    out = [f"{GENERATED_HEADING}", ""]
    out.append("Do not edit this section by hand; rerun the tool.")
    out.append("")
    out.append(f"Fonts: every `.ttf` under `{fonts_label}`. Presentation forms GDI uses: {len(needed)}, "
               "from `TheArabicShapeTable` in `FontArabic.cpp`. Ranges are code points mapped out of the "
               "range size.")
    out.append("")
    header = ["Font"] + [f"{n} ({hi - lo + 1})" for n, (lo, hi) in RANGES.items()]
    header += [f"GDI forms ({len(needed)})", "Layout tables"]
    out.append("| " + " | ".join(header) + " |")
    out.append("| --- | " + " | ".join("---:" for _ in range(len(header) - 2)) + " | --- |")
    for r in reports:
        cells = [f"`{r.path.name}`"] + [str(r.ranges[n]) for n in RANGES]
        cells += [str(len(needed) - len(r.missing)), ", ".join(sorted(r.tables)) or "none"]
        out.append("| " + " | ".join(cells) + " |")
    gaps = [r for r in reports if r.missing and len(r.missing) < len(needed)]
    if gaps:
        out.append("")
        out.append("Fonts that map only some of the forms GDI uses:")
        out.append("")
        for r in gaps:
            out.append(f"- `{r.path.name}`: missing " + ", ".join(f"U+{c:04X}" for c in r.missing[:20])
                       + (f" and {len(r.missing) - 20} more" if len(r.missing) > 20 else ""))
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fonts", type=Path, default=DEFAULT_FONTS, help="folder searched for .ttf files")
    parser.add_argument("--shape-table", type=Path, default=DEFAULT_SHAPE_TABLE, help="GDI's FontArabic.cpp")
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--check", type=Path, metavar="REPORT")
    args = parser.parse_args()
    fonts = sorted(args.fonts.rglob("*.ttf"), key=lambda p: p.name.lower())
    if not fonts or not args.shape_table.is_file():
        print(f"fontcheck: need .ttf files under {args.fonts} and {args.shape_table}", file=sys.stderr)
        return 2
    needed = presentation_forms(args.shape_table.read_text(encoding="latin-1"))
    reports = [check_font(f, needed) for f in fonts]
    for r in reports:
        print(f"{r.path.name:<32} " + " ".join(f"{v:>4}" for v in r.ranges.values())
              + f"  forms {len(needed) - len(r.missing)}/{len(needed)}  {','.join(sorted(r.tables))}")
    folders = sorted({f.parent.name for f in fonts})
    section = markdown(reports, needed, "noon-private/fonts/" + ", ".join(folders)).rstrip("\n") + "\n"
    if args.markdown:
        args.markdown.write_text(section, encoding="utf-8", newline="\n")
        print(f"Wrote {args.markdown}")
    if args.check:
        current = deps.report_section(args.check.read_text(encoding="utf-8"), section.splitlines()[0])
        if current != section:
            print(f"\nfontcheck: {args.check} is out of date; regenerate its section", file=sys.stderr)
            return 1
        print(f"\n{args.check}: section is up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
