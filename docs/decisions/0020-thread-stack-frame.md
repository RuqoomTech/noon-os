# ADR 0020 — What a waiting thread has on its stack

Date: 2026-12-29
Status: Accepted

A thread that is not running keeps its registers on its own stack, and `iSavedSP` points to
them. `NThread::Create` builds this frame for a new thread, and the thread switch
(task 2.6) will save and load it.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Layout | `SThreadStack` in `nk_plat.h`, 112 bytes | A struct, as on x86, so the compiler checks the offsets |
| Registers | `x19` to `x30`, `SP_EL0` and `TPIDR_EL0` | A C++ function keeps `x19` to `x29` for its caller. The last two belong to the user's side of the thread, and ARM saves the same two |
| Not in it | Floating point registers, PSTATE | The kernel does not use floating point. The switch always happens with the same PSTATE |
| New thread | Starts at `__StartThread`, with its function in `x19` and its parameter in `x20` | As on ARM and x86 |
| Parameter block | Copied to the top of the stack; `sp` rounded down to 16 bytes | The processor requires that alignment |
| Smallest stack | 1 KB, plus the parameter block. It was 512 bytes until task 2.6 | See [ADR 0021](0021-thread-switch.md) |
| Wrong stack or block | `KErrArgument` | As on x86. ARM stops the system, and only in debug builds |
| `OnKill`, `OnExit` | Empty | As on x86. ARM notes how the thread left user mode, for debuggers |

## Consequences

- Task 2.6 must save and load exactly this frame, and enter it with interrupts off and the
  kernel unlocked.
- Floating point registers of user threads need a place of their own in Phase 3.
