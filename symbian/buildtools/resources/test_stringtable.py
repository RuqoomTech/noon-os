"""Tests of stringtable.py. Run: py -3 -m unittest discover -s symbian/buildtools/resources"""

import unittest

import stringtable

TABLE = """# not for the header
!// The words of a test
fstringtable Words
# a comment
ELt &lt; <
!// two of them
EStar /*x*/ # not a comment
EEmpty
"""


class StringTableTest(unittest.TestCase):
    def test_a_table(self) -> None:
        cpp, header = stringtable.convert(TABLE, "Words.st", "words.h")
        self.assertIn('#include "words.h"\n', cpp)
        self.assertIn('_STLIT8(K1, "&lt; <");\n_STLIT8(K2, "/*x*/ # not a comment");\n_STLIT8(K3, "");\n', cpp)
        self.assertIn("\t(const void*)&K1,\n\t(const void*)&K2,\n\t(const void*)&K3\n\t};", cpp)
        self.assertIn("const TStringTable Words::Table = {3, KStringPointers, EFalse};", cpp)
        self.assertIn("// The words of a test\nclass Words\n", header)
        self.assertIn("\t\t/** &lt; < */\n\t\tELt,\n\t\t// two of them\n\t\t/** / *x* / # not a comment */\n\t\tEStar,\n", header)

    def test_words_in_any_case(self) -> None:
        self.assertIn("KStringPointers, ETrue}", stringtable.convert("stringtable A\nB c\n", "a.st", "a.h")[0])

    def test_mistakes(self) -> None:
        for text, message in (("", "not a string table"), ("something else\n", "not a string table"), ("stringtable A\n--\n", "badly formed")):
            with self.assertRaisesRegex(stringtable.StringTableError, message):
                stringtable.convert(text, "a.st", "a.h")


if __name__ == "__main__":
    unittest.main()
