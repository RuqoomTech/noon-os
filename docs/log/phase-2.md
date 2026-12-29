# Noon OS — Phase 2 log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2026-12-29 — Task 2.1, the small functions.
  - 16 of the 28 stubs are real: `memset`, `memclr`, `wordmove`, three atomic and three bit
    functions, interrupts off and on, and the kernel lock. They are C++, apart from the
    instructions that read and write the interrupt mask.
  - `run.py selftest` is new: a program that starts like the nanokernel and checks single
    functions. What all such programs share moved to `noon/baseport/virt/board.cpp`.
  - Atomic instructions run with the MMU off. QEMU accepts that; a real processor may not
    (ADR 0016).
  - `known-warnings.txt`: one more entry, for a warning in Symbian's string classes.
  - Check: 4,060 checks pass, release and debug. 15 deliberate mistakes in a scratch copy
    all made the self-test fail. The nanokernel now stops at `NKern::Init0`.
  - Not covered: the branches of `Unlock` and `PreemptionPoint` that call the scheduler,
    until task 2.6. CI builds the self-test but does not run it: it has no QEMU.
  - Next: task 2.2.
