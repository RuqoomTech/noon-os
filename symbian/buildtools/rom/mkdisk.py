#!/usr/bin/env python3
"""Make a disk image with files in it, for QEMU's virtual disk, and read one.

The image has a list of partitions with one entry, a FAT32 file system. Symbian, Windows and Linux
read it. The same files always give the same image: every date in it is 1 January 2010.

Usage:
    py -3 symbian/buildtools/rom/mkdisk.py make DISK.img [--size 64] [--folder FOLDER]
    py -3 symbian/buildtools/rom/mkdisk.py list DISK.img
    py -3 symbian/buildtools/rom/mkdisk.py get DISK.img Folder/file.txt OUTPUT

Source: Microsoft, "FAT: General Overview of On-Disk Format", version 1.03 (fatgen103).
"""

from __future__ import annotations

import argparse
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

SECTOR = 512
START = 2048                                    # the partition's first sector, 1 MB, as Windows does it
RESERVED = 32                                   # sectors before the tables
MIN_CLUSTERS = 65525                            # with fewer it would be FAT16
END = 0x0FFFFFFF                                # the last cluster of a file
DATE, TIME = (2010 - 1980) << 9 | 1 << 5 | 1, 0
FOLDER, LABEL, LONG = 0x10, 0x08, 0x0F          # attributes
VOLUME = 0x4E4F4F4E                             # its serial number
SHORT_CHARACTERS = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789$%'-_@~`!(){}^#&")


@dataclass
class Node:
    """A file, or a folder when it has "children"."""
    name: str
    data: bytes = b""
    children: list[Node] | None = None
    cluster: int = 0
    short: bytes = b""


# --- Writing -------------------------------------------------------------------------
def tree(folder: Path) -> list[Node]:
    return [Node(path.name, children=tree(path)) if path.is_dir() else Node(path.name, path.read_bytes())
            for path in sorted(folder.iterdir())]


def short_name(name: str, taken: set[bytes]) -> bytes:
    """The name's old form, 8 and 3 letters, which every file must have too."""
    base, dot, extension = name.rpartition(".")
    if not dot or not base:
        base, extension = name, ""
    def fit(text: str) -> bytes:
        letters = text.upper().encode("ascii", "replace").replace(b"?", b"_")
        return bytes(c if c in SHORT_CHARACTERS else ord("_") for c in letters if c not in b" .")
    first, last = fit(base), fit(extension)[:3]
    short = first[:8].ljust(8) + last.ljust(3)
    number = 0
    while short in taken or (number == 0 and plain(short) != name):
        number += 1
        tail = f"~{number}".encode()
        short = (first[:8 - len(tail)] + tail).ljust(8) + last.ljust(3)
    taken.add(short)
    return short


def plain(short: bytes) -> str:
    base, extension = (part.decode("ascii", "replace").rstrip() for part in (short[:8], short[8:11]))
    return base + ("." + extension if extension else "")


def checksum(short: bytes) -> int:
    total = 0
    for byte in short:
        total = ((total >> 1 | total << 7) + byte) & 0xFF
    return total


def entry(short: bytes, attributes: int, cluster: int = 0, size: int = 0) -> bytes:
    return struct.pack("<11sBBBHHHHHHHI", short, attributes, 0, 0, TIME, DATE, DATE, cluster >> 16, TIME, DATE,
                       cluster & 0xFFFF, size)


