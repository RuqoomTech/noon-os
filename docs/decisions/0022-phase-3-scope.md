# ADR 0022 — What Phase 3 leaves for Phase 4

Date: 2026-12-29
Status: Accepted

Phase 3's gate is one user program that starts and prints in QEMU. The plan also put the
loader and `elf2e32` in this phase. The gate needs neither (`research/port-size.md`).

## Decisions

Omar's choices:

| Topic | Decision | Why |
| --- | --- | --- |
| Loader | Phase 4 | It is part of the file server (`fileserver/sfile/sf_ldr.cpp`), which comes in Phase 4 |
| E32Image64 and `elf2e32` | Phase 4, with the loader | Nothing reads an E32Image64 file before the loader exists. The ROM builder reads Clang's ELF files |
| Messages between two processes | Start of Phase 4 | Nothing uses them before the file server. The other choice cost two or three tasks more now |

## Consequences

- The kernel starts its first program straight from the ROM (`kernel/exstart.cpp`).
- The layout of message arguments is still settled in Phase 3 (task 3.5), because it changes
  the system calls.
- Phase 3 proves less of the kernel: a mistake in messages shows up only in Phase 4.
- `E32Image64` stays the format for executables (ADR 0003).
