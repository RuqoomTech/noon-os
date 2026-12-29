<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS — Tasks for Phase 1

How to use this file: open `D:\Work\NoonOs` in Claude Code and paste one task prompt per
session, in order. After each task, review the changes and run the check yourself.
`CLAUDE.md` and `PROGRESS.md` carry the context between sessions.

When Phase 1 ends, this file is rewritten for Phase 2.

---

## Task 1.1 — Print "Noon" in QEMU

```
Task 1.1: print "Noon" in QEMU. Follow CLAUDE.md, including "Plan, then build".

Goal: prove the whole path from source to a running 64-bit program.

Deliver:
- noon/baseport/virt/hello/: a small freestanding AArch64 program (.S startup, a linker
  script, one C++ file) that prints "Noon" and the current exception level on the serial
  port, then stops.
- Serial port and memory addresses taken from the device tree of the pinned QEMU
  (-machine virt,dumpdtb=..., then dtc). Record them in docs/research/qemu-virt.md with
  the QEMU version.
- noon/baseport/virt/hello/run.py: builds the program, runs it in QEMU with a time limit,
  and fails unless "Noon" was printed.

Check: py -3 noon/baseport/virt/hello/run.py prints "Noon" and exits with success.
```

---

## Task 1.2 — Map the nanokernel

```
Task 1.2: map the nanokernel. Follow CLAUDE.md. Change nothing under symbian/.

Goal: know exactly what must be written for AArch64 before writing any of it.

Read symbian/kernelhwsrv/kernel/eka/nkern (nk_exe.mmp, nkern.mmp, nkern_sa.mmp and their
.mmh files), kernel/eka/common and kernel/eka/include/nkern. Compare the arm, x86 and
win32 versions: together they show what a new processor must supply.

Deliver docs/research/nanokernel-map.md:
- the shared files the standalone build compiles;
- every function and macro the processor-specific files supply, one row each: what it
  does, which ARM and x86 file has it, and whether it is needed to link, to run two
  threads, or only later;
- everything the standalone build expects from the board (variant.mmh and others);
- a size estimate (S/M/L) for each group.

Then propose, as one ADR, and wait for my OK:
- nkern or nkernsmp;
- where the AArch64 files live.

Check: every file in nk_exe.mmp and what it includes appears in the map.
```

---

## Task 1.3 — Build generator for one library

```
Task 1.3: build generator. Follow CLAUDE.md.

Goal: turn the nanokernel's .mmp files into a Ninja build, and nothing more.

Deliver:
- noon/build/: a Python generator that reads the .mmp and .mmh files used by nkern.mmp
  and nk_exe.mmp and writes a Ninja file for AArch64. Reuse the reading code in
  noon/tools/audit/audit.py by moving the shared part into one module; do not copy it.
- A board description for virt that supplies what variant.mmh supplied.
- Unsupported .mmp keywords stop with a clear error. They are never ignored.
- Unit tests, run by CI beside the audit tests.

Check: the tests pass, the kernelhwsrv audit --check still passes, and the Ninja file
lists the same sources as docs/research/nanokernel-map.md. Compiling comes in task 1.4.
```

---

## Task 1.4a — Shared nanokernel code compiles

Done, 2026-12-29. Task 1.4 was split in two; see `docs/log/phase-1.md`.

---

## Task 1.4b — Notes on 64-bit problems

```
Task 1.4b: write down the 64-bit problems. Follow CLAUDE.md. Change nothing under symbian/.

Goal: know roughly how big Phase 3 is.

Deliver docs/research/lp64-notes.md:
- each kind of 64-bit problem found in task 1.4a, with an example and how it was fixed;
- the kinds the compiler does not warn about, and how to search for them;
- roughly how often each kind occurs in the shared code of kernel/, euser/ and common/.
  Most of it does not parse for AArch64 yet. Use a scratch copy with the headers patched
  far enough, and say which files could not be counted;
- what must be redesigned rather than fixed, such as message arguments (TIpcArgs,
  RMessage2) and RArray<TInt>.

Check: every number can be produced again by a command given in the notes.
```

---

## Task 1.5 — Stub the rest and link

```
Task 1.5: link the nanokernel. Follow CLAUDE.md.

Goal: a complete 64-bit nanokernel image that links, even though it cannot run yet.

Deliver:
- a stub for each missing function in the map. Every stub stops the program and names
  itself; none returns quietly.
- the linked image for virt, started by the code from task 1.1;
- docs/research/nanokernel-map.md updated: which functions are real, which are stubs.

Check: it links in local and CI builds, and in QEMU it starts and stops at the first stub
with that stub's name printed.

Then close Phase 1: gate review in docs/PROGRESS.md, an honest size estimate for Phases 2
and 3, and a question to me about the split of hours with PyramidOS.
```
