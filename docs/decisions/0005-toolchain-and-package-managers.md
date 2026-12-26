<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0005 — Toolchain versions and package managers

Date: 2026-12-04
Status: Accepted

## Context

Noon OS builds natively on Windows (ADR 0002), with CI on Windows and Linux. Task 0.2
needed one way to install pinned tools. State of the development PC on 2026-12-04:
Python 3.14.5 (python.org), Ninja 1.13.2 (Scoop and MSYS2), MSYS2 with QEMU 11.1.1,
dtc 1.8.1 and lz4 1.10.0; no LLVM, no adb.

## Options compared

| | winget | Scoop | MSYS2 |
| --- | --- | --- | --- |
| LLVM | 23.1.7, official llvm.org MSI | 22.1.6 (local index out of date) | 22.1.8 |
| Exact version pin | Yes (`--version`) | Yes (`app@ver`) | No, rolling release |
| dtc | Third-party 1.6.1 only | No | 1.8.1 |
| lz4 | Only inside 7-Zip ZS | 1.10.0 | 1.10.0 |
| QEMU | 11.1.0 | 11.0.0 | 11.1.1 |
| adb | Platform-tools 37.0.3 | 37.0.0 | No |
| Clean PATH | Yes | Yes | No: its bin folder also brings Python, Ninja, clang |

## Decision

| Topic | Decision |
| --- | --- |
| Primary manager | winget, pinned: LLVM 23.1.7, Google platform-tools 37.0.3 |
| MSYS2 | Only for QEMU, dtc and lz4, called by full path from `tools.toml` |
| Python | python.org 3.11+ (3.14 on the dev PC), run as `py -3` |
| Python tools | `reuse` 6.3.0 in the repo `.venv`, pinned in `scripts/requirements.txt` |
| LLVM version | 23.1.x. Windows CI uses the same MSI, checked by SHA-256 and unpacked with `msiexec /a`. Linux CI uses apt.llvm.org `llvm-toolchain-noble-23` on `ubuntu-24.04` |
| Version check | `tools.toml` holds each pin and how strictly it must match; `scripts/env-check.py` checks it and runs an AArch64 smoke build |
| CI scope | CI checks LLVM, Ninja, reuse and Python. QEMU, dtc, lz4 and adb are local only until a task needs them in CI |
| PATH | Not changed by Noon OS. env-check warns about duplicate copies on PATH |

## Consequences

- LLVM tools match on major.minor (23.1), because apt.llvm.org ships the newest 23.1.x
  patch while Windows pins 23.1.7 exactly.
- The smoke test proves the kernel's compiler flags (`--target=aarch64-none-elf
  -ffreestanding -nostdlib`, ld.lld) produce an AArch64 ELF and a raw image.
- Load addresses are set with a linker script, never `-Ttext`: LLVM 23's ld.lld rejects
  `-Ttext` below its default image base (found by the first CI run).
- ELF inspection uses `llvm-readobj`, not `llvm-readelf`: the llvm.org Windows MSI does
  not ship `llvm-readelf.exe` (found by the first CI run).
- On the dev PC, drive C: had 0.22 GB free, so the winget install failed (MSI exit 112).
  LLVM was instead unpacked from the same hash-checked MSI with `msiexec /a` into
  `D:\Work\noon-tools\llvm`, the same method CI uses. `tools.toml` searches that folder,
  `C:\Program Files\LLVM\bin` and the winget alias folder after PATH.
- 2026-12-26: MSYS2 stopped shipping QEMU for its mingw64 environment, so QEMU and dtc
  now come from ucrt64 (`mingw-w64-ucrt-x86_64-*`), same versions. The LLVM tools are
  also called by full path, because MSYS2's clang 22 can come first on PATH.
- Upgrading LLVM is one ADR plus edits to `tools.toml`, `build.yml` (version and MSI
  checksum) and `scripts/setup-windows.ps1`.
- The emulator's Windows ABI (MSVC or MinGW) is still open and decided in Phase 1. The
  llvm.org build defaults to the MSVC target.
