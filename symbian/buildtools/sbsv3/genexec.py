"""Generate the system call headers from execs.txt, as kernel/eka/kernel/genexec.pl does.

Run: py -3 genexec.py -i execs.txt -e exec_enum.h -u exec_user.h -k exec_kernel.h

The syntax of execs.txt is described in the comment at its top. It needs no C preprocessor:
only comments are used, and any preprocessor directive is an error here.

The text produced is the Perl script's. Where the script goes on silently after bad input,
this one stops: a line it cannot read, a block left open, "return" with no value, a user or
kernel name it cannot use, a number that is not a number. An explicit number 0 is reserved
like any other, and "extended" is checked against 2..8 (the script misspells the variable).
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Bit 0: argument permitted, bit 1: mandatory, bit 2: fast, bit 3: slow, bit 4: may repeat.
ARGUMENT, MANDATORY, FAST, SLOW, REPEAT = 1, 2, 4, 8, 16

KEYWORDS = {
    "name": 0x0F, "number": 0x0F, "user": 0x0F, "specialuser": 0x0C, "kernel": 0x0F,
    "specialkernel": 0x0F, "export": 0x0C, "return": 0x0D, "arg1": 0x0F, "arg2": 0x0B,
    "arg3": 0x0B, "arg4": 0x0B, "karg1": 0x0F, "karg2": 0x0B, "karg3": 0x0B, "karg4": 0x0B,
    "unprotected": 0x08, "lock": 0x08, "nr": 0x08, "handle": 0x0B, "asm": 0x0D, "hw": 0x0C,
    "emulator": 0x0C, "extended": 0x0B, "ifdef": 0x1F, "ifndef": 0x1F,
}
KEYWORD_SYNONYMS = {"norelease": "nr", "noemulator": "hw"}

# Object type: enumerator, kernel class, whether 1 is added to the enumerator.
OBJECTS = {
    "thread": ("EThread", "DThread", True),
    "process": ("EProcess", "DProcess", True),
    "chunk": ("EChunk", "DChunk", True),
    "library": ("ELibrary", "DLibrary", True),
    "semaphore": ("ESemaphore", "DSemaphore", True),
    "mutex": ("EMutex", "DMutex", True),
    "timer": ("ETimer", "DTimer", True),
    "server": ("EServer", "DServer", True),
    "session": ("ESession", "DSession", True),
    "logicaldevice": ("ELogicalDevice", "DLogicalDevice", True),
    "physicaldevice": ("EPhysicalDevice", "DPhysicalDevice", True),
    "logicalchannel": ("ELogicalChannel", "DLogicalChannelBase", True),
    "changenotifier": ("EChangeNotifier", "DChangeNotifier", True),
    "undertaker": ("EUndertaker", "DUndertaker", True),
    "msgqueue": ("EMsgQueue", "DMsgQueue", True),
    "property": ("EPropertyRef", "DPropertyRef", True),
    "condvar": ("ECondVar", "DCondVar", True),
    "shpool": ("EShPool", "DShPool", True),
    "shbuf": ("EShBuf", "DShBuf", True),
    "any": ("", "DObject", True),
    "ipcmessaged": ("EIpcMessageD", "RMessageK", False),
    "ipcmessage": ("EIpcMessage", "RMessageK", False),
    "ipcclient": ("EIpcClient", "DThread", False),
}
OBJECT_SYNONYMS = {
    "ldevice": "logicaldevice", "pdevice": "physicaldevice",
    "channel": "logicalchannel", "chnotifier": "changenotifier",
}

FILE_HEADER = """//
// Copyright (c) 2005 Nokia Corporation and/or its subsidiary(-ies).All rights reserved.
//
// GENERATED FILE - DO NOT EDIT
//

/**
 * @file
 * @internalComponent
 */

