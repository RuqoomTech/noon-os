<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0037 — The user library

Date: 2026-12-31. Status: Accepted; ADR 0040 replaces the part on leaves. Tasks 3.35 to 3.37 and 3.39 to 3.41.

## Context

`euser.dll` is what every Symbian program is linked with. Its processor files exist for ARM and
x86 only. A leave, Symbian's way to report an error, has two forms: the older one saves the
registers at each `TRAP` and jumps back, and Symbian^3 on ARM uses C++ exceptions.

## Decision

**Leaves jump back.** `TRAP` saves the 21 registers that a function must keep, and `User::Leave`
runs the clean-up stack and puts them back, as on x86. It needs no tables, no unwinder and no
memory, and a leave costs the same at any depth.

**The start of a program.** `eexe.lib` and `edll.lib` hold the entry points, as in Symbian.
The linker's list of global objects takes the place of ARM's.

**The software numbers, `TRealX`,** are C++ with 128-bit integers. ARM has 2000 lines of assembly
for them. They round as Symbian's do.

**Small blocks of the heap** have 16, 32 or 48 bytes, not every multiple of 4: a cell must be
aligned to 16 (ADR 0032). A program that asks for an alignment of 4 or 8 gets 16.

**Symbian's own tests** of the user library run in QEMU, with small changes for 64-bit. A test
prints to the debug port when there is no console, and carries on when there is no loader.

## Consequences

Two things that C++ exceptions do and this does not:

- A local C++ object is not destroyed when a leave passes over it. Symbian's own code does not
  count on that; it uses the clean-up stack.
- After a leave, a local variable that was changed inside the `TRAP` may have its old value.

Code with `try` and `throw` does not build. How much of Phase 5's code has it is not counted yet.
Moving to exceptions later means an unwinder in the user library, tables in the ROM, and compiling
everything again; no source changes. Look at it again before the code of Phase 5.

When a program handles an exception itself and goes on, register x17 is lost: the jump back to the
program needs one register, and the compiler never keeps a value in x17 over a call.
