# ADR 0034 — The kernel's own AArch64 code

Date: 2026-12-30. Status: Accepted. Tasks 3.10 to 3.15.

## Context

The full kernel compiles for AArch64. Symbian has processor code for ARM and x86 in the kernel,
its library and the flexible memory model. AArch64 needed the same files, and in a few places
neither original fits.

## Decision

**Where the files are.** `aarch64/` folders beside `arm/` and `x86/`, with the same file names.
Our files are C++ wherever the compiler can do it. Only `cexec.S` and `cumem.S` are assembly.

**Page directories.** An address space keeps one page directory of 2048 entries, as Symbian's
code expects: 1024 for programs and 1024 for the kernel. AArch64 finds it through a level 1
table. Every address space has a small one of its own for programs, and all share one for the
kernel. They live in five fixed pages. `PageDirectoryIndex()` turns an address into an index,
because a kernel address has more bits than the index.

**Page information.** `SPageInfo` has 64 bytes, before 32. `SPageTableInfo` grew too.

**Page tables are cached.** The processor reads them through its data cache, so the kernel maps
them as normal memory. A change needs a barrier, not a cache clean.

**Who asked?** ARM's kernel looks at the saved processor state to see whether a system call came
from a program. We keep a flag in the thread, `iUserCall`. A function that reads a program's
memory then uses instructions that may touch only what the program may touch. `Kern::HalFunction`
clears the flag while the kernel calls itself.

**Faults that are allowed.** Reading a program's memory may fault. All instructions that may do
so lie between two labels in `cexec.S`, and there the fault handler returns to the caller with
the address.

**Numbers that hold addresses.** Fields that only code in the same program reads are widened.
Three places keep 32 bits because a fixed layout needs it: `TFindCodeSeg::iProcess`, the trace
calls' extra arguments and the import table of a paged program. The low half is enough to restore
an address, because every address in our memory map ([ADR 0023](0023-memory-map.md)) is a 32-bit
number with its sign copied upwards.

**Searching for silent mistakes.** `lp64.py` now reads the real build. It fails if a mask, a
cast, an offset or a size of a kind that hides mistakes was not reviewed.

## Consequences

- The memory map cannot grow past 2 GB for programs and 2 GB for the kernel without going back to
  those three places.
- Code that replaces a valid page table entry directly, as Symbian's does, is fine on one
  processor in QEMU. Arm asks for an empty entry in between. This must be settled before Phase 7.
