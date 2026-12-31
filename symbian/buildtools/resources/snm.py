#!/usr/bin/env python3
"""Make an .snm file: the internet's names and numbers of character sets, for charconv.dll.

Symbian's own build ran charconv_fw/tools/snmtool.pl. The format is that program's; the character
sets come in the order of the text file.

Usage: snm.py names.txt out.snm
"""

from __future__ import annotations

import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rom"))
from programs import uid_checksum  # noqa: E402

UIDS = [0x1000589B, 0, 0]
LINE = re.compile(r'(?:(CharacterSet)\s+0x([0-9a-f]+)|(StandardName)\s+"(.*)"|(MibEnum)\s+([0-9]+))', re.I)


def compact(value: int, bits: int) -> bytes:
    """A number in as few bytes as it needs, the highest first; the top bits say how many."""
    if value < 0x80:
        return bytes([value])
    if bits == 15 and value < 0x8000 or bits == 30 and value < 0x4000:
        return struct.pack(">H", value | 0x8000)
    if bits == 30 and value < 0x40000000:
        return struct.pack(">I", value | 0xC0000000)
    raise ValueError(f"{value} is too large")


def convert(text: str) -> bytes:
    sets: dict[int, tuple[list[bytes], list[int]]] = {}
    names: list[bytes] = []
    numbers: list[int] = []
    for number, line in enumerate(text.splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        match = LINE.fullmatch(line)
        if match is None or not (match[1] or sets):
            raise ValueError(f"line {number}: unexpected: {line}")
        if match[1]:
            names, numbers = sets[int(match[2], 16)] = ([], [])
        elif match[3]:
            names.append(match[4].encode("ascii"))
        else:
            numbers.append(int(match[6]))
    out = struct.pack("<4I", *UIDS, uid_checksum(UIDS))
    for uid, (names, numbers) in sets.items():
        out += struct.pack("<I", uid) + compact(len(names), 15) + compact(len(numbers), 15)
        out += b"".join(compact(len(name), 15) + name for name in names)
        out += b"".join(compact(number, 30) for number in numbers)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        Path(sys.argv[2]).write_bytes(convert(Path(sys.argv[1]).read_text(encoding="latin-1")))
    except ValueError as err:
        sys.exit(f"FAIL: {sys.argv[1]}: {err}")
