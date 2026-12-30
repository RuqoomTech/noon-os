# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Tests for deps.py. Run: py -3 -m unittest discover -s symbian/buildtools/audit -v"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sbsv3"))

import deps  # noqa: E402
import symbuild  # noqa: E402

ROOT = "oss.FCL.sf.mw.root"

# Package -> {path: text}. A text of None is listed in the index but not checked out
# (the package is a sparse, build-files-only clone).
PACKAGES: dict[str, dict[str, str | None]] = {
    ROOT: {
        "group/bld.inf": "PRJ_MMPFILES\nroot.mmp\nPRJ_TESTMMPFILES\nroottest.mmp\n",
        "group/root.mmp": (
            "TARGET\t\troot.dll\n"
            "TARGETTYPE\tdll\n"
            "MW_LAYER_SYSTEMINCLUDE\n"
            "SOURCEPATH\t../src\n"
            "SOURCE\t\troot.cpp\n"
            "START RESOURCE ../data/root.rss\n"
            "HEADER\n"
            "TARGETPATH resource/apps\n"
            "END\n"
            "LIBRARY\t\tA.LIB b.lib d.lib\n"
            "LIBRARY\t\tgone.lib\n"
            "STATICLIBRARY\tc.lib\n"
        ),
        "group/roottest.mmp": "TARGET roottest.exe\nLIBRARY unused.lib\n",
        "src/root.cpp": (
            "#include <a.h>\n"
            "#include <root.rsg>\n"
            "#include <icons.mbg>\n"
            "#include <pub.h>\n"
            "#include <nowhere.h>\n"
        ),
        "data/root.rss": "// resource\n",
    },
    "oss.FCL.sf.mw.a": {
        "group/bld.inf": (
            "PRJ_EXPORTS\n../inc/a.h\tMW_LAYER_PLATFORM_EXPORT_PATH(a.h)\n"
            "PRJ_MMPFILES\na\n"  # no .mmp extension, which bld.inf allows
        ),
        "group/a.mmp": "TARGET a.dll\nTARGETTYPE dll\nLIBRARY c.lib\n",
        "inc/a.h": None,
    },
    "oss.FCL.sf.mw.b": {
        "group/bld.inf": "PRJ_MMPFILES\nb.mmp\n",
        "group/b.mmp": "TARGET b.dll\nTARGETTYPE dll\n",
    },
    "oss.FCL.sf.os.c": {
        "group/bld.inf": "PRJ_MMPFILES\nc.mmp\n",
        "group/c.mmp": "TARGET c.lib\nTARGETTYPE lib\n",
    },
    "oss.FCL.sf.mw.icons": {
        "group/bld.inf": "PRJ_EXTENSIONS\nPRJ_MMPFILES\ngnumakefile icons.mk\n",
        "group/icons.mk": "HEADERFILENAME=$(HEADERDIR)/icons.mbg\n",
    },
    "oss.FCL.sf.mw.unused": {
        "group/bld.inf": "PRJ_MMPFILES\nunused.mmp\n",
        "group/unused.mmp": "TARGET unused.dll\nTARGETTYPE dll\n",
        "inc/orphan.h": None,  # in the tree, exported by nothing
    },
    # Fully fetched; its build files use the features the real packages need.
    "oss.FCL.sf.mw.d": {
        "group/bld.inf": (
            "#define LOCAL_FOLDER(P) ../##P\n"
            "PRJ_EXPORTS\n"
            "LOCAL_FOLDER(inc/d.h)\tMW_LAYER_PLATFORM_EXPORT_PATH(d.h)\n"
            "../inc/dl.h\t|../shared/dl.h\n"  # '|' exports into the source tree
            "PRJ_MMPFILES\n"
            "#ifdef __D_TESTCFG__\n"
            "dtest.mmp\n"
            "#else\n"
            "d/d.mmp\n"
            "#endif\n"
        ),
        "group/common.mmpi": (  # relative to this file, not to d/d.mmp
            "MW_LAYER_SYSTEMINCLUDE\n"
            "USERINCLUDE ../shared\n"
            "SOURCEPATH ../src\n"
        ),
        "group/d/d.mmp": (
            '#include "../common.mmpi"\n'
            "#ifndef __D_TESTCFG__\n"
            "TARGET d.dll\n"
            "#else\n"
            "TARGET d_test.dll\n"
            "LIBRARY dtest.lib\n"
            "#endif\n"
            "TARGETTYPE dll\n"
            "SOURCE d1.cpp \\\n"
            "\td2.cpp\n"
            "#if defined(WINSCW)\n"
            "LIBRARY emulator.lib\n"
            "#endif\n"
        ),
        "inc/d.h": "// d\n",
        "inc/dl.h": "// dl\n",
        "src/d1.cpp": (
            '#include <d.h>\n'
            '#include "dl.h"\n'
            '#include "d1Traces.h"\n'
            "#include <QString>\n"
            "#include <ctype.h>\n"
            "#include <orphan.h>\n"
        ),
        "src/d2.cpp": "#include <lost.h>\n",
    },
    "oss.FCL.sf.os.libc": {
        "group/bld.inf": "PRJ_EXPORTS\n../inc/ctype.h\t/epoc32/include/stdapis/ctype.h\n",
        "inc/ctype.h": None,
    },
    deps.PUBLIC_API: {"epoc32/include/pub.h": None},
}
FULL = {ROOT, "oss.FCL.sf.mw.d"}  # every other package is a sparse clone


