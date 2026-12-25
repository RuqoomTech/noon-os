<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0008 — New philosophy, one track, seven phases

Date: 2026-12-25
Status: Accepted
Changes: parts of ADR 0001, 0002, 0003 and 0007, listed below. Those files are kept as
written; this one wins where they differ.

## Context

Omar reopened every decision and answered them again from the start. The source, audits
and toolchain from Phase 0 still fit. The plan around them did not: it aimed at a
product, tied Phase 0 to phone tests, and ran two porting tracks at once.

## Decisions

| Topic | Before | Now |
| --- | --- | --- |
| Purpose | Hobby first, product later | Built for Omar himself. Still public on GitHub |
| Meaning | Port of Symbian^3 to the A21s | Keep all of Symbian alive: look, engine, original apps |
| First target | QEMU, a Windows emulator, and phone tests in Phase 0 | QEMU `virt` only. The A21s is Phase 7 |
| Windows emulator | 64-bit rebuild for user-side work | Dropped. It has 2,759 `_asm` statements of its own to replace |
| Original apps | Ported from source; later a 32-bit layer in the kernel | Emulated by an app, in Phase 6 |
| 32-bit design hooks | Kept open from Phase 2 | Dropped, except the architecture field in E32Image64 |
| SDK and porting kit | Planned | Dropped |
| First proof | Not defined | Two nanokernel threads take turns in QEMU |
| Pace | Under 5 hours a week | Half of 5 to 15 hours a week; the other half is PyramidOS |

Unchanged: all 64-bit, original Avkon, Clang, the Python and Ninja build, native Windows,
the flexible memory model, licenses, byte-for-byte imports, the ADR 0007 replacements.

## Phase mapping

Older documents use the old phase numbers. Read them like this:

| Old phase | New phase |
| --- | --- |
| 0 Setup and audit | 0, closed. Tasks 0.5 to 0.7 are parked for Phase 7 |
| 1 Build system | 1 for the nanokernel; 3 for the rest of the kernel; `svgtbinencode` moves to 5 |
| 2 Nanokernel on QEMU | 2 |
| 3 Emulator base | Dropped. EUSER moves to 3 and F32 to 4 |
| 4 Kernel and memory model | 3 |
| 5 Middleware on the emulator | 5, on QEMU |
| 6 First boot on the A21s | 7 |
| 7 Avkon on the emulator | 5, on QEMU |
| 8 Drivers and userland | 4 for the shell; 7 for phone drivers and sound |
| 9 UI and SMP on the phone | 7 |

## Consequences

- Interface work starts later than it would have on a Windows emulator, but there is one
  system to port instead of two.
- If the port proves far bigger than expected, work continues. The split of hours with
  PyramidOS is reviewed after Phase 1.
- The full plan moves into `docs/PLAN.md`. The earlier plan document outside the repo is
  retired.
