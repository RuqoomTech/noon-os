<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS — Plan

> Noon OS keeps Symbian alive: the whole system, rebuilt in 64-bit, simple and fast on
> modest hardware. Built for one person, at his own pace.

"Alive" means all of it: the look and feel, the EKA2 engine, and the original apps and
games. The principles are in `CLAUDE.md`; the reasons are in ADR 0008.

## Phases

One phase at a time. A phase starts only when the previous gate passes.

| Phase | Work | Gate: what you can see |
| --- | --- | --- |
| 0 | Setup and audit | **Done.** Kernel audited, Avkon confirmed buildable |
| 1 | Nanokernel compiles for 64-bit | **Done.** A build of the standalone nanokernel links, with a written list of every stubbed function |
| 2 | **The proof** | Two Symbian threads take turns in QEMU |
| 3 | Full kernel | A user program starts and prints in QEMU |
| 4 | Files and a text shell | You type a command in the shell and list a folder |
| 5 | Avkon | The Avkon home screen appears in QEMU |
| 6 | Original apps | An original .sis app runs in the emulator app |
| 7 | Galaxy A21s | Noon OS boots on the phone |

### Phase 1: nanokernel compiles

The nanokernel is EKA2's smallest core: threads, scheduling, timers and interrupts.
Symbian ships a standalone build of it (`kernel/eka/nkern/nk_exe.mmp`), which needs no
processes, files or memory model. Phases 1 and 2 use that build.

Tasks are in `TASKS.md`.

### Phase 2: the proof

Replace the stubs with real AArch64 code, in this order: startup, exception vectors,
interrupt controller and timer, context switch, scheduler. Then run two threads.

**Review after Phase 1.** The size estimate is in `research/port-size.md`. Decide now
whether the even split with PyramidOS still makes sense.

### Phases 3 to 7

These are deliberately short here. Each gets its task list when the phase before it ends.

- **Phase 3:** kernel proper, exec calls, the flexible memory model with 64-bit page
  tables, `euser` and the loader. `elf2e32` and the ROM builder are rewritten here. The
  loader may move to Phase 4: an open question in `PROGRESS.md`.
- **Phase 4:** file server, storage on QEMU's virtual disk, text shell, keyboard input.
- **Phase 5:** the 43-package chain found in the platform inventory, plus the ADR 0007
  replacements. Includes display, touch or mouse input, fonts, Arabic text and keyboard.
- **Phase 6:** an app that emulates the original 32-bit system for .sis apps and games.
- **Phase 7:** the phone. Parked material is in `later/a21s.md`.

## What Phase 0 established

- **The kernel is mostly portable.** The cost is hand-written ARM32 assembly: about
  23,000 statements in `kernel/eka`. Much of the user-side part has C++ fallbacks. The
  scheduler, vectors, exec dispatch, memory-management code and startup do not.
  See `research/kernelhwsrv-audit.md`.
- **Avkon can be built** from released source plus ten limited replacements. The largest
  is a text-input engine and on-screen keyboard. See `research/platform-inventory.md`.
- **The toolchain works** on Windows and Linux, checked by CI.

## Not planned

Selling Noon OS, a public SDK, a porting kit, a rebuilt Windows emulator, and Wi-Fi,
calls, camera or GPU acceleration on the phone.
