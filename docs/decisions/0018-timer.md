# ADR 0018 — Timer and interrupt controller

Date: 2026-12-29
Status: Accepted

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Which timer | The core's virtual timer, interrupt 27 | It works in the kernel without setup by other software, and uses the counter that `NKern::FastCounter` will read |
| Tick | 1 ms | Symbian's: `MsTickPeriod` in its template board returns 1000 microseconds |
| Next tick | The previous time plus 1 ms, not now plus 1 ms | The clock does not drift, and a late tick is caught up instead of lost |
| Priorities | All interrupts the same | One interrupt at a time is simpler. Symbian's fast interrupts (FIQ) can come if something needs them |
| Which interrupts | Only the core's own, 0 to 31 | Nothing uses a device's interrupt yet |

## Consequences

- After a long pause, for example when the PC is busy, the missed ticks come one right after
  the other. Symbian's millisecond count stays right.
- The first device that needs an interrupt must add the target core to the controller code.
