#!/usr/bin/env python3
"""Put .bmp pictures into one Symbian picture file (.mbm), with a header (.mbg) that numbers them.

This does the work of Symbian's bmconv with its option -n: the same bytes, without compression
(ADR 0045). As there, 8-bit colour means Symbian's palette, and two grays move a little.

Usage, as Ninja runs it. In front of each picture goes its depth, as in an .mmp file: c is for colour.
    py -3 symbian/buildtools/resources/mbm.py --mbm NAME.mbm --mbg NAME.mbg c24:one.bmp 1:one_mask.bmp
"""

from __future__ import annotations

import argparse
import struct
import sys
import zipfile
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rom"))

from programs import uid_checksum  # noqa: E402
from rcomp import write_if_changed  # noqa: E402

UIDS = (0x10000037, 0x10000042, 0)  # KDirectFileStoreLayoutUid, KMultiBitmapFileImageUid
HEADER = struct.Struct("<10i")  # SEpocBitmapHeader, bitmap.h
GRAY_DEPTHS, COLOUR_DEPTHS = (1, 2, 4, 8), (4, 8, 12, 16, 24, 32)
Colour = tuple[int, int, int]


class PictureError(Exception):
    pass


def palette() -> list[Colour]:
    """TRgb::Color256(): a cube of 6x6x6 colours, with 40 pure ones in its middle."""
    cube = [(red, green, blue) for blue in range(0, 256, 51) for green in range(0, 256, 51) for red in range(0, 256, 51)]
    pure: list[Colour] = []
    dark, light = (0x11, 0x22, 0x44, 0x55, 0x77), (0x88, 0xAA, 0xBB, 0xDD, 0xEE)
    for shades, order in ((dark, "arGB"), (light, "BGra")):
        for part in order.lower():
            pure += [tuple(shade if part in (name, "a") else 0 for name in "rgb") for shade in shades]  # type: ignore[misc]
    return cube[:108] + pure + cube[108:]


PALETTE = palette()
# TRgb::Color16(), the colours of the first PCs
PALETTE_16: list[Colour] = [
    (0, 0, 0), (85, 85, 85), (128, 0, 0), (128, 128, 0), (0, 128, 0), (255, 0, 0), (255, 255, 0), (0, 255, 0),
    (255, 0, 255), (0, 0, 255), (0, 255, 255), (128, 0, 128), (0, 0, 128), (0, 128, 128), (170, 170, 170), (255, 255, 255)]


@lru_cache(maxsize=None)
def nearest(red: int, green: int, blue: int) -> int:
    """The entry for a colour of 4 bits a part. An entry that is exactly right wins."""
    wanted = (red * 17, green * 17, blue * 17)
    return min(range(256), key=lambda index: sum(abs(a - b) for a, b in zip(PALETTE[index], wanted)))


