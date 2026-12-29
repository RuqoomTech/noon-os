# Noon OS — Phase 3 log

Newest first. One entry per finished task: date, task, what changed, what's next.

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
