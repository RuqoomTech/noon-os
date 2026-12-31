"""Tests for rombuild.py. Run: py -3 -m unittest discover -s symbian/buildtools/rom -v

They compile small programs, so they need clang and ld.lld."""

from __future__ import annotations

import datetime
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import programs  # noqa: E402
import rombuild  # noqa: E402
import romformat as rom  # noqa: E402

import generate  # noqa: E402  (rombuild adds its folder)
import symbuild  # noqa: E402

BASE, DATA, LOAD = 0xFFFF_FFFF_8000_0000, 0xFFFF_FFFF_C800_0000, 0x4020_0000
HEAD = f"romlinearbase={BASE:#x}\nromloadaddress={LOAD:#x}\nkerneldataaddress={DATA:#x}\n"
KERNEL = r"""
#define EXPORT __attribute__((visibility("default")))
int values[3] = {1, 2, 3};
char cleared[100];
struct Base { virtual int Number(); };
int Base::Number() { return 7; }
EXPORT int Add(int a, int b) { return a + b + values[1]; }
EXPORT int Second() { return 2; }
EXPORT int variable = 5;
int Hidden() { return cleared[4]; }
static int started = Add(1, 2);
extern "C" int _E32Startup_Body() { return Second() + started; }
"""
DRIVER = r"""
int Add(int a, int b);
extern int variable;
extern "C" __attribute__((aligned(2048))) int _E32Dll(int) { return Add(variable, 4); }
alignas(256) int big[64] = {9};
__attribute__((visibility("default"))) int Service() { return 3; }
"""

# What the compiler needs for "catch", and a program that catches something.
RUNTIME = r"""
#define EXPORT extern "C" __attribute__((visibility("default")))
EXPORT void __gxx_personality_v0() {}
EXPORT void* __cxa_begin_catch(void*) { return 0; }
EXPORT void __cxa_end_catch() {}
extern "C" int _E32Dll(int) { return 0; }
void operator delete(void*, unsigned long) noexcept {}
namespace __cxxabiv1 { struct __class_type_info { virtual ~__class_type_info(); }; }
__cxxabiv1::__class_type_info::~__class_type_info() {}
"""
CATCHES = r"""
struct X { int a; };
__attribute__((weak)) void Call() { asm(""); }
extern "C" int ENTRY(int) {
    try { Call(); } catch (X& x) { return x.a; }
    return 0;
}
asm(R"(
    .section .rodata.descriptor, "a"
    .balign 8
    .globl "Symbian$$CPP$$Exception$$Descriptor"
"Symbian$$CPP$$Exception$$Descriptor":
    .quad __exception_index_start, __exception_index_end, __code_start, __code_end
    .text
)");
"""


class SmallRomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        tools = generate.find_tools(["clang", "ld-lld"])
        cls.clang, cls.linker = str(tools["clang"]), str(tools["ld-lld"])

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.programs: dict[str, dict] = {}

    def add(self, name: str, code: str, kind: str = "ldd", **facts: object) -> None:
        source = self.root / f"{name}.cpp"
        source.write_text(code, encoding="utf-8")
        user = ["-fexceptions", "-fdata-sections"] if kind in ("exe", "dll") else ["-fno-exceptions"]
        subprocess.run([self.clang, "--target=aarch64-none-elf", "-ffreestanding", *user, "-fno-rtti",
                        "-O1", "-g", "-fvisibility=hidden", "-mcmodel=small", "-c", str(source), "-o", str(self.root / name)],
                       check=True)
        self.programs[name] = {"type": kind, "libraries": [], "def": "", **facts}

    def add_kernel(self, code: str = KERNEL) -> None:
        self.add("k.exe", code, "exexp", uid=["0x1000008b", "0x100041af"], linkas=["ekern.exe"],
                 vendorid=["0x70000001"], capability=["all"])

    def build(self, text: str) -> bytes:
        (self.root / "rom").mkdir(exist_ok=True)
        (self.root / "rom/x.oby").write_text(HEAD + text, encoding="utf-8")
        description = rombuild.read_description(self.root, "rom/x.oby")
        self.builder = rombuild.Builder(description, self.programs, self.root, self.linker, self.root / "out/x.elf",
                                        self.root)
        return self.builder.build()

    def fails(self, text: str, message: str) -> None:
        with self.assertRaises((rombuild.RomError, symbuild.BuildFileError)) as caught:
            self.build(text)
        self.assertIn(message, str(caught.exception))

    def head(self, image: bytes, name: str) -> dict:
        """The header of a program, found as the kernel finds it: through the folders."""
        folder = rom.ROM_HEADER.get(image, 0, "iRomRootDirectoryList") - BASE
        self.assertEqual(rom.ROOT_DIRECTORY_LIST.get(image, folder, "iNumRootDirs"), 1)
        at = rom.ROOT_DIR_INFO.get(image, folder + 8, "iAddressLin") - BASE
        for part in name.split("\\"):
            size, = struct.unpack_from("<i", image, at)
            place, end = at + 8, at + 8 + size
            while place < end:
                self.assertEqual(place % 8, 0)
                length = rom.ROM_ENTRY.get(image, place, "iNameLength")
                if image[place + 18:place + 18 + 2 * length].decode("utf-16-le") == part:
                    break
                place += rombuild.align(18 + 2 * length, 8)
            self.assertLess(place, end, part)
            at = rom.ROM_ENTRY.get(image, place, "iAddressLin") - BASE
        self.entry = place + BASE
        return {f.name: rom.ROM_IMAGE_HEADER.get(image, at, f.name) for f in rom.ROM_IMAGE_HEADER.fields} | {"at": at + BASE}

    def test_one_program(self) -> None:
        self.add_kernel()
        image = self.build("version=1.02(3)\ntime=02/03/2026 04:05:06\nkernelheapmin=0x5000\n"
                           "kerneltrace 0x80000000 1\nPlatSecEnforcement ON\nPlatSecDisabledCaps -TCB+CommDD+DRM\nprimary=k.exe sys\\bin\\ekern.exe\n")
        head = self.head(image, "sys\\bin\\ekern.exe")
        get = lambda name: rom.ROM_HEADER.get(image, 0, name)  # noqa: E731
        self.assertEqual((get("iRomBase"), get("iRomSize"), get("iUncompressedSize"), len(image) % 4096),
                         (BASE, len(image), len(image), 0))
        self.assertEqual((get("iPrimaryFile"), get("iVariantFile"), get("iExtensionFile")), (self.entry, 0, 0))
        self.assertEqual((get("iVersion"), get("iTraceMask")), ([0x201, 3], [1, 0x80000000, 0, 0, 0, 0, 0, 0]))
        self.assertEqual((get("iKernelConfigFlags"), get("iDisabledCapabilities")), (2, [1 << 1 | 1 << 6, 0]))
        since = datetime.timedelta(microseconds=get("iTime")) - datetime.timedelta(days=366 + 12)
        self.assertEqual(datetime.datetime(1, 1, 1) + since, datetime.datetime(2026, 3, 2, 4, 5, 6))

        self.assertEqual((head["iUid1"], head["iUid2"], head["iUid3"]), (0x1000007A, 0x1000008B, 0x100041AF))
        self.assertEqual(head["iS"], [0x100041AF, 0x70000001, 0xFFFFF, 0])
        self.assertEqual(head["iFlags"] & 0xF80000FF, 0x80000028)
        self.assertEqual((head["iHeapSizeMin"], head["iHardwareVariant"]), (0x5000, 0x01000000))
        self.assertEqual(head["iDataBssLinearBase"], DATA)
        self.assertEqual(head["iTotalDataSize"], head["iDataSize"] + head["iBssSize"])
        self.assertEqual(get("iTotalSvDataSize"), rombuild.align(head["iTotalDataSize"], 64))
        self.assertGreaterEqual(head["iBssSize"], 100)
        data = image[head["iDataAddress"] - BASE:][:head["iDataSize"]]
        self.assertIn(struct.pack("<3i", 1, 2, 3), data)
        # The code is what the linker made for this address, and the entry point is inside it.
        elf = rombuild.Elf((self.root / "out/x/sys.bin.ekern.exe.elf").read_bytes())
        self.assertEqual(elf.section(".text").address, head["iCodeAddress"])
        self.assertEqual(image[head["iCodeAddress"] - BASE:][:head["iTextSize"]], elf.section(".text").data)
        self.assertEqual(head["iEntryPoint"], elf.address("_E32Startup_Body"))

        names = ["_Z3Addii", "_Z6Secondv", "_ZTV4Base", "variable"]
        self.assertEqual(head["iExportDirCount"], len(names))
        table = struct.unpack_from("<4Q", image, head["iExportDir"] - BASE)
        self.assertEqual(table, tuple(elf.address(name) for name in names))
        self.assertGreaterEqual(table[3], DATA)

    def test_a_driver_uses_the_kernel(self) -> None:
        self.add_kernel()
        self.add("d.ldd", DRIVER, libraries=["ekern.lib"])
        image = self.build("primary=k.exe ekern.exe\nextension=d.ldd one.dll\nextension[0x5]=d.ldd two.dll\n"
                           "device=d.ldd three.ldd\n")
        chain, entry = [], rom.ROM_HEADER.get(image, 0, "iExtensionFile")
        while entry:
            at = rom.ROM_ENTRY.get(image, entry - BASE, "iAddressLin") - BASE
            chain.append((rom.ROM_IMAGE_HEADER.get(image, at, "iHardwareVariant"),
                          rom.ROM_IMAGE_HEADER.get(image, at, "iFlags") & 0xF0000009))
            entry = rom.ROM_IMAGE_HEADER.get(image, at, "iNextExtension")
        self.assertEqual(chain, [(0x01000000, 0x20000009), (5, 0x20000009)])
        kernel = rombuild.Elf((self.root / "out/x/ekern.exe.elf").read_bytes())
        driver = rombuild.Elf((self.root / "out/x/two.dll.elf").read_bytes())
        for name in ("_Z3Addii", "variable"):
            self.assertEqual(driver.address(name) or next(s.value for s in driver.symbols if s.name == name),
                             kernel.address(name))
        head = self.head(image, "three.ldd")
        self.assertEqual(head["iDllRefTable"], 0)  # the kernel needs no loading
        self.assertEqual((head["iUid1"], head["iUid2"]), (0x10000079, 0x100000AF))  # the loader asks for them
        # Code and data that need a larger step than the ROM's still are where the linker put them.
        driver = rombuild.Elf((self.root / "out/x/three.ldd.elf").read_bytes())
        self.assertEqual((head["iEntryPoint"] % 2048, head["iEntryPoint"]), (0, driver.address("_E32Dll")))
        self.assertEqual((head["iCodeAddress"], head["iDataBssLinearBase"]),
                         (driver.section(".text").address, driver.section(".data").address))
        self.assertEqual(image[head["iCodeAddress"] - BASE:][:head["iTextSize"]], driver.section(".text").data)
        self.assertEqual(driver.address("big") % 256, 0)

    def test_a_driver_names_the_library_it_needs(self) -> None:
        self.add_kernel()
        self.add("lib.dll", "extern \"C\" int _E32Dll(int) { return 0; }\n"
                            "__attribute__((visibility(\"default\"))) int Add(int a, int b) { return a - b; }\n", "kdll")
        self.add("d.ldd", "int Add(int, int); extern \"C\" int _E32Dll(int) { return Add(1, 4); }", libraries=["lib.lib"])
        image = self.build("primary=k.exe ekern.exe\ndevice=lib.dll lib.dll\ndevice=d.ldd d.ldd\n")
        table = self.head(image, "d.ldd")["iDllRefTable"] - BASE
        self.assertEqual(rom.DLL_REF_TABLE.get(image, table, "iNumberOfEntries"), 1)
        self.assertEqual(struct.unpack_from("<Q", image, table + 8)[0], self.head(image, "lib.dll")["at"])

    def test_missing_functions_are_named(self) -> None:
        self.add_kernel()
        self.add("d.ldd", "int Hidden(); int None(); extern \"C\" int _E32Dll(int) { return Hidden() + None(); }",
                 libraries=["ekern.lib"])
        roms = "primary=k.exe ekern.exe\ndevice=d.ldd d.ldd\n"
        self.fails(roms, "d.ldd: missing functions:\n  _Z4Nonev\n  _Z6Hiddenv, which k.exe does not export")
        self.programs["d.ldd"]["libraries"] = ["euser.lib"]
        self.fails(roms, "d.ldd: euser.lib is not in this ROM")
        self.add_kernel("int f() { return 1; }")
        self.fails("primary=k.exe ekern.exe\n", "k.exe: no entry point")

    def test_the_bootstrap_comes_first(self) -> None:
        self.add_kernel()
        self.add("boot.bin", "extern \"C\" void _start() { asm(\"mov x7, #7\"); }")
        text = "bootbinary=boot.bin\nprimary=k.exe ekern.exe\n"
        image = self.build(text)
        jump, = struct.unpack_from("<I", image)
        self.assertEqual(jump >> 26, 5)  # B
        self.assertEqual(struct.unpack_from("<I", image, (jump & 0x3FFFFFF) * 4)[0], 0xD28000E7)  # mov x7, #7
        elf = rombuild.one_segment_elf(image, LOAD)
        self.assertEqual(struct.unpack_from("<Q", elf, 24)[0], LOAD)
        self.assertEqual(elf[4096:], image)
        self.add("boot.bin", "int n = 4; extern \"C\" int* _start() { return &n; }")
        self.fails(text, "the bootstrap cannot have variables")

    def test_files_are_sorted_as_the_file_server_searches(self) -> None:
        self.add_kernel()
        (self.root / "f.txt").write_bytes(b"hello")
        names = ["b.txt", "A.TXT", "_c.txt", "z\\in.txt", "Y\\deep\\in.txt"]
        image = self.build("primary=k.exe ekern.exe\n" + "".join(f"data=f.txt {name}\n" for name in names))
        lines = [line.split()[0] for line in rombuild.list_rom(image)[1:]]
        self.assertEqual(lines, ["\\Y\\deep\\in.txt", "\\z\\in.txt", "\\_c.txt", "\\A.TXT", "\\b.txt", "\\ekern.exe"])
        self.assertIn(b"hello", image)

    def test_text_becomes_utf_16(self) -> None:
        self.add_kernel()
        (self.root / "f.ini").write_bytes("نون 1\n".encode())
        self.assertIn(b"\xff\xfe" + "نون 1\n".encode("utf-16-le"), self.build("primary=k.exe ekern.exe\ntext=f.ini f.ini\n"))

    def test_pictures_for_a_rom_become_wider(self) -> None:
        header = (40, 1, 1, 0, 0, 8, 0, 0, 0)
        old = struct.pack("<2i2i", 0x10000041, 2, 16, 16 + 72) + b"".join(
            struct.pack("<17i", 0x10000040, 3, 0, 0, 4, 44, *header, -1, 68) + pixels for pixels in (b"abcd", b"efgh"))
        new = rombuild.wider_pictures(old)
        self.assertEqual(struct.unpack_from("<4i", new), (0x10000041, 2, 16, 16 + 88))
        for start, pixels in ((16, b"abcd"), (104, b"efgh")):
            self.assertEqual(struct.unpack_from("<2i2q14i", new, start), (0x10000040, 3, 0, 0, 4, 44, *header, -1, 80, 0))
            self.assertEqual(new[start + 80:start + 84], pixels)
        self.assertEqual(rombuild.wider_pictures(b"resource" + old), b"resource" + new)
        with self.assertRaises(rombuild.RomError):
            rombuild.wider_pictures(old[4:])

    def test_mistakes_in_the_description(self) -> None:
        self.add_kernel()
        self.add("u.dll", "int n = 4; extern \"C\" int* _E32Dll(int) { return &n; }")
        kernel = "primary=k.exe ekern.exe\n"
        for text, message in {
            "stack=5": "x.oby:4: unsupported: stack=5", "romsize=x": "romsize: not a number: x",
            "rom size": "unsupported", "???": "cannot read: ???", "time=2026": "time is day/month/year",
            kernel + "file=k.exe": "file needs a file and its path",
            kernel + "data=none b": "none: no such file", kernel + kernel: "twice in the ROM: ekern.exe", "data=rom\\x.oby b": "a ROM needs one primary file",
            "file=none.exe a": "none.exe: no .mmp file makes it",
            kernel + "romsize=0x800": "and romsize is 0x800",
        }.items():
            with self.subTest(text=text):
                self.fails(text, message)

    def test_user_programs_have_their_data_in_their_own_memory(self) -> None:
        self.add_kernel()
        library = "extern \"C\" int _E32Dll(int) { return 0; } "
        self.add("a.dll", library + "__attribute__((visibility(\"default\"))) int a = 4; int big[2000]; int* p = big;",
                 "dll")
        self.add("b.dll", library + "extern int a; __attribute__((visibility(\"default\"))) int* B() { return &a; }",
                 "dll", libraries=["a.dll"])
        self.add("c.dll", library + "int c = 1; __attribute__((visibility(\"default\"))) int* C() { return &c; }", "dll")
        self.add("p.exe", "int* B(); int n[2] = {5}; extern \"C\" int* _E32Startup(int i) { return i ? B() : n; }",
                 "exe", libraries=["b.dll"], epocheapsize=["0x2000", "0x3000"], secureid=["7"],
                 epocprocesspriority=["fileserver"])
        image = self.build("primary=k.exe ekern.exe\nsecondary=p.exe p.exe\nfile=a.dll a.dll\nfile=b.dll b.dll\n"
                           "file=c.dll c.dll\n")
        data, init, present = rombuild.FLAG_DATA, rombuild.FLAG_DATA_INIT, rombuild.FLAG_DATA_PRESENT
        for name, address, flags in (("p.exe", 0x400000, data | init | present), ("a.dll", 0x7EFFE000, data | init | present),
                                     ("b.dll", 0, init | present), ("c.dll", 0x7EFFD000, data | init | present)):
            head = self.head(image, name)
            self.assertEqual((head["iDataBssLinearBase"], head["iFlags"] & (data | init | present)), (address, flags), name)
        head = self.head(image, "p.exe")
        self.assertEqual((head["iUid1"], head["iHeapSizeMin"], head["iHeapSizeMax"], head["iPriority"]),
                         (programs.KEXE_UID, 0x2000, 0x3000, 750))
        self.assertEqual(head["iS"][0], 7)
        # The kernel gives data blocks of 1, 2, 4... pages, and no two programs may share one.
        self.add("a.dll", library + "__attribute__((visibility(\"default\"))) int a = 4; char d[0x4800]; char* p = d;", "dll")
        big = self.build("primary=k.exe ekern.exe\nfile=c.dll c.dll\nfile=a.dll a.dll\nfile=b.dll b.dll\nfile=p.exe p.exe\n")
        self.assertEqual([self.head(big, name)["iDataBssLinearBase"] for name in ("c.dll", "a.dll")],
                         [0x7EFFF000, 0x7EFF0000])
        self.programs["p.exe"]["epocprocesspriority"] = ["urgent"]
        self.fails("primary=k.exe ekern.exe\nfile=p.exe p.exe\nfile=b.dll b.dll\nfile=a.dll a.dll\n",
                   "no process priority is called urgent")
        self.assertEqual(rom.ROM_HEADER.get(image, 0, "iTotalUserDataSize"), 0x3000)
        self.assertEqual(rom.ROM_HEADER.get(image, 0, "iRomExceptionSearchTable"), 0)

    def test_exceptions_find_their_tables(self) -> None:
        """The compiler's tables are in the ROM's code, and a list leads to them by address."""
        self.add_kernel()
        self.add("r.dll", RUNTIME, "dll")
        self.add("p.exe", CATCHES.replace("ENTRY", "_E32Startup"), "exe", libraries=["r.dll"])
        self.add("q.dll", CATCHES.replace("ENTRY", "_E32Dll"), "dll", libraries=["r.dll"])
        image = self.build("primary=k.exe ekern.exe\nfile=q.dll q.dll\nfile=r.dll r.dll\nfile=p.exe p.exe\n")
        at = rom.ROM_HEADER.get(image, 0, "iRomExceptionSearchTable") - BASE
        count, _, first, second, end = struct.unpack_from("<iI3Q", image, at)
        heads = [self.head(image, name) for name in ("q.dll", "p.exe")]     # r.dll has no descriptor
        self.assertEqual((count, first, second), (2, *(head["iCodeAddress"] for head in heads)))
        self.assertEqual(end, second + heads[1]["iCodeSize"])
        for head in heads:
            self.assertEqual(head["at"] + rom.ROM_IMAGE_HEADER.size, head["iCodeAddress"])
            index, index_end, code, code_end = struct.unpack_from("<4Q", image, head["iExceptionDescriptor"] - BASE)
            self.assertEqual((code, code_end), (head["iCodeAddress"], head["iCodeAddress"] + head["iCodeSize"]))
            self.assertEqual(image[index - BASE:index - BASE + 4], bytes([1, 0x1B, 3, 0x3B]))  # see unwind.cpp
            functions, = struct.unpack_from("<I", image, index - BASE + 8)
            self.assertEqual(index_end - index, 12 + 8 * functions)
            self.assertEqual((head["iDataSize"], head["iDataBssLinearBase"]), (0, 0))  # no variables
        self.add("bad.exe", "asm(\".data\\n.type v, %object\\nv: .word 1\\n.text\"); extern \"C\" void _E32Startup() {}", "exe")
        self.fails("primary=k.exe ekern.exe\nfile=bad.exe bad.exe\n", "bad.exe: v is in .data")

    def test_defines_and_included_files(self) -> None:
        self.add_kernel()
        (self.root / "rom").mkdir()
        (self.root / "rom/k.iby").write_text("define PLACE sys\\bin\n#ifdef __TWICE__\nrubbish\n#endif\n", encoding="utf-8")
        image = self.build("#include \"k.iby\"\nREM a comment\nprimary=k.exe ##PLACE##\\ekern.exe\n")
        self.assertTrue(self.head(image, "sys\\bin\\ekern.exe"))

    def test_resources_come_with_their_program(self) -> None:
        self.add_kernel()
        self.add("p.dll", "struct A {}; const A* ImplementationGroupProxy(int&) { return 0; } extern \"C\" int _E32Dll() { return 0; }",
                 "plugin", resources=["resource/plugins/p.rsc"])
        for name in ("plugins/p", "apps/q"):
            (self.root / f"z/resource/{name}.rsc").parent.mkdir(parents=True, exist_ok=True)
            (self.root / f"z/resource/{name}.rsc").write_bytes(name.encode() + b" is here")
        image = self.build("primary=k.exe ekern.exe\nfile=p.dll p.dll\ndata=p.dll img\\p.dll\n"
                           "resource=resource/apps/q.rsc other\\q.rsc\n")
        self.head(image, "resource\\plugins\\p.rsc")
        self.head(image, "other\\q.rsc")
        self.assertEqual((image.count(b"plugins/p is here"), image.count(b"apps/q is here")), (1, 1))

    def test_a_program_as_a_file(self) -> None:
        self.add_kernel()
        code = "extern \"C\" int _E32Startup() { return 1; }"
        self.add("p{00010002}.exe", code, "exe", version=["1.2"])
        image = self.build("define KIND data\nprimary=k.exe ekern.exe\n##KIND##=p{00010002}.exe img\\p.exe\n"
                           "file=p{00010002}.exe p.exe\n")
        at = image.index(b"EPOC") - 16
        self.assertEqual(rom.E32_HEADER.get(image, at, "iUid1"), 0x1000007A)
        self.assertEqual(rom.E32_HEADER.get(image, at, "iModuleVersion"), 0x10002)
        self.assertEqual(self.head(image, "p.exe")["iModuleVersion"], 0x10002)


