#!/usr/bin/env python3
"""Make a theme of S60 with Symbian's own skin compiler (AknSkins/sdcsrc), built for this PC.

This is the recipe of AknSkinContent/group/skingenerator.flm: the compiler turns the theme's text
into NAME.skn and a list of icons, and the list becomes NAME.mif. mif.py stands in for mifconv,
which was never released. The compiler looks for S60's icons below $EPOCROOT/epoc32/s60/icons, so
the ones that the text names are unpacked there first. It leaves out an icon that does not exist.

Usage, as Ninja runs it:
    py -3 symbian/buildtools/resources/skin.py --compiler COMPILER --skn NAME.skn --mif NAME.mif
        --icons Icons.zip --icons A_H.zip THEME.txt
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mbm import PictureError  # noqa: E402
from mif import Icon, convert  # noqa: E402

ICONS = "/epoc32/s60/icons/"  # S60_SRC_ICON_DIR, where Symbian's build unpacked the archives
LINE = re.compile(r"-(c?\d+)(?:,(\d+))? (-A )?(.+)")


def text_of(theme: Path) -> str:
    data = theme.read_bytes()
    return data.decode("utf-16" if data[:2] == b"\xff\xfe" else "latin-1")


def named_icons(text: str) -> dict[str, str]:
    """The icons that a theme may take from S60: each path as the text writes it, and in ICONS."""
    found, folder = {}, ""
    for line in text.splitlines():
        words = line.split()
        if not words or line.startswith("/"):
            continue
        if words[0].upper() == "BITMAPPATH":
            folder = f"{words[1].rstrip('/')}/" if len(words) > 1 else ""
        if folder.lower().startswith(ICONS):
            for word in words:
                name = word.rpartition("=")[2]
                if name.lower().endswith((".svg", ".bmp")):
                    found[folder + name] = (folder + name)[len(ICONS):].lower()
    return found


def unpack(icons: dict[str, str], archives: list[Path], top: Path) -> None:
    members = {}
    for path in archives:
        archive = zipfile.ZipFile(path)
        for name in archive.namelist():
            members.setdefault(name.lower(), (archive, name))
    for path, name in icons.items():
        if name in members:
            archive, member = members[name]
            target = top / path.lstrip("/")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))


def read_list(listing: str, folder: Path) -> tuple[list[Icon], dict[str, Path]]:
    """The compiler's list of icons. Two folders may have the same name, so the whole path counts."""
    icons, files = [], {}
    for line in listing.splitlines():
        if line == "-E":  # for mifconv: how to make the drawings smaller
            continue
        words = LINE.fullmatch(line)
        if not words:
            raise PictureError(f"not a line of an icon list: {line}")
        path = folder / words[4]
        icons.append(Icon(str(path.with_suffix("")), words[1], words[2] or "", bool(words[3])))
        for file in [path, *path.parent.glob(f"{path.stem}_mask*.bmp")] if path.suffix.lower() == ".bmp" else [path]:
            files[str(file).lower()] = file
    return icons, files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--skn", type=Path, required=True)
    parser.add_argument("--mif", type=Path, required=True)
    parser.add_argument("--icons", type=Path, action="append", required=True)
    parser.add_argument("theme", type=Path)
    args = parser.parse_args()
    name = args.skn.stem
    try:
        with tempfile.TemporaryDirectory() as folder:
            top = Path(folder)
            unpack(named_icons(text_of(args.theme)), args.icons, top)
            # The compiler writes its own paths with "/" and cuts them at 511 characters.
            run = subprocess.run([args.compiler.resolve(), f"-m{top.as_posix()}", f"-t{top.as_posix()}", args.theme.name, name],
                                 cwd=args.theme.parent, env={**os.environ, "EPOCROOT": top.as_posix()}, capture_output=True, text=True)
            if run.returncode or "Completed successfully" not in run.stdout:
                raise PictureError(f"{args.theme}: the skin compiler failed\n{run.stdout[-1000:]}{run.stderr}")
            icons, files = read_list((top / f"{name}_MIFList.txt").read_text(encoding="latin-1"), args.theme.parent)
            mif, mbm = convert(icons, files, str(args.theme))
            skn = (top / f"{name}.skn").read_bytes()
    except (PictureError, OSError, zipfile.BadZipFile) as err:
        print(f"skin: {err}", file=sys.stderr)
        return 1
    for path, data in [(args.skn, skn), (args.mif, mif), (args.mif.with_suffix(".mbm"), mbm)]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
