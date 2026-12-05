# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Tests for audit.py. Run: py -3 -m unittest discover -s noon/tools/audit -v"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import audit  # noqa: E402

EPL = (
    "// Copyright (c) 2009 Nokia Corporation and/or its subsidiary(-ies).\n"
    '// under the terms of the License "Eclipse Public License v1.0"\n'
)

# A tiny package laid out like a Symbian one. Keys are package-relative paths.
FIXTURE = {
    "UPSTREAM.md": "Noon OS provenance notes, not upstream code.\n",
    "group/bld.inf": (
        "PRJ_EXPORTS\n"
        "../inc/pub.h\t\tSYMBIAN_OS_LAYER_PUBLIC_EXPORT_PATH(pub.h)\n"
        "../inc/kpriv.h\t\tSYMBIAN_OS_LAYER_PLATFORM_EXPORT_PATH(kernel/)\n"
        "../inc/other.h\t\tOS_LAYER_PLATFORM_EXPORT_PATH(sub/other.h)\n"
        "base.mmh\t\tSYMBIAN_OS_LAYER_PLATFORM_EXPORT_PATH(kernel/base.mmh)\n"
        ":zip ../inc/stuff.zip\n"
    ),
    "group/base.mmh": "SYMBIAN_BASE_SYSTEMINCLUDE(kernel)\n",
    # Tabs between keywords and values, as in the real kernelhwsrv files.
    "group/app.mmp": (
        '#include "kernel/base.mmh"\n'
        "OS_LAYER_SYSTEMINCLUDE_SYMBIAN\n"
        "userinclude\t\t../inc\n"
        "sourcepath\t\t../src\n"
        "source\t\t\ta.cpp b.cia\n"
        "SOURCEPATH\t../src/arm\n"
        "SOURCE\tc.cpp\n"
        "SOURCEPATH ../src/win32\n"
        "SOURCE d.cpp\n"
        "SYSTEMINCLUDE\tVariantIncludePath\n"
    ),
    "inc/local.h": "// local header\n",
    "inc/pub.h": "// public header\n",
    "inc/kpriv.h": "// kernel-private header\n",
    "inc/other.h": "// platform header\n",
    "inc/sub/x.h": "// reached with a backslash\n",
    "src/a.cpp": EPL + (
        '#include "local.h"\n'
        '#include "LOCAL.H"\n'
        "#include <pub.h>\n"
        "#include <kpriv.h>\n"
        "#include <sub/other.h>\n"
        '#include "sub\\x.h"\n'
        "#include MY_HEADER\n"
        "#include <missing.h>\n"
    ),
    "src/b.cia": EPL + '__NAKED__ void F()\n\t{\n\tasm("mov r0, r1");\n\tasm("bx lr");\n\t}\n',
    "src/arm/c.cpp": "// Copyright (c) 2008 ARM Limited.\nTLinAddr A() { return (TLinAddr)this; }\n",
    "src/win32/d.cpp": EPL + "void G()\n\t{\n\t_asm mov eax, 1\n\t_asm ret\n\t}\n",
    "orphan/o.cpp": "int unused;\n",
}


class PackageTest(unittest.TestCase):
    report: audit.Report

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        for rel, text in FIXTURE.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("latin-1"))
        cls.report = audit.audit(root)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_upstream_notes_are_ignored(self) -> None:
        self.assertEqual(self.report.ext_counts[".md"], 0)

    def test_exports(self) -> None:
        self.assertEqual(self.report.exports.count, 4)
        self.assertEqual(self.report.exports.skipped, [])

    def test_include_kinds(self) -> None:
        kinds = self.report.files["src/a.cpp"].includes
        # local.h, pub.h, kpriv.h (via the exported .mmh), sub/other.h
        self.assertEqual(kinds["exact"], 4)
        self.assertEqual(kinds["case_only"], 1)  # LOCAL.H
        self.assertEqual(kinds["backslash"], 1)  # sub\x.h
        self.assertEqual(kinds["computed"], 1)  # MY_HEADER
        self.assertEqual(kinds["unresolved"], 1)  # missing.h
        self.assertEqual(self.report.unresolved["missing.h"], 1)

    def test_tab_separated_mmp_finds_every_source(self) -> None:
        self.assertEqual(self.report.no_mmp_context, ["orphan/o.cpp"])

    def test_unknown_mmp_variable(self) -> None:
        self.assertEqual(set(self.report.unknown_vars), {"VariantIncludePath"})

    def test_rvct_and_msvc_constructs(self) -> None:
        cia = self.report.files["src/b.cia"].rvct
        self.assertEqual((cia["naked"], cia["asm"], cia["cia_file"]), (1, 2, 1))
        self.assertEqual(self.report.files["src/win32/d.cpp"].rvct["asm"], 2)

    def test_address_indicators(self) -> None:
        stats = self.report.files["src/arm/c.cpp"]
        self.assertEqual(stats.addr_uses, 2)
        self.assertEqual(stats.ptr_casts, 1)

    def test_architecture_totals(self) -> None:
        self.assertEqual(audit.totals(self.report, {"arm"})["ptr_casts"], 1)
        self.assertEqual(audit.totals(self.report, {"emulator"})["asm"], 2)
        self.assertEqual(audit.totals(self.report, {"generic"})["naked"], 1)

    def test_license_headers(self) -> None:
        self.assertEqual(self.report.license_epl, 3)
        self.assertEqual([rel for rel, _ in self.report.license_other], ["src/arm/c.cpp"])
        self.assertIn("orphan/o.cpp", self.report.license_none)

    def test_markdown_renders(self) -> None:
        text = audit.markdown(self.report, 5)
        for heading in ("### Includes", "### By architecture", "### License headers"):
            self.assertIn(heading, text)


