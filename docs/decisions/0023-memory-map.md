# ADR 0023 — The memory map

Date: 2026-12-29
Status: Accepted

Symbian's flexible memory model fixes where everything lives. On ARM, each program has the
lower 2 GB of a 4 GB address space, and all programs share the upper 2 GB with the kernel.
AArch64 has a much larger address space, split into two halves with their own tables.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Addresses | Symbian's own ARM addresses. From `80000000` up, the 32 bits above are all ones: the ROM starts at `FFFFFFFF80000000` | Restore before redesigning. The shared code keeps its order and distances |
| Size of each half | 2 GB. The rest of the address space is never valid | See below |
| Page tables | 4 KB pages. A page table covers 2 MB, where ARM's covers 1 MB. Entries are 8 bytes | It is the processor's own table size |
| Page directory | One for each process, 16 KB, as four of the processor's tables in a row | Symbian's code sees one table, as before |
| Level above | A small table of two entries for each process, 64 bytes, and one for the shared half | The processor starts there, and Symbian has nothing like it |
| Address spaces | 256, as on ARM | Every AArch64 processor has at least that many |
| Physical addresses | `TPhysAddr` stays 32-bit | QEMU's board fits, and it is used in several hundred places |

Omar chose the 32-bit physical address.

## Why 2 GB halves

The first idea was 4 GB each. A program that runs from the ROM has its code in the upper half
and its data in the lower. Clang reaches data with instructions that span 4 GB. We linked
such a program both ways: with 2 GB halves it links from both ends of the ROM and of the data,
and with 4 GB halves every layout we tried failed. The other ways out are slower code or a
second copy of each program in RAM.

It also keeps the low half of every address unique, which trace records need (ADR 0013).

## Consequences

- A program can use about 2 GB, as on Symbian.
- Physical memory above the first 4 GB cannot be used. Phase 7 must check where the phone's
  RAM is (`later/a21s.md`). Widening `TPhysAddr` later touches the whole memory model.
- Shared code that finds a page directory entry with `address >> KChunkShift` must keep only
  the low 11 bits of the result (tasks 3.14 and 3.23).
- The records for page tables and pages are larger with 64-bit pointers, so two areas in the
  fixed part of the map change size and place.
- Users are kept out of the IPC alias area by a bit in the page directory entry. ARM used
  domains, which AArch64 does not have.
- The map is checked when the self-test is compiled. Task 3.2 is the first to use it.

Every constant, with its reason and source, is in `research/memory-map.md`.
