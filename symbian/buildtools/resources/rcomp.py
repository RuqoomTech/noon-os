#!/usr/bin/env python3
"""Compile a resource file (.rss) into what programs read (.rsc) and its header (.rsg).

A resource file describes menus, dialogs, texts and settings. This does the work of Symbian's
rcomp, and writes the same bytes (ADR 0045); Symbian's BAFL library reads them. Symbian's rcomp also
checked comments for translators; those are skipped here.

Usage, as Ninja runs it (what follows -- goes to the preprocessor):
    py -3 symbian/buildtools/resources/rcomp.py NAME.rss --rsc NAME.rsc --rsg NAME.rsg --clang CLANG -- -I...
"""

from __future__ import annotations

import argparse
import re
import struct
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import NoReturn, Union

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rom"))

from programs import uid_checksum  # noqa: E402

UID1 = 0x101F4A6B  # a resource file whose Unicode text may be compressed
ESCAPE = "\x81"  # in a text of Windows-1252, goes before a character in UTF-8. The code page has no 81
SIZES = {"BYTE": 1, "WORD": 2, "LONG": 4}
UNICODE_TYPES = {"BUF": "BUF16", "TEXT": "TEXT16", "LTEXT": "LTEXT16"}
TEXT_TYPES = {"BUF8", "TEXT8", "LTEXT8", "BUF16", "TEXT16", "LTEXT16"}
DATA_TYPES = {*SIZES, "DOUBLE", *UNICODE_TYPES, *TEXT_TYPES, "LINK", "LLINK", "SRLINK"}
RLS_TYPES = {"rls_string", "rls_string8", "rls_double", "rls_byte", "rls_word", "rls_long"}
KEYWORDS = {"STRUCT", "RESOURCE", "NAME", "CHARACTER_SET", "OFFSET", "SYSTEM", "GLOBAL", "LOCAL", "ENUM", "enum",
            "UID2", "UID3", "LEN", "multi", *DATA_TYPES, *RLS_TYPES}
CHARACTER_SETS = {"CP1252", "UTF8", "ISOLATIN1", "ASCII"}
ESCAPES = {"r": "\r", "b": "\b", "f": "\f", "n": "\n", "t": "\t", "v": "\v"}
ESCAPED = re.compile("\x81([\0-\x7f]|[\xc0-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2})")
CP1252 = {code: bytes([code]).decode("cp1252", "replace").replace("\ufffd", "\ufffe") for code in range(0x80, 0xA0)}

TOKEN = re.compile(r"""
    (?P<line>^\#[ ]\d+[ ]"[^"]*"[^\n]*)
  | (?P<space>\s+|//[^\n]*|/\*.*?\*/|\#[^\n]*)
  | (?P<string>"(?:\\.|[^"\\\n])*")
  | (?P<char>'(?:\\.|[^'\\\n])*')
  | (?P<label>[A-Za-z_]\w*)
  | (?P<float>-?\d+(?:\.\d+(?:[eE]\d+)?|[eE]\d+))
  | (?P<number>0x[0-9A-Fa-f]+|\d+)
  | (?P<sign>[.{};=\[\],()+\-*/|<>])
""", re.VERBOSE | re.MULTILINE | re.DOTALL | re.ASCII)


class ResourceError(Exception):
    pass


@dataclass
class Token:
    kind: str  # string, char, label, float, number, or the sign or the keyword itself
    text: str
    place: str  # file:line


@dataclass
class Item:
    """One member of a STRUCT. A type of "" is a STRUCT inside it."""

    type: str
    label: str
    array: bool = False
    limit: str = ""  # most characters
    size: str = ""  # an array of fixed size has no count in front
    count: str = "WORD"  # the type of the count
    default: Union[str, list[str], None] = None


@dataclass
class Struct:
    items: list[Item]
    size: str  # the type of the size in front, or ""


@dataclass
class Value:
    """An Item with what a resource says about it."""

    item: Item
    value: Union[str, list[str], None] = None
    parts: list["Block"] = field(default_factory=list)
    place: str = ""


