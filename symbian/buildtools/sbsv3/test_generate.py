"""Tests for generate.py. Run: py -3 -m unittest discover -s symbian/buildtools/sbsv3 -v

The tests on the real nanokernel compare what is read with docs/research/nanokernel-map.md.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import generate  # noqa: E402
import symbuild  # noqa: E402

REPO = generate.REPO
BOARD = "symbian/qemu/baseport/virt"
TOOLS = {"python": sys.executable, "clang": "clang", "llvm-ar": "llvm-ar", "ld-lld": "ld.lld", "g++": "g++"}


def map_sources() -> dict[str, dict[str, list[str]]]:
    """The map's "Source files" table: row -> column -> file names."""
    text = (REPO / "docs/research/nanokernel-map.md").read_text(encoding="utf-8")
    table = text.split("### Source files", 1)[1].split("\n\n", 2)[1].splitlines()
    head, _rule, *rows = [[cell.strip() for cell in row.strip("|").split("|")] for row in table]
    return {
        row[0]: {column: re.findall(r"`([\w/]+\.(?:cpp|cia|S))`", cell) for column, cell in zip(head[1:], row[1:])}
        for row in rows
    }


class NanokernelTest(unittest.TestCase):
    """The real .mmp files, read for each processor."""

    def sources(self, *defines: str) -> tuple[list[str], list[str]]:
        """Sources of nk_exe and of nkern, relative to the kernel's folder."""
        index = generate.index_files(REPO, [generate.KERNEL, BOARD])
        result = []
        for name in ("nk_exe", "nkern_sa"):
            mmp = symbuild.read_mmp_exact(
                REPO, f"{generate.KERNEL}/nkern/{name}.mmp", index, list(defines), [BOARD])
            result.append(sorted(s.removeprefix(generate.KERNEL + "/") for s in mmp.sources))
        return result[0], result[1]

    def expected(self, column: str, folder: str, *more: str) -> tuple[list[str], list[str]]:
        table = map_sources()
        entry = [f"nkern/{folder}/{name}" for name in table["`nk_exe`"][column]]
        nkern = [f"nkern/{name}" for name in table["`nkern`"]["Shared"]]
        nkern += [f"nkern/{folder}/{name}" for name in table["`nkern`"][column]]
        return sorted(entry), sorted([*nkern, *more])

    def test_arm_matches_the_map(self) -> None:
        self.assertEqual(self.sources("MARM"), self.expected("ARM", "arm", "common/arm/atomics.cia"))

    def test_x86_matches_the_map(self) -> None:
        table = map_sources()
        gcc, visual = table["Atomics, in `nkern`"]["x86"]
        memory = table["Memory functions"]["x86"]
        self.assertEqual(self.sources("X86", "GCC32"), self.expected("x86", "x86", gcc, *memory))
        self.assertEqual(self.sources("X86", "VC32"), self.expected("x86", "x86", visual))

    def test_win32_matches_the_map(self) -> None:
        self.assertEqual(self.sources("WINS"), self.expected("win32", "win32", "common/win32/atomics.cpp"))

    def test_aarch64_matches_the_map(self) -> None:
        table = map_sources()
        self.assertEqual(len(table["`nkern`"]["Shared"]), 6)
        more = table["Atomics, in `nkern`"]["AArch64"] + table["Memory functions"]["AArch64"]
        self.assertEqual(self.sources(*generate.DEFINES), self.expected("AArch64", "aarch64", *more))

    def test_nothing_is_missing(self) -> None:
        plan = generate.make_plan(REPO, BOARD, "out/test", generate.DEFINES)
        self.assertEqual((plan.missing_sources, plan.missing_folders), ([], []))

    def test_ninja_file_lists_every_source_and_ninja_accepts_it(self) -> None:
        plan = generate.make_plan(REPO, BOARD, "out/test", generate.DEFINES)
        tests = [lib.target for lib in plan.libs if lib.path.startswith("symbian/kernelhwsrv/kerneltest/")
                 and "/group/" in lib.path]
        self.assertEqual(len(tests), 264)
        ported = [lib for lib in plan.libs if generate.PORTED.match(lib.path)]  # they change with every task
        self.assertIn("bafl.dll", [lib.target for lib in ported])
        self.assertEqual([lib.target for lib in plan.libs if lib not in ported], ["_virt_nk_exe.lib", "_virt_nkern.lib", "_virt_nanokernel.elf",
                                                             "_virt_text.lib", "_virt_selftest.elf", "_virt_crash.elf",
                                                             "_virt_nktest_lib.lib", "_virt_nktest.elf", "_virt_hello.elf",
                                                             "_virt_kc_exe.lib", "_virt_ekern.exe", "evar.lib",
                                                             "eext.lib", "edev.lib", "ekll.lib", "_virt_boot.bin",
                                                             "_virt_ecust.dll", "_virt_power.dll", "_virt_options.dll",
                                                             "_virt_kerneltest.dll", "exstart.dll",
                                                             "eexe.lib", "edll.lib", "edllstub.lib", "euser.dll",
                                                             "_virt_hal.dll", "efsrv.dll", "efile.exe", "elocd.ldd",
                                                             "_virt_medint.pdd", "_virt_medvirtio.pdd", "_virt_lcd.dll",
                                                             "_virt_keyb.dll", "_virt_xyin.dll", "ekdata.dll",
                                                             "ektran.dll", "econs.dll", "edisp.dll", "domaincli.dll",
                                                             "domainpolicy.dll", "domainsrv.exe", "ewsrv.exe", "e32strt.exe",
                                                             "eshell.exe", "efat32.fsy", "_virt_ustart.lib",
                                                             "_virt_uhello.exe", "_virt_usertest.exe", "t_leave.exe",
                                                             "t_files.exe", "t_letters.exe", "t_disk.exe", "t_screen.exe", "t_input.exe", "_virt_runner.exe",
                                                             *tests,
                                                             "sgresource.dll", "t_window.exe", "t_app.exe", "t_avkon.exe", "t_home.exe", "hello.exe",
                                                             "mediaclientaudio.dll", "drmhelper.dll", "esock.dll", "lbs.dll",
                                                             "phoneclient.dll", "rfileloggerclient.dll"])
        text = generate.ninja_text(plan, TOOLS)
        compiled = re.findall(r"^build \S+\.o: (?:cxx|cc|as) (\S+) ", text, re.M)
        self.assertEqual(compiled, [f"out/test/{s}" if s.startswith("epoc32/") else s for lib in plan.libs for s in lib.sources])
        ninja = generate.find_tools(["ninja"])["ninja"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "build.ninja"
            path.write_text(text, encoding="utf-8")
            # A dry run would still read exports.txt, which this test does not write.
            run = subprocess.run([str(ninja), "-f", str(path), "-t", "targets", "all"],
                                 cwd=REPO, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        for lib in plan.libs:
            rule = ("join" if lib.targettype in generate.ROM_TYPES
                    else "ar" if lib.targettype in generate.LIBRARY_TYPES else "ld")
            self.assertIn(f"out/test/{lib.target}: {rule}", run.stdout)
        self.assertIn("out/test/rom/kernel.elf: rom", run.stdout)

    def test_only_our_own_code_is_cpp17(self) -> None:
        text = generate.ninja_text(generate.make_plan(REPO, BOARD, "out/test", generate.DEFINES), TOOLS)
        rules = re.findall(r"^build \S+\.o: cxx (\S+) .*\n  flags = (.*)$", text, re.M)
        self.assertGreater(len(rules), 10)
        for source, flags in rules:
            self.assertEqual("-std=gnu++17" in flags, source.startswith("symbian/qemu/"), source)


class WarningTest(unittest.TestCase):
    """What the compiler must refuse, with the real options and headers."""

    HEAD = "#include <e32cmn.h>\n#include <e32atomics.h>\n#include <e32btrace.h>\n"

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.clang = generate.find_tools(["clang"])["clang"]
        plan = generate.make_plan(REPO, BOARD, "out/x", generate.DEFINES)
        for path, source in plan.exports.items():
            (cls.root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / source, cls.root / path)

    def compile(self, code: str) -> subprocess.CompletedProcess[str]:
        test = self.root / "test.cpp"
        test.write_text(self.HEAD + code, encoding="utf-8")
        top = self.root / "epoc32/include"
        return subprocess.run(
            [str(self.clang), *generate.COMMON_FLAGS, *generate.KERNEL_FLAGS, *generate.VARIANT_FLAGS["debug"],
             *generate.CXX_FLAGS,
             "-D__KERNEL_MODE__", "-include", str(self.root / generate.PREINCLUDE),
             f"-I{top}", f"-I{top}/platform", "-fsyntax-only", str(test)],
            cwd=REPO, capture_output=True, text=True)

    def test_good_code_gives_no_warnings(self) -> None:
        run = self.compile("TUint32 Low(TAny* a) { return (TUint32)(T_UintPtr)a; }\n"
                           "TAny* Swap(TAny** a) { return __e32_atomic_swp_ord_ptr(a, 0); }\n"
                           "void Trace(TAny* a) { BTrace4(0, 0, a); }\n")
        self.assertEqual((run.returncode, run.stderr), (0, ""))

    def test_a_cut_pointer_is_an_error(self) -> None:
        for code in ("TUint32 F(TAny* a) { return (TUint32)a; }",
                     "TInt F(TInt64* a) { return (TInt)a; }",
                     "TUint32 F(TLinAddr a) { return a; }",
                     "TAny* F(TInt a) { return (TAny*)a; }",
                     "TInt64* F(TUint32 a) { return (TInt64*)a; }"):
            with self.subTest(code=code):
                run = self.compile(code + "\n")
                self.assertNotEqual(run.returncode, 0)
                self.assertRegex(run.stderr, r"error: .*\[-Werror,-W(shorten-64-to-32|.*-cast)\]")


class SmallTreeTest(unittest.TestCase):
    """A made-up package and board, to change one thing at a time."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.write("kern/bld.inf", "PRJ_EXPORTS\ninc/a.h SYMBIAN_OS_LAYER_PLATFORM_EXPORT_PATH(sub/)\n")
        self.write("kern/inc/a.h", "// a\n")
        self.write("kern/x.mmp", "TARGET x.lib\nTARGETTYPE klib\nSOURCE a.cpp b.S\nSYMBIAN_BASE_SYSTEMINCLUDE(sub)\n")
        self.write("kern/a.cpp", "")
        self.write("kern/b.S", "")
        self.write("board/bld.inf", "PRJ_MMPFILES\n../kern/x\n")

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())

    def plan(self) -> generate.Plan:
        return generate.make_plan(self.root, "board", "out/b", [], kernel="kern")

    def fails(self, message: str) -> None:
        with self.assertRaises(symbuild.BuildFileError) as caught:
            self.plan()
        self.assertIn(message, str(caught.exception))

    def test_complete_tree_misses_nothing(self) -> None:
        plan = self.plan()
        self.assertEqual((plan.missing_sources, plan.missing_folders), ([], []))
        self.assertEqual(plan.exports, {"epoc32/include/platform/sub/a.h": "kern/inc/a.h"})
        text = generate.ninja_text(plan, TOOLS)
        self.assertIn("build out/b/obj/x/kern/a.cpp.o: cxx kern/a.cpp | symbian/buildtools/sbsv3/known-warnings.txt || headers\n", text)
        self.assertIn("build out/b/obj/x/kern/b.S.o: as kern/b.S || headers\n", text)
        self.assertIn("-Iout/b/epoc32/include/platform/sub", text)
        self.assertIn(" -DNDEBUG ", text)

    def test_debug_build(self) -> None:
        plan = generate.make_plan(self.root, "board", "out/b-debug", [], kernel="kern", variant="debug")
        text = generate.ninja_text(plan, TOOLS)
        self.assertEqual((text.count(" -D_DEBUG"), text.count("NDEBUG")), (3, 0))  # C++, C and assembly

    def add_program(self, *lines: str) -> None:
        self.write("board/bld.inf", "PRJ_MMPFILES\n../kern/x\np\n")
        self.write("board/p.mmp", "\n".join(("TARGET p.elf", "TARGETTYPE standalone", "SOURCE main.cpp", *lines)) + "\n")
        self.write("board/main.cpp", "")
        self.write("board/board.ld", "")

    def test_a_program_is_linked_with_the_whole_library(self) -> None:
        self.add_program("STATICLIBRARY x.lib")
        text = generate.ninja_text(self.plan(), TOOLS)
        self.assertIn("ld.lld --fatal-warnings -T board/board.ld $options -o $out $in --whole-archive $libs\n", text)
        self.assertIn("build out/b/p.elf: ld out/b/obj/p/board/main.cpp.o | board/board.ld out/b/x.lib\n"
                      "  libs = out/b/x.lib\n", text)
        self.assertIn("\nbuild all: phony out/b/x.lib out/b/p.elf\n", text)

    def test_a_program_in_the_rom_is_user_code_with_its_first_library(self) -> None:
        self.write("board/bld.inf", "PRJ_MMPFILES\np\nq\nfirst\n")
        self.write("board/main.cpp", "")
        self.write("board/first.mmp", "TARGET eexe.lib\nTARGETTYPE lib\nSOURCE first.cpp\n")
        self.write("board/first.cpp", "")
        self.write("board/p.mmp", "TARGET p.exe\nTARGETTYPE exe\nSOURCE main.cpp\n")
        self.write("board/q.mmp", "TARGET q.dll\nTARGETTYPE dll\nFIRSTLIB eexe.lib\nSOURCE main.cpp\n")
        text = generate.ninja_text(self.plan(), TOOLS)
        self.assertNotIn("-mgeneral-regs-only", text)
        self.assertRegex(text, r"build out/b/p.exe: join .*out/b/eexe.lib")
        self.assertRegex(text, r"build out/b/q.dll: join .*out/b/eexe.lib")

    def test_two_files_with_one_name_have_their_own_folders(self) -> None:
        self.write("board/bld.inf", "PRJ_MMPFILES\n../kern/x\nx\n")
        self.write("board/x.mmp", "TARGET y.lib\nTARGETTYPE lib\nSOURCE main.cpp\n")
        self.write("board/main.cpp", "")
        self.assertEqual(self.plan().names, {"kern/x.mmp": "x", "board/x.mmp": "y"})
        self.write("board/x.mmp", "TARGET x.dll\nTARGETTYPE lib\nSOURCE main.cpp\n")
        self.assertEqual(len(set(self.plan().names.values())), 2)

    def add_component(self) -> None:
        """A package besides the kernel's, with a header, a C file and a resource."""
        self.write("symbian/components.txt", "# list\nui  part  group/bld.inf\n")
        self.write("symbian/ui/part/group/bld.inf", "PRJ_EXPORTS\n#ifdef SYMBIAN_SECURE_ECOM\n../inc/ui.h\n#endif\n../inc/gone.h\n")
        self.write("symbian/ui/part/inc/ui.h", "")
        self.write("symbian/ui/part/src/ui.c", "")
        self.write("symbian/ui/part/src/ui.rss", '#include "other.rsg"\n')
        self.write("symbian/ui/part/group/ui.mmp", "TARGET ui.dll\nTARGETTYPE plugin3\nSOURCEPATH ../src\nSOURCE ui.c\n"
                                                   "START RESOURCE ui.rss\nTARGET Main.rsc\nHEADER\nEND\n")
        self.write("board/edll.mmp", "TARGET edll.lib\nTARGETTYPE lib\nSOURCE main.cpp\n")
        self.write("board/main.cpp", "")
        self.write("board/bld.inf", "PRJ_MMPFILES\nedll\n../symbian/ui/part/group/ui\n")

    def test_a_component(self) -> None:
        self.add_component()
        plan = self.plan()
        self.assertEqual(plan.exports["epoc32/include/ui.h"], "symbian/ui/part/inc/ui.h")  # gone.h was not imported
        text = generate.ninja_text(plan, TOOLS)
        flags = re.search(r"^build out/b/obj/ui/\S+: cc symbian/ui/part/src/ui.c .*\n  flags = (.*)$", text, re.M)
        self.assertIn("-DSYMBIAN_SECURE_ECOM", flags[1])
        self.assertIn("-Werror=int-to-pointer-cast", flags[1])
        self.assertNotIn("SYMBIAN_SECURE_ECOM", re.search(r"^build out/b/obj/edll/.*\n  flags = (.*)$", text, re.M)[1])
        self.assertRegex(text, r"build out/b/z/resource/plugins/main\.rsc out/b/epoc32/include/main\.rsg: rcomp ")
        facts = json.loads(generate.programs_json(self.root, plan))["ui.dll"]
        self.assertEqual((facts["type"], facts["resources"]), ("plugin", ["resource/plugins/main.rsc"]))

    def test_a_list_of_features_comes_before_every_file_of_a_component(self) -> None:
        self.add_component()
        self.write("symbian/ui/part/group/bld.inf", "PRJ_EXPORTS\n#if defined(SBSV2) && defined(RD_NEW)\n../inc/ui.h\n#endif\n")
        self.write("kern/bld.inf", "PRJ_EXPORTS\ninc/a.h\ninc/bldvariant.hrh  /epoc32/include/bldvariant.hrh\n")
        self.write("kern/inc/bldvariant.hrh", "#define RD_NEW\n#define RD_COUNT 2\n")
        self.write("symbian/ui/part/group/ui.mmp", "TARGET ui.dll\nTARGETTYPE dll\nSOURCEPATH ../src\nSOURCE ui.c\n"
                                                   "#ifdef RD_NEW\nMACRO SAW_IT\n#endif\n")
        plan = self.plan()
        self.assertIn("epoc32/include/ui.h", plan.exports)
        self.assertEqual([lib.macros for lib in plan.libs if lib.target == "ui.dll"], [["SAW_IT"]])
        flags = dict(re.findall(r"^build out/b/obj/(\w+)/.*\n  flags = (.*)$", generate.ninja_text(plan, TOOLS), re.M))
        self.assertIn("-include out/b/epoc32/include/bldvariant.hrh", flags["ui"])
        self.assertNotIn("-include", flags["edll"])

    def test_a_header_written_with_other_capital_letters_is_found(self) -> None:
        self.add_component()
        self.write("symbian/ui/part/src/ui.c", '#include <UI.h>\n#include <Main.rsg>\n  # include "../inc/Ui.h"\n#include <ui.h>\n')
        plan = self.plan()
        self.assertEqual(plan.spellings, {"epoc32/include/UI.h": "epoc32/include/ui.h",
                                          "epoc32/include/Main.rsg": "epoc32/include/main.rsg", "symbian/ui/part/inc/UI.h": "symbian/ui/part/inc/ui.h",
                                          "symbian/ui/part/inc/Ui.h": "symbian/ui/part/inc/ui.h"})
        made = json.loads(generate.spellings_json(plan))["roots"]
        self.assertEqual(made[0]["name"], "out/b/epoc32/include")
        self.assertIn({"name": "UI.h", "type": "file", "external-contents": "out/b/epoc32/include/ui.h"}, made[0]["contents"])
        self.assertIn("-ivfsoverlay out/b/spellings.json", generate.ninja_text(plan, TOOLS))

    def test_a_folder_written_with_other_capital_letters_is_found(self) -> None:
        self.add_component()
        self.write("symbian/ui/part/group/ui.mmp", "TARGET ui.dll\nTARGETTYPE dll\nSOURCEPATH ../Src\nSOURCE UI.c\nUSERINCLUDE ../Inc\n")
        ui = next(lib for lib in self.plan().libs if lib.target == "ui.dll")
        self.assertEqual((ui.sources, ui.user), (["symbian/ui/part/src/ui.c"], ["symbian/ui/part/inc"]))

    def test_an_icon_file(self) -> None:
        self.add_component()
        self.write("symbian/ui/part/group/bld.inf", "PRJ_EXTENSIONS\nSTART EXTENSION s60/mifconv\nOPTION TARGETFILE ui.mif\n"
                                                    "OPTION HEADERFILE ui.mbg\nOPTION SOURCEDIR ../icons\n"
                                                    "OPTION SOURCEFILE list.txt\nEND\n")
        self.write("symbian/ui/part/group/list.txt", "/c8,8 one.svg\n")
        text = generate.ninja_text(self.plan(), TOOLS)
        made = re.search(r"^build (.*): mif \| .*\n  made = (.*)\n  name = ui.mif\n  icons = (.*)$", text, re.M)
        self.assertEqual(made[1], "out/b/z/resource/apps/ui.mif out/b/epoc32/include/ui.mbg out/b/z/resource/apps/ui.mbm")
        self.assertEqual(made[2], "--mif out/b/z/resource/apps/ui.mif --mbg out/b/epoc32/include/ui.mbg")
        self.assertRegex(made[3], r"^--from symbian/ui/part/icons --from \S+Icons\.zip .* -- symbian/ui/part/group/list\.txt$")

    def test_the_boards_own_list_may_have_icons(self) -> None:
        self.add_component()
        self.write("board/bld.inf", "PRJ_MMPFILES\nedll\nPRJ_EXTENSIONS\nSTART EXTENSION s60/mifconv\nOPTION TARGETFILE own.mif\n"
                                    "OPTION SOURCEDIR ../symbian/ui/part/icons\nOPTION SOURCES -c8,8 one.svg\nEND\n")
        self.assertRegex(generate.ninja_text(self.plan(), TOOLS), r"(?m)^build out/b/z/resource/apps/own\.mif \S+: mif ")

    def test_a_theme(self) -> None:
        self.add_component()
        self.assertNotIn("rule skin", generate.ninja_text(self.plan(), TOOLS))  # no need of a compiler for the PC
        self.write("symbian/ui/part/group/bld.inf", "PRJ_EXTENSIONS\n" + "".join(
            f"START EXTENSION skins/skingenerator\nOPTION AKNSSKINNAME {name}\nOPTION AKNSSKINREALNAME {name}Skin\n"
            f"OPTION AKNSSKINUID 101F84B9\nOPTION AKNSSRCDIR ../theme\nEND\n" for name in ("Blue", "Packed")))
        self.write("symbian/ui/part/theme/Blue.txt", "")  # the other one's text is not there
        text = generate.ninja_text(self.plan(), TOOLS)
        made = re.findall(r"^build (.*): skin (\S+) .*\n  name = (.*)\n  flags = (.*)$", text, re.M)
        self.assertEqual(len(made), 1)
        self.assertEqual(made[0][:3], ("out/b/z/private/10207114/import/101f84b9/blueskin.skn out/b/z/resource/skins/101f84b9/blueskin.mif "
                                       "out/b/z/resource/skins/101f84b9/blueskin.mbm", "symbian/ui/part/theme/Blue.txt", "blueskin"))
        self.assertIn("--icons symbian/uiresources/uigraphics/Icons/data/Icons.zip", made[0][3])
        self.assertRegex(text, r"(?m)^build out/b/tools/AknSkinDescCompiler_NR\.exe: hostcxx ")

    def test_an_export_into_symbians_own_tree_goes_beside_the_headers(self) -> None:
        self.add_component()
        self.write("symbian/ui/part/group/bld.inf", "PRJ_EXPORTS\n../inc/ui.h |../src/copy.h\n")
        self.write("symbian/ui/part/group/ui.mmp", "TARGET ui.dll\nTARGETTYPE dll\nSOURCEPATH ../src\nSOURCE ui.c\nUSERINCLUDE ../src\n")
        plan = self.plan()
        self.assertEqual(plan.exports["epoc32/tree/symbian/ui/part/src/copy.h"], "symbian/ui/part/inc/ui.h")
        self.assertIn("-iquote symbian/ui/part/src -idirafter symbian/ui/part/src -iquote out/b/epoc32/tree/symbian/ui/part/src",
                      generate.ninja_text(plan, TOOLS))

    def test_two_programs_may_share_a_resource_but_not_its_name(self) -> None:
        self.add_component()
        mmp = "TARGET two.dll\nTARGETTYPE plugin\nSOURCEPATH ../src\nSOURCE ui.c\nSTART RESOURCE {}\nTARGET main.rsc\nHEADER\nEND\n"
        self.write("symbian/ui/part/src/two.rss", "")
        self.write("board/bld.inf", "PRJ_MMPFILES\nedll\n../symbian/ui/part/group/ui\n../symbian/ui/part/group/two\n")
        self.write("symbian/ui/part/group/two.mmp", mmp.format("ui.rss"))
        self.assertEqual(generate.ninja_text(self.plan(), TOOLS).count(": rcomp "), 1)
        self.write("symbian/ui/part/group/two.mmp", mmp.format("two.rss"))
        with self.assertRaisesRegex(symbuild.BuildFileError, "two resources make"):
            generate.ninja_text(self.plan(), TOOLS)

    def test_a_resource_waits_for_what_a_header_written_by_hand_includes(self) -> None:
        self.add_component()
        self.write("symbian/ui/part/src/two.rss", "#include <all.rsg>\n")
        self.write("symbian/ui/part/inc/all.rsg", "#include <main.rsg>\n")  # as Symbian's eikon.rsg
        self.write("symbian/ui/part/group/two.mmp", "TARGET two.dll\nTARGETTYPE plugin\nSOURCEPATH ../src\nSOURCE ui.c\n"
                                                    "START RESOURCE two.rss\nEND\n")
        self.write("board/bld.inf", "PRJ_MMPFILES\nedll\n../symbian/ui/part/group/ui\n../symbian/ui/part/group/two\n")
        self.assertRegex(generate.ninja_text(self.plan(), TOOLS), r"(?m): rcomp symbian/ui/part/src/two\.rss \|.* out/b/epoc32/include/main\.rsg ")

    def test_a_string_table_becomes_a_source_and_a_header(self) -> None:
        self.add_component()
        self.write("symbian/ui/part/src/Words.st", "stringtable Words\nEOne one\n")
        mmp = "TARGET {}.dll\nTARGETTYPE plugin\nSOURCEPATH ../src\nSTART STRINGTABLE {}\nEXPORTPATH /epoc32/include\nEND\nSOURCE ui.c\n"
        self.write("symbian/ui/part/group/two.mmp", mmp.format("two", "words.st"))
        self.write("board/bld.inf", "PRJ_MMPFILES\nedll\n../symbian/ui/part/group/ui\n../symbian/ui/part/group/two\n")
        plan = self.plan()
        text = generate.ninja_text(plan, TOOLS)
        self.assertIn("build out/b/epoc32/stringtables/words.cpp out/b/epoc32/include/words.h: strings symbian/ui/part/src/Words.st | "
                      "symbian/buildtools/resources/stringtable.py\n"
                      "  made = --cpp out/b/epoc32/stringtables/words.cpp --header out/b/epoc32/include/words.h\n", text)
        self.assertRegex(text, r"build out/b/obj/two/epoc32/stringtables/words\.cpp\.o: cxx out/b/epoc32/stringtables/words\.cpp .*headers\n")
        self.assertRegex(text, r"(?m)^build headers: .* out/b/epoc32/include/words\.h")
        self.assertEqual(plan.missing_sources, [])
        # Programs may share a table, but not the name of one.
        self.write("symbian/ui/part/group/three.mmp", mmp.format("three", "Words.st"))
        self.write("board/bld.inf", "PRJ_MMPFILES\nedll\n../symbian/ui/part/group/ui\n../symbian/ui/part/group/two\n../symbian/ui/part/group/three\n")
        self.assertEqual(generate.ninja_text(self.plan(), TOOLS).count(": strings "), 1)
        self.write("symbian/ui/part/inc/words.st", "stringtable Words\nETwo two\n")
        self.write("symbian/ui/part/group/three.mmp", mmp.format("three", "../inc/words.st"))
        with self.assertRaisesRegex(symbuild.BuildFileError, "two string tables make"):
            generate.ninja_text(self.plan(), TOOLS)

    def test_options_reach_only_their_own_program(self) -> None:
        self.add_program("SOURCE start.S", "OPTION CLANG -ffunction-sections", "LINKEROPTION CLANG --gc-sections")
        self.write("board/start.S", "")
        text = generate.ninja_text(self.plan(), TOOLS)
        self.assertEqual(re.findall(r"^build out/b/obj/(\S+): .*\n  flags = (.*)$", text, re.M),
                         [("x/kern/a.cpp.o", "$x_flags"), ("x/kern/b.S.o", "$x_flags"),
                          ("p/board/main.cpp.o", "$p_flags -ffunction-sections"), ("p/board/start.S.o", "$p_flags")])
        self.assertEqual(re.findall(r"^  options = .*$", text, re.M), ["  options = --gc-sections"])
        self.assertIn("p/board/start.S.o | board/board.ld\n  libs = \n  options = --gc-sections\n", text)

    def test_user_code_has_its_own_flags(self) -> None:
        self.write("board/bld.inf", "PRJ_MMPFILES\n../kern/x\nu\n")
        self.write("board/u.mmp", "TARGET u.lib\nTARGETTYPE lib\nSOURCE u.cpp\n")
        self.write("board/u.cpp", "")
        text = generate.ninja_text(self.plan(), TOOLS)
        kernel, user = re.findall(r"^\w_flags = (.*)$", text, re.M)
        self.assertIn("-mgeneral-regs-only", kernel)
        self.assertNotIn("-mgeneral-regs-only", user)
        self.assertEqual(text.count("-mgeneral-regs-only"), 1)  # not in the rules, which serve both
        self.assertIn("build out/b/u.lib: ar out/b/obj/u/board/u.cpp.o\n", text)
        # Only user code has exceptions, and only its C++ files get the options for them.
        self.assertEqual(re.findall(r"^  flags = (.*-fexceptions.*)$", text, re.M),
                         ["$u_flags -fexceptions -fdata-sections -fPIE"])

    def test_programs_for_a_rom(self) -> None:
        self.write("board/bld.inf", "PRJ_MMPFILES\n../kern/x\n../kern/eext\next\n")
        self.write("board/ext.mmp", "TARGET ext.dll\nTARGETTYPE kext\nSOURCE main.cpp\nLIBRARY ekern.lib\n"
                                    "STATICLIBRARY x.lib\nDEFFILE ../~/ext.def\nUID 0x1000008d 5\nCAPABILITY all\n")
        self.write("board/main.cpp", "")
        self.write("kern/eext.mmp", "TARGET other.lib\nTARGETTYPE klib\nSOURCE a.cpp\n")
        self.fails("board/ext.mmp: no .mmp makes eext.lib")
        self.write("kern/eext.mmp", "TARGET eext.lib\nTARGETTYPE klib\nSOURCE a.cpp\n")
        self.write("eabi/extu.def", "")
        for name in ("a.oby", "b.iby", "notes.txt"):
            self.write(f"board/rom/{name}", "")
        plan = self.plan()
        text = generate.ninja_text(plan, TOOLS)
        self.assertIn("ld.lld --fatal-warnings -r -o $out $in --whole-archive $first --no-whole-archive $libs\n", text)
        self.assertIn("build out/b/ext.dll: join out/b/obj/ext/board/main.cpp.o | out/b/eext.lib out/b/x.lib\n"
                      "  first = out/b/eext.lib\n  libs = out/b/x.lib\n", text)
        self.assertRegex(text, r"\nbuild out/b/rom/a\.elf: rom board/rom/a\.oby \| out/b/programs\.json "
                               r"(?:\S+\.py \$\n +){4}board/rom/b\.iby \$\n +board/rom/notes\.txt \$\n +out/b/ext\.dll\n")
        self.assertIn("\nbuild all: phony out/b/x.lib out/b/eext.lib out/b/ext.dll out/b/rom/a.elf\n", text)
        self.assertEqual(json.loads(generate.programs_json(self.root, plan)), {"ext.dll": {
            "type": "kext", "libraries": ["ekern.lib"], "def": "eabi/extu.def", "uid": ["0x1000008d", "5"],
            "capability": ["all"], "resources": []}})

    def test_programs_with_exports(self) -> None:
        """Symbian's file server: a program that other programs link to. Without a DEFFILE, the
        numbers of its functions are in the file that has its name."""
        self.write("board/bld.inf", "PRJ_MMPFILES\n../kern/x\n../kern/eexe\n../kern/edll\n../kern/edllstub\np\nq\nr\ns\n")
        for name in ("eexe", "edll", "edllstub"):
            self.write(f"kern/{name}.mmp", f"TARGET {name}.lib\nTARGETTYPE lib\nSOURCE a.cpp\n")
        self.write("board/p.mmp", "TARGET p.exe\nTARGETTYPE exexp\nSOURCE main.cpp\n")
        self.write("board/q.mmp", "TARGET q.fsy\nTARGETTYPE fsy\nSOURCE main.cpp\n")
        self.write("board/main.cpp", "")
        self.write("eabi/pu.def", "")
        self.write("board/r.mmp", "TARGET r.dll\nTARGETTYPE dll\nNOSTRICTDEF\nSOURCE main.cpp\n")
        self.write("board/s.mmp", "TARGET s.dll\nTARGETTYPE dll\nSOURCE main.cpp\n")
        for name in ("r", "ru", "s", "su"):
            self.write(f"eabi/{name}.def", "")
        plan = self.plan()
        self.assertRegex(generate.ninja_text(plan, TOOLS), r"build out/b/q.fsy: join .*out/b/edll.lib.*out/b/edllstub.lib")
        programs = json.loads(generate.programs_json(self.root, plan))
        self.assertEqual((programs["p.exe"]["type"], programs["p.exe"]["def"]), ("exe", "eabi/pu.def"))
        self.assertEqual((programs["q.fsy"]["type"], programs["q.fsy"]["def"]), ("fsy", ""))
        # Symbian adds a u to the name of the file, unless the .mmp says NOSTRICTDEF
        self.assertEqual((programs["r.dll"]["def"], programs["s.dll"]["def"]), ("eabi/r.def", "eabi/su.def"))
        self.assertNotIn("nostrictdef", programs["r.dll"])
        # in the letter case that the file has, or Linux does not find it
        (self.root / "eabi/su.def").rename(self.root / "eabi/SU.DEF")
        self.assertEqual(json.loads(generate.programs_json(self.root, plan))["s.dll"]["def"], "eabi/SU.DEF")
        # and the version, if the DLL's own name has it
        self.write("bmarm/oldu.def", "")  # names that no compiler of today makes
        self.write("board/s.mmp", "TARGET s.dll\nTARGETTYPE dll\nSOURCE main.cpp\nDEFFILE ../bmarm/old.def\n")
        self.assertEqual(json.loads(generate.programs_json(self.root, self.plan()))["s.dll"]["def"], "")
        self.write("board/s.mmp", "TARGET s.dll\nTARGETTYPE dll\nSOURCE main.cpp\nVERSION 1.2 explicit\nDEFFILE s.def\n")
        self.write("eabi/s{00010002}u.def", "")
        programs = json.loads(generate.programs_json(self.root, self.plan()))
        self.assertEqual(programs["s{00010002}.dll"]["def"], "eabi/s{00010002}u.def")
        # A package can export the file.
        self.write("kern/bld.inf", "PRJ_EXPORTS\ninc/a.h SYMBIAN_OS_LAYER_PLATFORM_EXPORT_PATH(sub/)\ninc/tu.def /epoc32/include/def/tu.def\n")
        self.write("kern/inc/tu.def", "")
        self.write("board/s.mmp", "TARGET s.dll\nTARGETTYPE dll\nSOURCE main.cpp\nDEFFILE /epoc32/include/def/t.def\n")
        programs = json.loads(generate.programs_json(self.root, self.plan()))
        self.assertEqual(programs["s.dll"]["def"], "kern/inc/tu.def")

    def test_libraries_of_the_debug_build(self) -> None:
        self.write("board/bld.inf", "PRJ_MMPFILES\n../kern/eexe\np\n")
        self.write("kern/eexe.mmp", "TARGET eexe.lib\nTARGETTYPE lib\nSOURCE a.cpp\n")
        self.write("board/p.mmp", "TARGET p.exe\nTARGETTYPE exe\nSOURCE main.cpp\nLIBRARY a.lib\nDEBUGLIBRARY b.lib a.lib\n")
        self.write("board/main.cpp", "")
        for variant, libraries in (("release", ["a.lib"]), ("debug", ["a.lib", "b.lib"])):
            plan = generate.make_plan(self.root, "board", "out/b", [], kernel="kern", variant=variant)
            self.assertEqual(json.loads(generate.programs_json(self.root, plan))["p.exe"]["libraries"], libraries)

    def test_link_errors(self) -> None:
        self.add_program("STATICLIBRARY y.lib")
        self.fails("board/p.mmp: no .mmp makes y.lib")
        self.add_program("STATICLIBRARY p.elf")
        self.fails("board/p.mmp: no .mmp makes p.elf")
        (self.root / "board/board.ld").unlink()
        self.write("board/p.mmp", "TARGET p.elf\nTARGETTYPE standalone\nSOURCE main.cpp\n")
        self.fails("no linker script board/board.ld")
        for kind in ("klib", "lib"):
            self.write("kern/x.mmp", f"TARGET x.lib\nTARGETTYPE {kind}\nSOURCE a.cpp\nSTATICLIBRARY z.lib\n")
            self.fails("a library cannot have a STATICLIBRARY")
            self.write("kern/x.mmp", f"TARGET x.lib\nTARGETTYPE {kind}\nSOURCE a.cpp\nLINKEROPTION CLANG --z\n")
            self.fails("a library cannot have a LINKEROPTION")

    def test_missing_files_are_listed_and_left_out_of_ready(self) -> None:
        (self.root / "kern/b.S").unlink()
        self.write("kern/x.mmp", "TARGET x.lib\nTARGETTYPE klib\nSOURCE a.cpp b.S\nUSERINCLUDE none\n")
        plan = self.plan()
        self.assertEqual((plan.missing_sources, plan.missing_folders), (["kern/b.S"], ["kern/none"]))
        self.assertIn("\nbuild ready: phony out/b/obj/x/kern/a.cpp.o\n", generate.ninja_text(plan, TOOLS))

    def test_errors(self) -> None:
        self.write("kern/x.mmp", "TARGET x.dll\nTARGETTYPE pdl\nSOURCE a.cpp\n")
        self.fails("unsupported TARGETTYPE pdl")
        self.write("kern/x.mmp", "TARGET x.lib\nTARGETTYPE klib\nSOURCE a.cia\n")
        self.fails("no rule to compile kern/a.cia")
        self.write("kern/x.mmp", "TARGET x.lib\nTARGETTYPE klib\n")
        self.fails("no SOURCE files")
        self.write("board/bld.inf", "PRJ_MMPFILES\n../kern/gone\n")
        self.fails("../kern/gone.mmp not found".removeprefix("../"))
        self.write("board/bld.inf", "PRJ_EXPORTS\n")
        self.fails("lists no .mmp files")
        self.write("kern/bld.inf", "PRJ_EXPORTS\ninc/gone.h\n")
        self.fails("cannot export: kern/bld.inf: inc/gone.h")

    def test_exports_are_copied_updated_and_removed(self) -> None:
        def copy() -> None:
            generate.write_plan(self.root, self.plan(), TOOLS)
            generate.copy_exports(self.root, self.root / "out/b/exports.txt")

        a = self.root / "out/b/epoc32/include/platform/sub/a.h"
        copy()
        self.assertEqual(a.read_bytes(), b"// a\n")
        before = a.stat().st_mtime_ns
        copy()
        self.assertEqual(a.stat().st_mtime_ns, before)  # unchanged, so nothing is rebuilt
        self.write("kern/inc/a.h", "// new\n")
        copy()
        self.assertEqual(a.read_bytes(), b"// new\n")
        self.write("kern/bld.inf", "PRJ_EXPORTS\ninc/a.h SYMBIAN_OS_LAYER_PLATFORM_EXPORT_PATH(sub/b.h)\n")
        copy()
        self.assertFalse(a.exists())
        self.assertTrue(a.with_name("b.h").is_file())

    def test_the_system_call_headers_are_made_and_kept(self) -> None:
        self.assertNotIn(": genexec", generate.ninja_text(self.plan(), TOOLS))  # no list, no headers
        self.write("kern/kernel/execs.txt", "slow {\n\tname = One\n}\n")
        plan = self.plan()
        text = generate.ninja_text(plan, TOOLS)
        made = "epoc32/include/platform/"
        self.assertIn(f"build out/b/{made}exec_enum.h out/b/{made}exec_user.h out/b/{made}kernel/exec_kernel.h: "
                      "genexec kern/kernel/execs.txt | symbian/buildtools/sbsv3/genexec.py\n", text)
        self.assertRegex(text, r"build exports: phony [^|]*exec_kernel\.h\n")
        self.assertIn("build headers: phony exports", text)
        generate.write_plan(self.root, plan, TOOLS)
        self.write(f"out/b/{made}exec_enum.h", "made")
        self.write(f"out/b/{made}exec_old.h", "left over")
        generate.copy_exports(self.root, self.root / "out/b/exports.txt")
        self.assertTrue((self.root / f"out/b/{made}exec_enum.h").exists())
        self.assertFalse((self.root / f"out/b/{made}exec_old.h").exists())

    def test_a_changed_build_drops_the_old_library(self) -> None:
        generate.write_plan(self.root, self.plan(), TOOLS)
        self.write("out/b/x.lib", "old")
        generate.write_plan(self.root, self.plan(), TOOLS)
        self.assertTrue((self.root / "out/b/x.lib").exists())
        self.write("kern/x.mmp", "TARGET x.lib\nTARGETTYPE klib\nSOURCE a.cpp\n")
        generate.write_plan(self.root, self.plan(), TOOLS)
        self.assertFalse((self.root / "out/b/x.lib").exists())


if __name__ == "__main__":
    unittest.main()
