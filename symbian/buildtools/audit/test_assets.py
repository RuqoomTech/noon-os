# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
"""Tests for assets.py. Run: py -3 -m unittest discover -s symbian/buildtools/audit -v"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import assets  # noqa: E402
import deps  # noqa: E402

ROOT = "oss.FCL.sf.mw.ui"
FONT = "oss.FCL.sf.mw.font"

# Package -> {path: text}. A text of None is listed in the index but not checked out.
PACKAGES: dict[str, dict[str, str | None]] = {
    ROOT: {
        "group/bld.inf": "PRJ_MMPFILES\nui.mmp\n",
        "group/ui.mmp": "TARGET ui.dll\nTARGETTYPE dll\nSOURCEPATH ../src\nSOURCE ui.cpp\nLIBRARY font.lib\n",
        "group/icons.mk": "MIFCONV=mifconv.exe\n",
        "src/ui.cpp": (
            "const TUid KUidFooInterface = { KFooInterfaceValue };\n"
            "void F()\n"
            "    {\n"
            "    REComSession::ListImplementationsL(KUidFooInterface, array);\n"
            "    REComSession::CreateImplementationL(aUid, key);\n"
            "    REComSession::ListImplementationsL(TUid::Uid(0x10000002), array);\n"
            "    }\n"
            '_LIT(KSkinLib, "skinsrv.dll");\n'
            "void G() { RLibrary lib; lib.Load(KSkinLib); }\n"
            '_LIT(KMyFont, "Series 60 Sans");\n'
            "TFontSpec spec;\n"
            "void H() { REComSession::ListImplementationsL(\n"  # argument on the next line
            "    KUidFooInterface, array); }\n"
        ),
        "rom/fontstest.iby": "data=ZRESOURCE\\Fonts\\t.gdr\tresource\\fonts\\t.gdr\n",
        "data/typefaces.xml": '<typeface_mapping role="Primary" family="Series 60 Sans" weight="bold">\n',
        "rom/fonts.iby": "data=ZRESOURCE\\Fonts\\s60snr.ttf\tresource\\fonts\\s60snr.ttf\n",
        "gfx/a.svg": "<svg/>\n",
        "gfx/b.bmp": "BM\n",
        "tsrc/t.svg": "<svg/>\n",
        "loc/ui.loc": '#define text_ok "Ok"\n',
        "layouts/abrw_pack.cpp": "// mirrored\n",
    },
    "oss.FCL.sf.mw.loc": {
        "group/bld.inf": "PRJ_MMPFILES\nelocl_language_ar.mmp\nelocl_region_sa.mmp\nelocl_region_de.mmp\n",
        "group/elocl_language_ar.mmp": "TARGET elocl_lan.037\nTARGETTYPE dll\nSOURCE ../src/language_ar.cpp\n",
        "group/elocl_region_sa.mmp": "TARGET elocl_reg.682\nTARGETTYPE dll\nSOURCE ../src/region_sa.cpp\n",
        "group/elocl_region_de.mmp": "TARGET elocl_reg.276\nTARGETTYPE dll\nSOURCE ../src/region_de.cpp\n",
        "src/language_ar.cpp": None,
        "src/region_sa.cpp": None,
        "src/region_de.cpp": None,
        "languages/PtiKeymappings_ITUT_37.mmp": None,
        "app/text_37.loc": None,
        "tsrc/test_37.loc": None,
    },
    FONT: {
        "group/bld.inf": "PRJ_MMPFILES\nfont.mmp\nplugin.mmp\nskinsrv.mmp\n",
        "group/font.mmp": "TARGET font.dll\nTARGETTYPE dll\n",
        "group/skinsrv.mmp": "TARGET skinsrv.dll\nTARGETTYPE dll\n",
        "group/plugin.mmp": (
            "TARGET fooplugin.dll\nTARGETTYPE PLUGIN\nSOURCEPATH ../src\nSOURCE p.cpp\n"
            "START RESOURCE ../data/10000010.rss\nEND\n"
        ),
        "inc/foo.hrh": "#define KFooInterfaceValue 0x10000001\n",
        "src/p.cpp": "// plugin\n",
        "data/10000010.rss": (
            "RESOURCE REGISTRY_INFO r { interfaces = { INTERFACE_INFO {\n"
            "interface_uid = KFooInterfaceValue;\n"
            'implementations = { IMPLEMENTATION_INFO { implementation_uid = 0x10000011; display_name = "One"; },\n'
            'IMPLEMENTATION_INFO { implementation_uid = 0x10000012; display_name = "Two"; } };\n'
            "} }; }\n"
        ),
        "tsrc/10000013.rss": "interface_uid = 0x10000001; implementation_uid = 0x10000013;\n",
        "fonts/test/x.ttf": "font\n",
    },
    "oss.FCL.sf.mw.outside": {
        "group/bld.inf": "PRJ_MMPFILES\nplugin2.mmp\n",
        "group/plugin2.mmp": "TARGET p2.dll\nTARGETTYPE plugin\nSTART RESOURCE 10000020.rss\nEND\n",
        "group/10000020.rss": "interface_uid = 0x10000002; implementation_uid = 0x10000021;\n",
    },
    "oss.FCL.sf.mw.sparse": {
        "group/bld.inf": "PRJ_MMPFILES\nsp.mmp\n",
        "group/sp.mmp": "TARGET sp.dll\nTARGETTYPE PLUGIN\nSTART RESOURCE sp.rss\nEND\n",
        "group/sp.rss": None,
    },
    "oss.FCL.sf.mw.tools": {
        "group/bld.inf": "PRJ_PLATFORMS\nTOOLS2\nPRJ_MMPFILES\nmifconv.mmp\n",
        "group/mifconv.mmp": "TARGET mifconv.exe\nTARGETTYPE exe\nSOURCEPATH ../src\nSOURCE mifconv.cpp\n",
        "bin/mifconv.exe": None,
    },
}
FULL = {ROOT, FONT, "oss.FCL.sf.mw.outside"}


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
        rows.append({"name": name, "url": f"https://example.invalid/{name}", "size_kb": 2, "layer": "mw"})
    (up / "repos.json").write_text(json.dumps(rows))


class AssetsTest(unittest.TestCase):
    a: assets.Assets

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.up = Path(cls._tmp.name)
        make_upstream(cls.up)
        cls.a = assets.scan(deps.walk(cls.up, ROOT), cls.up)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_mmp_resources(self) -> None:
        plugin = next(m for m in self.a.walk.packages[FONT].mmps if m.target == "fooplugin.dll")
        self.assertEqual(plugin.resources, [f"{FONT}/data/10000010.rss"])

    def test_interface_through_constants(self) -> None:
        face = self.a.interfaces["0x10000001"]
        self.assertEqual(face.names, {"KUidFooInterface"})
        self.assertEqual(face.callers, [f"{ROOT}/src/ui.cpp:4", f"{ROOT}/src/ui.cpp:12"])
        (prod,) = face.production()
        self.assertEqual((prod.count, prod.names, prod.state), (2, ["One", "Two"], "source"))
        self.assertEqual(len(face.implementations), 2)  # plus the unbuilt test one

    def test_literal_uid_outside_the_walk(self) -> None:
        (prod,) = self.a.interfaces["0x10000002"].production()
        self.assertEqual(assets.where(self.a, prod.rss), "outside")

    def test_variable_calls_and_framework_interfaces(self) -> None:
        self.assertEqual(self.a.variable_calls, [(f"{ROOT}/src/ui.cpp:5", "aUid")])
        self.assertEqual(self.a.interfaces["KMmfUidPluginInterfaceCodec"].reason, "MMF codecs")

    def test_unfetched_plugins(self) -> None:
        self.assertEqual(self.a.unfetched_plugins, {"oss.FCL.sf.mw.sparse": 1})

    def test_named_dll(self) -> None:
        load = self.a.loads["KSkinLib"]
        self.assertEqual(load["files"], ["skinsrv.dll"])
        self.assertEqual(load["built_by"], [f"{FONT}/group/skinsrv.mmp"])

    def test_fonts(self) -> None:
        self.assertEqual(self.a.typefaces, [(f"{ROOT}/data/typefaces.xml", "Primary", "Series 60 Sans", "bold")])
        self.assertEqual(self.a.families, {"Series 60 Sans": [f"{ROOT}/src/ui.cpp:10"]})
        self.assertEqual(self.a.rom_fonts, [(f"{ROOT}/rom/fonts.iby", "s60snr.ttf", [])])
        self.assertEqual(self.a.font_files, [(f"{FONT}/fonts/test/x.ttf", "")])

    def test_images_skip_test_folders(self) -> None:
        self.assertEqual(dict(self.a.images[ROOT]), {"SVG": 1, "BMP": 1})

    def test_tools(self) -> None:
        mifconv = self.a.tools["mifconv"]
        self.assertEqual(mifconv["mmps"], [("oss.FCL.sf.mw.tools/group/mifconv.mmp", "no source")])
        self.assertEqual(mifconv["binaries"], ["oss.FCL.sf.mw.tools/bin/mifconv.exe"])
        self.assertEqual(mifconv["users"], [f"{ROOT}/group/icons.mk"])

    def test_languages(self) -> None:
        arabic = self.a.languages[37]
        self.assertEqual(arabic["locale"],
                         [("oss.FCL.sf.mw.loc/group/elocl_language_ar.mmp", "elocl_lan.037", "source")])
        self.assertEqual(arabic["keymaps"], [("ITUT", "oss.FCL.sf.mw.loc/languages/PtiKeymappings_ITUT_37.mmp")])
        self.assertEqual(arabic["translations"], ["oss.FCL.sf.mw.loc/app/text_37.loc"])  # not the tsrc one
        self.assertEqual(self.a.languages[1], {"locale": [], "keymaps": [], "translations": []})
        self.assertEqual(self.a.regions,
                         [("oss.FCL.sf.mw.loc/group/elocl_region_sa.mmp", "elocl_reg.682", "source")])
        self.assertEqual(self.a.region_count, 2)
        self.assertEqual(self.a.mirrored, {ROOT: 1})
        self.assertEqual(self.a.text_files, 1)
        self.assertIn("### Language support", assets.markdown(self.a))

    def test_markdown_and_check(self) -> None:
        section = assets.markdown(self.a)
        self.assertTrue(section.startswith(assets.GENERATED_HEADING + " --root " + ROOT))
        report = f"# Report\n\n{deps.GENERATED_HEADING} --root x\n\nold\n\n{section}"
        self.assertEqual(deps.report_section(report, section.splitlines()[0]), section)
        self.assertEqual(deps.report_section(report, f"{deps.GENERATED_HEADING} --root x"),
                         f"{deps.GENERATED_HEADING} --root x\n\nold\n")


class HelperTest(unittest.TestCase):
    def test_interfaces_that_share_a_name(self) -> None:
        def order(*keys: str) -> list[str]:
            faces = {key: assets.Interface(key, {"KSame"}) for key in keys}
            return [f.key for f in assets.interface_order(SimpleNamespace(interfaces=faces))]
        self.assertEqual(order("0x2", "0x1"), ["0x1", "0x2"])
        self.assertEqual(order("0x1", "0x2"), ["0x1", "0x2"])

    def test_uid_token(self) -> None:
        self.assertEqual(assets.uid_token("KUidFoo"), "KUidFoo")
        self.assertEqual(assets.uid_token("TUid::Uid( K_ALF_SERVICE"), "K_ALF_SERVICE")
        self.assertEqual(assets.uid_token("KFoo.iUid"), "KFoo")
        self.assertEqual(assets.uid_token("0x101F45AD"), "0x101F45AD")
        self.assertIsNone(assets.uid_token("aInterfaceUid"))
        self.assertIsNone(assets.uid_token("TUid aInterfaceUid"))  # the framework's own definition

    def test_resolve(self) -> None:
        defs = {"KA": {"KB"}, "KB": {"0x1020233F"}, "KLoop": {"KLoop"}}
        self.assertEqual(assets.resolve("KA", defs), {"0x1020233f"})
        self.assertEqual(assets.resolve("KLoop", defs), set())
        self.assertEqual(assets.resolve("0xABC", defs), {"0xabc"})


if __name__ == "__main__":
    unittest.main()