@dataclass
class Block:
    values: list[Value]
    size: str


@dataclass
class Resource:
    label: str
    id: int
    block: Block
    local: bool
    place: str


def fail(place: str, text: str) -> NoReturn:
    raise ResourceError(f"{place}: {text}")


# --- Reading -------------------------------------------------------------------------
def tokens_of(text: str, name: str) -> list[Token]:
    """Split preprocessed text. Its characters are the bytes of the file."""
    found: list[Token] = []
    position, line, file = 0, 1, name
    while position < len(text):
        match = TOKEN.match(text, position)
        if match is None:
            fail(f"{file}:{line}", f"cannot read {text[position:position + 20]!r}")
        kind, piece = match.lastgroup or "", match[0]
        if kind == "line":  # the next line is this one of this file
            _, number, rest = piece.split(" ", 2)
            line, file = int(number) - 1, rest.split('"')[1].replace("\\\\", "/")
        elif kind != "space":
            if kind in ("string", "char"):
                piece = re.sub(r"\\(\n|.)", lambda m: "" if m[1] == "\n" else
                               ESCAPES.get(m[1], m[1] if m[1] in "\"'\\" else m[0]), piece[1:-1])
            if kind == "sign" or kind == "label" and piece in KEYWORDS:
                kind = piece
            found.append(Token(kind, piece, f"{file}:{line}"))
        line += match[0].count("\n")
        position = match.end()
    found.append(Token("end of file", "", f"{file}:{line}"))
    return found


def signed(value: int) -> int:
    """What a 32-bit number holds."""
    return (value + 0x80000000 & 0xFFFFFFFF) - 0x80000000


