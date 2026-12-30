<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS — Tasks for Phase 3

Agreed with Omar on 2026-12-29. The Phase 2 prompts are in the git history.

**Gate:** a user program starts and prints in QEMU.

**Current goal** (Omar, 2026-12-30): the Symbian screen shows in QEMU, the end of Phase 5, with
every task on the way done. Work straight through to it: no stop for a plan or an OK, take the
recommended option for each decision and write it in an ADR, commit locally, do not push. The
first milestone is 3.28, the kernel idling. Phases 4 and 5 get their task lists when reached.

How to use this file: open the repo in Claude Code and name the next task. `CLAUDE.md` and
`PROGRESS.md` carry the context between sessions.

## The method

The same as in Phases 1 and 2: compile everything, link it with stubs (ADR 0014), then boot
and replace each stub as the system reaches it.

Every task also:

- keeps the Phase 2 programs passing (`run.py`, `selftest`, `crash`), release and debug;
- adds checks where the code can be tested alone, and tries deliberate mistakes against them;
- removes the stubs it replaces from the list that CI compares with the image;
- is split into lettered parts if it grows too large for one sitting.

A task marked **decide** ends with an ADR. If it changes what the system can do, Omar picks.

## What you can see, stage by stage

| Stage | Tasks | At the end |
| --- | --- | --- |
| A. The MMU | 3.1 to 3.3 | The Phase 2 demo runs with the MMU and caches on |
| B. 64-bit designs | 3.4 to 3.9 | The new layouts are settled and tested on the PC and in the self-test |
| C. The kernel links | 3.10 to 3.16 | A full kernel image, with a list of its stubs |
| D. The ROM | 3.17 to 3.21 | The full kernel prints its first line in QEMU |
| E. The kernel boots | 3.22 to 3.28 | The kernel starts its own threads and extensions, then idles |
| F. User mode | 3.29 to 3.34 | A tiny program without `euser` makes a system call |
| G. The user library | 3.35 to 3.39 | `euser.dll` links |
| H. The gate | 3.40 to 3.42 | A normal Symbian program prints |

42 tasks. The estimate was 39 to 75 (`research/port-size.md`), and some of these will split.
Later stages are less certain: they are looked at again when the stage before them ends.

---

## Stage A — The MMU

**3.1 The memory map (decide).** Where the kernel, the ROM, devices and user programs live,
and how Symbian's two table levels fit AArch64's. Done: Symbian's own ARM map, with the
kernel in the top half of the address space and each program's own memory in the bottom half,
2 GB each ([ADR 0023](decisions/0023-memory-map.md)).
Check: every constant in the x86 and ARM `mmboot.h` has an AArch64 value or a reason to go.

**3.2 MMU and caches on.** Done: start-up builds page tables where each address maps to
itself, before the first atomic function runs ([ADR 0024](decisions/0024-mmu-on.md)).
Check: the demo, self-test and crash checks pass. A new crash case writes to read-only
memory, and a null pointer now crashes.

**3.3 The nanokernel in the top half.** Done: every program is linked at Symbian's addresses
and jumps there ([ADR 0025](decisions/0025-programs-in-the-top-half.md)).
Check: as in 3.2, with every reported address in the top half.

## Stage B — 64-bit designs

Six of the nine designs in `research/lp64-notes.md`, which everything after them uses.
Page tables are 3.1 and 3.23, saved registers are 3.29, and language DLLs wait for Phase 5.

**3.4 Arrays and handle tables.** Done: `RArray<TInt>` and `RArray<TUint>` have 4-byte
entries, and `RPointerArray` and the handle table keep whole addresses
([ADR 0026](decisions/0026-arrays-and-handle-tables.md)).
Check: self-test, with addresses above 4 GB.

**3.5 Message arguments.** Done: `TIpcArgs`, `RMessage2` and `RMessageK` have 64-bit slots.
A server reads one as a 32-bit number or as a whole pointer
([ADR 0029](decisions/0029-message-arguments.md)).
Check: sizes and offsets are fixed by compile-time checks; pointers survive a round trip.

**3.6a Text classes as user code.** Done: the build makes libraries of user code, the headers
that every program includes compile, and Symbian's descriptors and `TLex` run in the self-test
([ADR 0030](decisions/0030-user-code.md)).
Check: self-test of the 8-bit and the 16-bit classes.

