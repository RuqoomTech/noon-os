<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0001 — Foundational decisions

Date: 2026-11-20
Status: Accepted. Partly superseded by ADR 0002 (Host, Old apps, Licenses for Symbian
files), ADR 0003 (UI layout) and ADR 0027 (the `noon/` folder). The rows below are kept as
written; the later ADRs win where they differ.

## Context

Noon OS ports Symbian^3 to the Samsung Galaxy A21s. These decisions were made during
planning and shape everything after Phase 0.

## Decisions

| Topic | Decision | Consequence |
| --- | --- | --- |
| Purpose | Hobby first, RuqoomTech product later | Keep EPL and Apache code strictly separated |
| Bitness | All 64-bit (AArch64), kernel and user space, LP64 | Avkon and all user-side code need pointer-size cleanup |
| Old apps | Ported from source; 32-bit binaries do not run | Public Symbian^3 C++ APIs stay source-compatible; porting kit needed |
| New apps | Noon OS SDK | Headers, Clang toolchain, QEMU image, templates (2.0 "Naskh") |
| App packages | Extended SIS with a 64-bit architecture tag | Keep the Symbian installer |
| UI | Original Avkon/S60, scaled to 720x1600 | Largest single user-side porting job |
| Compiler | Clang/LLVM | New AArch64 ABI; no GCCE compatibility needed |
| Build system | Python 3 generator: bld.inf + .mmp to Ninja | Raptor, Perl and Python 2 removed |
| Memory model | Flexible model only | Moving and multiple models dropped |
| DLL linking | Keep ordinal exports and .def files for now | Revisit name-based linking later |
| Host | Windows + WSL2 + Docker | Source lives in the WSL2 filesystem |
| Licenses | EPL-2.0 for Symbian files, Apache-2.0 for new code | REUSE layout, SPDX header on every file |
| Repo | One monorepo, RuqoomTech GitHub org, public from day one | symbian/ and noon/ top-level split |
| Language | Picker on first boot (Arabic, English) | First-run setup app in 1.0 |
| Device | Galaxy A21s SM-A217F, 4 GB RAM | Baseport memory map for 4 GB |
| Brand | Noon OS (نون), logo concept A, codenames from Arabic scripts | Trademark search before commercial use |

## Out of scope for 1.0

Wi-Fi, cellular modem, camera, GPU acceleration, running old 32-bit binaries.
