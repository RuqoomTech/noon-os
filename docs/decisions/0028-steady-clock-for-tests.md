# ADR 0028 — A steady clock for Symbian's tests

Date: 2026-12-30
Status: Accepted

Symbian's nanokernel tests measure timeslices to within 1% or 0.1 ms. QEMU normally follows
the PC's clock, so every pause on the PC looks like a late thread. In a trial, 1452 of 2164
timeslice checks failed that way.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Clock | `run.py nktest` starts QEMU with `-icount shift=4,sleep=off` | Time follows the number of instructions, 16 ns for each, so what the PC does makes no difference. When the core sleeps, QEMU jumps to the next timer. Source: QEMU's manual page, `-icount` |
| Speed | `shift=4` | With `shift=0`, 1 ns for each, the timeslice test did not finish in 25 seconds |
| Other programs | Keep the PC's clock | The demo, self-test and crash checks pass with it, and it is closer to a real device |
| Tolerance | Symbian's limits stay, except 0.01 ms before a 5 ms timeslice ends | One core counts timeslices in ticks. The tests now start at a tick, and measure from just after it |

## Consequences

- A failure comes back in the same way at every run, so it can be studied.
- The tests cannot show timing problems that come from real hardware: caches, memory or slow
  devices. That needs the phone (Phase 7).
