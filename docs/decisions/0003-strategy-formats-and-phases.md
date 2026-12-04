<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0003 — Two-track strategy, formats and combined phases

Date: 2026-12-04
Status: Accepted
Changes: the phase table in CLAUDE.md (replaced), the UI row of ADR 0001 (refined).

## Context

A second design discussion on 2026-12-04 looked past Phase 0 at the risks most likely to
stall the project: unreleased Symbian parts, GPL source, firmware, display layout, a
single test phone and limited weekly time. The native Windows host (ADR 0002) also makes
it practical to bring back Symbian's Windows emulator.

## Decisions

| Topic | Decision | Consequence |
| --- | --- | --- |
| Strategy | Kernel work (QEMU, then the phone) and a 64-bit Windows emulator for user-side work | Avkon and middleware 64-bit cleanup starts long before the phone boots |
| Phases | One combined phase list; one active phase at a time | Kernel and emulator phases alternate (table below) |
| Executable format | E32Image64: E32Image with 64-bit fields and an architecture field | Loader, elf2e32, ROM builder and SIS installer keep their design; the same format can carry 32-bit images later (ADR 0002) |
| Display | New S60 layout at 360x800 logical pixels, drawn at 2x (720x1600) | Layout data must be generated for the new size |
| Fonts | Unreleased Nokia fonts are replaced by Noto Sans, Noto Kufi Arabic and Noto Naskh Arabic | OFL-1.1 license text added to LICENSES/ when the fonts are imported |
| Platform inventory | New task 0.3b: every package Avkon needs, checked for source, with what is missing | Part of the Phase 0 gate |
| Samsung GPL source | Reference only. Cite facts (registers, sequences, timings) by file:line. Never copy or translate its code | Added to hard rule 4 |
| Firmware | Noon OS ships no third-party firmware. Where hardware needs firmware, Noon OS writes its own | Task 0.7 records, per block, whether firmware is needed and where it runs |
| Bootloader handoff | Task 0.5 checks whether the Samsung bootloader expects a Linux arm64 Image header | Kernel and test stub follow the answer |
| Test gates | `e32test` pass counts are used in gates where possible | Phase 2 and 4 gates name agreed counts |
| Phone | One phone only | Protected partitions need an OK that names them; no unattended test images while charging |
| Contributions | Public to read; no outside pull requests until revisited | CONTRIBUTING.md says so (task 0.1) |
| Weekly time | Under 5 hours a week | Tasks are sized to fit one sitting; larger tasks are split into lettered parts |

## Combined phases

| Phase | Work | Gate |
| --- | --- | --- |
| 0 | Setup and audit | Kernel audited, platform inventory done, exception level known |
| 1 | Build system | Nanokernel and e32 kernel compile and link for AArch64 (ARM32 assembly stubbed); emulator base compiles for Windows x64 |
| 2 | Nanokernel on QEMU | Threads switch; nanokernel subset of `e32test` passes |
| 3 | Emulator base | A console app runs on the x64 Windows emulator (EUSER, F32) |
| 4 | Kernel and memory model | A user process runs in QEMU; agreed `e32test` pass count |
| 5 | Middleware on the emulator | Window server, CONE/UIKON, fonts; a test app draws a window |
| 6 | First boot on the A21s | Text console on the phone |
| 7 | Avkon on the emulator | Avkon home screen at 360x800@2x on Windows |
| 8 | Drivers and userland | Shell running from eMMC |
| 9 | UI and SMP on the phone | Noon OS 1.0 "Kufi" ships |

## Risks

- Firmware: some blocks may run code on their own processor (for example the audio DSP)
  with no public documentation. Writing our own firmware there may be impractical; the
  fallback is to run without that feature in 1.0. Task 0.7 sizes this per block.
- Pace: at under 5 hours a week, 1.0 is a multi-year effort. An earlier public milestone
  is an open question in PROGRESS.md.
- One phone: a hard brick stops device work until a replacement arrives.
