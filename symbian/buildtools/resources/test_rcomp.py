"""Tests of rcomp.py. The expected bytes come from Symbian's own compiler (ADR 0045)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rcomp  # noqa: E402

SOURCE = """
NAME TEST
CHARACTER_SET UTF8
enum { EOne = 1, ETwo, EBig = 0x8001 };
rls_string STRING_r_hello "Hello"
STRUCT INNER BYTE { WORD number = ETwo; LTEXT text; }
STRUCT ALL { BYTE b = -1; LONG l; DOUBLE d; LLINK link; SRLINK self; BUF buf; TEXT8 old; LEN BYTE WORD list[] = {1, 2}; STRUCT one; STRUCT many[]; LEN BYTE STRUCT few[]; WORD fixed[2]; }
RESOURCE ALL r_all
    {
    l = (1|2) + 3 * 4 - 0x10; d = 1.5; link = r_other; buf = <0x2026> STRING_r_hello "\tworld"; old = "old";
    list = { 'A' }; one = INNER { text = "مرحبا بالعالم"; }; fixed = { EBig, 3 };
    many = { INNER { number = 7; }, INNER { text = "A long English text, which gets smaller"; } };
    }
RESOURCE INNER { }
LOCAL RESOURCE INNER r_hidden { text = "x"; }
RESOURCE INNER r_other { text = "日本語テキスト"; }
"""
MADE = bytes.fromhex(
    "6b4a1f10000000000e120600d0be598d01b300050015ffffffffff000000000000f83f04e0206101e020610e0e202648656c"
    "6c6f09776f726c640d6f6c640002410002001e02000d0e13c5b1ada8a720a8a7c4b9a7c4c50a020003070000510200272741"
    "206c6f6e6720456e676c69736820746578742c207768696368206765747320736d616c6c6572050001800300020000000302"
    "00010178020007abe5652c679e8ac630ad30b930c8301400900093009a00ac00"
)


def parse(text: str) -> rcomp.Parser:
    return rcomp.Parser(text.encode("utf-8").decode("latin-1"), "test.rss")


class Rcomp(unittest.TestCase):
    def test_every_kind_of_member(self) -> None:
        self.assertEqual(rcomp.write_rsc(parse(SOURCE)), MADE)

    def test_header(self) -> None:
        self.assertEqual(rcomp.write_rsg(parse(SOURCE)),
                         "#define R_ALL                                     0x6120e001\n"
                         "#define R_OTHER                                   0x6120e004\n")

    def test_changed_text_changes_the_file(self) -> None:
        self.assertNotEqual(rcomp.write_rsc(parse(SOURCE.replace("world", "World"))), MADE)

    def test_mistakes(self) -> None:
        struct = "NAME TEST\nSTRUCT ONE { BYTE b; }\n"
        for text in (
            struct + "RESOURCE TWO r_x { }",
            struct + "RESOURCE ONE r_x { c = 1; }",
            struct + "RESOURCE ONE r_x { b = 256; }",
            struct + "RESOURCE ONE r_x { b = other; }",
            struct + "RESOURCE ONE r_x { b = 1 }",
            struct + "RESOURCE ONE r_x { } RESOURCE ONE r_x { }",
        ):
            with self.subTest(text), self.assertRaises(rcomp.ResourceError):
                rcomp.write_rsc(parse(text))


if __name__ == "__main__":
    unittest.main()
