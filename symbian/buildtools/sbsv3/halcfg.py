"""Generate the two C++ files of hal.dll that hold a board's settings, as halservices/hal/halcfg.pl does.

Run: py -3 halcfg.py hal_data.h values.hda values.cpp
     py -3 halcfg.py -x hal_data.h config.hcf config.cpp

config.hcf says which attributes the board has, which of them a program may set, and the function
in userhal.cpp that answers for one (0: a fixed value). values.hda holds the fixed values.
hal_data.h numbers the attributes and names some values.

Two differences from the Perl script. It stops where the script goes on: an attribute named twice,
or one with a fixed value of which values.hda is silent. And the output has no date in it.
The script's options -s and -h, which write empty functions for a new board, are left out.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path


class SettingsError(Exception):
    pass


@dataclass
class Setting:
    properties: list[str]  # e.g. ["ESettable"], from TAttributeProperty
    value: str  # a number, or in config.hcf the name of a function


def without_comments(text: str) -> str:
    """The text with every comment gone and every line in its place."""
    return re.sub(r"/\*.*?\*/|//[^\n]*", lambda found: "\n" * found[0].count("\n"), text, flags=re.S)


def number(text: str) -> int | None:
    found = re.fullmatch(r"(-?)(0[xX][0-9a-fA-F]+|\d+)", text)
    return int(found[1] + found[2], 0 if found[2][:2] in ("0x", "0X") else 10) if found else None


def read_enums(header: str) -> dict[str, dict[str, int]]:
    """The enums of class HALData. One whose values are bits is written `bitmask`."""
    start = re.search(r"\bclass\s+HALData\s*\{", text := without_comments(header))
    if not start:
        raise SettingsError("no class HALData")
    enums: dict[str, dict[str, int]] = {}
    for found in re.finditer(r"\b(?:enum|bitmask)\s+(\w+)\s*\{(.*?)\}\s*;", text[start.end():], re.S):
        values: dict[str, int] = {}
        following = 0
        for item in filter(None, map(str.strip, found[2].split(","))):
            name, _, given = map(str.strip, item.partition("="))
            value = number(given) if given else following
            if value is None or not re.fullmatch(r"\w+", name):
                raise SettingsError(f"enum {found[1]}: cannot read {item!r}")
            values[name] = value
            following = value + 1
        enums[found[1]] = values
    if "TAttribute" not in enums or "TAttributeProperty" not in enums:
        raise SettingsError("no enum TAttribute or TAttributeProperty")
    return enums


def attributes(enums: dict[str, dict[str, int]]) -> list[str]:
    """The attributes in the order of their numbers, without the last name, which counts them."""
    names = sorted((value, name) for name, value in enums["TAttribute"].items() if name != "ENumHalAttributes")
    if [value for value, _ in names] != list(range(len(names))):
        raise SettingsError("the attributes are not numbered 0, 1, 2 ...")
    return [name for _, name in names]


def full_name(part: str, names: list[str], where: str) -> str:
    """The one name that is or contains `part`. Upper and lower case are the same."""
    found = [name for name in names if part.lower() in name.lower()]
    found = [name for name in found if name.lower() == part.lower()] or found
    if len(found) != 1:
        raise SettingsError(f"{where}: {part} is {'ambiguous' if found else 'unknown'}")
    return found[0]


def read_settings(text: str, enums: dict[str, dict[str, int]], functions: bool) -> dict[str, Setting]:
    known = attributes(enums)
    settings: dict[str, Setting] = {}
    for count, line in enumerate(without_comments(text).splitlines(), 1):
        if not line.strip():
            continue
        where = f"line {count}"
        found = re.fullmatch(r"\s*(\w+)\s*(?::([\w\s,]*))?=\s*(.*?)\s*", line)
        if not found:
            raise SettingsError(f"{where}: cannot read {line.strip()!r}")
        name, properties, value = found.groups()
        if name not in known:
            raise SettingsError(f"{where}: unknown attribute {name}")
        if name in settings:
            raise SettingsError(f"{where}: {name} is named twice")
        choices = enums.get("T" + name[1:])
        if functions:
            if not re.fullmatch(r"0|[A-Za-z_]\w*(::\w+)*", value):
                raise SettingsError(f"{where}: not a function: {value}")
        elif properties is not None:
            raise SettingsError(f"{where}: properties belong in config.hcf")
        elif choices and number(value) is None:  # one or more names, joined by +
            total = 0
            for part in map(str.strip, value.split("+")):
                total |= 0 if part.lower() == "none" else choices[full_name(part, list(choices), where)]
            value = str(total)
        elif (amount := number(value)) is not None and -(1 << 31) <= amount < 1 << 32:
            value = str(amount - (1 << 32) if amount >= 1 << 31 else amount)  # a TInt
        else:
            raise SettingsError(f"{where}: not a number: {value}")
        settings[name] = Setting([full_name(part.strip(), list(enums["TAttributeProperty"]), where)
                                  for part in properties.split(",")] if properties else [], value)
    return settings


def table(rows: list[tuple[str, str]]) -> str:
    return "\t{\n" + "".join(f"\t{value},\t\t// {name}\n" for name, value in rows) + "\t};\n"


HEAD = "// Written by symbian/buildtools/sbsv3/halcfg.py from {}. Do not edit.\n\n#include <kernel/hal_int.h>\n\n"


def values_cpp(names: list[str], values: dict[str, Setting], source: str) -> str:
    rows = [(name, values[name].value if name in values else "0") for name in names]
    return HEAD.format(source) + "EXPORT_D const TInt HalInternal::InitialValue[]=\n" + table(rows)


def config_cpp(names: list[str], config: dict[str, Setting], source: str) -> str:
    functions = [(name, config[name].value) for name in names if name in config and config[name].value != "0"]
    properties = [(name, "|".join(f"HAL::{p}" for p in dict.fromkeys(["EValid", *config[name].properties]))
                   if name in config else "0") for name in names]
    return (HEAD.format(source)
            + "".join(f"GLREF_C TInt {function}(TInt, TInt, TBool, TAny*);\t// {name}\n" for name, function in functions)
            + "\nconst TUint8 HalInternal::Properties[]=\n" + table(properties)
            + "\nconst THalImplementation HalInternal::Implementation[]=\n"
            + table([(name, dict(functions).get(name, "NULL")) for name in names]))


def missing_values(config: dict[str, Setting], values: dict[str, Setting]) -> list[str]:
    return [name for name, setting in config.items() if setting.value == "0" and name not in values]


def main(arguments: list[str]) -> int:
    functions = arguments[:1] == ["-x"]
    paths = [Path(argument) for argument in arguments[functions:]]
    if len(paths) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    header, source, target = paths
    try:
        enums = read_enums(header.read_text(encoding="latin-1"))
        settings = read_settings(source.read_text(encoding="latin-1"), enums, functions)
        if functions:
            values = source.with_name("values.hda")
            fixed = read_settings(values.read_text(encoding="latin-1"), enums, False)
            if missing := missing_values(settings, fixed):
                raise SettingsError(f"{values}: no value for {', '.join(missing)}")
        text = (config_cpp if functions else values_cpp)(attributes(enums), settings, source.as_posix())
    except (SettingsError, OSError) as error:
        print(f"{source}: {error}", file=sys.stderr)
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
