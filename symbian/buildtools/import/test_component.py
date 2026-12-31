"""Tests of component.py. Run: py -3 -m unittest discover -s symbian/buildtools/import"""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

import component


class ComponentTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # git's files are read-only
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.source = self.root / "mirror/oss.FCL.sf.os.pack"
        for name, body in {"part/group/bld.inf": b"PRJ_EXPORTS\r\n", "part/src/a.cpp": b"// \xa9\r\n",
                           "part/tsrc/t_a.cpp": b"", "part/doc/a.doc": b"", "partial/b.cpp": b""}.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        for words in (["init", "-q"], ["add", "."], ["-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "x"]):
            subprocess.run(["git", "-c", "core.autocrlf=false", "-C", str(self.source), *words], check=True)

    def test_the_list(self) -> None:
        parts = component.read_list("# note\n\npack part group/bld.inf # why\npack part/tsrc/ -\n")
        self.assertEqual(parts, [component.Component("pack", "part", "group/bld.inf"), component.Component("pack", "part/tsrc", "")])
        with self.assertRaisesRegex(component.ComponentError, "components.txt:1: needs"):
            component.read_list("pack part\n")

    def test_tests_and_documents_stay_behind_unless_named(self) -> None:
        part = component.Component("pack", "part", "group/bld.inf")
        files = component.files_of(part, self.source)
        self.assertEqual([path for path, _ in files], ["part/group/bld.inf", "part/src/a.cpp"])
        self.assertEqual([path for path, _ in component.files_of(component.Component("pack", "part/tsrc", ""), self.source)],
                         ["part/tsrc/t_a.cpp"])
        component.copy(part, self.source, files, self.root / "to")
        self.assertEqual((self.root / "to/part/src/a.cpp").read_bytes(), b"// \xa9\r\n")
        self.assertFalse((self.root / "to/part/tsrc").exists())

    def test_a_folder_without_its_subfolders(self) -> None:
        (self.source / "part/top.h").write_bytes(b"")
        for words in (["add", "."], ["-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "y"]):
            subprocess.run(["git", "-C", str(self.source), *words], check=True)
        part, = component.read_list("pack part/* -\n")
        self.assertEqual((part.folder, part.flat, part.name), ("part", True, "part/*"))
        self.assertEqual([path for path, _ in component.files_of(part, self.source)], ["part/top.h"])
        # A subfolder that is here already does not count as the folder's own files.
        (self.root / "symbian/pack/part/src").mkdir(parents=True)
        self.assertFalse(part.is_here(self.root))
        (self.root / "symbian/pack/part/top.h").write_bytes(b"")
        self.assertTrue(part.is_here(self.root))

    def test_mistakes(self) -> None:
        for part, message in ((component.Component("pack", "none", ""), "no such folder"),
                              (component.Component("pack", "partial", "bld.inf"), "has no bld.inf")):
            with self.assertRaisesRegex(component.ComponentError, message):
                component.files_of(part, self.source)
        with self.assertRaisesRegex(component.ComponentError, "0 packages"):
            component.mirror_of("other", self.root / "mirror")

    def test_the_record(self) -> None:
        text = component.upstream_text("pack", self.source, [component.Component("pack", "part", "")])
        commit = component.git(self.source, "rev-parse", "HEAD").decode().strip()
        self.assertIn(f"| Commit | `{commit}` |", text)
        self.assertIn("- `part`\n", text)


if __name__ == "__main__":
    unittest.main()
