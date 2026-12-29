<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS — Tasks for Phase 2

How to use this file: open the repo in Claude Code and name the next task. `CLAUDE.md` and
`PROGRESS.md` carry the context between sessions. The Phase 1 prompts are in the git history.

**All seven tasks are done** (2026-12-29). Next, this file is rewritten for Phase 3, with
Omar.

**Gate:** two Symbian threads take turns in QEMU.

Every task replaces stubs with real code (ADR 0014), removes their rows from
`docs/research/nanokernel-map.md`, adds checks to the self-test where the code can be tested
alone, and passes with `run.py`, release and debug. "Group" means a group in the map. A task
that grows too large is split into lettered parts.

---

## Task 2.1 — The small functions

Groups 2, 9 and 10: memory functions, atomic and bit functions, interrupts off and on, and
the kernel lock.

Check: `run.py selftest` passes. The nanokernel now stops at `NKern::Init0`.

## Task 2.2 — Exceptions say what went wrong

Group 6 and the board's `ExcFault`: the vector table, saved registers, and a printout of the
kind of exception, its address and the registers. No system calls yet.

Check: a deliberate bad access and an undefined instruction each print a report and power
off, where today they hang.

## Task 2.3 — Interrupt controller and timer

Board code: the GIC and the timer, with addresses and interrupt numbers from
`docs/research/qemu-virt.md` and Arm's manuals.

Check: a program that polls, without taking an interrupt yet, sees the timer fire.

## Task 2.4 — Interrupts

Groups 4 and 5: `NKern::Init0`, the interrupt entry, its own stack, and the call to
`NTimerQ::Tick`.

Check: the tick count rises while the main program runs, and no register is lost.

## Task 2.5 — Threads can be created

Group 3: `NThread::Create`, the first stack frame, and thread exit.

The nanokernel program then has a current thread, so it can start the tick
(`virt::TickStart`).

Check: a new thread's stack holds what the thread switch expects.

## Task 2.6 — The thread switch

Group 1: `TScheduler::Reschedule` and `TScheduler::YieldTo`.

Check: two threads pass a semaphore back and forth, and keep their registers.

## Task 2.7 — Two threads take turns

Groups 7 and 8: idle and tracing, then the gate. Two threads of equal priority print in
turn, once by semaphore and once because the timer interrupts them.

Check: the output shows both, in release and debug, with no stub left that the demo can
reach. Write the gate review in `PROGRESS.md`.
