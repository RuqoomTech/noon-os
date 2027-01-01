# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Tests for symbuild.py. Run: py -3 -m unittest discover -s symbian/buildtools/sbsv3 -v"""

from __future__ import annotations

import sys
import tempfile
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
            symbuild.expand_export_dest("MW_LAYER_LOC_EXPORT_PATH(errorres.loc)"),
            "epoc32/include/platform/mw/loc/sc/errorres.loc",
        )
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



class ExactTest(unittest.TestCase):
    """read_mmp_exact: one branch of each #if, and an error for anything not understood."""

    HEAD = "TARGET x.lib\nTARGETTYPE klib\n"

    def read(self, text: str, defines: tuple[str, ...] = (), **files: str) -> symbuild.ExactMmp:
        """Read text as group/x.mmp. In file names, __ stands for a folder and _ for a dot."""
        with tempfile.TemporaryDirectory() as tmp:
            root, index = Path(tmp), symbuild.FileIndex()
            tree = {"group/x.mmp": text, "board/variant.mmh": files.pop("variant", "")}
            tree |= {name.replace("__", "/").replace("_", "."): body for name, body in files.items()}
            for rel, body in tree.items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_bytes(body.encode("latin-1"))
                index.add(rel, rel)
            return symbuild.read_mmp_exact(root, "group/x.mmp", index, list(defines), ["board"])

    def fails(self, text: str, message: str, **files: str) -> None:
        with self.assertRaises(symbuild.BuildFileError) as caught:
            self.read(text, **files)
        self.assertIn(message, str(caught.exception))

    def test_board_macros_name_the_target(self) -> None:
        mmp = self.read(
            "#include <variant.mmh>\r\ntarget\tVariantTarget(nk_exe,lib)\r\ntargettype klib\r\n",
            variant="macro __CPU__\n#define VariantTarget(name,ext) _virt_##name##.##ext\n",
        )
        self.assertEqual((mmp.target, mmp.targettype, mmp.macros), ("_virt_nk_exe.lib", "klib", ["__CPU__"]))

    def test_static_libraries(self) -> None:
        mmp = self.read("TARGET x.elf\nTARGETTYPE exe\nSTATICLIBRARY b.lib a.lib\nstaticlibrary b.lib\n")
        self.assertEqual((mmp.libraries, mmp.imports), (["b.lib", "a.lib"], []))
        mmp = self.read("TARGET x.dll\nTARGETTYPE kext\nLIBRARY b.lib a.lib\nlibrary b.lib\nEPOCALLOWDLLDATA\n")
        self.assertEqual((mmp.libraries, mmp.imports), ([], ["b.lib", "a.lib"]))

    def test_types_that_are_built_alike(self) -> None:
        for kind, built_as in (("plugin3", "plugin"), ("ANI", "dll"), ("fsy", "fsy")):
            self.assertEqual(self.read(f"TARGET x.dll\nTARGETTYPE {kind}\n").targettype, built_as)

    def test_facts_for_the_rom(self) -> None:
        mmp = self.read(self.HEAD + "ROMTARGET + \\a\\\nEPOCHEAPSIZE 0x1000 0x2000\nEPOCPROCESSPRIORITY fileserver\nSECUREID 5\n")
        self.assertEqual(mmp.image, {"EPOCHEAPSIZE": ["0x1000", "0x2000"], "EPOCPROCESSPRIORITY": ["fileserver"],
                                     "SECUREID": ["5"]})

    def test_versions(self) -> None:
        """Versions of one DLL can stand side by side: the number is in the file's name, and in that
        of the library which names it."""
        text = "TARGET a.dll\nTARGETTYPE dll\nLIBRARY b{1.1}.lib c.lib\nVERSION 2.16"
        mmp = self.read(text + " explicit\n")
        self.assertEqual((mmp.target, mmp.imports), ("a{00020010}.dll", ["b{00010001}.lib", "c.lib"]))
        self.assertEqual(self.read(text + "\n").target, "a.dll")
        self.fails(self.HEAD + "VERSION 2\n", "group/x.mmp:3: not a version: 2")

    def test_options(self) -> None:
        mmp = self.read(self.HEAD + "option clang -a -b\nLINKEROPTION CLANG --c\nOPTION CLANG -d\n")
        self.assertEqual((mmp.options, mmp.linker_options), (["-a", "-b", "-d"], ["--c"]))
        self.assertEqual(self.read(self.HEAD + "OPTION ARMCC --x\n").options, [])
        self.fails(self.HEAD + "OPTION OTHER -O3\n", "group/x.mmp:3: OPTION needs CLANG and an option: OPTION OTHER -O3")
        self.fails(self.HEAD + "LINKEROPTION CLANG\n", "LINKEROPTION needs CLANG and an option")

    def test_one_branch_is_taken(self) -> None:
        text = self.HEAD + (
            "#ifdef MARM\nmacro ARM\n#elif defined(X86) && !defined(GCC32)\nmacro VC\n"
            "#elif defined(X86)\nmacro GCC\n#else\nmacro NONE\n#endif\n"
        )
        self.assertEqual(self.read(text, ("MARM", "X86")).macros, ["ARM"])
        self.assertEqual(self.read(text, ("X86",)).macros, ["VC"])
        self.assertEqual(self.read(text, ("X86", "GCC32")).macros, ["GCC"])
        self.assertEqual(self.read(text).macros, ["NONE"])

    def test_nothing_in_a_dropped_branch_counts(self) -> None:
        text = self.HEAD + (
            "#ifdef OFF\n#define ON\n#include <none.mmh>\n#error no\nrubbish\n"
            "#if 1 > 0\n#else\nmacro A\n#endif\n#endif\n#ifdef ON\nmacro B\n#endif\n"
        )
        self.assertEqual(self.read(text).macros, [])

    def test_defines_change_later_conditions(self) -> None:
        text = self.HEAD + "#define A\n#ifdef A\nmacro ONE\n#endif\n#undef A\n#ifdef A\nmacro TWO\n#endif\n"
        self.assertEqual(self.read(text).macros, ["ONE"])

    def test_include_folders(self) -> None:
        mmp = self.read(
            self.HEAD + '#include "../inc/x.mmh"\n#define Extra SYMBIAN_OS_LAYER_PLATFORM_EXPORT_PATH(kernel/arm)\n'
            "userinclude Extra\nOS_LAYER_SYSTEMINCLUDE_SYMBIAN\n",
            inc__x_mmh="userinclude sub\nSYMBIAN_BASE_SYSTEMINCLUDE(nkern)\n",
        )
        # "sub" is relative to the .mmh that names it.
        self.assertEqual(mmp.user, ["inc/sub", "epoc32/include/platform/kernel/arm"])
        self.assertEqual(mmp.system, ["epoc32/include/platform/nkern", "epoc32/include", "epoc32/include/platform"])

    def test_sources(self) -> None:
        mmp = self.read(self.HEAD + "SOURCEPATH ../src\nSOURCE a.cpp \\\n  gone.cpp // note\n", src__A_cpp="")
        self.assertEqual(mmp.sources, ["src/A.cpp", "src/gone.cpp"])
        self.assertEqual(mmp.absent, ["src/gone.cpp"])

    def test_words_with_no_effect(self) -> None:
        mmp = self.read(self.HEAD + "SMPSAFE\nALWAYS_BUILD_AS_ARM\nSTART ARMCC\nARMLIBS c.l\nARMRT\nEND\nmacro A\n")
        self.assertEqual(mmp.macros, ["A"])

    def test_resources_and_pictures(self) -> None:
        mmp = self.read(self.HEAD + "SOURCEPATH ../src\nTARGETPATH resource\nRESOURCE a.rss\n"
                        "START RESOURCE b.rss\nHEADERONLY\nEND\nSTART RESOURCE a.rss\nTARGET c\nTARGETPATH Resource\\Apps\nHEADER\nEND\n"
                        "START BITMAP p.mbm\nHEADER\nTARGETPATH resource\\apps\nSOURCEPATH ../pic\nSOURCE c8,1 one.bmp two.bmp\nEND\n",
                        src__a_rss="", src__b_rss="", pic__one_bmp="", pic__two_bmp="")
        self.assertEqual([(item.source, item.target.lower(), item.file, item.header) for item in mmp.resources][1:],
                         [("src/b.rss", "b", False, True), ("src/a.rss", "c", True, True)])
        self.assertEqual(mmp.resources[2].folder.lower(), "resource/apps")
        self.assertEqual([(item.target, item.header) for item in mmp.pictures], [("p.mbm", True)])
        self.assertEqual([path for _, path in mmp.pictures[0].sources], ["pic/one.bmp", "pic/two.bmp"])

    def test_errors_name_the_file_and_line(self) -> None:
        self.fails(self.HEAD + "/* two\nlines */\nEPOCFIXEDPROCESS 1 2\n",
                   "group/x.mmp:5: unsupported keyword: EPOCFIXEDPROCESS 1 2")
        self.fails('#include "y.mmh"\n', "group/y.mmh:2: unsupported keyword: EPOCFIXEDPROCESS",
                   group__y_mmh="\nEPOCFIXEDPROCESS 1 2\n")

    def test_errors(self) -> None:
        for text, message in {
            "START RESOURCE x.rss\nEND\n": "group/x.mmp:3: group/x.rss not found",
            "START STRINGTABLE x.st\nEND\n": "group/x.mmp:3: group/x.st not found",
            "START OTHER\nEND\n": "unsupported block",
            "START ARMCC\n": "a START has no END",
            "#if __GNUC__ >= 3\n#endif\n": "cannot decide this condition",
            "#error Not on WINS\n": "#error Not on WINS",
            "#include <none.mmh>\n": "none.mmh not found in: board/none.mmh",
            "#pragma once\n": "unknown directive",
            "#ifdef A\n": "group/x.mmp:3: this #if has no #endif",
            "#endif\n": "#endif without #if",
            "#ifdef A\n#else\n#else\n#endif\n": "#else after #else",
            "TARGET y.lib\n": "a second TARGET",
            "SOURCE\n": "SOURCE needs a value",
            "SOURCE a.cpp a.cpp\n": "a.cpp is named twice",
            "#define F(a,b) a\nmacro F(1)\n": "F takes 2 argument(s)",
            "#define A B A\nmacro A\n": "macros nest too deeply",
        }.items():
            with self.subTest(text=text):
                self.fails(self.HEAD + text, message)
        self.fails("TARGET x.lib\n", "group/x.mmp: no TARGETTYPE")
        self.fails("#include <variant.mmh>\n", "#includes nest too deeply", variant="#include <variant.mmh>\n")


if __name__ == "__main__":
    unittest.main()
