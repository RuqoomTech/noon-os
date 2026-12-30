# ADR 0033 — The ROM format and system calls

Date: 2026-12-30
Status: Accepted

A Symbian ROM is one image: a header, a list of files, and programs that run in place. The
kernel finds everything through addresses in it. System calls come from one list,
`execs.txt`, which a Perl script turned into headers.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Addresses in the ROM | 64-bit, wherever the kernel reads one | The kernel turns them into pointers. Fields that already said `TLinAddr` grew by themselves; the ones that said `TUint32` now say `TLinAddr` |
| Size of the ROM header | 512 bytes, as before | The larger fields come out of the spare space at its end |
| List of files | An entry starts at a multiple of 8, was 4. Positions in the sorted tables still count in units of 4 | An entry holds an address. A directory can still be 256 KB |
| One description for the PC | `symbian/buildtools/rom/romformat.py` | The ROM builder fills these structures in. `--check` asks the compiler for every field, so the two cannot drift apart |
| Numbers of a DLL's functions | Symbian's own, from its `.def` files (`eabi/*.def`). A function that is new here gets a number after the last one. One that is gone leaves a slot that holds the program's entry point, which the kernel already takes for "not there" | Symbian finds some functions by number, such as number 1 of a plug-in |
| System call instruction | `SVC` with the call's number; bit 15 set for a fast call | AArch64 hands the kernel this 16-bit number in a register. On ARM the kernel had to read the instruction from memory |
| System call list | `genexec.py`, a Python copy of `genexec.pl`, run by the build | No Perl (ADR 0005). It writes the same three files, byte for byte |

A `.def` file names functions the compiler's way, and that spelling changes when a type does:
`size_t` is `j` on ARM and `m` here. The ROM builder must match those names (task 3.18).

## Consequences

- The file server and the loader read the same list of files with their own steps of 4 bytes
  (`sr_rom.cpp`, `sf_lepoc.cpp`). They must use 8 when they are ported, in Phase 4.
- `TCodeSegCreateInfo`, which describes a program to the kernel, has 64-bit addresses too.
- Calls with more than four arguments pass the rest in memory, as on ARM. The kernel's side
  comes with the first user program (stage H).
