# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Tests for symbuild.py. Run: py -3 -m unittest discover -s noon/build -v"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import symbuild  # noqa: E402


class HelperTest(unittest.TestCase):
    def test_norm(self) -> None:
        self.assertEqual(symbuild.norm("a\\b/./c/../d"), "a/b/d")
        self.assertEqual(symbuild.norm("../x"), "../x")

    def test_expand_export_dest(self) -> None:
        self.assertEqual(
            symbuild.expand_export_dest("SYMBIAN_OS_LAYER_PLATFORM_EXPORT_PATH(kernel/)"),
            "epoc32/include/platform/kernel/",
        )
        self.assertEqual(symbuild.expand_export_dest("/epoc32/rom/x.iby"), "epoc32/rom/x.iby")
        self.assertIsNone(symbuild.expand_export_dest("UNKNOWN_MACRO(x)"))
        self.assertIsNone(symbuild.expand_export_dest("z:\\sys\\x"))

    def test_index_lookup(self) -> None:
        index = symbuild.FileIndex()
        index.add("inc/Local.h", "inc/Local.h")
        self.assertEqual(index.lookup("inc/Local.h"), ("exact", "inc/Local.h"))
        self.assertEqual(index.lookup("INC/local.H"), ("case_only", "inc/Local.h"))
        self.assertEqual(index.lookup("inc/none.h"), ("missing", None))

    def test_join_continued(self) -> None:
        self.assertEqual(symbuild.join_continued("SOURCE a.c \\\n\tb.c\n"), "SOURCE a.c \tb.c\n")
        # A path that ends in a backslash is not a continuation.
        self.assertEqual(symbuild.join_continued("SYSTEMINCLUDE \\epoc32\\include\\\nX\n"),
                         "SYSTEMINCLUDE \\epoc32\\include\\\nX\n")

    def test_expand_local_macros(self) -> None:
        defines = {"FOLDER": ("P", "../##P"), "ROOT": (None, "/epoc32/x")}
        self.assertEqual(symbuild.expand_local_macros("FOLDER(inc/a.h) ROOT/a.h", defines),
                         "../inc/a.h /epoc32/x/a.h")


class ConditionTest(unittest.TestCase):
    COND = symbuild.Conditions(defined=frozenset({"ARMCC", "EABI"}), undefined=frozenset({"WINSCW"}),
                            undefined_re=r"TEST")

    def check(self, kind: str, rest: str) -> bool | None:
        return symbuild.eval_condition(kind, rest, self.COND)

    def test_eval_condition(self) -> None:
        self.assertTrue(self.check("ifdef", "ARMCC"))
        self.assertFalse(self.check("ifndef", "EABI // comment"))
        self.assertTrue(self.check("ifndef", "__X_TESTCFG__"))  # matches undefined_re
        self.assertIsNone(self.check("ifdef", "RD_FEATURE"))  # unknown
        self.assertFalse(self.check("if", "defined(WINSCW) || defined WINS_TEST"))
        self.assertTrue(self.check("if", "!defined(WINSCW) && (defined(ARMCC) || 0)"))
        self.assertIsNone(self.check("if", "defined(ARMCC) && defined(RD_FEATURE)"))
        self.assertIsNone(self.check("if", "__GNUC__ >= 3"))
        self.assertFalse(self.check("if", "0"))

    def test_select_branches(self) -> None:
        text = "\n".join([
            "a", "#ifdef WINSCW", "emu", "#elif defined(ARMCC)", "arm", "#else", "other", "#endif",
            "#ifdef RD_FEATURE", "on", "#else", "off", "#endif",
            "#if 0", symbuild.FILE_MARK + "x.mmh", "#endif", "z",
        ])
        kept = symbuild.select_branches(text, self.COND).splitlines()
        self.assertEqual(kept, ["a", "arm", "on", "off", symbuild.FILE_MARK + "x.mmh", "z"])
        self.assertEqual(symbuild.select_branches(text, None), text)


if __name__ == "__main__":
    unittest.main()
