# Noon OS — Phase 2 log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2026-12-29 — Task 2.3, interrupt controller and timer.
  - `noon/baseport/virt/interrupt.cpp` and `timer.cpp`: the GICv2 and the core's virtual
    timer, 1 ms per tick ([ADR 0018](../decisions/0018-timer.md)). Addresses, registers and
    sources are in `docs/research/qemu-virt.md`.
  - The self-test polls 100 ticks without taking an interrupt.
  - Check: 4576 checks pass, release and debug. 14 deliberate faults in scratch copies were
    caught. By the PC's clock, 5000 ticks took 5.002 seconds. With pauses of 3 ms added to
    the test, no tick was lost.
  - Checked once in a scratch copy: with interrupts on, the timer's interrupt reaches the
    core and is reported as unexpected (task 2.2).
  - Not covered: interrupts of devices. CI builds the self-test but does not run it.
  - Next: task 2.4.
- 2026-12-29 — Task 2.2, exceptions say what went wrong.
  - `nkern/aarch64/vectors.S` saves every register and calls `ExcFault`. The board prints
    the reason, the address and the registers, and `run.py` adds the function and line
    ([ADR 0017](../decisions/0017-fatal-exceptions.md)).
  - `run.py crash` is new: eight deliberate crashes, one per run. `--show` prints them.
  - `tools.toml` pins `llvm-symbolizer`, which is part of our LLVM.
  - Finding: reading a null pointer does not crash while the MMU is off, because address 0
    is flash memory on this board.
  - Check: all eight reports are right, release and debug, with a known value in each of
    the 31 registers. Nine deliberate faults in a scratch copy were caught, among them a
    crash inside the report.
  - Not covered: interrupts, system errors and user mode, which nothing causes yet. CI
    builds the crash program but does not run it.
  - Next: task 2.3.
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