class Parser:
    def __init__(self, text: str, name: str) -> None:
        self.tokens = tokens_of(text, name)
        self.at = 0
        self.structs: dict[str, Struct] = {}
        self.names: dict[str, str] = {}  # enum and rls_ values
        self.resources: list[Resource] = []
        self.ids: dict[str, int] = {}
        self.character_set = "CP1252"
        self.id, self.step, self.hexadecimal = 0, 1, False
        self.uid2 = self.uid3 = 0
        while self.tokens[self.at].kind != "end of file":
            self.statement()

    # What every rule uses
    def peek(self, ahead: int = 0) -> str:
        return self.tokens[min(self.at + ahead, len(self.tokens) - 1)].kind

    @property
    def place(self) -> str:
        return self.tokens[self.at].place

    def take(self, *kinds: str) -> str:
        token = self.tokens[self.at]
        if kinds and token.kind not in kinds:
            fail(token.place, f"expected {' or '.join(kinds)}, found {token.text or token.kind!r}")
        self.at += 1
        return token.text

    def accept(self, kind: str) -> bool:
        if self.peek() != kind:
            return False
        self.at += 1
        return True

    # Statements
    def statement(self) -> None:
        kind = self.take()
        if kind == "STRUCT":
            self.struct()
        elif kind in ("RESOURCE", "GLOBAL", "LOCAL"):
            if kind != "RESOURCE":
                self.take("RESOURCE")
            self.resource(local=kind == "LOCAL")
        elif kind == "CHARACTER_SET":
            self.character_set = self.take("label")
            if self.character_set not in CHARACTER_SETS:
                fail(self.tokens[self.at - 1].place, f"unknown character set {self.character_set}")
        elif kind == "NAME":
            name = self.take("label", "string")
            if len(name) > 4:
                fail(self.tokens[self.at - 1].place, "a NAME has at most four letters")
            number = 0
            for letter in name.upper():
                number = number * 27 + (ord(letter) - 64 if letter.isalpha() else 0)
            self.id, self.hexadecimal = number << 12, True
        elif kind == "OFFSET":
            self.id = self.number()
        elif kind == "SYSTEM":
            self.step = -1
        elif kind == "UID2":
            self.uid2 = self.number() & 0xFFFFFFFF
        elif kind == "UID3":
            self.uid3 = self.number() & 0xFFFFFFFF
        elif kind in ("enum", "ENUM"):
            self.enum()
        elif kind in RLS_TYPES:
            self.constant(kind)
        else:
            fail(self.tokens[self.at - 1].place, f"no statement starts with {kind!r}")
        while self.accept(";"):
            pass

    def enum(self) -> None:
        if self.peek() == "label":
            self.take()
        self.take("{")
        value = 0
        while True:
            label = self.take("label")
            if self.accept("="):
                place = self.place
                text = self.value()
                if not re.fullmatch(r"-?\d+|0x[0-9a-fA-F]+", text):
                    fail(place, f"{text!r} is not a number")
                value = int(text, 0)
            self.names.setdefault(label, str(value))  # the first of a name counts
            value += 1
            if not self.accept(","):
                break
            if self.peek() == "}":  # Symbian's did not allow this comma
                break
        self.take("}")

    def constant(self, kind: str) -> None:
        """rls_string and the like: a text or a number for translators to change."""
        limit = 0
        if kind.startswith("rls_string") and self.accept("<"):
            limit = int(self.take("number"), 0)
            self.take(">")
        self.accept("multi")
        label, place = self.take("label"), self.place
        if self.peek() == "char":
            value = self.value()
        elif kind.startswith("rls_string"):
            value = self.text()
            if limit and len(self.unicode(value)) // 2 > limit:
                fail(place, f"{label} is longer than {limit} characters")
        else:
            value = self.take("float" if kind == "rls_double" else "number")
        self.names[label] = value

    def struct(self) -> None:
        label = self.take("label")
        size = ""
        if self.peek() in ("BYTE", "WORD"):
            size = self.take()
        elif self.accept("LEN"):
            size = self.take() if self.peek() in ("BYTE", "WORD") else "WORD"
        self.take("{")
        items: list[Item] = []
        while not self.accept("}"):
            item = self.struct_item()
            if any(item.label == other.label for other in items):
                fail(self.place, f"{label} has {item.label} twice")
            items.append(item)
            self.take(";")
        if label in self.structs:
            fail(self.place, f"a second STRUCT {label}")
        self.structs[label] = Struct(items, size)

    def struct_item(self) -> Item:
        count = self.take("BYTE", "WORD") if self.accept("LEN") else ""
        kind = self.take("STRUCT", *sorted(DATA_TYPES))
        item = Item("" if kind == "STRUCT" else UNICODE_TYPES.get(kind, kind), "")
        if item.type and not count and self.accept("<"):  # the other way to write a limit
            item.limit = str(self.number())
            self.take(">")
        item.label = self.take("label")
        if not item.limit and self.accept("["):
            item.array, item.count = True, count or "WORD"
            if self.peek() != "]":
                item.size = str(self.number())
            self.take("]")
            item.default = []
            if item.type and self.accept("="):
                item.default = self.value_list()
                if item.size and len(item.default) != int(item.size):
                    fail(self.place, f"{item.label} has {len(item.default)} values, not {item.size}")
            return item
        if count:
            fail(self.place, "LEN is only for an array")
        if not item.type:
            return item
        item.default = "0" if item.type in SIZES else "0.0" if item.type == "DOUBLE" else ""
        if self.accept("("):
            item.limit = str(self.number())
            self.take(")")
        if self.accept("="):
            item.default = self.value()
        return item

    def resource(self, local: bool) -> None:
        place = self.place
        struct = self.take("label")
        label = self.take("label") if self.peek() == "label" else ""
        if label and label in self.ids:
            fail(place, f"a second resource {label}")
        block = self.block(struct, place)
        self.id = signed(self.id + self.step)
        if label:
            self.ids[label] = self.id
        self.resources.append(Resource(label, self.id, block, local, place))

    def block(self, struct: str, place: str) -> Block:
        """{ label = value; ... } for a STRUCT."""
        if struct not in self.structs:
            fail(place, f"no STRUCT {struct}")
        block = Block([Value(item) for item in self.structs[struct].items], self.structs[struct].size)
        self.take("{")
        while not self.accept("}"):
            place, label = self.place, self.take("label")
            value = next((value for value in block.values if value.item.label == label), None)
            if value is None:
                fail(place, f"{struct} has no {label}")
            self.take("=")
            value.place = place
            self.fill(value)
            self.take(";")
        return block

    def fill(self, value: Value) -> None:
        item = value.item
        place = self.place
        if self.peek() == "label" and self.peek(1) == "{":  # a STRUCT
            if item.type:
                fail(place, f"{item.label} is not a STRUCT")
            value.parts.append(self.block(self.take(), place))
        elif self.peek() == "{" and self.peek(1) == "label" and self.peek(2) == "{":  # STRUCTs
            if item.type:
                fail(place, f"{item.label} is not an array of STRUCTs")
            self.take()
            while True:
                if value.parts and not item.array:
                    fail(self.place, f"{item.label} holds one STRUCT")
                value.parts.append(self.block(self.take("label"), self.place))
                if not self.accept(","):
                    break
            self.take("}")
        elif self.peek() == "{":
            values = self.value_list()
            if values and not (item.type and item.array):
                fail(place, f"{item.label} is not an array of values")
            if item.array:
                value.value = values
        else:
            if item.array or not item.type:
                fail(place, f"{item.label} needs {{ }}")
            value.value = self.value()

    # Values. Each is a text, as in Symbian's rcomp: a number is its digits.
    def value_list(self) -> list[str]:
        self.take("{")
        values: list[str] = []
        while self.peek() != "}":
            values.append(self.value())
            if not self.accept(","):
                break
            if self.peek() == "}":
                fail(self.place, "a value is missing")
        self.take("}")
        return values

    def value(self) -> str:
        kind, place = self.peek(), self.place
        if kind == "float":
            return self.take()
        if kind == "char":
            text = self.unicode(self.take())
            if len(text) != 2:
                fail(place, "not one character between the ' '")
            return str(struct.unpack("<H", text)[0])
        if kind in ("string", "label", "<"):
            return self.text()
        return str(self.number())

    def text(self) -> str:
        parts = []
        while self.peek() in ("string", "label", "<"):
            place = self.place
            if self.accept("<"):
                code = self.number()
                self.take(">")
                if not 0 <= code <= 0x10FFFF:
                    fail(place, f"no character {code}")
                units = chr(code).encode("utf-16-le")
                utf8 = b"".join(chr(unit).encode("utf-8", "surrogatepass") for unit in struct.unpack(f"<{len(units) // 2}H", units))
                parts.append(("" if self.character_set == "UTF8" else ESCAPE) + utf8.decode("latin-1"))
            elif self.peek() == "string":
                parts.append(self.take())
            else:  # the name of a value, or of a resource for a LINK
                label = self.take()
                parts.append(self.names.get(label, label))
        if not parts:
            self.take("string", "label", "<")
        return "".join(parts)

    def number(self, level: int = 1) -> int:
        """Symbian's grammar gives | the most weight, then * and /, then + and -."""
        if level == 4:
            place = self.place
            if self.accept("-"):
                return signed(-self.number(4))
            if self.accept("("):
                value = self.number()
                self.take(")")
                return value
            value = int(self.take("number"), 0) if self.tokens[self.at].text.startswith("0x") else int(self.take("number"))
            if value > 0xFFFFFFFF:
                fail(place, f"{value} is too big")
            return signed(value)
        value = self.number(level + 1)
        while self.peek() in (("+", "-"), ("*", "/"), ("|",))[level - 1]:
            place, sign = self.place, self.take()
            other = self.number(level + 1)
            if sign == "/":
                if other == 0:
                    fail(place, "a division by zero")
                quotient = abs(value) // abs(other)
                value = quotient if (value < 0) == (other < 0) else -quotient
            else:
                value = {"+": value + other, "-": value - other, "*": value * other, "|": value | other}[sign]
            value = signed(value)
        return value

    def unicode(self, text: str) -> bytes:
        """UTF-16 for a text made of the source file's bytes."""
        if self.character_set == "UTF8":
            made = text.encode("latin-1").decode("utf-8", "surrogatepass")
        elif self.character_set == "CP1252":
            made = ESCAPED.sub(lambda match: match[1].encode("latin-1").decode("utf-8", "surrogatepass"), text)
            made = "".join(CP1252.get(ord(letter), letter) for letter in made)
        else:
            made = text
        return made.encode("utf-16-le", "surrogatepass")