def make_upstream(up: Path) -> None:
    (up / "meta").mkdir()
    rows = []
    for name, files in PACKAGES.items():
        for rel, text in files.items():
            if text is not None:
                path = up / name / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="latin-1")
        if name not in FULL:
            git = up / name / ".git"
            git.mkdir(parents=True, exist_ok=True)
            (git / "config").write_text("[core]\n\tsparseCheckout = true\n")
        meta = {"name": name, "commit": "0" * 40, "truncated": False,
                "tree_bytes": 1024 * len(files), "files": {rel: 1024 for rel in files}}
        (up / "meta" / f"{name}.json").write_text(json.dumps(meta))
        rows.append({"name": name, "url": f"https://example.invalid/{name}", "size_kb": 2,
                     "layer": name.split(".")[3] if name.count(".") >= 4 else "API_REF"})
    (up / "repos.json").write_text(json.dumps(rows))


class WalkTest(unittest.TestCase):
    w: deps.Walk

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.up = Path(cls._tmp.name)
        make_upstream(cls.up)
        cls.w = deps.walk(cls.up, ROOT)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_needed_packages(self) -> None:
        self.assertEqual(
            set(self.w.needed),
            {ROOT, "oss.FCL.sf.mw.a", "oss.FCL.sf.mw.b", "oss.FCL.sf.os.c", "oss.FCL.sf.mw.icons",
             "oss.FCL.sf.mw.d"},
        )

    def test_depths_and_reasons(self) -> None:
        self.assertEqual(self.w.depth["oss.FCL.sf.os.c"], 1)  # STATICLIBRARY from the root
        self.assertTrue(self.w.needed["oss.FCL.sf.mw.a"].startswith("a.lib"))
        self.assertTrue(self.w.needed["oss.FCL.sf.mw.icons"].startswith("generated header icons.mbg"))

    def test_missing_library(self) -> None:
        # unused.lib is test-only; dtest.lib and emulator.lib sit in test and emulator
        # branches of d.mmp, which a device build skips.
        self.assertEqual(set(self.w.missing_libs), {"gone.lib"})

    def test_headers(self) -> None:
        self.assertEqual(set(self.w.headers_public_only), {"pub.h"})
        self.assertIn("oss.FCL.sf.mw.a", self.w.header_edges[ROOT])
        # root.rsg is generated; d.h and dl.h resolve (bld.inf macro, '|' export, and
        # paths relative to common.mmpi); lost.h is reached through a continued SOURCE line.
        self.assertEqual(
            {name: kind for name, (kind, _) in self.w.header_kind.items()},
            {"nowhere.h": "not_found", "lost.h": "not_found", "d1Traces.h": "generated",
             "QString": "other_platform", "ctype.h": "elsewhere", "orphan.h": "unexported"},
        )
        self.assertEqual(self.w.header_kind["ctype.h"][1], "epoc32/include/stdapis/ctype.h")
        self.assertEqual(self.w.header_kind["orphan.h"][1], "oss.FCL.sf.mw.unused/inc/orphan.h")

    def test_only_full_packages_are_header_walked(self) -> None:
        self.assertTrue(self.w.packages[ROOT].full)
        self.assertFalse(self.w.packages["oss.FCL.sf.mw.a"].full)

    def test_test_mmp_is_counted_not_walked(self) -> None:
        self.assertEqual(self.w.packages[ROOT].test_mmps, 1)
        self.assertEqual(self.w.mmps_reached, 5)  # root, a, b, c, d

    def test_package_states(self) -> None:
        states = {r: s for r, (s, _) in deps.package_states(self.w).items()}
        self.assertEqual(states["oss.FCL.sf.mw.d"], "source")
        self.assertEqual(states["oss.FCL.sf.mw.icons"], "headers")  # only a generated header
        # a.mmp has no SOURCE lines and is not data-only.
        self.assertEqual(states["oss.FCL.sf.mw.a"], "partial")

    def test_stubs(self) -> None:
        w = deps.walk(self.up, ROOT, stubs=["B.lib"])
        self.assertNotIn("oss.FCL.sf.mw.b", w.needed)
        self.assertEqual(w.stubbed, {"b.lib": {f"{ROOT}/group/root.mmp"}})
        self.assertIn("--stub b.lib", deps.markdown(w).splitlines()[0])

    def test_outputs(self) -> None:
        text = deps.markdown(self.w)
        self.assertIn("### Packages needed", text)
        self.assertIn("`gone.lib`", text)
        self.assertIn(f"(https://example.invalid/{ROOT}/blob/{'0' * 40}/group/root.mmp)", text)
        self.assertEqual(deps.to_json(self.w)["tree_bytes"], sum(
            self.w.packages[r].tree_bytes for r in self.w.needed))

    def test_report_section(self) -> None:
        section = deps.markdown(self.w).rstrip("\n") + "\n"
        heading = section.splitlines()[0]
        other = deps.GENERATED_HEADING + " --root other\n\nmore\n"
        report = "# Report\n\nText.\n\n" + section + "\n" + other
        self.assertEqual(deps.report_section(report, heading), section)
        self.assertIsNone(deps.report_section("# Report\n", heading))


