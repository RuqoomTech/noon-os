#!/usr/bin/env python3
"""Make the C++ of a string table, as Symbian's stringtable.pl does.

A .st file lists the fixed words of a language such as HTTP or XML. Programs get an enum with a name
for each word, and a table that the string pool (bafl) reads. `stringtable` makes one whose words
match in any letter case, `fstringtable` one whose words do not.

Usage: py -3 symbian/buildtools/resources/stringtable.py words.st --cpp words.cpp --header words.h
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


class StringTableError(Exception):
    pass


def convert(text: str, name: str, header: str) -> tuple[str, str]:
    """The .cpp and the .h of a table. `name` is that of the .st file, for messages."""
    lines = [line for line in text.splitlines() if line.strip() and not re.match(r"\s*#", line)]
    notes = []  # lines with a ! are comments for the header
    while lines and "!" in lines[0]:
        notes.append(lines.pop(0).split("!", 1)[1])
    first = re.search(r"(f*stringtable) ([A-Za-z0-9_]+)", lines[0]) if lines else None
    if not first:
        raise StringTableError(f"{name} is not a string table")
    table, folding = first[2], "ETrue" if first[1] == "stringtable" else "EFalse"
    words: list[str] = []
    enum = ""
    pending = ""
    for line in lines[1:]:
        if "!" in line:
            pending += f"\t\t{line.split('!', 1)[1]}\n"
            continue
        found = re.search(r"([A-Za-z0-9]+)\s*(.*)", line)
        if not found:
            raise StringTableError(f"{name}: badly formed at {line!r}")
        word = found[2].rstrip()
        comment = word.replace("/*", "/ *").replace("*/", "* /")
        enum += f"{',' + chr(10) if words else ''}{pending}\t\t/** {comment} */\n\t\t{found[1]}"
        pending = ""
        words.append(word)
    made = f"// Made from {name} by stringtable.py. Do not edit.\n"
    cpp = (f"{made}#include <e32std.h>\n#include <stringpool.h>\n#include <stringtablesupport.h>\n#include \"{header}\"\n\n"
           + "".join(f'_STLIT8(K{number}, "{word}");\n' for number, word in enumerate(words, 1))
           + "\nconst void * const KStringPointers[] =\n\t{\n"
           + ",\n".join(f"\t(const void*)&K{number}" for number in range(1, len(words) + 1))
           + f"\n\t}};\n\nconst TStringTable {table}::Table = {{{len(words)}, KStringPointers, {folding}}};\n")
    about = "".join(f"{note}\n" for note in notes) or "/** A String table */\n"
    h = (f"{made}\n#ifndef STRINGTABLE_{table}\n#define STRINGTABLE_{table}\n\n#include <stringpool.h>\n\nstruct TStringTable;\n\n"
         f"{about}class {table}\n\t{{\npublic:\n\tenum TStrings\n\t\t{{\n{enum}\n{pending}\t\t}};\n"
         f"\tstatic const TStringTable Table;\n\t}};\n\n#endif // STRINGTABLE_{table}\n")
    return cpp, h


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("--cpp", type=Path, required=True)
    parser.add_argument("--header", type=Path, required=True)
    args = parser.parse_args()
    try:
        cpp, header = convert(args.source.read_text(encoding="latin-1"), args.source.name, args.header.name)
    except (OSError, StringTableError) as err:
        print(f"FAIL: {err}", file=sys.stderr)
        return 1
    for path, text in ((args.cpp, cpp), (args.header, header)):
        data = text.encode("latin-1")
        if not path.is_file() or path.read_bytes() != data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