class HelperTest(unittest.TestCase):
    def test_norm(self) -> None:
        self.assertEqual(audit.norm("a\\b/./c/../d"), "a/b/d")
        self.assertEqual(audit.norm("../x"), "../x")

    def test_arch_of(self) -> None:
        self.assertEqual(audit.arch_of("kernel/eka/nkern/arm/ncsched.cia"), "arm")
        self.assertEqual(audit.arch_of("kernel/eka/euser/epoc/x86/uc_realx.cia"), "x86")
        self.assertEqual(audit.arch_of("kernel/eka/memmodel/emul/win32/mutils.cpp"), "emulator")
        self.assertEqual(audit.arch_of("kernel/eka/kernel/arm.h"), "generic")

    def test_expand_export_dest(self) -> None:
        self.assertEqual(
            audit.expand_export_dest("SYMBIAN_OS_LAYER_PLATFORM_EXPORT_PATH(kernel/)"),
            "epoc32/include/platform/kernel/",
        )
        self.assertEqual(audit.expand_export_dest("/epoc32/rom/x.iby"), "epoc32/rom/x.iby")
        self.assertIsNone(audit.expand_export_dest("UNKNOWN_MACRO(x)"))
        self.assertIsNone(audit.expand_export_dest("z:\\sys\\x"))

    def test_index_lookup(self) -> None:
        index = audit.FileIndex()
        index.add("inc/Local.h", "inc/Local.h")
        self.assertEqual(index.lookup("inc/Local.h"), ("exact", "inc/Local.h"))
        self.assertEqual(index.lookup("INC/local.H"), ("case_only", "inc/Local.h"))
        self.assertEqual(index.lookup("inc/none.h"), ("missing", None))

    def test_join_continued(self) -> None:
        self.assertEqual(audit.join_continued("SOURCE a.c \\\n\tb.c\n"), "SOURCE a.c \tb.c\n")
        # A path that ends in a backslash is not a continuation.
        self.assertEqual(audit.join_continued("SYSTEMINCLUDE \\epoc32\\include\\\nX\n"),
                         "SYSTEMINCLUDE \\epoc32\\include\\\nX\n")

    def test_expand_local_macros(self) -> None:
        defines = {"FOLDER": ("P", "../##P"), "ROOT": (None, "/epoc32/x")}
        self.assertEqual(audit.expand_local_macros("FOLDER(inc/a.h) ROOT/a.h", defines),
                         "../inc/a.h /epoc32/x/a.h")


class ConditionTest(unittest.TestCase):
    COND = audit.Conditions(defined=frozenset({"ARMCC", "EABI"}), undefined=frozenset({"WINSCW"}),
                            undefined_re=r"TEST")

    def check(self, kind: str, rest: str) -> bool | None:
        return audit.eval_condition(kind, rest, self.COND)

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
            "#if 0", audit.FILE_MARK + "x.mmh", "#endif", "z",
        ])
        kept = audit.select_branches(text, self.COND).splitlines()
        self.assertEqual(kept, ["a", "arm", "on", "off", audit.FILE_MARK + "x.mmh", "z"])
        self.assertEqual(audit.select_branches(text, None), text)


if __name__ == "__main__":
    unittest.main()
