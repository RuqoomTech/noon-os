"""Tests of package.py. Run: py -3 -m unittest discover -s symbian/buildtools/import"""

import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import package  # noqa: E402


class PackageTest(unittest.TestCase):
    def test_folders(self) -> None:
        self.assertEqual(package.folder_of("oss.FCL.sf.mw.qt"), "symbian/qt")
        self.assertEqual(package.folder_of("oss.FCL.sf.adapt.Qemu"), "symbian/adaptation/Qemu")
        self.assertEqual(package.folder_of("oss.API_REF.Public_API"), "symbian/publicapi")
        self.assertEqual(package.folder_of("oss.FCL.sf.app.homescreen", "RCL_3"), "symbian/rcl3/homescreen")
        with self.assertRaises(package.PackageError):
            package.folder_of("oss.FCL.other")

    def test_what_is_taken(self) -> None:
        part = package.Package(Path("oss.FCL.sf.mw.qt.git"), "symbian/qt")
        package.choose(part, [("100644", "1", "src/A.cpp", 5), ("100644", "2", "src/b.cpp", 5), ("100644", "3", "SRC/B.cpp", 5),
                              ("160000", "4", "link", 0), ("100644", "5", "big.zip", package.GITHUB_LIMIT + 1)], {"symbian/qt/src/a.cpp"})
        self.assertEqual([path for _, _, path, _ in part.new], ["symbian/qt/src/b.cpp"])
        self.assertEqual(part.here, 1)
        self.assertEqual([line.split(":")[0] for line in part.left_out], ["SRC/B.cpp", "link", "big.zip"])

    def test_confidential_files_stay_behind(self) -> None:
        part = package.Package(Path("x"), "symbian/adaptation/beagleboard")
        package.choose(part, [("100644", "1", "omap3530/beagle_drivers/wb/a.h", 5), ("100644", "2", "omap3530/uart.h", 5)], set())
        self.assertEqual([path for _, _, path, _ in part.new], ["symbian/adaptation/beagleboard/omap3530/uart.h"])

    def test_commits_keep_our_changes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def git(where: str, *words: str) -> str:
                return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t", "-C", str(root / where), *words], check=True,
                                      capture_output=True, text=True).stdout.strip()

            def repo(where: str, branch: str, files: dict[str, bytes]) -> None:
                (root / where).mkdir(parents=True)
                git(where, "init", "-q", "-b", branch)
                git(where, "config", "user.name", "t")
                git(where, "config", "user.email", "t")
                git(where, "config", "core.autocrlf", "false")
                for name, data in files.items():
                    (root / where / name).parent.mkdir(parents=True, exist_ok=True)
                    (root / where / name).write_bytes(data)
                git(where, "add", "-A")
                git(where, "commit", "-qm", "first")

            repo("oss.FCL.sf.mw.qt.git", "up", {"a.cpp": b"theirs", "new.cpp": b"x\r\n"})
            repo("ours", "main", {"symbian/qt/a.cpp": b"changed"})
            with (mock.patch.object(package, "REPO", root / "ours"), mock.patch("builtins.print"),
                  mock.patch.object(sys, "argv", ["package.py", "--branch", "import", "--mirror", str(root)])):
                self.assertEqual(package.main(), 0)
            self.assertEqual(git("ours", "log", "--format=%s", "import").split("\n"), ["feat: import all of Symbian's qt", "first"])
            self.assertEqual(git("ours", "diff", "--name-status", "main", "import").split("\n"),
                             ["A\tsymbian/qt/UPSTREAM.md", "A\tsymbian/qt/new.cpp"])
            self.assertEqual(git("ours", "cat-file", "-s", "import:symbian/qt/new.cpp"), "3")

            # The release line: beside the main one, and without the files that say they are confidential.
            repo("rcl3/oss.FCL.sf.mw.qt.git", "up", {"a.cpp": b"newer", "b.dtd": b"This material also contains confidential \r\n"})
            with (mock.patch.object(package, "REPO", root / "ours"), mock.patch("builtins.print"), mock.patch.object(
                    sys, "argv", ["package.py", "--branch", "line", "--mirror", str(root / "rcl3"), "--line", "RCL_3"])):
                self.assertEqual(package.main(), 0)
            self.assertEqual(git("ours", "diff", "--name-status", "main", "line").split("\n"),
                             ["A\tsymbian/rcl3/qt/UPSTREAM.md", "A\tsymbian/rcl3/qt/a.cpp"])
            record = git("ours", "show", "line:symbian/rcl3/qt/UPSTREAM.md")
            self.assertIn("| Branch | `BRANCH_RCL_3` |", record)
            self.assertIn("`b.dtd`: its own header says", record)


if __name__ == "__main__":
    unittest.main()
