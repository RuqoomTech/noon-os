# ADR 0019 — How an interrupt enters the nanokernel

Date: 2026-12-29
Status: Accepted

ARM and x86 do this differently in Symbian. A 32-bit ARM processor changes to a mode with
its own stack. On x86 and AArch64 the interrupt arrives on the stack of the interrupted code.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Model | Symbian's x86 entry | It has the same starting point |
| Registers | `x0` to `x18`, `x30`, the return address and PSTATE go on the interrupted stack | They then belong to the thread, so a thread switch at the end of an interrupt needs no copying. A C++ handler keeps the others |
| Interrupt stack | One, 4 KB. x86 has 1 KB | 64-bit registers take twice the room, and a thread's stack need not hold the handler |
| Interrupt on top of an interrupt | Allowed, only if the handler switches interrupts on | As on x86. Our board's handler does not |
| End of an interrupt | If the kernel is not locked and a reschedule or DFC is waiting: lock, interrupts on, `Reschedule` | As in Symbian |
| No handler set | Reported as an unexpected interrupt | Better than a jump to address 0 |
| `NKern::Init0` | Empty | What ARM and x86 do there is not needed yet |

## Consequences

- Every kernel stack needs 176 spare bytes for an interrupt.
- `Reschedule` (task 2.6) must return with interrupts off and the kernel unlocked.