# --- Compressing text: the Standard Compression Scheme for Unicode, as Symbian's store does it --
STATIC_WINDOWS = (0x0000, 0x0080, 0x0100, 0x0300, 0x2000, 0x2080, 0x2100, 0x3000)
DYNAMIC_WINDOWS = (0x0080, 0x00C0, 0x0400, 0x0600, 0x0900, 0x3040, 0x30A0, 0xFF00)
SPECIAL_WINDOWS = (0x00C0, 0x0250, 0x0370, 0x0530, 0x3040, 0x30A0, 0xFF60)
PLAIN_UNICODE, PLAIN_ASCII, FIRST_STATIC = -2, -1, 256  # other than 0 to 255, the numbers of windows
QUOTE_FROM, QUOTE, TO_UNICODE, SELECT, DEFINE = 0x01, 0x0E, 0x0F, 0x10, 0x18  # in single-byte mode
UNICODE_SELECT, UNICODE_DEFINE, UNICODE_QUOTE = 0xE0, 0xE8, 0xF0  # in Unicode mode
LOOK_AHEAD = 4  # characters


def treatment(code: int) -> int:
    if code in (0, 9, 10, 13) or 0x20 <= code <= 0x7F:
        return PLAIN_ASCII
    if code >= 0x80 and not 0x3400 <= code <= 0xDFFF:
        for number, base in enumerate(SPECIAL_WINDOWS):
            if base <= code < base + 128:
                return 0xF9 + number
        return (code - 0xAC00 if code >= 0xE000 else code) // 0x80
    for number, base in enumerate(STATIC_WINDOWS):
        if base <= code < base + 128:
            return FIRST_STATIC + number
    return PLAIN_UNICODE


