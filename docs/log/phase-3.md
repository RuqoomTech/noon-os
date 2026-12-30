# Noon OS — Phase 3 log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2026-12-30 — Task 3.3, the nanokernel in the top half. Stage A is done.
  - Every program runs at Symbian's addresses: code in the ROM area, data and the stack in
    kernel data, devices in the device area
    ([ADR 0025](../decisions/0025-programs-in-the-top-half.md)).
  - `start.S` jumps to the top half and switches the bottom half off. The nanokernel's own code
    did not change.
  - The self-test checks every page of code and data, where the program runs, and that the
    physical addresses no longer work. The crash case for the top half became one for the
    bottom half.
  - Check: 5824 checks pass in release and 5837 in debug, with the demo, hello and all 15 crash
    cases. Of 40 deliberate mistakes, 38 were caught, one of them by the linker script and one
    only after a check of TTBR0_EL1 was added. The other two, not dropping old translations and
    not clearing `.bss`, make no difference in QEMU.
  - Not covered: real caches, as in 3.2.
  - Next: task 3.4.
- 2026-12-30 — Task 3.2, MMU and caches on.
  - `noon/baseport/virt/mmu.cpp` builds the tables and switches on. `start.S` calls it before
    anything else ([ADR 0024](../decisions/0024-mmu-on.md)).
  - A null pointer now crashes, and so do writing to code or constants and running data.
  - The self-test asks the processor how every page of the program, all RAM and the devices
    are mapped, and compares it with the tables. It also reads the control registers.
  - Six new crash cases. Four old ones now say "not mapped": the address after the end of RAM
    has no table entry any more.
  - Check: 4944 checks pass in release and 4959 in debug, with the demo, hello and all 15
    crash cases. Of 31 deliberate mistakes, 29 were caught, three of them only after a check
    of TCR_EL1 was added. The other two, not clearing old translations and leaving out the
    last barrier, make no difference in QEMU.
  - Not covered: real caches. QEMU does not imitate them, so a missing cache operation would
    not show.
  - Next: task 3.3.
- 2026-12-29 — Task 3.1, the memory map.
  - The AArch64 `mmboot.h`: Symbian's own ARM map, 2 GB for each program and 2 GB shared,
    with the shared addresses moved to the top of the 64-bit space
    ([ADR 0023](../decisions/0023-memory-map.md)). Page table entries are 64-bit, and
    physical addresses stay 32-bit.
  - The task list's first idea, 4 GB each, does not work for programs in the ROM: the linker
    refuses code and data that far apart.
  - The page directories and the page records changed places, because the records doubled in
    size.
  - Check: [memory-map.md](../research/memory-map.md) covers every constant of the x86 and ARM
    headers; a script compared the names. The self-test's new file checks the map when it is
    compiled, and refused all 36 deliberate mistakes. The demo, self-test (4761 checks in
    release, 4774 in debug) and crash checks still pass.
  - Not covered: no program uses the map yet, so nothing here has run.
  - Next: task 3.2.
- 2026-12-29 — The task list for Phase 3.
  - 42 tasks in 8 stages, in `docs/TASKS.md`. The estimate was 39 to 75.
  - The loader, `elf2e32` and messages between processes move to Phase 4
    ([ADR 0022](../decisions/0022-phase-3-scope.md)).
  - Next: task 3.1.