class PartsTest(unittest.TestCase):
    def test_numbers_of_exports(self) -> None:
        text = "EXPORTS\n\t_Z1av @ 2 NONAME\n\t_Z1bmm @ 3 NONAME ; note\n\t_Z1c @ 4 NONAME ABSENT\n\t_Z4mlilm @ 5\n"
        numbers = programs.read_def(text)
        self.assertEqual(numbers, {2: "_Z1av", 3: "_Z1bmm", 5: "_Z4mlilm"})
        def symbol(name: str, visible: bool = True) -> programs.Symbol:
            return programs.Symbol(name, 0, 4, 1, 2, 1, visible)
        found = programs.number_exports([symbol("_Z1bjm"), symbol("_Z1av", False), symbol("_Z4mlilj"), symbol("other"),
                                         symbol("hidden", False), symbol("_E32Dll")], numbers)
        # 1 and 4 are gaps. What the file does not name comes last, and hidden ones stay out.
        # So does the entry point.
        self.assertEqual(found, [None, "_Z1av", "_Z1bjm", None, "_Z4mlilj", "other"])

    def test_capabilities(self) -> None:
        self.assertEqual(programs.capability_words(["all", "-tcb"]), [0xFFFFE, 0])
        self.assertEqual(programs.capability_words(["CommDD", "UserEnvironment"]), [0x80002, 0])
        self.assertEqual(programs.capability_words(["none"]), [0, 0])
        with self.assertRaisesRegex(rombuild.RomError, "no capability is called fly"):
            programs.capability_words(["fly"])

    def test_uid_checksum(self) -> None:
        # From the start of a Symbian executable: 1000007A 100039CE 00000000
        self.assertEqual(programs.uid_checksum([0, 0, 0]), 0)
        self.assertEqual(programs.uid_checksum([1, 0, 0]) >> 16, 0)
        self.assertNotEqual(programs.uid_checksum([1, 0, 0]), programs.uid_checksum([0, 1, 0]))


if __name__ == "__main__":
    unittest.main()
