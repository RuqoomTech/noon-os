#!/usr/bin/env python3
"""Put icons into one Symbian icon file (.mif), with a header (.mbg) that numbers them.

This does the work of S60's mifconv. A list names the icons; for each one there is a drawing (.svg)
or else a picture (.bmp). Drawings go into the .mif file as they are: the tool that made them
smaller, svgtbinencode, was never released, and the icon server reads both forms. Pictures go into
a second file, NAME.mbm, and the .mif file says so.

Usage, as Ninja runs it. A list has one icon a line, with its depth in front as in an .mmp file;
the --from folders and .zip files are searched in their order.
    py -3 symbian/buildtools/resources/mif.py --mif NAME.mif --mbg NAME.mbg --from Icons.zip Iconlist.txt
    py -3 symbian/buildtools/resources/mif.py --mif NAME.mif --from FOLDER -- -c8,1 one.svg -c8,1 two.bmp
"""

from __future__ import annotations

import argparse
import struct
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mbm import PictureError, ZipMember, enum_name, picture, write_mbm  # noqa: E402
from rcomp import write_if_changed  # noqa: E402

FILE_UID, FILE_VERSION, ICON_UID, ICON_VERSION = 0x34232342, 2, 0x34232343, 1
FILE_HEADER, ICON_HEADER = struct.Struct("<4i"), struct.Struct("<8i")
FIRST_NUMBER = 16384  # of the icons, so that no picture of an .mbm file has the same
# TDisplayMode for each depth
MODES = {"1": 1, "2": 2, "4": 3, "8": 4, "c4": 5, "c8": 6, "c12": 10, "c16": 7, "c24": 8, "c32": 11}
MASKS = {"": "", "1": "_mask", "8": "_mask_soft"}  # what the name of a picture's mask ends in
SVG_FORMAT = 1


@dataclass(frozen=True)
class Icon:
    name: str  # without an extension
    depth: str
    mask: str = ""
    animated: bool = False


def read_list(words: list[str], where: str) -> list[Icon]:
    """The icons of a list, which is options and names. An option is for the next name only."""
    icons = []
    depth, mask, animated = "", "", False
    for word in words:
        if word[0] in "/-":
            option = word[1:].lower()
            if option == "a":
                animated = True
                continue
            depth, _, mask = option.partition(",")
            if depth not in MODES or mask not in MASKS:
                raise PictureError(f"{where}: unknown option {word}")
        elif not depth:
            raise PictureError(f"{where}: {word} has no depth")
        else:
            name = PurePosixPath(word.replace("\\", "/")).name
            icons.append(Icon(name.rsplit(".", 1)[0] if name.lower().endswith((".svg", ".bmp")) else name, depth, mask, animated))
            depth, mask, animated = "", "", False
    if not icons:
        raise PictureError(f"{where}: no icons")
    return icons


def find_files(places: list[Path]) -> dict[str, Path | ZipMember]:
    """Every file in these folders and .zip files, by its name in small letters. The first one wins."""
    found: dict[str, Path | ZipMember] = {}
    for place in places:
        if place.is_dir():
            files: list[Path | ZipMember] = [path for path in sorted(place.iterdir()) if path.is_file()]
        else:
            archive = zipfile.ZipFile(place)
            files = [ZipMember(archive, name) for name in archive.namelist() if not name.endswith("/")]
        for file in files:
            found.setdefault(file.name.lower(), file)
    return found


def convert(icons: list[Icon], files: dict[str, Path | ZipMember], where: str) -> tuple[bytes, bytes]:
    """The .mif file and the .mbm file; the second is empty if every icon is a drawing."""
    array, drawings, pictures = b"", b"", []
    start = FILE_HEADER.size + 16 * len(icons)
    for icon in icons:
        if drawing := files.get(f"{icon.name.lower()}.svg"):
            data = drawing.read_bytes()
            place = struct.pack("<2i", start + len(drawings), ICON_HEADER.size + len(data))
            array += place + place  # the mask is part of the drawing
            drawings += ICON_HEADER.pack(ICON_UID, ICON_VERSION, ICON_HEADER.size, len(data), SVG_FORMAT, MODES[icon.depth],
                                         int(icon.animated), MODES[icon.mask] if icon.mask else 0) + data
            continue
        for number, (mode, end) in enumerate([(icon.depth, ""), (icon.mask, MASKS[icon.mask])]):
            if mode:
                file = files.get(f"{icon.name.lower()}{end}.bmp")
                if file is None:
                    raise PictureError(f"{where}: there is no {icon.name}.svg and no {icon.name}{end}.bmp")
                pictures.append(picture(file, mode))
            array += struct.pack("<2i", 1 - len(pictures), 0)  # not above 0: in the .mbm file
    header = FILE_HEADER.pack(FILE_UID, FILE_VERSION, FILE_HEADER.size, 2 * len(icons))
    return header + array + drawings, write_mbm(pictures) if pictures else b""


def write_header(name: str, icons: list[Icon]) -> str:
    title = enum_name(name)
    lines = ""
    for number, icon in enumerate(icons):
        first = FIRST_NUMBER + 2 * number  # there is a number for a mask even without one
        lines += f"\tEMbm{title}{enum_name(icon.name)} = {first},\n"
        if icon.mask:
            lines += f"\tEMbm{title}{enum_name(icon.name)}_mask = {first + 1},\n"
    return f"// Made by symbian/buildtools/resources/mif.py\n\nenum TMif{title}\n\t{{\n{lines}\tEMbm{title}LastElement\n\t}};\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mif", type=Path, required=True)
    parser.add_argument("--mbg", type=Path)
    parser.add_argument("--from", type=Path, action="append", required=True, dest="places")
    parser.add_argument("icons", nargs="+", help="a list, or the words of one")
    args = parser.parse_args()
    try:
        if len(args.icons) == 1:
            where = args.icons[0]
            icons = read_list(Path(where).read_text(encoding="latin-1").split(), where)
        else:
            where = str(args.mif)
            icons = read_list(args.icons, where)
        mif, mbm = convert(icons, find_files(args.places), where)
        args.mif.parent.mkdir(parents=True, exist_ok=True)
        args.mif.with_suffix(".mbm").write_bytes(mbm)
        args.mif.write_bytes(mif)
        if args.mbg:
            write_if_changed(args.mbg, write_header(args.mbg.name, icons).encode())
    except (PictureError, OSError, zipfile.BadZipFile) as err:
        print(f"mif: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
