"""Tests for run.py. Run: py -3 -m unittest discover -s symbian/qemu/baseport/virt -v"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run  # noqa: E402

DEMO = "\n".join(["Noon nanokernel", "By semaphore:", *["  Thread 1", "  Thread 2"] * 5, "By timer:",
                  *(f"  Thread {turn % 2 + 1}, {21 + 20 * min(turn, 8)} ms" for turn in range(10)),
                  "Idle for 100 ms, woken 66 times", "Done", ""])


class OutputTest(unittest.TestCase):
    def test_bare_name(self) -> None:
        for text, name in (("static void NKern::Init0(TAny *)", "NKern::Init0"),
                           ("TAny *memclr(TAny *, unsigned int)", "memclr"),
                           ("NKern::Init0(void*)", "NKern::Init0"),
                           ("memclr", "memclr")):
            with self.subTest(text=text):
                self.assertEqual(run.bare_name(text), name)

    def test_the_demo(self) -> None:
        def check(old: str = "", new: str = "") -> str:
            self.assertIn(old, DEMO)
            return run.check_output("nanokernel", DEMO.replace(old, new, 1)) or ""

        self.assertEqual(check(), "")
        self.assertIn("not printed first", check("Noon nanokernel\n"))
        self.assertIn("by semaphore", check("  Thread 1\n  Thread 2\n", "  Thread 2\n  Thread 1\n"))
        self.assertIn("by semaphore", check("  Thread 1\n"))
        self.assertIn("by timer", check("By timer:\n"))
        self.assertIn("by timer", check("Thread 2, 41 ms", "Thread 1, 41 ms"))
        self.assertIn("by timer", check("  Thread 2, 41 ms\n"))
        self.assertIn("timeslice", check("41 ms", "25 ms"))
        self.assertIn("sleep", check("woken 66 times", "woken 5000 times"))
        self.assertIn("sleep", check("woken 66 times", "woken 0 times"))
        self.assertIn("Done", check("Done\n"))
        self.assertIn("Done", check("Done\n", "Fault: a.cpp, line 1\n"))
        for end in range(len(DEMO.splitlines())):   # wherever it stops too early
            text = "\n".join([*DEMO.splitlines()[:end], "Stub: static void NKern::Lock()"])
            self.assertIsNotNone(run.check_output("nanokernel", text))

    def test_no_check_of_the_self_test_may_fail(self) -> None:
        def check(text: str) -> str | None:
            return run.check_output("selftest", "Noon nanokernel\n" + text)

        self.assertIsNone(check("Self-test: 10 checks, 0 failed\n"))
        for text in ("", "Self-test: 10 checks, 1 failed\n", "Self-test: 10 checks, 10 failed\n",
                     "Self-test: 0 checks, 0 failed\n", "Fault: a.cpp, line 1\n"):
            with self.subTest(text=text):
                self.assertIsNotNone(check(text))

    def test_every_one_of_symbians_tests_must_run_and_pass(self) -> None:
        good = "\n".join(["Noon nanokernel", "0:KernelMain()", *(f"0:NKTEST: {part}" for part in run.NKTEST_PARTS),
                          "0:NKTEST: 50 checks, 0 failed", ""])
        self.assertIsNone(run.check_output("nktest", good))
        for old, new in (("Noon nanokernel\n", ""), ("50 checks", "0 checks"),
                         *((f"0:NKTEST: {part}\n", "") for part in run.NKTEST_PARTS),
                         ("0 failed", "1 failed"), ("0 failed", "10 failed"),
                         ("0:NKTEST: 50 checks, 0 failed\n", ""),
                         ("0 failed\n", "0 failed\nFault: a.cpp, line 1\n")):
            with self.subTest(old=old, new=new):
                self.assertIn(old, good)
                self.assertIsNotNone(run.check_output("nktest", good.replace(old, new, 1)))

    def test_a_script_must_pass_every_step(self) -> None:
        good = "<font color=00AFFF>SUMMARY:</font>\n<font>PASS = 2</font>\n<font>FAIL = 0</font>\n<font>PANIC = 0</font>\n"
        self.assertIsNone(run.script_problem(good))
        for old, new in (("PASS = 2", "PASS = 0"), ("FAIL = 0", "FAIL = 1"), ("PANIC = 0", "PANIC = 1")):
            with self.subTest(old=old, new=new):
                self.assertIsNotNone(run.script_problem(good.replace(old, new)))
        self.assertEqual(run.script_problem(""), "no step passed")

    def test_a_picture_file_gives_the_picture_back(self) -> None:
        pixels = bytes(range(18))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.png"
            run.write_png(path, 3, 2, pixels)
            self.assertEqual(run.read_png(path), (3, 2, pixels))

    def test_hello_must_print_noon(self) -> None:
        self.assertIsNone(run.check_output("hello", "Noon\nException level: EL1\n"))
        self.assertIsNotNone(run.check_output("hello", "Moon\n"))


class CrashTest(unittest.TestCase):
    def test_the_program_and_the_script_agree_on_the_order(self) -> None:
        code = (run.HERE / "crash/main.cpp").read_text(encoding="utf-8")
        listed = re.search(r"cases\[\]\)\(\) = \{(.*?)\}", code, re.S)
        assert listed
        self.assertEqual(re.findall(r"\w+", listed[1]), [name for name, _, _ in run.CASES])
        self.assertIn(f"kCasePhysical = {run.CASE_ADDRESS:#x};", code)

    def test_the_kernel_test_and_the_script_agree_on_the_order(self) -> None:
        code = (run.HERE / "kerneltest/crash.cpp").read_text(encoding="utf-8")
        listed = re.search(r"cases\[\]\)\(\) = \{(.*?)\}", code, re.S)
        self.assertEqual(re.findall(r"\w+", listed[1]), [name for name, _, _ in run.KERNEL_CASES])

    def test_no_check_of_the_kernel_test_may_fail(self) -> None:
        self.assertIsNone(run.check_output("kerneltest", "Kernel test: 81 checks, 0 failed\n"))
        for text in ("", "Kernel test: 81 checks, 1 failed\n", "Kernel test: 0 checks, 0 failed\n",
                     "Kernel test: 81 checks, 0 failed\nCrashed\n"):
            self.assertIsNotNone(run.check_output("kerneltest", text))

    def test_the_kernel_must_reach_its_idle_loop(self) -> None:
        self.assertIsNone(run.check_output("kernel", f"Start\n{run.IDLE}\n{run.HELLO}\n"))
        self.assertIsNotNone(run.check_output("kernel", f"Start\n{run.IDLE}\n"))
        self.assertIsNotNone(run.check_output("kernel", "Start\n"))
        self.assertIsNotNone(run.check_output("kernel", f"{run.IDLE}\n{run.HELLO}\nFAULT: KERN\n"))

    def test_text_without_a_report_has_no_places(self) -> None:
        self.assertEqual(run.places(Path("none.elf"), "Noon nanokernel\npc 0x0000000000000010\n"), {})


class StubTest(unittest.TestCase):
    def test_the_map_table(self) -> None:
        text = "## A\n| `no` | x |\n## Stubs\n\n| F | G |\n| --- | --- |\n| `b` | `c` |\n| `a` | d |\n## B\n| `no` | x |\n"
        self.assertEqual(run.stubs_in_map(text), ["a", "b"])

    def test_stubs_are_read_from_an_image(self) -> None:
        tools = run.generate.find_tools(["clang", "ld-lld"])
        code = ('#define STUB __attribute__((section(".text.stub")))\n'
                "struct A { static void F(int); };\n"
                "STUB void A::F(int) {}\n"
                'extern "C" STUB void g() {}\n'
                'extern "C" void MmuOn() {}\n'
                'extern "C" void BoardMain() { A::F(1); g(); }\n')
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            (work / "a.cpp").write_text(code, encoding="utf-8")
            for command in (
                [tools["clang"], "--target=aarch64-none-elf", "-c", "a.cpp", "-o", "a.o"],
                [tools["clang"], "--target=aarch64-none-elf", "-c", run.HERE / "start.S", "-o", "start.o"],
                [tools["ld-lld"], "-T", run.HERE / "virt.ld", "-o", "a.elf", "start.o", "a.o"],
            ):
                subprocess.run([str(part) for part in command], cwd=work, check=True)
            self.assertEqual(run.stubs_in(work / "a.elf"), ["A::F", "g"])


if __name__ == "__main__":
    unittest.main()