"""


class ExecError(Exception):
    """An error in execs.txt; the message names the file and line."""


@dataclass
class Exec:
    """One system call. In "args" and "kargs" the position is the argument number."""

    fast: bool
    path: str
    line: int
    name: str = ""
    number: int = 0
    return_type: str = "void"
    args: tuple[str, ...] = ()          # user side types
    kargs: tuple[str, ...] = ()         # kernel side types
    nargs: int = 0
    flags: str = "0"                    # flags word of the slow table
    handle: str = ""                    # object type, unabbreviated
    extended: int = 0
    asm: str | None = None              # None: not asm; "": always; else the macro
    export: bool = False
    special_user: bool = False
    user_class: str | None = None
    user_func: str = ""
    kernel_class: str | None = None
    kernel_func: str = ""               # empty: no kernel function
    dispatch: str = ""                  # function named in the kernel's table
    ifdefs: tuple[str, ...] = ()
    ifndefs: tuple[str, ...] = ()

    @property
    def enum_name(self) -> str:
        return f"{'EFastExec' if self.fast else 'EExec'}{self.name}"


@dataclass
class Outputs:
    enum: str
    user: str
    kernel: str
    fast: list[Exec] = field(default_factory=list)  # in number order
    slow: list[Exec] = field(default_factory=list)


@dataclass
class _Block:
    fast: bool
    line: int
    values: dict[str, str] = field(default_factory=dict)
    lists: dict[str, list[str]] = field(default_factory=lambda: {"ifdef": [], "ifndef": []})


def _fail(path: str, line: int, message: str) -> ExecError:
    return ExecError(f"{message} at {path} line {line}")


def _strip_comments(text: str, path: str) -> str:
    """Replace comments by a space, keeping the line numbers."""
    def blank(match: re.Match[str]) -> str:
        found = match.group()
        if found == "/*":
            raise _fail(path, text.count("\n", 0, match.start()) + 1, "Unterminated comment")
        return " " + "\n" * found.count("\n")

    return re.sub(r"//[^\n]*|/\*.*?\*/|/\*", blank, text, flags=re.DOTALL)


def _match(word: str, names: dict, synonyms: dict[str, str]) -> str:
    """The full name of an abbreviation; ValueError says "Unknown" or "Ambiguous"."""
    lower = word.lower()
    matches = [name for name in names if name.startswith(lower)]
    if not matches:
        matches = [name for name in synonyms if name.startswith(lower)]
    if not matches:
        raise ValueError("Unknown")
    if len(matches) > 1:
        if lower not in matches:
            raise ValueError("Ambiguous")
        matches = [lower]
    return synonyms.get(matches[0], matches[0])


def _keyword_line(block: _Block, text: str, path: str, line: int) -> None:
    found = re.fullmatch(r"\s*(\w+)(.*)", text, re.ASCII)
    if not found or text.rstrip().endswith("\\"):
        raise _fail(path, line, "Syntax error")
    word, rest = found.group(1), found.group(2).strip()
    try:
        keyword = _match(word, KEYWORDS, KEYWORD_SYNONYMS)
    except ValueError as error:
        raise _fail(path, line, f"{error} keyword {word}") from None
    flags = KEYWORDS[keyword]
    if block.fast and not flags & FAST:
        raise _fail(path, line, f"Keyword {keyword} not permitted with FAST exec")
    if not block.fast and not flags & SLOW:
        raise _fail(path, line, f"Keyword {keyword} not permitted with SLOW exec")

    value = ""
    if not rest:
        if flags & MANDATORY or keyword == "return":
            raise _fail(path, line, "Missing argument")
    else:
        if not flags & ARGUMENT:
            raise _fail(path, line, "Invalid argument")
        if not rest.startswith("="):
            raise _fail(path, line, "Invalid argument syntax")
        value = rest[1:].strip()
        if not value:
            raise _fail(path, line, "Missing argument")

    if keyword == "hw":
        keyword, value, flags = "ifdef", "__EPOC32__", KEYWORDS["ifdef"]
    elif keyword == "emulator":
        keyword, value, flags = "ifndef", "__EPOC32__", KEYWORDS["ifndef"]
    if flags & REPEAT:
        block.lists[keyword].append(value)
    elif keyword in block.values:
        raise _fail(path, line, f"Duplicate keyword {keyword}")
    else:
        block.values[keyword] = value


def _parse(text: str, path: str) -> tuple[list[_Block], list[_Block]]:
    fast: list[_Block] = []
    slow: list[_Block] = []
    block: _Block | None = None
    line = 0
    for line, content in enumerate(_strip_comments(text, path).split("\n"), 1):
        content = content.rstrip()
        if not content:
            continue
        if content.lstrip().startswith("#"):
            raise _fail(path, line, "Preprocessor directives are not supported")
        if block is None:
            found = re.fullmatch(r"\s*(fast|slow)\s*\{", content)
            if not found:
                raise _fail(path, line, "Syntax error")
            block = _Block(found.group(1) == "fast", line)
        elif content.strip() == "}":
            (fast if block.fast else slow).append(block)
            block = None
        else:
            _keyword_line(block, content, path, line)
    if block is not None:
        raise _fail(path, block.line, "Unterminated exec")
    return fast, slow


def _function(value: str | None, default_class: str, name: str) -> tuple[str, str] | None:
    """The class and function named by "user" or "kernel"; None when not understood."""
    if value is None:
        return default_class, f"{default_class}::{name}"
    if found := re.fullmatch(r"(\w+)::(\w+)", value, re.ASCII):
        return found.group(1), value
    if found := re.fullmatch(r"::(\w+)", value, re.ASCII):
        return "", found.group(1)
    if re.fullmatch(r"\w+", value, re.ASCII):
        return value, f"{value}::{name}"
    return None


def _make_exec(block: _Block, path: str) -> Exec:
    """One checked call; the number is given later unless the block has one."""
    values = dict(block.values)
    call = Exec(fast=block.fast, path=path, line=block.line)

    def fail(message: str) -> ExecError:
        return _fail(path, block.line, message)

    kind = "fast" if block.fast else "slow"
    call.name = values.get("name", "")
    if not call.name:
        raise fail(f"Unnamed {kind} exec")
    if not re.fullmatch(r"\w+", call.name, re.ASCII):
        raise fail(f"Invalid {kind} exec name {call.name}")
    if "number" in values:
        if not re.fullmatch(r"[0-9]+", values["number"]):
            raise fail(f"Invalid {kind} exec number {values['number']}")
        call.number = int(values["number"])

    call.export = "export" in values
    call.special_user = "specialuser" in values
    if values.get("user") == "special":
        call.special_user = True
    else:
        user = _function(values.get("user"), "Exec", call.name)
        if user is None:
            raise fail(f"Invalid function name with USER {values['user']}")
        call.user_class, call.user_func = user

    if values.get("kernel") == "special":
        if not block.fast:
            raise fail("special kernel only applicable to FAST EXEC 0")
    else:
        kernel = _function(values.get("kernel"), "ExecHandler", call.name)
        if kernel is None:
            raise fail(f"Invalid function name with KERNEL {values['kernel']}")
        call.kernel_class, call.kernel_func = kernel

    call.dispatch = values.get("specialkernel", call.kernel_func)
    if "specialkernel" in values and not re.search(r"\w", call.dispatch, re.ASCII):
        raise fail("Invalid function name with SPECIALKERNEL")

    call.return_type = values.get("return", "void")
    call.asm = values.get("asm")
    call.ifdefs = tuple(block.lists["ifdef"])
    call.ifndefs = tuple(block.lists["ifndef"])

    count = 1 if block.fast else 4
    args = [values.get(f"arg{i}") for i in range(1, count + 1)]
    kargs = [values.get(f"karg{i}", args[i - 1]) for i in range(1, count + 1)]
    lock = "lock" in values
    handle_flag = None
    if "handle" in values:
        try:
            call.handle = _match(values["handle"], OBJECTS, OBJECT_SYNONYMS)
        except ValueError as error:
            raise fail(f"{error} object type {values['handle']}") from None
        enumerator, kernel_class, add_one = OBJECTS[call.handle]
        handle_flag = "0" if call.handle == "any" else enumerator + ("+1" if add_one else "")
        args[0], kargs[0] = "TInt", f"{kernel_class}*"
        lock = True

    call.args = tuple(a or "" for a in args)
    call.kargs = tuple(a or "" for a in kargs)
    call.nargs = max((i for i, a in enumerate(kargs, 1) if a is not None), default=0)
    if block.fast:
        return call

    if "nr" in values and not lock:
        raise fail("NR without LOCK/HANDLE")
    if "unprotected" in values and lock:
        raise fail("UNPROTECTED and LOCK/HANDLE incompatible")
    if "extended" in values:
        if not re.fullmatch(r"[2-8]", values["extended"]):
            raise fail("Invalid argument to EXTENDED")
        if call.nargs < 3:
            raise fail("Need >=3 normal arguments with EXTENDED")
        call.extended = int(values["extended"])

    if lock:
        call.flags += "|EF_C" + ("" if "nr" in values else "|EF_R")
    if handle_flag is not None:
        call.flags += f"|EF_P|({handle_flag})"
    if call.extended:
        call.flags += f"|EF_A{call.extended}"
    return call


def _check(blocks: list[_Block], path: str) -> list[Exec]:
    """The calls of one kind, numbered and in number order."""
    calls: list[Exec] = []
    numbers: set[int] = set()
    names: set[str] = set()
    unnumbered: list[Exec] = []
    for block in blocks:
        call = _make_exec(block, path)
        kind = "fast" if call.fast else "slow"
        if "number" not in block.values:
            unnumbered.append(call)
        elif call.number in numbers:
            raise _fail(path, call.line, f"Duplicate {kind} exec number {call.number}")
        else:
            numbers.add(call.number)
        if call.name in names:
            raise _fail(path, call.line, f"Duplicate {kind} exec name {call.name}")
        names.add(call.name)
        calls.append(call)

    number = 0
    for call in unnumbered:
        while number in numbers:
            number += 1
        call.number = number
        number += 1

    for call in calls:
        if call.kernel_class is None and call.number != 0:
            raise _fail(path, call.line, "special kernel only applicable to FAST EXEC 0")
    return sorted(calls, key=lambda call: call.number)


def _types(types: tuple[str, ...]) -> str:
    # An absent first argument still leaves the comma, as in the Perl script.
    return "".join((", " if i else "") + name for i, name in enumerate(types) if name)


def _enum(calls: list[Exec], name: str) -> str:
    lines = "".join(f"\t{call.enum_name} = {call.number},\n" for call in calls)
    return f"\nenum {name}\n\t{{\n{lines}\t}};\n"


def _condition(call: Exec) -> str:
    terms = [f"defined({x})" for x in call.ifdefs] + [f"!defined({x})" for x in call.ifndefs]
    return "#if " + " && ".join(terms) if terms else ""


def _user_text(calls: list[Exec]) -> str:
    text = [FILE_HEADER, "class Exec\n\t{\npublic:\n"]
    for call in calls:
        if call.user_class == "Exec":
            export = "IMPORT_C " if call.export else ""
            function = call.user_func.removeprefix("Exec::")
            text.append(f"\t{export}static {call.return_type} {function}({_types(call.args)});\n")
    text.append("\t};\n\n#ifdef __GEN_USER_EXEC_CODE__\n")
    for call in calls:
        if call.special_user:
            continue
        condition = "" if call.export else _condition(call)
        export = "EXPORT_C " if call.export else ""
        macro = f"{'FAST' if call.fast else 'SLOW'}_EXEC{call.nargs}"
        text.append(
            (f"{condition}\n" if condition else "")
            + f"{export}__EXECDECL__ {call.return_type} {call.user_func}({_types(call.args)})\n"
            + f"\t{{\n\t{macro}({call.enum_name});\n\t}}\n"
            + ("#endif\n" if condition else "")
            + "\n")
    text.append("#endif\n")
    return "".join(text)


def _table(calls: list[Exec], fast: bool) -> str:
    """One dispatch table, with a filler for each number not used."""
    prefix = "FAST" if fast else "SLOW"
    by_number = {call.number: call for call in calls}
    count = max(by_number, default=-1) + 1
    text = [f"#define\t{prefix}_EXEC_COUNT\t\t{count}\n\n{prefix}_EXEC_BEGIN\n",
            f"DECLARE_WORD({prefix}_EXEC_COUNT)\n"]
    if not fast:
        text.append("DECLARE_INVALID_EXEC_HANDLER\nDECLARE_EXEC_PREPROCESS_HANDLER\n")
    invalid = f"DECLARE_{prefix}_EXEC_INVALID\n"
    for number in range(count):
        call = by_number.get(number)
        if call is None or not call.kernel_func:
            # Fast call 0 (kernel=special) has no table entry at all.
            if not (fast and call is not None and number == 0):
                text.append(invalid)
            continue
        condition = _condition(call)
        if condition:
            text.append(f"{condition}\n")
        flags = "" if fast else f"{call.flags}, "
        plain = f"DECLARE_{'' if fast else 'FLAGS_'}FUNC({flags}{call.dispatch})\n"
        if call.asm is None:
            text.append(plain)
        else:
            macro = "DECLARE_ASM_FUNC(" if fast else "DECLARE_FLAGS_ASMFUNC("
            assembler = f"{macro}{flags}_asm_exec_{call.name}, {call.dispatch})\n"
            if re.fullmatch(r"\w+", call.asm, re.ASCII):
                text.append(f"#ifdef {call.asm}\n{assembler}#else\n{plain}#endif\n")
            else:
                text.append(assembler)
        if condition:
            text.append(f"#else\n{invalid}#endif\n")
    text.append(f"{prefix}_EXEC_END\n\n\n")
    return "".join(text)


def _kernel_text(fast: list[Exec], slow: list[Exec]) -> str:
    text = [FILE_HEADER, "class ExecHandler\n\t{\npublic:\n"]
    for call in fast + slow:
        if call.kernel_class == "ExecHandler":
            function = call.kernel_func.removeprefix("ExecHandler::")
            text.append(f"\tstatic {call.return_type} {function}({_types(call.kargs)});\n")
    text.append("\t};\n\n#ifdef __GEN_KERNEL_EXEC_CODE__\n")
    text += [_table(fast, True), _table(slow, False), "#endif\n"]
    return "".join(text)


def generate(text: str, path: str) -> Outputs:
    """The three headers for the text of execs.txt; "path" is used in error messages."""
    fast_blocks, slow_blocks = _parse(text.replace("\r\n", "\n"), path)
    fast = _check(fast_blocks, path)
    slow = _check(slow_blocks, path)
    enum = FILE_HEADER + _enum(fast, "TFastExecDispatch") + _enum(slow, "TExecDispatch")
    return Outputs(enum, _user_text(fast + slow), _kernel_text(fast, slow), fast, slow)


def write_if_changed(path: Path, text: str) -> None:
    data = text.encode("latin-1")
    if not path.is_file() or path.read_bytes() != data:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-i", "--input", type=Path, required=True, help="execs.txt")
    parser.add_argument("-e", "--enum", type=Path, help="exec_enum.h to write")
    parser.add_argument("-u", "--user", type=Path, help="exec_user.h to write")
    parser.add_argument("-k", "--kernel", type=Path, help="exec_kernel.h to write")
    args = parser.parse_args(argv)
    try:
        outputs = generate(args.input.read_text(encoding="latin-1"), args.input.as_posix())
        for path, text in ((args.enum, outputs.enum), (args.user, outputs.user), (args.kernel, outputs.kernel)):
            if path:
                write_if_changed(path, text)
    except (ExecError, OSError) as error:
        print(f"genexec: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
