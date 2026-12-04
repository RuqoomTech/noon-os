<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0002 — Windows host, phone access and scope updates

Date: 2026-12-04
Status: Accepted
Supersedes in ADR 0001: Host, Old apps, Licenses (Symbian side).

## Context

The orientation review of the starter kit found that the plan assumed a WSL2 + Docker
host, a phone Claude never touches, and no path to old 32-bit apps. Omar wants to build
and work on Windows, wants Claude to work with the phone directly, and wants 32-bit apps
supported after 1.0. These decisions were settled in discussion on 2026-12-04.

## Decisions

| Topic | Decision | Consequence |
| --- | --- | --- |
| Host | Native Windows 11. Working copy at `D:\Work\NoonOs`. No WSL2, no Docker. | SETUP.md and task 0.2 rewritten. Case-insensitive NTFS matches how Symbian was built, so the case-folded volume is dropped. |
| Toolchain | LLVM/Clang + lld, Ninja, Python 3.11+, QEMU, all native Windows builds, versions pinned in one file in the repo | Task 0.2 delivers the pin file and an env-check script |
| CI | GitHub Actions builds on Windows and Linux runners | Linux CI catches include-case mismatches and Windows-only path assumptions |
| Line endings and paths | LF in the repo via `.gitattributes`; Git long paths on | Assembly and scripts stay LF despite Git for Windows' `autocrlf=true` default; deep Symbian paths work |
| Scripts | Python for anything that runs in CI or on both hosts; PowerShell only for Windows-only setup helpers | No bash scripts |
| Private files | Firmware, backups and Samsung source in `D:\Work\noon-private\`, outside the repo | Replaces `~/noon-private/` |
| 32-bit apps | Not in 1.0. Supported after 1.0 through a 32-bit compatibility layer | Design hooks start in Phase 2 (see below) |
| Phone access | Claude may work with the connected A21s directly, including flashing. Every flash needs Omar's explicit OK for that flash | Hard rule 3 in CLAUDE.md rewritten |
| Flash preconditions | Before any flash: matching stock firmware kept, EFS/IMEI backup taken, written restore steps for that flash | Task 0.5 guide covers all three |
| Protected partitions | Bootloader, EFS and modem partitions are never written unless Omar's OK names them | Default fence; not a blanket ban |
| Unlock and wipe | Bootloader unlock and factory resets are done by Omar by hand | The bootloader is still locked as of 2026-12-04 |
| QEMU board | QEMU `virt` (GICv3, generic timer, PL011, virtio) for phases 2 and 3 | Syborg is reference material only |
| Symbian license | `symbian/` keeps the EPL version of its upstream headers. Expected: EPL-1.0. Confirm at the first import (task 0.3) | REUSE ships the matching EPL text. No relicensing to EPL-2.0 |
| GitHub | Push to the public RuqoomTech repo after task 0.1, once `reuse lint` passes | The first public commit is already clean |
| 1.0 scope | Unchanged: offline device. No Wi-Fi, modem, camera or GPU acceleration | |
| Debug output | The display first: solid colors (task 0.6), then a framebuffer text console | A Samsung USB-UART jig for the A21s is an open question |
| Devlog | GitHub Pages from `docs/` | Closes the open question in PROGRESS.md |

## 32-bit design hooks

Nothing 32-bit ships in 1.0, but these are kept open from Phase 2 so the layer can be
added later without breaking the 64-bit ABI:

- Each process records its ABI (AArch64 or AArch32) in its kernel object, set from the
  image header.
- The executive-call dispatch is a table selected per process ABI, so a second table for
  32-bit callers can be added.
- The 64-bit E32Image header keeps an explicit ABI/architecture field.
- The SIS architecture tag distinguishes 64-bit, 32-bit and "both".

## Out of scope for 1.0

Wi-Fi, cellular modem, camera, GPU acceleration, running 32-bit binaries.

## Open questions

- Does the Exynos 850 CPU core support AArch32 at EL0? Needed before the 32-bit layer is
  more than a plan. Cite Arm's technical reference manual for the core.
- Which flash tool Claude drives on Windows: Heimdall (open source, CLI, needs a libusb
  driver) or Odin (Samsung, GUI). Decide in task 0.5.
- The anti-rollback revision of the firmware on Omar's phone. Stock firmware kept for
  restore must have the same or a newer revision.
- Does a Samsung USB-UART jig give a serial console on the A21s?
