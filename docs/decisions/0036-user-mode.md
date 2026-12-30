<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0036 — User mode

Date: 2026-12-30. Status: Accepted. Tasks 3.29 to 3.34 and 3.38.

## Context

Programs run in user mode (EL0) and ask the kernel for everything with `SVC`. ADR 0033 set the
form of a system call as the program sees it. This is the kernel's side, and the program's.

## Decision

**Entry.** A slow call saves all registers of the program at the top of the thread's supervisor
stack, in the same form as an exception. A fast call saves only what it uses. Interrupts and
crashes of a program use the same place, so its registers are always found there.

**More than four arguments.** A program passes the address of an array of 64-bit words as the
third argument, as on x86, and the kernel copies the array with the instructions that check the
program's own rights. No address means zeros. Two structures that travel this way,
`SIpcCopyInfo` and `BTrace::SExecExtension`, are padded to whole words.

**Bad calls.** A number that does not exist ends the program with `KERN-EXEC 27`, a bad handle
with `KERN-EXEC 0`, and a bad address with `KERN-EXEC 3`, as in Symbian.

**Floating point.** The compiler uses these registers for ordinary copies in user code, so every
program needs them, and 3.38 moved forward. The kernel itself never uses them. Each thread has
room for its 32 registers. They are saved and loaded only when a second thread uses them: until
then the first one's stay in the processor, and the second one's first use is trapped. Symbian
does the same on ARM.

**Program types.** `TARGETTYPE exe` now means a Symbian program in the ROM. Our test programs
that run without a ROM have a type of their own, `standalone`. `exe` starts with `eexe.lib`, as
in Symbian's build, unless its `.mmp` names another with `FIRSTLIB`, as our small tests do.

**Variables of programs in the ROM** have fixed addresses, as in Symbian: those of an `exe` start
at the first address of a program, 0x00400000, and those of DLLs end at 0x7F000000. The kernel
gives each process its own copy when the program's start-up code asks for it.

## Consequences

- Every thread grows by 528 bytes.
- A program that starts without Symbian's start-up code must call `StaticCallList` itself, or
  its variables are zero.
- Two programs in the ROM may use the same DLL only at the same address, which the ROM builder
  gives it.
