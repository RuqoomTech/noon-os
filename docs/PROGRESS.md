<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS — Progress

Current phase: **1 — Nanokernel compiles for 64-bit**
Gate: the standalone nanokernel links for AArch64, with a list of every stubbed function.
Next task: **1.3**, once Omar has decided on ADR 0011

## Phase 1 tasks

| # | Task | Status | Notes |
| --- | --- | --- | --- |
| 1.1 | Print "Noon" in QEMU | Done | EL1; ADR 0010; [log/phase-1.md](log/phase-1.md) |
| 1.2 | Map the nanokernel | Done | [nanokernel-map.md](research/nanokernel-map.md). [ADR 0011](decisions/0011-aarch64-nanokernel.md) waits for Omar's OK |
| 1.3 | Build generator for one library | Not started | |
| 1.4 | Shared nanokernel code compiles | Not started | |
| 1.5 | Stub the rest and link | Not started | Phase 1 gate |

## Finished

| Phase | Result | Log |
| --- | --- | --- |
| 0 | Repo, toolchain, kernel import, kernel audit, Avkon inventory | [log/phase-0.md](log/phase-0.md) |

## Open questions

**Phase 1**
- Start from `nkern` (one core) or `nkernsmp`? ADR 0011 proposes `nkern`.
- Where do the AArch64 nanokernel files live? ADR 0011 proposes `nkern/aarch64/` and
  matching folders beside the ARM and x86 ones.

**Later phases**
- What does SymOS (an EKA2-based system for the Raspberry Pi) really contain, and can its
  source be reused? It was never verified. Worth one short look before Phase 2.
- Does Avkon's icon server accept plain SVG in `.mif` files, or only binary SVG-T?
  Phase 5.
- Which product feature flags (`RD_*`, `__*_FEATURE`) are on? Phase 5.
- Which Arab countries' region DLLs to write? Only the UAE's is released. Phase 5.
- Write the app emulator, or reuse an existing one such as EKA2L1? Phase 6.
- What does "1.0" mean now: the full system in QEMU, or on the phone?

Phone questions are in [later/a21s.md](later/a21s.md).