def window_base(number: int) -> int:
    if number >= 0xF9:
        return SPECIAL_WINDOWS[number - 0xF9]
    return number * 0x80 + (0xAC00 if number >= 0x68 else 0)


def compress(text: bytes) -> bytes:
    codes = struct.unpack(f"<{len(text) // 2}H", text)
    windows = list(DYNAMIC_WINDOWS)
    out = bytearray()
    unicode_mode, window, base = False, 0, windows[0]
    waiting: list[tuple[int, int]] = []

    def write(code: int, how: int) -> None:
        if unicode_mode:
            if 0xE000 <= code <= 0xF2FF:
                out.append(UNICODE_QUOTE)
            out.extend((code >> 8, code & 0xFF))
        elif how == PLAIN_ASCII:
            out.append(code)
        elif how >= FIRST_STATIC:
            out.extend((QUOTE_FROM + how - FIRST_STATIC, code & 0xFF))
        elif base <= code < base + 128:
            out.append(code - base + 0x80)
        else:
            for number, start in enumerate(windows):
                if start <= code < start + 128:
                    out.extend((QUOTE_FROM + number, code - start + 0x80))
                    return
            out.extend((QUOTE, code >> 8, code & 0xFF))

    def select(how: int) -> None:
        nonlocal unicode_mode, window, base
        if how == PLAIN_UNICODE:
            if not unicode_mode:
                out.append(TO_UNICODE)
                unicode_mode = True
        elif how == PLAIN_ASCII:
            if unicode_mode:
                out.append(UNICODE_SELECT + window)
                unicode_mode = False
        elif how < FIRST_STATIC:
            base = window_base(how)
            if base in windows:
                number = windows.index(base)
                if unicode_mode:
                    out.append(UNICODE_SELECT + number)
                elif number != window:
                    out.append(SELECT + number)
                window = number
            else:
                window = 4
                out.extend(((UNICODE_DEFINE if unicode_mode else DEFINE) + window, how))
                windows[window] = base
            unicode_mode = False

    def write_run() -> None:
        while waiting and not unicode_mode and (waiting[0][1] == PLAIN_ASCII or base <= waiting[0][0] < base + 128):
            write(*waiting.pop(0))
        if waiting:
            how = waiting[0][1]
            run = 1
            while run < len(waiting) and waiting[run][1] == how:
                run += 1
            if run > 1:
                select(how)
            for _ in range(run):
                write(*waiting.pop(0))

    for code in codes:
        waiting.append((code, treatment(code)))
        if len(waiting) == LOOK_AHEAD:
            write_run()
    while waiting:
        write_run()
    return bytes(out)