**3.6b Text formatting.** Done: the user library reads its arguments with `va_arg`, as the
kernel already did, and the kernel prints whole addresses
([ADR 0031](decisions/0031-text-formatting.md)). Turning a real number into text comes with
`TRealX`, in Phase 4 or 5; here the test checks that the right value arrives.
Check: self-test for every format letter, with more arguments than fit in registers.

**3.7a The kernel's heap (decide).** Done: cells aligned to 16 bytes, block sizes of 32 bits
([ADR 0032](decisions/0032-the-heap.md)).
Check: the self-test allocates, frees, grows and checks a heap in the nanokernel image.

**3.7b The heap for programs.** After 3.28: the kernel boots without it. The allocators for
small and for large blocks (`slab.h`, `page_alloc.h`). A page of small blocks counts 1008 bytes
of room but has 992; cells of 12 and 20 bytes go, because a pointer in one is not aligned;
`RHybridHeap::Reset` measures from the wrong place, as shrinking did. Try Symbian's own stress
test, `t_heap2.cpp`.
Check: self-test, as for the kernel's heap.

**3.8 The ROM format (decide).** Done: 64-bit addresses in `TRomHeader`, `TRomImageHeader` and
the ROM's file list, and how a DLL's functions are numbered
([ADR 0033](decisions/0033-rom-format-and-system-calls.md)).
Check: Python and C++ agree on every offset.

**3.9 System call list.** Done: `genexec.py` turns `execs.txt`, 315 calls, into the kernel's
tables and the user library's stubs. Arguments are 64-bit. The calls that send a message will
pass five 64-bit words (ADR 0029).
Check: the same calls, numbers and flags as `genexec.pl` gives.

## Stage C — The kernel links

**3.10 Build the full kernel's file list.** The generator reads `ekern.mmp`, `kc_exe.mmp` and
`memmodel.mmp`, with the flexible memory model, and lists what does not compile.
Check: a count of files that compile, compared in CI.

**3.11 `common/` and `klib/` compile.** 12 warnings: 3.7a fixed the others. The text
classes (`des8.cpp`, `des16.cpp`) already compile as user code. Collation, the sorting of text by
a country's rules, is still to do: `euser/unicode/collate.cpp` has 4 warnings.

**3.12 `kernel/` compiles, first half.** 140 warnings in all, and the silent bugs in
`skernel.cpp`. The kernel's copies of a descriptor's header, `TRawDesHeader` and `TDesHeader`,
keep only 32 bits of an address: widen them, and read the 64-bit layout of `TPtr` and `TPtrC`.

**3.13 `kernel/` compiles, second half.**

**3.14 The memory model compiles, first half.** 95 warnings, the masks in `mvalloc.cpp`, and
the new constants from 3.1.

**3.15 The memory model compiles, second half.**
Check for 3.11 to 3.15: the files compile, release and debug, with no new exception in
`known-warnings.txt`. `lp64.py` shows the numbers falling.

**3.16 Link it with stubs.** The full kernel links, and a new page lists every stub in the
order the kernel should reach them, with its x86 and ARM version. It includes nanokernel
functions that Phase 2 did not need ("Later" in `nanokernel-map.md`).
Check: CI compares the list with the image, as it does for the nanokernel.

## Stage D — The ROM

**3.17 ROM builder: one program.** Python reads the linked kernel and writes a ROM image with
its header. Decide first whether to update Symbian's own `romkiteka2` instead (ADR 0027).
Check: tests on the PC read every field back.

**3.18 Build DLLs.** The generator links kernel extensions and DLLs, with exported functions.
Check: a small DLL shows the exports and imports it should.

**3.19 ROM builder: several programs.** It places each file, connects imports to exports and
fills in the kernel's data area, the list of extensions and the file list.
Check: tests on the PC; a missing function stops the build and is named.

**3.20 Start-up.** Our bootstrap finds the memory, builds the kernel's page tables, fills in
the super page and enters the kernel in the ROM.
Check: `run.py kernel` reaches `KernelMain`.

**3.21 The board library.** `virt`'s version of Symbian's `Asic` class: serial output,
interrupts and tick, moved from Phase 2's code. Guides: `bsptemplate/` and Symbian's own QEMU
board, `syborg`. `KPrintf` becomes real, so the last nanokernel stub goes. `Kern::Printf`
also needs some of the tracing functions that Phase 2 left out.
Check: `Kern::Printf` prints from the full kernel.

## Stage E — The kernel boots

In the order of `K::InitialiseMicrokernel` and `K::Init3` (`kernel/sinit.cpp`).

