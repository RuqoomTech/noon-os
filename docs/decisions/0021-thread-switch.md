# ADR 0021 — How threads are switched

Date: 2026-12-29
Status: Accepted

Symbian's `Reschedule` is one long assembly function on ARM and on x86. The Windows
emulator's version is C++, but it switches Windows threads. None of them runs on AArch64.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Choosing the next thread | C++, with the rules of Symbian's win32 version (`SelectThread`) | Easier to read and to compare. The ARM and x86 rules are the same |
| Registers | Assembly: save an `SThreadStack`, call the C++ part, load the next thread's | The only part that needs assembly |
| When to load | Once, after the last decision. ARM and x86 load, then look again | If an interrupt changes the choice, nothing is loaded for nothing. A new thread needs no special case |
| `YieldTo` | Asks for a reschedule, as on x86. ARM switches straight to the holder | Less code; `SelectThread` finds the holder anyway |
| Smallest stack | 1 KB, not 512 bytes | An interrupt, a switch, an IDFC and a second interrupt take about 670 bytes |
| Address spaces | A thread that asks for one stops the system | They come with the memory model, in Phase 3 |

## Consequences

- IDFCs that run during a switch use the old thread's stack, even one that is finished. Its
  memory is still valid then: only another thread can free it.
- Symbian's sleep timers need a DFC thread. The Phase 2 demo must create one if it sleeps.