class MmpTest(unittest.TestCase):
    def test_target_libraries_and_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "x.mmp").write_text(
                "TARGET Foo.DLL\nLIBRARY euser.lib\nDEBUGLIBRARY flogger.lib\n"
                "START RESOURCE foo.rss\nTARGET foo_reg\nHEADER\nEND\n"
                "START BITMAP icons.mbm\nHEADER\nSOURCE c8 a.bmp\nEND\n"
            )
            index = symbuild.FileIndex()
            index.add("x.mmp", "x.mmp")
            mmp = symbuild.parse_mmp(root, "x.mmp", index)
        self.assertEqual(mmp.target, "foo.dll")
        self.assertEqual(mmp.import_lib(), "foo.lib")
        self.assertEqual(mmp.libraries, {"euser.lib", "flogger.lib"})
        self.assertEqual(mmp.generated, {"foo_reg.rsg", "icons.mbg"})
        self.assertEqual(mmp.sources, [])  # SOURCE inside START BITMAP is not C++

    def test_every_target_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "x.mmp").write_text("#ifdef MS_CONFIG\nTARGET x_ms.dll\n#else\nTARGET x.dll\n#endif\n")
            index = symbuild.FileIndex()
            index.add("x.mmp", "x.mmp")
            mmp = symbuild.parse_mmp(root, "x.mmp", index, deps.DEVICE_BUILD)  # MS_CONFIG is unknown
        self.assertEqual(mmp.import_libs(), ["x_ms.lib", "x.lib"])

    def test_emulator_only_bld_inf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bld.inf").write_text("PRJ_PLATFORMS\nwinscw\nPRJ_MMPFILES\nx.mmp\n")
            (root / "x.mmp").write_text("TARGET x.dll\n")
            index = symbuild.FileIndex()
            for rel in ("bld.inf", "x.mmp"):
                index.add(rel, rel)
            for cond, expected in ((None, ["x.mmp"]), (deps.DEVICE_BUILD, [])):
                exports = symbuild.Exports()
                symbuild.parse_bld_inf(root, "bld.inf", index, exports, set(), cond=cond)
                self.assertEqual(exports.mmps, expected)


if __name__ == "__main__":
    unittest.main()
