<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS (نون) — Project Guide for Claude Code

Noon OS is an all-64-bit port of the Symbian^3 platform (EKA2 kernel, Avkon/S60 UI)
to the Samsung Galaxy A21s (SM-A217F, Exynos 850, 4 GB RAM).
Owner: Omar, RuqoomTech. Hobby first, product later. Public on GitHub once task 0.1 lands.

Full plan: "Symbian 64-bit Port Plan: Galaxy A21s" (Claude Docs). This file is the
working summary. Decisions live in `docs/decisions/` (ADR 0001, updated by ADR 0002
and ADR 0003). If they disagree, ask Omar.

## Confirmed decisions

| Topic | Decision |
| --- | --- |
| Bitness | All 64-bit (AArch64), kernel and user space. LP64. `TInt` stays 32-bit. |
| Old apps | 1.0: ported from source to 64-bit. After 1.0: 32-bit binaries run through a compatibility layer. Keep the design hooks from ADR 0002 open from Phase 2. |
| New apps | Noon OS SDK (Symbian C++ APIs, Clang, QEMU image). |
| App packages | Extended SIS with an architecture tag (64-bit, 32-bit, both). |
| Executables | E32Image64: E32Image with 64-bit fields and an architecture field. |
| UI | Original Avkon/S60 with a new 360x800 layout drawn at 2x (720x1600). |
| Fonts | Noto Sans, Noto Kufi Arabic, Noto Naskh Arabic replace unreleased Nokia fonts. Avkon text uses Noto Sans with Noto Naskh Arabic UI; Kufi is for display (ADR 0007). |
| Strategy | Kernel work on QEMU and the phone, plus a 64-bit Windows emulator for user-side work. One combined phase list. |
| Compiler | Clang/LLVM only. Kernel: `--target=aarch64-none-elf -ffreestanding`. Emulator: Windows x64 (ABI chosen in Phase 1). |
| Firmware | Noon OS ships no third-party firmware. Where hardware needs firmware, we write our own. |
| Build | Python 3 generator: `bld.inf` + `.mmp` -> Ninja. No Raptor, Perl or Python 2. |
| Memory model | Port the flexible memory model; drop moving and multiple models. |
| Host | Native Windows 11. Working copy at `D:\Work\NoonOs`. No WSL2, no Docker. CI builds on Windows and Linux. |
| QEMU | `virt` board for phases 2 and 3. |
| Debug output | On the phone: the display (colors, then a text console). |
| Licenses | EPL-1.0 for `symbian/` (confirmed from headers). Apache-2.0 for new code. SPDX header on every file. Upstream third-party files are kept as-is and labelled in REUSE.toml (ADR 0006). |
| Repo | One monorepo in the RuqoomTech GitHub org. Public to read; no outside pull requests yet. |
| Test device | One SM-A217F. No spare. |
| Pace | Under 5 hours a week. |
| Language | Language picker on first boot (Arabic, English). |
| 1.0 scope | Offline device. No Wi-Fi, modem, camera or GPU acceleration. |

## Repo layout

```
noon-os/
  symbian/        EPL-1.0: upstream Symbian^3 packages, byte-for-byte, minimal changes
  noon/           Apache-2.0: all new code
    baseport/     Exynos 850 and A21s
    build/        .mmp-to-Ninja generator
    tools/        elf2e32, ROM builder, porting kit
    apps/         new built-in apps
  docs/           PROGRESS.md, decisions/, hardware/, research/, devlog/
  scripts/        helper scripts (Python; PowerShell for Windows-only setup)
  assets/         logos and artwork
  LICENSES/       license texts (REUSE layout)
  .github/        CI
```

## Hard rules

1. **One task at a time.** Work only on the task Omar names. Do not start the next task.
   Size each task to fit one sitting; split larger work into lettered parts (0.3a, 0.3b).
2. **Plan, then build.** For each task: restate the goal, list the files you will touch,
   wait for Omar's OK, then implement.
3. **Phone work: OK per flash.** Claude may work with the connected A21s directly
   (adb, device info, reboots, pulling logs). Every flash needs Omar's explicit OK for
   that flash. Before the first flash, all three must be true:
   - matching stock firmware is kept in `D:\Work\noon-private\stock\`;
   - an EFS/IMEI backup exists in `D:\Work\noon-private\backup\`;
   - written restore steps for that flash are in the flash request.
   There is only one phone. Never write the bootloader, EFS or modem partitions unless
   Omar's OK names that partition; a general OK does not cover them.
   Never leave a test image running unattended while the phone charges, until Noon OS
   has its own thermal and charger control.
   Bootloader unlock and factory resets are Omar's, by hand.
4. **License hygiene.** Every new file outside `symbian/` gets an SPDX header:
   copyright `2026 RuqoomTech`, license `Apache-2.0` (copy the header of any file in
   `docs/`). Files that cannot hold a comment are covered in `REUSE.toml`.
   Files under `symbian/` keep their original
   EPL headers. Mark every change to an EPL file with a `// NOON:` comment. Never copy
   EPL code into `noon/`. Keep `reuse lint` passing.
   Samsung's kernel source is GPL-2.0 and is reference only: cite hardware facts
   (registers, sequences, timings) by file and line, and never copy or translate its
   code into Noon OS. Never ship third-party firmware.
5. **Provenance.** Every imported Symbian package records its upstream repo and commit
   in `symbian/<package>/UPSTREAM.md`.
6. **No guessing hardware facts.** Register addresses, load addresses, framebuffer
   location: cite the source (Samsung kernel source, mainline `exynos850.dtsi`, the
   unpacked stock boot.img). If unknown, write it down as an open question.
7. **Big downloads need approval.** Ask before fetching more than 1 GB.
8. **Verify before done.** Build it, run it (QEMU where possible), and show the output.
   A task is not done until its check passes.
9. **Keep the record.** At the end of each task, update `docs/PROGRESS.md`
   (status, what changed, what's next), record any decision in `docs/decisions/`
   as a short ADR, and commit.

## Commits

- Conventional commits: `feat(baseport): ...`, `build: ...`, `docs: ...`, `chore: ...`.
- One task = one or a few focused commits. Never commit secrets, firmware dumps or
  Samsung binaries.
- Firmware, backups and Samsung source stay in `D:\Work\noon-private\`, outside the repo.

## Windows notes

- The repo stores text with LF line endings (`.gitattributes`). Git for Windows defaults
  to `autocrlf=true`; `.gitattributes` overrides it.
- Git long paths must be on (`core.longpaths`); Symbian paths are deep.
- Scripts that CI runs are Python, so they work on both Windows and Linux runners.

## Phases and gates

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

One active phase at a time. Never start a phase before the previous gate passes (ADR 0003).

## Style

- Short, direct writing in docs. No emojis.
- C/C++: match the surrounding Symbian style inside `symbian/`; modern C++17 in `noon/`.
- Assembly: GNU syntax `.S` files, one function per label, comments on every non-obvious line.
- Python: 3.11+, type hints, no external deps unless agreed.
