<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0035 — The ROM builder and the start-up

Date: 2026-12-30. Status: Accepted. Tasks 3.16 to 3.21.

## Context

The kernel runs inside a ROM image that also holds its extensions. Symbian builds that image
with `rombuild` (C++, part of `romkiteka2`), which reads 32-bit E32 files that `elf2e32` made.
A bootstrap in ARM assembly then starts the kernel.

## Decision

**A new ROM builder in Python**, `symbian/buildtools/rom/rombuild.py`. Symbian's own tool is
built around 32-bit files, 32-bit addresses and the ARM instruction set, so little of it would
be left. The description of a ROM keeps Symbian's `.oby` format and its words.

**No E32 files yet.** The build joins each program into one relocatable object file. The ROM
builder links it twice: once to learn its size and where its functions are, and once at its
final address, with the addresses of the functions it uses from other programs. This is what
`elf2e32` and `rombuild` do together, with the linker doing the arithmetic. `elf2e32` comes in
Phase 4, for programs that the loader reads from a disk ([ADR 0022](0022-phase-3-scope.md)).

**What a program exports** is everything marked `EXPORT_C`. The compiler hides the rest. If the
program has a `.def` file, that file gives the numbers. A missing function stops the build.

**The ROM is an ELF file with one segment**, because QEMU loads ELF files at their physical
address. One more ELF file for each program keeps the names for crash reports.

**The bootstrap is C++**, `symbian/qemu/baseport/virt/boot/`, with a few instructions of
assembly. It does what Symbian's `bootmain.s` promises the kernel. It is a program in the ROM of
a type of its own, `boot`, because Symbian built it with a makefile.

**One board library.** Symbian splits a board into a chip (ASSP) and a variant. There is only
one `virt`, so `_virt_ecust.dll` is both. `_virt_power.dll` is the power extension, with
Symbian's own battery and power code. Every Symbian ROM has at least one extension, and the
kernel stops without one.

**Tests for the full kernel are an extension.** `kerneltest.dll` runs its checks in a kernel
thread, then switches the machine off. QEMU's `fw_cfg` device tells it to crash on purpose
instead, so all crash cases use the same ROM.

## Consequences

- A ROM cannot hold programs with variables in user space yet. That comes with 3.33.
- The kernel can be tested without user mode.
- The page tables, stacks and heap start twice as large as in Symbian, or larger.