# --- Writing -------------------------------------------------------------------------
@dataclass
class Text:
    """A text in a resource's data."""

    plain: bytes
    packed: bytes  # b"" if it is written plain


@dataclass
class Size:
    """The size of a STRUCT, in front of it. End is where it ends."""

    type: str


END = object()
Piece = Union[bytes, Text, Size, object]


def number_bytes(text: str, kind: str, place: str) -> bytes:
    match = re.fullmatch(r"(0x[0-9A-Fa-f]+)|(-?)(\d+)", text)
    if not match:
        fail(place, f"{text!r} is not a number")
    size = SIZES[kind]
    value = int(text, 16) if match[1] else int(text)
    if not -(1 << size * 8 - 1) <= value < 1 << size * 8:
        fail(place, f"{text} does not fit in a {kind}")
    return (value & (1 << size * 8) - 1).to_bytes(size, "little")


class Writer:
    def __init__(self, parser: Parser) -> None:
        self.parser = parser

    def one(self, kind: str, text: str, item: Item, id_: int, place: str) -> list[Piece]:
        if kind in SIZES:
            return [number_bytes(text, kind, place)]
        if kind == "DOUBLE":
            return [struct.pack("<d", float(text))]
        if kind == "SRLINK":
            return [number_bytes(str(id_), "LONG", place)]
        if kind in ("LINK", "LLINK"):
            if not text:
                return []
            if not re.fullmatch(r"-?\d+", text):
                if text not in self.parser.ids:
                    fail(place, f"no resource {text}")
                text = str(self.parser.ids[text])
            return [number_bytes(text, "WORD" if kind == "LINK" else "LONG", place)]
        data = text.encode("latin-1") if kind.endswith("8") else self.parser.unicode(text)
        length = len(data) if kind.endswith("8") else len(data) // 2
        limit = int(item.limit) if item.limit else 255 if kind.startswith("LTEXT") else 0
        if limit and length > limit:
            fail(place, f"the text of {item.label} has {length} characters, not up to {limit}")
        before: list[Piece] = [bytes([length & 0xFF])] if kind.startswith("LTEXT") else []
        end = b"\0" if kind == "TEXT8" else b"\0\0" if kind == "TEXT16" else b""
        if kind.endswith("8"):
            return [*before, data + end]
        data += end
        packed = compress(data)
        return [*before, *([Text(data, packed if len(packed) < len(data) else b"")] if data else [])]

    def block(self, block: Block, resource: Resource, top: bool = False) -> list[Piece]:
        pieces: list[Piece] = []
        for value in block.values:
            item, place = value.item, value.place or resource.place
            if not item.type:
                if item.array:
                    pieces.append(number_bytes(str(len(value.parts)), item.count, place))
                for part in value.parts:
                    pieces += self.block(part, resource)
            elif item.array:
                values = value.value if isinstance(value.value, list) else []
                if isinstance(item.default, list):
                    values = values + item.default[len(values):]
                if not item.size:
                    pieces.append(number_bytes(str(len(values)), item.count, place))
                for text in values:
                    pieces += self.one(item.type, text, item, 0, place)
            else:
                text = value.value if isinstance(value.value, str) else item.default
                assert isinstance(text, str)
                pieces += self.one(item.type, text, item, resource.id, place)
        if block.size and not top and block.values:
            return [Size(block.size), *pieces, END]
        return pieces

    def data(self, resource: Resource) -> tuple[bytes, int, bool]:
        """What the file has for a resource, how long it is in memory, and whether that has
        compressed texts. If so, it goes: length of a compressed text, the text, length of what
        follows, that, and so on. It starts with a compressed text, even if that is empty."""
        pieces = self.block(resource.block, resource, top=True)
        if any(isinstance(piece, Text) and piece.packed for piece in pieces):
            before = 0
            for piece in pieces:
                if isinstance(piece, Text) and piece.packed:
                    break
                before += 1 if isinstance(piece, Size) else len(piece.plain) if isinstance(piece, Text) \
                    else len(piece) if isinstance(piece, bytes) else 0
            if before:
                pieces.insert(0, Text(b"", b""))
        else:
            return self.layout(pieces, False)
        while True:
            useless = self.useless(pieces)
            if useless is None:
                return self.layout(pieces, True)
            piece = pieces[useless]
            assert isinstance(piece, Text)
            if piece.plain:
                pieces[useless] = Text(piece.plain, b"")
            else:
                del pieces[useless]
            if not any(self.is_run(pieces, index) for index in range(len(pieces))):
                return self.layout(pieces, False)

    @staticmethod
    def is_run(pieces: list[Piece], index: int) -> bool:
        piece = pieces[index]
        return isinstance(piece, Text) and (bool(piece.packed) or not piece.plain)

    def walk(self, pieces: list[Piece]) -> tuple[list[tuple[int, int, int]], int, list[int], list[bool]]:
        """For each run: its index, the length of what follows it, and whether a byte goes before
        it in memory to make its address even. Then the length in memory, the sizes of STRUCTs in
        the order they start, and whether a byte goes before each piece in the file."""
        runs: list[tuple[int, int, int]] = []
        total = after = 0
        sizes: list[int] = []
        open_sizes: list[tuple[int, int]] = []
        padded = [False] * len(pieces)
        for index, piece in enumerate(pieces):
            if isinstance(piece, Size):
                total += SIZES[piece.type]
                after += SIZES[piece.type]
                open_sizes.append((len(sizes), total))
                sizes.append(0)
            elif piece is END:
                number, start = open_sizes.pop()
                sizes[number] = total - start
            elif isinstance(piece, Text):
                odd = total % 2
                if self.is_run(pieces, index):
                    if runs:
                        runs[-1] = (runs[-1][0], after, runs[-1][2])
                    after = 0
                    runs.append((index, 0, odd))
                else:
                    padded[index] = bool(odd)
                    after += odd + len(piece.plain)
                total += odd + len(piece.plain)
            else:
                assert isinstance(piece, bytes)
                total += len(piece)
                after += len(piece)
        if runs:
            runs[-1] = (runs[-1][0], after, runs[-1][2])
        return runs, total, sizes, padded

    def useless(self, pieces: list[Piece]) -> int | None:
        """The first compressed text that, with the lengths beside it, saves nothing."""
        runs = self.walk(pieces)[0]
        for number, (index, after, odd) in enumerate(runs):
            last = number == len(runs) - 1
            if number == 0 and not last:
                continue  # the others need it
            piece = pieces[index]
            assert isinstance(piece, Text)
            cost = len(length_bytes(len(piece.packed))) + len(piece.packed)
            if not last or after:
                cost += len(length_bytes(after))
            if cost >= len(piece.plain) + odd:
                return index
        return None

    def layout(self, pieces: list[Piece], compressed: bool) -> tuple[bytes, int, bool]:
        runs, total, sizes, padded = self.walk(pieces)
        follows = {index: (after, number == len(runs) - 1) for number, (index, after, _) in enumerate(runs)}
        out = bytearray()
        starts = 0
        for index, piece in enumerate(pieces):
            if isinstance(piece, Size):
                out += number_bytes(str(sizes[starts]), piece.type, "the size of a STRUCT")
                starts += 1
            elif isinstance(piece, Text):
                if index in follows:
                    after, last = follows[index]
                    out += length_bytes(len(piece.packed)) + piece.packed
                    if not last or after:
                        out += length_bytes(after)
                else:
                    out += b"\xab" * padded[index] + piece.plain
            elif isinstance(piece, bytes):
                out += piece
        return bytes(out), total, compressed


