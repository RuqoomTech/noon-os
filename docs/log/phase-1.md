# Noon OS — Phase 1 log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2026-12-25 — Task 1.1, print "Noon" in QEMU.
  - Added `noon/baseport/virt/hello/`: startup code, linker script, one C++ file and
    `run.py`, which builds, runs and checks the program.
  - Added `docs/research/qemu-virt.md` (addresses and their sources) and ADR 0010
    (machine settings).
  - Findings:
    - The program starts at EL1 with floating point off.
    - QEMU silently leaves out its device tree if the program overlaps the first 1 MB of
      RAM. The program loads at `0x40200000` for that reason.
  - Check: `run.py` prints "Noon" and "Exception level: EL1" and exits with 0. Four broken
    copies all fail as they should: wrong text, no power-off, a build error, and a crash
    before the first character.
  - Not covered: CI does not run it, because QEMU is not installed there.
  - Next: task 1.2.
