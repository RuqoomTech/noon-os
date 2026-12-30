"""Tests for genexec.py. Run: py -3 -m unittest discover -s symbian/buildtools/sbsv3 -v"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import genexec  # noqa: E402

EXECS = Path(__file__).resolve().parents[2] / "kernelhwsrv/kernel/eka/kernel/execs.txt"


def block(kind: str, *lines: str) -> str:
    return "\n".join([kind + " {", *("\t" + line for line in lines), "}"]) + "\n"


def run(*blocks: str) -> genexec.Outputs:
    return genexec.generate("".join(blocks), "execs.txt")


class KeywordTest(unittest.TestCase):
    def test_defaults(self) -> None:
        out = run(block("slow", "name = Foo"))
        self.assertIn("enum TExecDispatch\n\t{\n\tEExecFoo = 0,\n\t};\n", out.enum)
        self.assertIn("\tstatic void Foo();\n", out.user)
        self.assertIn("__EXECDECL__ void Exec::Foo()\n\t{\n\tSLOW_EXEC0(EExecFoo);\n\t}\n", out.user)
        self.assertIn("\tstatic void Foo();\n", out.kernel)
        self.assertIn("DECLARE_FLAGS_FUNC(0, ExecHandler::Foo)\n", out.kernel)

    def test_number_leaves_gaps(self) -> None:
        out = run(block("fast", "name = A", "number = 2"), block("fast", "name = B"),
                  block("fast", "name = C"), block("fast", "name = D"))
        self.assertEqual([(c.name, c.number) for c in out.fast], [("B", 0), ("C", 1), ("A", 2), ("D", 3)])
        self.assertIn("FAST_EXEC_COUNT\t\t4\n", out.kernel)
        gap = run(block("fast", "name = A", "number = 1")).kernel
        self.assertIn("DECLARE_WORD(FAST_EXEC_COUNT)\nDECLARE_FAST_EXEC_INVALID\nDECLARE_FUNC(", gap)

    def test_user(self) -> None:
        out = run(block("slow", "name = A", "user = UserSvr"), block("slow", "name = B", "user = ::Fn"),
                  block("slow", "name = C", "user = Exec::Other"), block("slow", "name = D", "user = special"))
        self.assertIn("void UserSvr::A()", out.user)
        self.assertIn("void Fn()", out.user)
        self.assertIn("static void Other();", out.user)
        self.assertNotIn("EExecD)", out.user)

    def test_specialuser_declares_only(self) -> None:
        user = run(block("slow", "name = A", "specialuser")).user
        self.assertIn("static void A();", user)
        self.assertNotIn("EExecA", user)

    def test_kernel_names(self) -> None:
        out = run(block("fast", "name = Z", "kernel = special"),
                  block("fast", "name = A", "kernel = NKern"), block("fast", "name = B", "kernel = ::Fn"),
                  block("fast", "name = C", "specialkernel = ExecHandler::Other"))
        self.assertIn("DECLARE_FUNC(NKern::A)\nDECLARE_FUNC(Fn)\nDECLARE_FUNC(ExecHandler::Other)\n", out.kernel)
        self.assertIn("static void C();", out.kernel)
        self.assertNotIn("static void A();", out.kernel)
        self.assertNotIn("DECLARE_FAST_EXEC_INVALID", out.kernel)

    def test_export_return_and_args(self) -> None:
        out = run(block("slow", "name = A", "export", "hw", "return = TInt", "arg1 = TAny*", "arg2 = TInt",
                        "karg2 = TUint"))
        self.assertIn("IMPORT_C static TInt A(TAny*, TInt);", out.user)
        self.assertIn("EXPORT_C __EXECDECL__ TInt Exec::A(TAny*, TInt)\n", out.user)
        self.assertNotIn("#if defined(__EPOC32__)\nEXPORT_C", out.user)
        self.assertIn("static TInt A(TAny*, TUint);", out.kernel)
        self.assertEqual((out.slow[0].args, out.slow[0].kargs, out.slow[0].nargs),
                         (("TAny*", "TInt", "", ""), ("TAny*", "TUint", "", ""), 2))
        self.assertIn("SLOW_EXEC2(EExecA)", out.user)

    def test_locking_flags(self) -> None:
        out = run(block("slow", "name = A", "lock"), block("slow", "name = B", "lock", "nr"),
                  block("slow", "name = C", "norelease", "handle = ldev"),
                  block("slow", "name = D", "handle = any"), block("slow", "name = E", "handle = ipcmessage"),
                  block("slow", "name = F", "unp"))
        self.assertEqual([c.flags for c in out.slow], [
            "0|EF_C|EF_R", "0|EF_C", "0|EF_C|EF_P|(ELogicalDevice+1)", "0|EF_C|EF_R|EF_P|(0)",
            "0|EF_C|EF_R|EF_P|(EIpcMessage)", "0"])
        self.assertIn("static void C(TInt);", out.user)
        self.assertIn("static void C(DLogicalDevice*);", out.kernel)
        self.assertEqual(out.slow[2].handle, "logicaldevice")

    def test_asm(self) -> None:
        kernel = run(block("fast", "name = A", "asm"), block("slow", "name = B", "asm = __M__")).kernel
        self.assertIn("DECLARE_ASM_FUNC(_asm_exec_A, ExecHandler::A)\n", kernel)
        self.assertIn("#ifdef __M__\nDECLARE_FLAGS_ASMFUNC(0, _asm_exec_B, ExecHandler::B)\n"
                      "#else\nDECLARE_FLAGS_FUNC(0, ExecHandler::B)\n#endif\n", kernel)

    def test_conditions(self) -> None:
        out = run(block("slow", "name = A", "ifdef = X", "ifdef = Y", "ifndef = Z"),
                  block("slow", "name = B", "emulator"), block("slow", "name = C", "noemulator"))
        self.assertIn("#if defined(X) && defined(Y) && !defined(Z)\n__EXECDECL__", out.user)
        self.assertIn("#if !defined(__EPOC32__)\nDECLARE_FLAGS_FUNC(0, ExecHandler::B)\n"
                      "#else\nDECLARE_SLOW_EXEC_INVALID\n#endif\n", out.kernel)
        self.assertEqual(out.slow[2].ifdefs, ("__EPOC32__",))

    def test_extended(self) -> None:
        out = run(block("slow", "name = A", "arg1 = TInt", "arg2 = TInt", "arg3 = TInt*", "extended = 8"))
        self.assertEqual((out.slow[0].flags, out.slow[0].extended), ("0|EF_A8", 8))

    def test_comments(self) -> None:
        out = run("/* fast {\n #ifdef X\n */\n", block("slow", "name = A // B", "arg1 = TInt /* C */"))
        self.assertEqual((out.slow[0].name, out.slow[0].args[0], out.slow[0].line), ("A", "TInt", 4))


class ErrorTest(unittest.TestCase):
    def check(self, message: str, *blocks: str) -> None:
        with self.assertRaises(genexec.ExecError) as caught:
            run(*blocks)
        self.assertIn(message, str(caught.exception))
        self.assertRegex(str(caught.exception), r" at execs\.txt line \d+$")

    def slow(self, message: str, *lines: str) -> None:
        self.check(message, block("slow", "name = A", *lines))

    def test_keywords(self) -> None:
        self.slow("Unknown keyword bogus", "bogus")
        self.slow("Ambiguous keyword arg", "arg = TInt")
        self.slow("Ambiguous keyword no", "no")
        self.check("not permitted with FAST", block("fast", "name = A", "arg2 = TInt"))
        self.slow("Duplicate keyword lock", "lock", "lock")

    def test_arguments(self) -> None:
        self.slow("Missing argument", "arg1")
        self.slow("Missing argument", "arg1 =")
        self.slow("Missing argument", "return")
        self.slow("Invalid argument", "export = 1")
        self.slow("Invalid argument syntax", "arg1 TInt")

    def test_names_and_numbers(self) -> None:
        self.check("Unnamed slow exec", block("slow", "lock"))
        self.check("Invalid slow exec name", block("slow", "name = a-b"))
        self.check("Duplicate slow exec name A", block("slow", "name = A"), block("slow", "name = A"))
        self.check("Invalid slow exec number x", block("slow", "name = A", "number = x"))
        for number in ("0", "7"):
            self.check(f"Duplicate fast exec number {number}",
                       block("fast", "name = A", f"number = {number}"),
                       block("fast", "name = B", f"number = {number}"))
        self.slow("Invalid function name with USER", "user = a b")
        self.slow("Invalid function name with KERNEL", "kernel = a b")
        self.slow("Invalid function name with SPECIALKERNEL", "specialkernel = ::")

    def test_special_kernel(self) -> None:
        self.slow("special kernel only", "kernel = special")
        self.check("special kernel only", block("fast", "name = A"), block("fast", "name = B", "kernel = special"))

    def test_locks_and_handles(self) -> None:
        self.slow("NR without LOCK/HANDLE", "nr")
        self.slow("UNPROTECTED and LOCK/HANDLE", "unprotected", "handle = chunk")
        self.slow("Unknown object type bogus", "handle = bogus")
        self.slow("Ambiguous object type s", "handle = s")

    def test_extended(self) -> None:
        three = ("arg1 = TInt", "arg2 = TInt", "arg3 = TInt")
        for value in ("1", "9", "22"):
            self.slow("Invalid argument to EXTENDED", *three, f"extended = {value}")
        self.slow("Need >=3 normal arguments", "extended = 2")

    def test_file_structure(self) -> None:
        self.check("Syntax error", "medium {\n}\n")
        self.check("Syntax error", block("slow", "name = A", "{"))
        self.check("Unterminated exec", "slow {\n name = A\n")
        self.check("Unterminated comment", "/* slow {\n")
        self.check("Preprocessor directives", "#include <x.h>\n")


class CommandLineTest(unittest.TestCase):
    def test_writes_only_changes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            source, enum = Path(folder, "execs.txt"), Path(folder, "out/exec_enum.h")
            source.write_bytes(block("slow", "name = A").replace("\n", "\r\n").encode())
            args = ["-i", str(source), "-e", str(enum)]
            self.assertEqual(genexec.main(args), 0)
            self.assertNotIn(b"\r", enum.read_bytes())
            os.utime(enum, (0, 0))
            self.assertEqual(genexec.main(args), 0)
            self.assertEqual(enum.stat().st_mtime, 0)


class RealExecsTest(unittest.TestCase):
    def test_counts_and_numbers(self) -> None:
        out = genexec.generate(EXECS.read_text(encoding="latin-1"), str(EXECS))
        fast = {c.name: c.number for c in out.fast}
        slow = {c.name: c.number for c in out.slow}
        self.assertEqual((len(fast), len(slow)), (44, 271))
        self.assertEqual([c.number for c in out.fast], list(range(44)))
        self.assertEqual([c.number for c in out.slow], list(range(271)))
        self.assertEqual((fast["WaitForAnyRequest"], fast["Heap"], slow["ObjectNext"], slow["ChunkBase"]),
                         (0, 1, 0, 1))


if __name__ == "__main__":
    unittest.main()