def length_bytes(length: int) -> bytes:
    if length > 0x7FFF:
        raise ResourceError(f"{length} bytes between compressed texts, more than the format holds")
    return bytes([length >> 8 | 0x80, length & 0xFF]) if length > 0x7F else bytes([length])


def write_rsc(parser: Parser) -> bytes:
    writer = Writer(parser)
    made = [writer.data(resource) for resource in parser.resources]
    uid3 = parser.uid3 or (parser.id & 0xFFFFFFFF) >> 12
    ids = (UID1, parser.uid2, uid3)
    out = bytearray(struct.pack("<4I", *ids, uid_checksum(ids)))
    largest = max((total for _, total, _ in made), default=0)
    if largest > 0xFFFF:
        raise ResourceError("a resource has more than 65,535 bytes")
    out += struct.pack("<BH", 0 if parser.uid3 else 1, largest)  # 1: the third UID gives the resources' numbers
    bits = bytearray((len(made) + 7) // 8)
    for number, (_, _, compressed) in enumerate(made):
        bits[number // 8] |= compressed << number % 8
    out += bits
    index = []
    for data, _, _ in made:
        index.append(len(out))
        out += data
    if made:
        index.append(len(out))
        if len(out) > 0xFFFF:
            raise ResourceError("the resources have more than 65,535 bytes")
        out += struct.pack(f"<{len(index)}H", *index)
    return bytes(out)


def write_rsg(parser: Parser) -> str:
    return "".join(f"#define {resource.label.upper():<41} "
                   f"{hex(resource.id & 0xFFFFFFFF) if parser.hexadecimal else resource.id}\n"
                   for resource in parser.resources if resource.label and not resource.local)


# --- Command line --------------------------------------------------------------------
def preprocess(clang: str, source: Path, options: list[str], depfile: Path | None, target: str) -> str:
    command = [clang, "-E", "-x", "c++", "-undef", "-nostdinc", "-Wno-everything", "-D_UNICODE", *options]
    if depfile:
        command += ["-MD", "-MF", str(depfile), "-MT", target]
    done = subprocess.run([*command, str(source)], stdout=subprocess.PIPE)
    if done.returncode:
        raise ResourceError(f"{source}: the preprocessor failed")
    return done.stdout.decode("latin-1").replace("\r\n", "\n")


def write_if_changed(path: Path, data: bytes) -> None:
    """An unchanged file keeps its time, so that Ninja builds nothing again for it."""
    if not path.is_file() or path.read_bytes() != data:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("--rsc", type=Path)
    parser.add_argument("--rsg", type=Path)
    parser.add_argument("--clang", help="without it, the source is already preprocessed")
    parser.add_argument("--depfile", type=Path)
    argv = sys.argv[1:]
    options = argv[argv.index("--") + 1:] if "--" in argv else []
    args = parser.parse_args(argv[:argv.index("--")] if "--" in argv else argv)
    try:
        if args.clang:
            text = preprocess(args.clang, args.source, options, args.depfile, (args.rsc or args.rsg).as_posix())
        else:
            text = args.source.read_bytes().decode("latin-1").replace("\r\n", "\n")
        read = Parser(text.replace("\xef\xbb\xbf", "   "), args.source.as_posix())
        if args.rsc:
            args.rsc.parent.mkdir(parents=True, exist_ok=True)
            args.rsc.write_bytes(write_rsc(read))
        if args.rsg:
            write_if_changed(args.rsg, write_rsg(read).encode("latin-1"))
    except ResourceError as err:
        print(f"rcomp: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
