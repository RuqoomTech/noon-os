# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Tests for deps.py. Run: py -3 -m unittest discover -s noon/tools/audit -v"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import audit  # noqa: E402
import deps  # noqa: E402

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
            "LIBRARY\t\tA.LIB b.lib\n"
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
    },
    deps.PUBLIC_API: {"epoc32/include/pub.h": None},
}


class WalkTest(unittest.TestCase):
    w: deps.Walk

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        up = Path(cls._tmp.name)
        (up / "meta").mkdir()
        rows = []
        for name, files in PACKAGES.items():
            for rel, text in files.items():
                if text is not None:
                    path = up / name / rel
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text, encoding="latin-1")
            if name != ROOT:  # every package but the root is a sparse clone
                git = up / name / ".git"
                git.mkdir(parents=True, exist_ok=True)
                (git / "config").write_text("[core]\n\tsparseCheckout = true\n")
            meta = {"name": name, "commit": "0" * 40, "truncated": False,
                    "tree_bytes": 1024 * len(files), "files": {rel: 1024 for rel in files}}
            (up / "meta" / f"{name}.json").write_text(json.dumps(meta))
            rows.append({"name": name, "url": f"https://example.invalid/{name}", "size_kb": 2,
                         "layer": name.split(".")[3] if name.count(".") >= 4 else "API_REF"})
        (up / "repos.json").write_text(json.dumps(rows))
        cls.w = deps.walk(up, ROOT)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_needed_packages(self) -> None:
        self.assertEqual(
            set(self.w.needed),
            {ROOT, "oss.FCL.sf.mw.a", "oss.FCL.sf.mw.b", "oss.FCL.sf.os.c", "oss.FCL.sf.mw.icons"},
        )

    def test_depths_and_reasons(self) -> None:
        self.assertEqual(self.w.depth["oss.FCL.sf.os.c"], 1)  # STATICLIBRARY from the root
        self.assertTrue(self.w.needed["oss.FCL.sf.mw.a"].startswith("a.lib"))
        self.assertTrue(self.w.needed["oss.FCL.sf.mw.icons"].startswith("generated header icons.mbg"))

    def test_missing_library(self) -> None:
        self.assertEqual(set(self.w.missing_libs), {"gone.lib"})  # unused.lib is test-only

    def test_headers(self) -> None:
        self.assertEqual(set(self.w.headers_public_only), {"pub.h"})
        self.assertEqual(set(self.w.headers_missing), {"nowhere.h"})  # root.rsg is generated
        self.assertIn("oss.FCL.sf.mw.a", self.w.header_edges[ROOT])

    def test_only_full_packages_are_header_walked(self) -> None:
        self.assertTrue(self.w.packages[ROOT].full)
        self.assertFalse(self.w.packages["oss.FCL.sf.mw.a"].full)

    def test_test_mmp_is_counted_not_walked(self) -> None:
        self.assertEqual(self.w.packages[ROOT].test_mmps, 1)
        self.assertEqual(self.w.mmps_reached, 4)  # root, a, b, c

    def test_outputs(self) -> None:
        text = deps.markdown(self.w)
        self.assertIn("### Packages needed", text)
        self.assertIn("`gone.lib`", text)
        self.assertEqual(deps.to_json(self.w)["tree_bytes"], sum(
            self.w.packages[r].tree_bytes for r in self.w.needed))


class MmpTest(unittest.TestCase):
    def test_target_libraries_and_generated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "x.mmp").write_text(
                "TARGET Foo.DLL\nLIBRARY euser.lib\nDEBUGLIBRARY flogger.lib\n"
                "START RESOURCE foo.rss\nTARGET foo_reg\nHEADER\nEND\n"
                "START BITMAP icons.mbm\nHEADER\nSOURCE c8 a.bmp\nEND\n"
            )
            index = audit.FileIndex()
            index.add("x.mmp", "x.mmp")
            mmp = audit.parse_mmp(root, "x.mmp", index)
        self.assertEqual(mmp.target, "foo.dll")
        self.assertEqual(mmp.import_lib(), "foo.lib")
        self.assertEqual(mmp.libraries, {"euser.lib", "flogger.lib"})
        self.assertEqual(mmp.generated, {"foo_reg.rsg", "icons.mbg"})
        self.assertEqual(mmp.sources, [])  # SOURCE inside START BITMAP is not C++


if __name__ == "__main__":
    unittest.main()
