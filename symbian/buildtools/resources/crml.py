#!/usr/bin/env python3
"""Make a settings file for Symbian's central repository from S60's newer form of it.

S60 described its settings in two files: a .crml has the keys of one repository, and the .confml
files beside it have their values. Nokia's Configuration Engine, which is not in Symbian^3, made
the .txt (or .cre) for the phone from them. The format of the .txt is that of Symbian's own files,
such as AknSkins/CenRep/101F876F.txt. A key without a value is left out.

Usage: crml.py settings.crml out.txt
"""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

BACKUP = 0x1000000  # the bit of a key's metadata that asks for a copy in a backup
TYPES = {"int": "int", "string": "string", "string8": "string8", "real": "real", "binary": "binary"}


def bare(tag: str) -> str:
    return tag.rpartition("}")[2]


def values_in(confml: bytes) -> dict[str, str]:
    """The values of a .confml file, by feature/setting. With a list of them, the last counts."""
    found = {}
    for data in ET.fromstring(confml):
        if bare(data.tag) == "data":
            for feature in data:
                for setting in feature:
                    if not len(setting):
                        found[f"{bare(feature.tag)}/{bare(setting.tag)}"] = setting.text or ""
    return found


def access(item: ET.Element, before: dict[str, str]) -> dict[str, str]:
    """Who may read and write, as in the .txt file. What the item does not say stays as before."""
    result = dict(before)
    for rule in item:
        if bare(rule.tag) == "access":
            words = []
            if sid := rule.get("sid"):
                words.append(f"sid_{{}}={sid}")
            if caps := rule.get("capabilities"):
                caps = {"alwayspass": "alwayspass", "alwaysfail": "alwaysfail"}.get(caps.strip().lower(), caps.replace(" ", ""))
                words.append(f"cap_{{}}={caps}")
            for letter, name in (("R", "rd"), ("W", "wr")):
                if letter in rule.get("type", "RW"):
                    result[name] = " ".join(words).format(*[name] * len(words))
    if item.get("readOnly") == "true":
        result["wr"] = "cap_wr=alwaysfail"
    return result


def written(kind: str, value: str) -> str:
    if kind in ("string", "string8"):
        # A .confml file writes a \ as \\ already, as the .txt does
        return '"' + re.sub(r'(?<!\\)"', r'\\"', value) + '"'
    if kind == "int":
        value = {"true": "1", "false": "0"}.get(value.strip().lower(), value.strip())
        return str(int(value, 0)) if value else "0"
    return value.strip() or "-"


def convert(crml: bytes, values: dict[str, str]) -> str:
    repository = ET.fromstring(crml)
    rules = access(repository, {"rd": "cap_rd=alwaysfail", "wr": "cap_wr=alwaysfail"})
    meta = BACKUP if repository.get("backup") == "true" else 0
    metas, platsec, main = [f" {meta}"], [f" {rules['rd']} {rules['wr']}"], []
    for key in repository:
        if bare(key.tag) == "keyRange":
            ends = f" {int(key.get('firstInt'), 0):#x} {int(key.get('lastInt'), 0):#x}"
            own = access(key, rules)
            platsec.append(f"{ends} {own['rd']} {own['wr']}")
            if key.get("backup") == "true":
                metas.append(f"{ends} {BACKUP}")
        elif bare(key.tag) == "key":
            kind = TYPES[key.get("type", "int")]
            bits = [bit for bit in key if bare(bit.tag) == "bit"]
            if bits:
                on = [bit for bit in bits if values.get(bit.get("ref"), "").lower() in ("true", "1")]
                value: str | None = str(sum(1 << int(bit.text) for bit in on))
            else:
                value = values.get(key.get("ref", ""))
            if value is None:
                continue
            own = access(key, rules)
            bit_or_none = BACKUP if key.get("backup") == "true" else 0
            main.append(f"0x{int(key.get('int'), 0):X} {kind} {written(kind, value)} {bit_or_none} {own['rd']} {own['wr']}")
    owner = repository.get("owner")
    return "\r\n".join(["cenrep", "version 1", *(["[owner]", owner] if owner else []), "[defaultmeta]", *metas,
                        "[platsec]", *platsec, "[Main]", *main, ""])


def read(path: Path) -> bytes:
    """The .txt for a .crml file, with the values of every .confml file in its folder."""
    values: dict[str, str] = {}
    for other in sorted(path.parent.glob("*.confml")):
        values |= values_in(other.read_bytes())
    return b"\xff\xfe" + convert(path.read_bytes(), values).encode("utf-16-le")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    Path(sys.argv[2]).write_bytes(read(Path(sys.argv[1])))
