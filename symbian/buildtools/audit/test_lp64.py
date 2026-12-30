"""Tests for lp64.py: each kind of problem is planted once and must be found.

Run from the repo root:
    py -3 -m unittest discover -s symbian/buildtools/audit -v
"""

from __future__ import annotations

import json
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


def query_tool() -> Path | None:
    try:
        return lp64.query_tool()
    except (lp64.BuildFileError, lp64.ReadError):
        return None


TOOL = query_tool()


@unittest.skipIf(TOOL is None, "needs the pinned Clang with clang-query")
class KindTest(unittest.TestCase):
    def read(self, text: str) -> tuple[dict[str, list[int]], list[str]]:
        assert TOOL
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            (work / "t.cpp").write_text(text, encoding="utf-8")
            command = "clang --target=aarch64-none-elf -ffreestanding -std=gnu++98 -c t.cpp"
            (work / "compile_commands.json").write_text(
                json.dumps([{"directory": folder, "command": command, "file": "t.cpp"}]), encoding="utf-8")
            lp64.write_queries(work, work)
            found = lp64.silent_in(TOOL, work, work / "queries.txt", "t.cpp", work)
        kinds: dict[str, list[int]] = {}
        for kind, path, line, _ in sorted(found.places):
            self.assertEqual(path, "t.cpp")
            if line not in kinds.setdefault(kind, []):
                kinds[kind].append(line)
        return kinds, found.errors

    def test_each_planted_problem_is_found(self) -> None:
        kinds, errors = self.read(BUGGY)
        self.assertEqual(errors, [])
        for kind in lp64.SILENT:
            with self.subTest(kind=kind):
                self.assertTrue(planted(kind))
                self.assertEqual(kinds.get(kind), planted(kind))

    def test_correct_code_is_left_alone(self) -> None:
        self.assertEqual(self.read(FINE), ({}, []))


class CheckTest(unittest.TestCase):
    def test_reviewed_places_must_fit_exactly(self) -> None:
        places = {("half-mask", "a.cpp", 1, 1), ("half-mask", "a.cpp", 2, 1), ("short-trace", "a.cpp", 3, 1)}
        with mock.patch.dict(lp64.REVIEWED, {("half-mask", "a.cpp"): 2}, clear=True):
            self.assertEqual(lp64.check(places), [])
            self.assertEqual(lp64.check(set()), ["half-mask, a.cpp: 0 places, reviewed 2"])
        with mock.patch.dict(lp64.REVIEWED, {}, clear=True):
            self.assertEqual(lp64.check(places), ["half-mask, a.cpp: 2 places, reviewed 0"])


class ReportTest(unittest.TestCase):
    def test_makes_paths_relative(self) -> None:
        work = Path(tempfile.gettempdir())
        text = (f"{work.resolve() / 'a.cpp'}:3:4: note: \"half-mask\" binds here\n"
                f"inc{os.sep}b.h:5:6: note: \"half-view\" binds here\n"
                "a.cpp:7:8: fatal error: 'x.h' file not found\n")
        found = lp64.parse_output(text, work)
        self.assertEqual(found.places, {("half-mask", "a.cpp", 3, 4), ("half-view", "inc/b.h", 5, 6)})
        self.assertEqual(found.errors, ["a.cpp:7: 'x.h' file not found"])

    def test_a_folder_may_have_a_short_and_a_full_name(self) -> None:
        # Windows can call one folder both RUNNER~1 and runneradmin; the tools print either.
        short, full = (Path(tempfile.gettempdir()).absolute() / name for name in ("RUNNER~1", "runneradmin"))
        with mock.patch.object(Path, "resolve", return_value=full):
            for folder in (short, full):
                with self.subTest(folder=folder.name):
                    found = lp64.parse_output(f'{folder / "a.cpp"}:3:4: note: "half-mask" binds here\n', short)
                    self.assertEqual(found.places, {("half-mask", "a.cpp", 3, 4)})


if __name__ == "__main__":
    unittest.main()
