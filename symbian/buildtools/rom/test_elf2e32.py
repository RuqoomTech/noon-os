"""Tests for elf2e32.py. Run: py -3 -m unittest discover -s symbian/buildtools/rom -v

They compile small programs, so they need clang and ld.lld."""

from __future__ import annotations

import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import elf2e32  # noqa: E402
import programs  # noqa: E402
import romformat as rom  # noqa: E402

import generate  # noqa: E402  (programs adds its folder)

EXPORT = '#define EXPORT __attribute__((visibility("default")))\n'
LIBRARY = EXPORT + "EXPORT int One() { return 1; } EXPORT int Two() { return 2; } EXPORT extern const int table[] = {1, 2, 3};\n" \
    'extern "C" int _E32Dll(int) { return 0; }  // not the first, or a wrong gap in the exports looks right'
# Something of everything that has an address in it
PROGRAM = r"""
int One(); int Two(); extern const int table[];
char cleared[9000];
int first = 5, filler[3000] = {1};
int* pointer = &first;                              // data that points at data,
int (*function)() = 0;
__attribute__((noinline)) int Local() { return first + cleared[8999]; }
int (*local)() = Local;                             // at code,
const char* text = "text";                          // and at a constant
extern int (*const imported[])() = {One, Two, One};
extern int* const constants[] = {filler + 2999, &first};
extern const int* const third = table + 2;          // an import with an offset
extern "C" int _E32Startup(int n) {
    function = local;
    return One() + Two() + imported[n]() + *constants[n] + *third + function() + *text + *pointer;
}
"""


class FileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        tools = generate.find_tools(["clang", "ld-lld"])
        cls.clang, cls.linker = str(tools["clang"]), str(tools["ld-lld"])

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.programs: dict[str, dict] = {}

    def add(self, name: str, code: str, kind: str, **facts: object) -> None:
        source = self.root / f"{name}.cpp"
        source.write_text(code, encoding="utf-8")
        subprocess.run([self.clang, "--target=aarch64-none-elf", "-ffreestanding", "-fPIE", "-fdata-sections", "-O1",
                        "-fvisibility=hidden", "-mstrict-align", "-c", str(source), "-o", str(self.root / name)], check=True)
        self.programs[name] = {"type": kind, "libraries": [], "def": "", **facts}

    def add_both(self) -> None:
        self.add("a.dll", LIBRARY, "dll", uid=["0x1000008d", "0x1234"], version=["2.3"])
        self.add("p.exe", PROGRAM, "exe", libraries=["a.lib"], uid=["0", "0x99"], capability=["ReadUserData"],
                 epocstacksize=["0x5000"])

    def make(self, name: str) -> bytes:
        known = programs.Known(self.programs, self.root, self.root)
        self.elf = self.root / f"{name}.elf"
        return elf2e32.make(known.with_exports(name), self.linker, self.elf)

    def fails(self, name: str, message: str) -> None:
        with self.assertRaises(programs.RomError) as caught:
            self.make(name)
        self.assertIn(message, str(caught.exception))

    def test_a_loaded_program_is_what_the_linker_makes_for_that_place(self) -> None:
        self.add_both()
        image = self.make("p.exe")
        exports = {"a{00020003}[00001234].dll": [0x7100_0000, 0x7100_0010, 0x7100_0100]}
        for code_at, data_at in ((0x40_0000, 0x7000_0000), (0x9000, 0x7FFF_0000)):
            with self.subTest(code=hex(code_at)):
                with mock.patch.multiple(elf2e32, CODE_BASE=code_at, DATA_BASE=data_at, SPARE_BASE=0x8000_0000):
                    there = self.make("p.exe")
                self.assertNotEqual(image, there)
                code, data = elf2e32.load(image, code_at, data_at, exports)
                self.assertEqual((code, data), elf2e32.load(there, code_at, data_at, exports))
                elf = programs.Elf(self.elf.read_bytes())
                self.assertEqual(struct.unpack_from("<3Q", code, elf.address("imported") - code_at),
                                 (0x7100_0000, 0x7100_0010, 0x7100_0000))
                self.assertEqual(struct.unpack_from("<Q", code, elf.address("third") - code_at)[0], 0x7100_0108)
                self.assertEqual(struct.unpack_from("<Q", data, elf.address("pointer") - data_at)[0], elf.address("first"))

    def test_the_header(self) -> None:
        self.add_both()
        image = self.make("p.exe")
        head = {field.name: rom.E32_HEADER.get(image, 0, field.name) for field in rom.E32_HEADER.fields}
        self.assertEqual((head["iUid1"], head["iUid3"], image[16:20]), (0x1000007A, 0x99, b"EPOC"))
        self.assertEqual((head["iFlags"], head["iCpuIdentifier"], head["iModuleVersion"]), (0x12000028, 0x8000, 0xA0000))
        self.assertEqual((head["iStackSize"], head["iS"][2], head["iBssSize"] >= 9000), (0x5000, 1 << 15, True))
        self.assertEqual((head["iExportDirCount"], head["iExportDirOffset"], head["iDllRefTableCount"]), (0, 0, 1))
        self.assertEqual(head["iEntryPoint"] % 8, 0)
        self.assertEqual(len(image), head["iCodeOffset"] + head["iUncompressedSize"])
        for name in ("iDataOffset", "iCodeRelocOffset", "iDataRelocOffset", "iImportOffset"):
            self.assertEqual(head[name] % 8, 0, name)
        with self.assertRaisesRegex(ValueError, "damaged"):
            elf2e32.load(image[:40] + b"\1" + image[41:], 0x9000, 0x7FFF_0000, {})

    def test_exports_and_their_gaps(self) -> None:
        (self.root / "a.def").write_text("EXPORTS\n\t_Z3Twov @ 1 NONAME\n\t_Z4Gonev @ 2 NONAME ABSENT\n\t_Z3Onev @ 3 NONAME\n",
                                         encoding="utf-8")
        self.add("a.dll", LIBRARY.replace("EXPORT extern const int", "extern const int"), "dll")
        self.programs["a.dll"]["def"] = "a.def"
        image = self.make("a.dll")
        elf = programs.Elf(self.elf.read_bytes())
        get = lambda name: rom.E32_HEADER.get(image, 0, name)  # noqa: E731
        self.assertEqual((get("iFlags") & 1, get("iExportDirCount")), (1, 3))
        code, _ = elf2e32.load(image, 0x8000, 0x1000_0000, {})
        self.assertEqual(struct.unpack_from("<3Q", code, get("iExportDirOffset") - get("iCodeOffset")),
                         (elf.address("_Z3Twov"), elf.entry, elf.address("_Z3Onev")))
        self.assertEqual((get("iExportDescType"), get("iExportDescSize"), image[rom.E32_HEADER.fixed]), (1, 1, 0b101))

    def test_what_cannot_be_a_file(self) -> None:
        self.add_both()
        self.add("d.ldd", LIBRARY, "ldd")
        self.fails("d.ldd", "only a user program can be a file, not ldd")
        self.add("p.exe", "int One(); int (*f)() = One; extern \"C\" int _E32Startup() { return f(); }", "exe",
                 libraries=["a.lib"])
        self.fails("p.exe", "p.exe: a variable that starts with the address of _Z3Onev, from another DLL: make it const")
        self.add("p.exe", "int None(); extern \"C\" int _E32Startup() { return None(); }", "exe", libraries=["a.lib"])
        self.fails("p.exe", "missing")

    def test_the_command_line(self) -> None:
        self.add_both()
        (self.root / "programs.json").write_text(json.dumps(self.programs), encoding="utf-8")
        run = lambda *args: subprocess.run([sys.executable, elf2e32.__file__, *args],  # noqa: E731
                                           capture_output=True, text=True, encoding="utf-8")
        file = str(self.root / "p.out")
        done = run("--programs", str(self.root), "p.exe", "-o", file)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("a{00020003}[00001234].dll: 7 imports", run("--list", file).stdout)
        done = run("--programs", str(self.root), "none.exe", "-o", file)
        self.assertEqual((done.returncode, done.stderr), (1, "FAIL: none.exe: no .mmp file makes it\n"))


if __name__ == "__main__":
    unittest.main()
