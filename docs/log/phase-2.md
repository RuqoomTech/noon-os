# Noon OS — Phase 2 log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2026-12-29 — Task 2.7, two threads take turns. Phase 2 is finished.
  - The nanokernel program is now the demo. Two threads of equal priority print in turn,
    first by semaphore, then only because the timer interrupts them. `run.py` checks the
    order and the times.
  - `NKIdle` is written: the core sleeps until the next interrupt. 1 stub is left,
    `KPrintf`, which nothing can reach while debug messages are off.
  - An interrupt writes trace records at its start and end, in the debug build. The end is
    left out if a thread switch follows, as in Symbian. The first version had a wrong size
    in the record; the self-test now checks it.
  - Check: 4761 checks pass in release and 4774 in debug. The demo and the self-test ran 52
    times without a failure, half of them with every core of the PC busy. Of 20 deliberate
    faults in scratch copies, 19 were caught, two of them only after a test for an interrupt
    on top of another was added. The last one, `wfe` for `wfi`, makes no difference here.
  - The gate review is in `PROGRESS.md`.
  - Not covered: see the gate review.
  - Next: the task list for Phase 3.
- 2026-12-29 — Task 2.6, the thread switch.
  - `nkern/aarch64/ncsched.cpp` and `ncsched.S`: `Reschedule` and `YieldTo`
    ([ADR 0021](../decisions/0021-thread-switch.md)). The queues, semaphores, mutexes and
    DFCs around them are Symbian's shared code, unchanged.
  - `BTrace::OutX` and `NKern::CurrentContext` are written too: fast mutexes need them in
    the debug build. 2 stubs are left, `NKIdle` and `KPrintf`.
  - Two threads pass a semaphore back and forth 2000 times, in order, and keep their
    registers.
  - The self-test, now in two files, also covers timeslices, a thread woken by an interrupt,
    fast mutexes, the system lock, killed threads, DFCs and preemption points.
  - Found: the smallest stack from task 2.5 was too small. It is 1 KB now.
  - Check: 4744 checks pass in release and 4750 in debug. 35 deliberate faults in scratch
    copies were caught, one of them only after a check was added. Two tests that depended on
    timing were fixed on the way.
  - Not covered: address spaces and user mode (Phase 3). CI builds these programs but does
    not run them.
  - Next: task 2.7.
- 2026-12-29 — Task 2.5, threads can be created.
  - `nkern/aarch64/ncthrd.cpp` and `ncthrd.S`: `NThread::Create` builds a new thread's first
    stack frame ([ADR 0020](../decisions/0020-thread-stack-frame.md)). A thread whose
    function returns exits, and so does one that is forced to.
  - `BTrace::Out` is written too, earlier than planned: creating a thread calls it in the
    debug build. 5 stubs are left.
  - The nanokernel image now has its initial thread, starts the tick, counts 10 ticks, and
    stops at `NKIdle`.
  - The self-test checks every field of the frame. It also runs a thread, with a small
    switch of its own in place of the scheduler, while the timer interrupts it.
  - Check: 4647 checks pass, release and debug. 21 deliberate faults in scratch copies were
    caught, two of them only after the tests were made stricter.
  - Not covered: `NKern::ThreadCreate`, `ThreadResume` and `ThreadKill` as a whole, which
    need the scheduler (task 2.6). CI builds these programs but does not run them.
  - Next: task 2.6.
- 2026-12-29 — Task 2.4, interrupts.
  - `nkern/aarch64/vectors.S` has an interrupt entry, modelled on Symbian's x86 one, with a
    stack of its own ([ADR 0019](../decisions/0019-interrupt-entry.md)).
  - `noon/baseport/virt/tick.cpp`: the timer interrupt calls `NTimerQ::Tick`.
  - `NKern::Init0` is written, and has nothing to do yet. 11 stubs are left. The nanokernel
    image now stops at `NThread::Create`.
  - The self-test works with all 31 registers while 50 ticks come in, and 50 more with
    interrupts on top of interrupts. The handler spoils every register it is allowed to.
  - `run.py crash` has a ninth case: an interrupt without a handler.
  - Check: all pass, release and debug. 21 deliberate faults in scratch copies were caught,
    two of them only after the test for nested interrupts was made stricter.
  - Checked once in a scratch copy: with a stand-in for `Reschedule`, 35 requests led to 35
    calls, and no register was lost.
  - Not covered: the real `Reschedule` (task 2.6), interrupts in user mode, and trace
    records for interrupts (task 2.7). CI builds these programs but does not run them.
  - Next: task 2.5.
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