@lru_cache(maxsize=None)
def nearest_of_16(red: int, green: int, blue: int) -> int:
    """The entry for a colour of 3 bits a part."""
    wanted = [part * 255 // 7 for part in (red, green, blue)]
    return min(range(16), key=lambda index: sum(abs(a - b) for a, b in zip(PALETTE_16[index], wanted)))


def gray(colour: Colour) -> int:
    return (2 * colour[0] + 5 * colour[1] + colour[2]) // 8


class ZipMember:
    """A file in a .zip file, with what read_bmp and mif.py ask of a Path."""

    def __init__(self, archive: zipfile.ZipFile, path: str) -> None:
        self.archive, self.path, self.name = archive, path, PurePosixPath(path).name

    def read_bytes(self) -> bytes:
        return self.archive.read(self.path)

    def __str__(self) -> str:
        return f"{self.archive.filename}/{self.path}"


def file_at(path: str) -> Path | ZipMember:
    """A path can go on inside a .zip file: Bitmaps2.zip/one.bmp."""
    archive, _, member = path.replace("\\", "/").partition(".zip/")
    return ZipMember(zipfile.ZipFile(archive + ".zip"), member) if member else Path(path)


def read_bmp(path: Path | ZipMember) -> tuple[int, int, int, int, list[list[Colour]]]:
    """Width, height, dots a metre across and down, and the rows from the top."""
    data = path.read_bytes()
    if data[:2] != b"BM":
        raise PictureError(f"{path}: not a .bmp file")
    start = struct.unpack_from("<I", data, 10)[0]
    size, width, height, _, bits, compression, _, across, down, used, _ = struct.unpack_from("<IiiHHIIiiII", data, 14)
    if compression or bits not in (1, 4, 8, 24, 32) or height < 0:
        raise PictureError(f"{path}: this kind of .bmp file is not supported ({bits} bits, compression {compression})")
    colours: list[Colour] = []
    if bits <= 8:
        count = used or 1 << bits
        for number in range(count):
            blue, green, red = data[14 + size + 4 * number:14 + size + 4 * number + 3]
            colours.append((red, green, blue))
        start = 14 + size + 4 * count  # as Symbian's: the numbers in a file may be wrong
    line = (width * bits + 31) // 32 * 4

    def moved(colour: Colour) -> Colour:  # two grays become ones that Symbian's modes with few colours have
        return {(128, 128, 128): (127, 127, 127), (192, 192, 192): (187, 187, 187)}.get(colour, colour)

    colours = [moved(colour) for colour in colours]
    rows = []
    for row in range(height - 1, -1, -1):
        part = data[start + row * line:start + (row + 1) * line]
        if len(part) < line:
            raise PictureError(f"{path}: the file is too short")
        if bits == 8:
            rows.append([colours[value] for value in part[:width]])
        elif bits == 4:
            rows.append([colours[part[x >> 1] >> (0 if x & 1 else 4) & 15] for x in range(width)])
        elif bits == 1:
            rows.append([colours[part[x >> 3] >> (7 - (x & 7)) & 1] for x in range(width)])
        else:
            step = bits // 8
            rows.append([moved((part[x + 2], part[x + 1], part[x])) for x in range(0, width * step, step)])
    return width, height, across, down, rows


def line_bytes(width: int, depth: int) -> int:
    if depth == 24:
        return (width * 3 + 11) // 12 * 12
    return (width * (16 if depth == 12 else depth) + 31) // 32 * 4


def convert(rows: list[list[Colour]], width: int, depth: int, colour: bool, alpha: list[list[int]] | None) -> bytes:
    """The pixels, in the order of TDisplayMode's EGray2 to EColor16MA. Unused bits are ones."""
    line = line_bytes(width, depth)
    out = bytearray()
    if depth < 8:
        levels = {1: 128, 2: 64, 4: 16}[depth]
        in_byte = 8 // depth
        value = (lambda c: nearest_of_16(c[0] >> 5, c[1] >> 5, c[2] >> 5)) if colour else (lambda c: gray(c) // levels)
        for row in rows:
            packed = bytearray(b"\xff" * line)
            for x, pixel in enumerate(row):
                shift = x % in_byte * depth
                packed[x // in_byte] = packed[x // in_byte] & ~((1 << depth) - 1 << shift) | value(pixel) << shift
            out += packed
        return bytes(out)
    one: Callable[[Colour], bytes]
    if depth == 8:
        one = (lambda c: bytes([nearest(c[0] >> 4, c[1] >> 4, c[2] >> 4)])) if colour else (lambda c: bytes([gray(c)]))
    elif depth == 12:
        one = lambda c: struct.pack("<H", (c[0] & 0xF0) << 4 | c[1] & 0xF0 | c[2] >> 4)
    elif depth == 16:
        one = lambda c: struct.pack("<H", (c[0] & 0xF8) << 8 | (c[1] & 0xFC) << 3 | c[2] >> 3)
    else:
        one = lambda c: bytes((c[2], c[1], c[0], 0)[:depth // 8])
    one = lru_cache(maxsize=None)(one)
    for number, row in enumerate(rows):
        packed = bytearray(b"".join(map(one, row)))
        if alpha is not None:
            packed[3::4] = bytes(alpha[number])
        out += packed.ljust(line, b"\xff")
    return bytes(out)


def picture(path: Path | ZipMember, mode: str) -> bytes:
    """A picture with its header. A mode is c for colour, the bits of a pixel, and a if there is
    a second file, NAME-alpha.bmp, that says how solid each pixel is."""
    colour, with_alpha = mode.startswith("c"), mode.endswith("a")
    digits = mode.removeprefix("c").removesuffix("a")
    depth = int(digits) if digits.isdigit() else 0
    if depth not in (COLOUR_DEPTHS if colour else GRAY_DEPTHS) or with_alpha and mode != "c32a":
        raise PictureError(f"{path}: no picture has the depth {mode}")
    width, height, across, down, rows = read_bmp(path)
    alpha = None
    if with_alpha:
        assert isinstance(path, Path)
        other = path.with_name(f"{path.stem}-alpha{path.suffix}")
        _, alpha_height, _, _, _ = read_bmp(other)
        data = other.read_bytes()
        line = (width + 3) // 4 * 4
        if struct.unpack_from("<iiHH", data, 18) != (width, alpha_height, 1, 8) or alpha_height != height:
            raise PictureError(f"{other}: must have 8 bits a pixel and the size of {path.name}")
        start = 14 + 40 + 1024
        alpha = [list(data[start + row * line:start + row * line + width]) for row in range(height - 1, -1, -1)]
    pixels = convert(rows, width, depth, colour, alpha)
    twips = [size * 1440000 // 254 // dots if dots > 0 else 0 for size, dots in ((width, across), (height, down))]
    return HEADER.pack(HEADER.size + len(pixels), HEADER.size, width, height, *twips, depth,
                       2 if with_alpha else int(colour), 0, 0) + pixels


def write_mbm(pictures: list[bytes]) -> bytes:
    start = 20  # of the first picture
    out = struct.pack("<5I", *UIDS, uid_checksum(list(UIDS)), start + sum(map(len, pictures))) + b"".join(pictures)
    offsets = [start + sum(map(len, pictures[:number])) for number in range(len(pictures))]
    return out + struct.pack(f"<{len(pictures) + 1}I", len(pictures), *offsets)


def enum_name(name: str) -> str:
    stem = PurePosixPath(name.replace("\\", "/")).stem
    return stem[:1].upper() + stem[1:].lower()


def write_mbg(mbm_name: str, names: list[str]) -> str:
    title = enum_name(mbm_name)
    lines = "".join(f"\tEMbm{title}{enum_name(name)}{',' if number < len(names) - 1 else ''}\n"
                    for number, name in enumerate(names))
    return f"// Made by symbian/buildtools/resources/mbm.py\n\nenum TMbm{title}\n\t{{\n{lines}\t}};\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mbm", type=Path, required=True)
    parser.add_argument("--mbg", type=Path)
    parser.add_argument("pictures", nargs="+", metavar="DEPTH:FILE")
    args = parser.parse_args()
    try:
        modes = [text.split(":", 1) for text in args.pictures]
        made = write_mbm([picture(file_at(path), mode.lower()) for mode, path in modes])
        args.mbm.parent.mkdir(parents=True, exist_ok=True)
        args.mbm.write_bytes(made)
        if args.mbg:
            write_if_changed(args.mbg, write_mbg(args.mbm.name, [path for _, path in modes]).encode())
    except (PictureError, OSError, KeyError, zipfile.BadZipFile) as err:
        print(f"mbm: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