def entries(node: Node) -> bytes:
    """What a folder holds about this file: its long name in pieces of 13, the last piece first."""
    data = b""
    if plain(node.short) != node.name:
        text = node.name.encode("utf-16-le")
        if len(text) > 2 * 255:
            sys.exit(f"FAIL: the name is too long: {node.name}")
        if len(text) % 26:
            text = (text + b"\0\0").ljust(-(-(len(text) + 2) // 26) * 26, b"\xff")
        pieces = [text[i:i + 26] for i in range(0, len(text), 26)]
        for number, piece in reversed(list(enumerate(pieces, 1))):
            order = number | (0x40 if number == len(pieces) else 0)
            data += struct.pack("<B10sBBB12sH4s", order, piece[:10], LONG, 0, checksum(node.short),
                                piece[10:22], 0, piece[22:])
    folder = node.children is not None
    return data + entry(node.short, FOLDER if folder else 0x20, node.cluster, 0 if folder else len(node.data))


@dataclass
class Writer:
    clusters: int
    cluster_size: int
    table: list[int] = field(default_factory=lambda: [0x0FFFFFF8, END])
    parts: list[tuple[int, bytes]] = field(default_factory=list)  # first cluster, content

    def add(self, size: int) -> int:
        """The first of the clusters for so many bytes, one after the other."""
        count = -(-size // self.cluster_size)
        first = len(self.table)
        if first - 2 + count > self.clusters:
            sys.exit("FAIL: the files do not fit on the disk")
        self.table += [*range(first + 1, first + count), END] if count else []
        return first if count else 0

    def add_folder(self, nodes: list[Node], parent: int | None) -> int:
        """Adds the folder with all that is in it. The main folder has no parent."""
        taken: set[bytes] = set()
        for node in nodes:
            node.short = short_name(node.name, taken)
        head = entry(b"NOON       ", LABEL) if parent is None else bytes(64)
        cluster = self.add(max(len(head) + sum(len(entries(node)) for node in nodes), 1))
        for node in nodes:
            if node.children is not None:
                node.cluster = self.add_folder(node.children, 0 if parent is None else cluster)
            else:
                node.cluster = self.add(len(node.data))
                self.parts.append((node.cluster, node.data))
        if parent is not None:
            head = entry(b".          ", FOLDER, cluster) + entry(b"..         ", FOLDER, parent)
        self.parts.append((cluster, head + b"".join(entries(node) for node in nodes)))
        return cluster


def make(image: Path, megabytes: int, nodes: list[Node]) -> None:
    total = megabytes * 1024 * 1024 // SECTOR - START
    per_cluster = 1 if megabytes <= 260 else 8  # as Microsoft's table does it, up to 8 GB
    table_size = 0
    while True:                                 # the tables take room from the clusters they describe
        clusters = (total - RESERVED - 2 * table_size) // per_cluster
        needed = -(-(clusters + 2) * 4 // SECTOR)
        if needed <= table_size:
            break
        table_size = needed
    if clusters < MIN_CLUSTERS or megabytes > 8192:
        sys.exit("FAIL: the size must be from 35 to 8192 MB")
    writer = Writer(clusters, per_cluster * SECTOR)
    writer.add_folder(nodes, None)

    boot = struct.pack("<3s8sHBHBHHBHHHIIIHHIHH12sBBBI11s8s", b"\xEB\x58\x90", b"NOON    ", SECTOR, per_cluster,
                       RESERVED, 2, 0, 0, 0xF8, 0, 63, 255, START, total, table_size, 0, 0, 2, 1, 6, b"",
                       0x80, 0, 0x29, VOLUME, b"NOON       ", b"FAT32   ").ljust(510, b"\0") + b"\x55\xAA"
    used = len(writer.table)
    free = struct.pack("<I480xIII12xI", 0x41615252, 0x61417272, clusters - (used - 2), used, 0xAA550000)
    partition = struct.pack("<B3sB3sII", 0, b"\xFE\xFF\xFF", 0x0C, b"\xFE\xFF\xFF", START, total)
    first = (bytes(440) + struct.pack("<IH", VOLUME, 0) + partition).ljust(510, b"\0") + b"\x55\xAA"
    table = struct.pack(f"<{used}I", *writer.table)

    with image.open("wb") as file:
        def put(sector: int, data: bytes) -> None:
            file.seek(sector * SECTOR)
            file.write(data)

        file.truncate(megabytes * 1024 * 1024)
        put(0, first)
        for copy in (0, 6):
            put(START + copy, boot + free)
        for copy in (0, 1):
            put(START + RESERVED + copy * table_size, table)
        for cluster, data in writer.parts:
            if data:
                put(START + RESERVED + 2 * table_size + (cluster - 2) * per_cluster, data)


# --- Reading -------------------------------------------------------------------------
class Disk:
    """Reads FAT12, FAT16 and FAT32, with a list of partitions or without one."""

    def __init__(self, image: Path) -> None:
        self.data = image.read_bytes()
        boot = self.data[:SECTOR]
        if boot[510:512] != b"\x55\xAA":
            raise ValueError("there is no file system on it")
        self.start = 0
        if boot[0] not in (0xEB, 0xE9):
            self.start = struct.unpack_from("<I", boot, 446 + 8)[0] * SECTOR
            boot = self.data[self.start:self.start + SECTOR]
        (size, per_cluster, reserved, tables, roots, small, _, table_size) = struct.unpack_from("<HBHBHHBH", boot, 11)
        total, = struct.unpack_from("<I", boot, 32)
        big_table, = struct.unpack_from("<I", boot, 36)
        self.cluster_size = per_cluster * size
        self.table = self.start + reserved * size
        self.roots = self.table + tables * (table_size or big_table) * size, roots * 32
        self.clusters = self.roots[0] + roots * 32
        count = (self.start + (small or total) * size - self.clusters) // self.cluster_size
        self.bits = 12 if count < 4085 else 16 if count < MIN_CLUSTERS else 32
        self.root = struct.unpack_from("<I", boot, 44)[0] if self.bits == 32 else 0
        self.count = count

    def next(self, cluster: int) -> int:
        at = self.table + cluster * self.bits // 8
        if self.bits == 12:
            pair, = struct.unpack_from("<H", self.data, at)
            return pair >> 4 if cluster & 1 else pair & 0xFFF
        if self.bits == 16:
            return struct.unpack_from("<H", self.data, at)[0]
        return struct.unpack_from("<I", self.data, at)[0] & END

    def chain(self, cluster: int) -> bytes:
        data = []
        while cluster < (END >> (28 - min(self.bits, 28))) - 7:
            if not 2 <= cluster < self.count + 2 or len(data) > self.count:
                raise ValueError(f"cluster {cluster:#x} is not on the disk")
            at = self.clusters + (cluster - 2) * self.cluster_size
            data.append(self.data[at:at + self.cluster_size])
            cluster = self.next(cluster)
        return b"".join(data)

    def folder(self, cluster: int) -> list[Node]:
        at, length = self.roots
        data = self.chain(cluster or self.root) if cluster or self.root else self.data[at:at + length]
        nodes: list[Node] = []
        long: dict[int, bytes] = {}
        for i in range(0, len(data), 32):
            part = data[i:i + 32]
            if part[0] == 0:
                break
            if part[0] == 0xE5:
                long = {}
            elif part[11] == LONG:
                if part[0] & 0x40:
                    long = {}
                long[part[0] & 0x3F] = part[13:14] + part[1:11] + part[14:26] + part[28:32]
            else:
                short, attributes = part[:11], part[11]
                high, low, size = *struct.unpack_from("<H", part, 20), *struct.unpack_from("<HI", part, 26)
                first = (high if self.bits == 32 else 0) << 16 | low
                name = plain(short)
                if long and all(piece[0] == checksum(short) for piece in long.values()):
                    text = b"".join(long[number][1:] for number in sorted(long)).decode("utf-16-le", "replace")
                    name = text.split("\0")[0]
                long = {}
                if attributes & LABEL or name in (".", ".."):
                    continue
                if attributes & FOLDER:
                    nodes.append(Node(name, children=self.folder(first), cluster=first, short=short))
                else:
                    content = self.chain(first) if size else b""
                    if len(content) < size:
                        raise ValueError(f"{name} is cut off")
                    nodes.append(Node(name, content[:size], cluster=first, short=short))
        return nodes

    def files(self) -> dict[str, bytes]:
        def walk(nodes: list[Node], path: str) -> dict[str, bytes]:
            found: dict[str, bytes] = {}
            for node in nodes:
                if node.children is None:
                    found[path + node.name] = node.data
                else:
                    found |= walk(node.children, f"{path}{node.name}/")
            return found
        return walk(self.folder(0), "")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("make", help="make an image")
    command.add_argument("image", type=Path)
    command.add_argument("--size", type=int, default=64, metavar="MB", help="default: 64")
    command.add_argument("--folder", type=Path, help="everything in it goes on the disk")
    command = commands.add_parser("list", help="list its files")
    command.add_argument("image", type=Path)
    command = commands.add_parser("get", help="copy a file from it")
    command.add_argument("image", type=Path)
    command.add_argument("file")
    command.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "make":
        make(args.image, args.size, tree(args.folder) if args.folder else [])
        return 0
    try:
        files = Disk(args.image).files()
    except (ValueError, struct.error) as error:
        sys.exit(f"FAIL: {args.image}: {error}")
    if args.command == "list":
        sys.stdout.reconfigure(encoding="utf-8")
        for name, data in files.items():
            print(f"{len(data):10}  {name}")
    elif args.file in files:
        args.output.write_bytes(files[args.file])
    else:
        sys.exit(f"FAIL: {args.file} is not on the disk")
    return 0


if __name__ == "__main__":
    sys.exit(main())
