#!/usr/bin/env python3
"""Make features.dat: what the phone can do, for Symbian's feature server (featmgrserver.exe).

Symbian's build ran imgtools/buildrom/tools/featuresdat.pm, with lists that Nokia made from S60's
catalogue of features. The catalogue gives the number of each feature and the name of its macro in
bldvariant.hrh. A feature is on when that macro is defined, and is not 0.

Usage: features.py s60_features.xml features.dat --clang clang --header bldvariant.hrh -- flags
"""

from __future__ import annotations

import argparse
import re
import struct
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

# From featmgrfeatureregistry.cpp: the name of the format, its version and its flags
HEADER = struct.pack("<4sHH", b"feat", 1, 0)
SUPPORTED = 1 << 0  # EFeatureSupported, featurecmn.h
# Features that are on though the list does not have them: defaultfeaturerange in Symbian's
# imgtools_os/romkiteka2/include/featuredatabase.xml
ON_BY_DEFAULT = (0x10279806, 0x10281805)


def macros_in(text: str) -> dict[str, str]:
    """The macros at the end of a header, from clang -dM."""
    return {match[1]: match[2].strip() for match in re.finditer(r"^#define (\w+)(?: (.*))?$", text, re.M) if match[2] is not None} \
        | {match[1]: "" for match in re.finditer(r"^#define (\w+)\s*$", text, re.M)}


def is_on(name: str, macros: dict[str, str]) -> bool:
    value = macros.get(name)
    return value is not None and not re.fullmatch(r"\(?\s*0+\s*\)?", value)


def convert(catalogue: bytes, macros: dict[str, str]) -> bytes:
    features: dict[int, int] = {}
    for item in ET.fromstring(catalogue).iter("FeatureSpecification"):
        number, name = item.findtext("UniqueRuntimeId"), item.findtext("FeatureName")
        if number and name:
            uid = int(number, 0)  # some features have several macros: one that is on is enough
            features[uid] = features.get(uid, 0) | (SUPPORTED if is_on(name.strip(), macros) else 0)
    out = HEADER + struct.pack("<II", len(features), 1)
    return out + b"".join(struct.pack("<3I", uid, flags, 0) for uid, flags in sorted(features.items())) \
        + struct.pack("<II", *ON_BY_DEFAULT)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("catalogue", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--clang", required=True)
    parser.add_argument("--header", required=True)
    parser.add_argument("flags", nargs="*")
    args = parser.parse_args()
    found = subprocess.run([args.clang, "-E", "-dM", "-x", "c++", *args.flags, args.header], capture_output=True, text=True, check=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(convert(args.catalogue.read_bytes(), macros_in(found.stdout)))


if __name__ == "__main__":
    main()