**3.22 Kernel faults.** `Kern::Fault` and exceptions print what went wrong, then power off.
It comes first because every later task needs it.
Check: a deliberate fault and a bad access name the cause.

**3.23 Page-table code.** The AArch64 version of `xmmu.cpp`: entries, permissions, and
clearing the caches of old translations.
Check: self-test maps, changes and unmaps pages, and reads the result back from the
processor.

**3.24 First set-up.** `M::Init1`, `A::Init1`, the first kernel heap, thread and process.
Check: the kernel gets to `M::Init2`.

**3.25 Memory allocation.** `M::Init2` and what it needs from the memory model: free pages,
page tables, kernel heap growth.
Check: the kernel heap grows and shrinks, and no page is lost.

**3.26 The supervisor thread.** The rest of `K::InitialiseMicrokernel`. Every thread now
belongs to a process, so the thread switch calls the memory model's `DoProcessSwitch`. Today
it stops the system there.
Check: the supervisor thread runs.

**3.27 Kernel services.** `K::Init3`: timers, DFC threads, properties, the event queue and
random numbers.
Check: a kernel timer fires on time.

**3.28 Extensions.** The kernel finds and starts extensions from the ROM.
Check: a small extension prints, and the kernel then idles.

## Stage F — User mode

**3.29 In and out of user mode.** Saved registers, a user stack, and interrupts that arrive
in user mode.
Check: self-test. A user thread keeps all its registers while the timer interrupts it, and
cannot touch kernel memory.

**3.30 System calls.** The fast and slow tables from 3.9, and looking up handles.
Check: self-test. Wrong call numbers and bad handles are refused.

**3.31 Copying to and from programs.** `kumemget`, `umemput` and the traps around them.
Check: a bad user address gives an error, and the kernel goes on.

**3.32 Processes.** A second address space, and really switching between two of them.
Check: two processes see different data at the same address.

**3.33 The first process from the ROM.** `exstart` starts a tiny program that uses system
calls directly, without `euser`.
Check: it prints one line and exits.

**3.34 Programs that crash.** A bad access ends the program, not the system.
Check: it dies with `KERN-EXEC 3`, and the kernel goes on.

## Stage G — The user library

**3.35 `euser` compiles, first half.** 49,888 lines in all, with 71 warnings.

**3.36 `euser` compiles, second half.** `cbase`, `maths` and `unicode` with it.
Clang refuses calls that pass a `TRealX` to `Format`: pass a `TReal` there (ADR 0031).
Check for both: as for 3.11 to 3.15.

**3.37 Leaves (decide).** `TRAP` and `User::Leave` for AArch64. Starting point: Symbian's
older way, which saves the registers and jumps back, as on x86. The other way is C++
exceptions. Phase 5 may need them, so the ADR says what changing later would cost.
Check: self-test. Nested traps, and registers kept.

**3.38 Floating point in programs.** Save and load the registers when threads switch. The
large software number type, `TRealX`, stays a stub.
Check: two threads calculate at once and get the right results.

**3.39 Link `euser.dll`.** With the code that starts a program and its global objects.
Check: it links, and its stubs are listed and compared in CI.

## Stage H — The gate

**3.40 The first normal program.** `E32Main`, linked with `euser.dll`, prints with
`RDebug::Print`.
Check: `run.py kernel` shows it, release and debug.

**3.41 A user self-test.** Heap, threads, semaphores, timers, leaves, strings and a chunk.
Check: it passes, and every stub it can reach is gone.

**3.42 Gate review.** In `PROGRESS.md`, with an estimate for Phase 4 and its task list.

---

## Left for later

Each stays a listed stub, or out of the image, until something needs it. The first two are
Omar's choices ([ADR 0022](decisions/0022-phase-3-scope.md)).

| What | When | Why |
| --- | --- | --- |
| The loader, E32Image64 and `elf2e32` | Phase 4 | The kernel starts its first program straight from the ROM. The ROM builder reads Clang's ELF files |
| Messages between two processes | Start of Phase 4 | Nothing uses them until there is a file server. Their layout is settled in 3.5 |
| Shared buffers, demand paging | When a driver or a small phone needs them | The gate does not |
| `TRealX`, so also `%f` and `TReal` to text | Phase 4 or 5 | Up to 2,800 lines, and the gate prints no decimals |
| Language DLLs | Phase 5 | Default texts are enough |
| More than one core | Phase 7 | ADR 0011 |
| Symbian's own kernel tests | After Phase 4 | Most need the text shell |
