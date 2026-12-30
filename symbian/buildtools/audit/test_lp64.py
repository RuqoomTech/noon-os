"""Tests for lp64.py: each kind of problem is planted once and must be found.

Run from the repo root:
    py -3 -m unittest discover -s symbian/buildtools/audit -v
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import lp64  # noqa: E402

BUGGY = """\
typedef unsigned int TUint32;
typedef unsigned long TLinAddr;
typedef unsigned long long TUint64;
extern "C" void* memcpy(void*, const void*, unsigned long);
struct TRomThing { TLinAddr iEntry; TUint32 iSize; };
TUint32 a(char* p) { return (TUint32)p; }  // pointer-to-int-cast
int b(void* p) { return (int)p; }  // void-pointer-to-int-cast
char* c(TUint32 n) { return (char*)n; }  // int-to-pointer-cast
void* d(TUint32 n) { return (void*)n; }  // int-to-void-pointer-cast
TUint32 e(TLinAddr n) { return n; }  // shorten-64-to-32
TLinAddr f(TLinAddr n, TUint32 size) { return n & ~(size - 1); }  // half-mask
void g(TLinAddr& n) { n &= 0xfffff000; }  // half-mask
TUint32* h(char*& p) { return (TUint32*)&p; }  // half-view
void i(TLinAddr& n) { (TUint32&)n = 0; }  // half-view
TLinAddr j(TUint32 pages) { return pages << 12; }  // late-widening
char* k(char* p, TUint32 x, TUint32 y) { return p + (x - y); }  // unsigned-offset
void l(void** to, void** from, int n) { memcpy(to, from, n << 2); }  // four-byte-size late-widening
void m(void** to, void** from, int n) { memcpy(to, from, n * 4 + 4); }  // four-byte-size
enum { EFlag = 1u, EPointerMask = 0xfffffffcu };
void* o(TLinAddr n) { return (void*)(n & EPointerMask); }  // half-mask
void Printf(const char*, ...);
void n(TLinAddr n) { Printf("%08x", n); }  // short-trace
"""
LAYOUT_LINE = 5

FINE = """\
typedef unsigned int TUint32;
typedef unsigned long TLinAddr;
typedef unsigned long long TUint64;
extern "C" void* memcpy(void*, const void*, unsigned long);
struct TThing { TLinAddr iEntry; };
TLinAddr a(char* p) { return (TLinAddr)p; }
char* b(TLinAddr n) { return (char*)n; }
TLinAddr c(TLinAddr n, TLinAddr size) { return n & ~(size - 1); }
TLinAddr d(TLinAddr n) { return n & ~0xfff; }  // a signed mask keeps the top half
TUint32 e(TUint32 n) { return n & ~0xfffu; }
enum { ELowMask = 0xfffu };
TLinAddr k(TLinAddr n) { return n & ELowMask; }
TUint64 f(TUint64 n, TUint32 m) { return n & ~m; }  // the same on 32-bit systems
TLinAddr g(TLinAddr pages) { return pages << 12; }
char* h(char* p, TUint32 x) { return p + x; }
void i(void** to, void** from, int n) { memcpy(to, from, n * sizeof(void*)); }
TUint32* j(TUint32& n) { return &n; }
TUint32* l(char* p) { return (TUint32*)p; }
"""


def planted(kind: str) -> list[int]:
    lines = [n for n, line in enumerate(BUGGY.splitlines(), 1) if kind in line.partition("// ")[2].split()]
    return [LAYOUT_LINE] if kind == "file-layout" else lines


def query_tools() -> tuple[Path, Path] | None:
    try:
        clang = Path(lp64.generate.find_tools(["clang"])["clang"]).resolve()
    except lp64.BuildFileError:
        return None
    query = clang.with_name("clang-query" + clang.suffix)
    return (clang, query) if query.is_file() else None


TOOLS = query_tools()


@unittest.skipIf(TOOLS is None, "needs the pinned Clang with clang-query")
class KindTest(unittest.TestCase):
    def read(self, text: str) -> tuple[dict[str, list[int]], list[str]]:
        assert TOOLS
        clang, query = TOOLS
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            (work / "t.cpp").write_text(text, encoding="utf-8")
            lp64.write_queries(work)
            flags = lp64.flags_for(lp64.KERNEL_MODE, True)
            found = [lp64.warnings_in(clang, work, "t.cpp", flags), lp64.silent_in(query, work, "t.cpp", flags)]
        kinds: dict[str, list[int]] = {}
        # clang-query prints Clang's warnings too; its own finds are the bound names.
        for kind, path, line, _ in sorted(found[0].places | found[1].places):
            self.assertEqual(path, "t.cpp")
            if line not in kinds.setdefault(kind, []):
                kinds[kind].append(line)
        return kinds, found[0].errors + found[1].errors

    def test_each_planted_problem_is_found(self) -> None:
        kinds, errors = self.read(BUGGY)
        self.assertEqual(errors, [])
        for kind in [*lp64.WARNINGS, *lp64.SILENT]:
            with self.subTest(kind=kind):
                self.assertTrue(planted(kind))
                self.assertEqual(kinds.get(kind), planted(kind))

    def test_correct_code_is_left_alone(self) -> None:
        self.assertEqual(self.read(FINE), ({}, []))

    def test_sizes_are_those_of_aarch64(self) -> None:
        assert TOOLS
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "a.h").write_text("struct A { void* p; int n; };\n", encoding="utf-8")
            sizes = lp64.sizes_of(TOOLS[0], Path(folder), ["A", "int"], ["a.h"], lp64.flags_for(lp64.KERNEL_MODE, True))
        self.assertEqual(sizes, {"A": 16, "int": 4})

    def test_errors_are_reported(self) -> None:
        _, errors = self.read("int f() { return missing; }\n")
        self.assertIn("undeclared", errors[0])


class PatchTest(unittest.TestCase):
    def patch(self, text: bytes, patch: lp64.Patch) -> bytes:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "a.h").write_bytes(text)
            lp64.apply_patch(Path(folder), patch)
            return (Path(folder) / "a.h").read_bytes()

    def test_changes_the_code_and_keeps_every_other_byte(self) -> None:
        patch = lp64.Patch("*", r"\bTUint\b", "T_Size", 1, "test")
        self.assertEqual(self.patch(b"void f(TUint a);\r\n// \xa9 Nokia\r\n", patch),
                         b"void f(T_Size a);\r\n// \xa9 Nokia\r\n")

    def test_stops_when_the_code_is_not_what_it_expects(self) -> None:
        with self.assertRaisesRegex(lp64.CountError, "expected 2 places to patch, found 1"):
            self.patch(b"TUint", lp64.Patch("*", "TUint", "T_Size", 2, "test"))

    def test_operator_new_in_a_comment_does_not_count(self) -> None:
        import dataclasses
        patch = dataclasses.replace(lp64.PATCHES[0], count=1)
        text = b'// by operator new(TUint aSize)\n\tTAny* operator new[](TUint aSize) __NO_THROW;\n'
        self.assertEqual(self.patch(text, patch).count(b"T_Size"), 1)


class ReportTest(unittest.TestCase):
    def test_reads_both_tools_and_makes_paths_relative(self) -> None:
        work = Path(tempfile.gettempdir())
        text = (f"{work.resolve() / 'a.cpp'}:3:4: note: \"half-mask\" binds here\n"
                f"inc{os.sep}b.h:5:6: warning: cast [-Wpointer-to-int-cast]\n"
                "a.cpp:7:8: fatal error: 'x.h' file not found\n")
        found = lp64.parse_output(text, work)
        self.assertEqual(found.places, {("half-mask", "a.cpp", 3, 4), ("pointer-to-int-cast", "inc/b.h", 5, 6)})
        self.assertEqual(found.errors, ["a.cpp:7: 'x.h' file not found"])

    def test_a_folder_may_have_a_short_and_a_full_name(self) -> None:
        # Windows can call one folder both RUNNER~1 and runneradmin; the tools print either.
        short, full = (Path(tempfile.gettempdir()).absolute() / name for name in ("RUNNER~1", "runneradmin"))
        with mock.patch.object(Path, "resolve", return_value=full):
            for folder in (short, full):
                with self.subTest(folder=folder.name):
                    found = lp64.parse_output(f'{folder / "a.cpp"}:3:4: note: "half-mask" binds here\n', short)
                    self.assertEqual(found.places, {("half-mask", "a.cpp", 3, 4)})

    def test_the_sample_is_even_and_repeatable(self) -> None:
        places = [("k", "a", n, 1) for n in range(10)]
        self.assertEqual([p[2] for p in lp64.spread(places, 5)], [0, 2, 4, 6, 8])
        self.assertEqual(lp64.spread(places, 99), places)


if __name__ == "__main__":
    unittest.main()
