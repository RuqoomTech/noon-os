<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS — Progress

Current phase: **1 — Nanokernel compiles for 64-bit**
Gate: the standalone nanokernel links for AArch64, with a list of every stubbed function.
Next task: **1.5b**

## Phase 1 tasks

| # | Task | Status | Notes |
| --- | --- | --- | --- |
| 1.1 | Print "Noon" in QEMU | Done | EL1; ADR 0010; [log/phase-1.md](log/phase-1.md) |
| 1.2 | Map the nanokernel | Done | [nanokernel-map.md](research/nanokernel-map.md). Start from `nkern`: [ADR 0011](decisions/0011-aarch64-nanokernel.md) |
| 1.3a | Share the `.mmp` reader | Done | `noon/build/symbuild.py`; [log/phase-1.md](log/phase-1.md) |
| 1.3b | Build generator for one library | Done | `noon/build/generate.py`; [log/phase-1.md](log/phase-1.md) |
| 1.4a | Shared nanokernel code compiles | Done | Release and debug; [ADR 0013](decisions/0013-lp64-types.md); [log/phase-1.md](log/phase-1.md) |
| 1.4b | Notes on 64-bit problems, and how big Phase 3 is | Done | [lp64-notes.md](research/lp64-notes.md); [log/phase-1.md](log/phase-1.md) |
| 1.5a | Stub the rest and link | Done | 28 stubs; [ADR 0014](decisions/0014-stubs-and-link.md); [log/phase-1.md](log/phase-1.md) |
| 1.5b | Close Phase 1: gate review and size estimate | Not started | Phase 1 gate |

## Finished

| Phase | Result | Log |
| --- | --- | --- |
| 0 | Repo, toolchain, kernel import, kernel audit, Avkon inventory | [log/phase-0.md](log/phase-0.md) |

## Open questions

**Phase 3**
- Which heap alignment, 8 or 16 bytes, and are its block sizes 32-bit or 64-bit? Settle it
  before `euser` is built. See [lp64-notes.md](research/lp64-notes.md).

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
