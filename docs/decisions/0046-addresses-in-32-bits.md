<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0046 — Ported packages may keep an address in 32 bits

Date: 2026-12-31. Status: Accepted. Task 5.3.

## Context

In `kernelhwsrv` a pointer that is cut to 32 bits is an error (ADR 0013), and hundreds of places were
changed by hand. The packages above it have thousands more: an address in a `TInt`, a `TUint32` or a
message. Most of them are never turned back into a pointer.

The memory map (ADR 0023) puts a program's memory in the first 2 GB and the kernel's and the ROM's in
the last 2 GB. The lower 32 bits of any address, widened with their sign, are the address again.

## Decision

In every package but `kernelhwsrv` and our own `symbian/qemu`:

- Cutting a pointer is allowed, and the thousands of other warnings of old code are off.
- **A number becoming a pointer stays an error.** It is fixed with `(X*)(T_IntPtr)(TInt)number`, which
  widens with the sign.
- What the compiler cannot see is searched for with its syntax tree: a pointer seen as a `TInt&`,
  sizes written as 4, a 64-bit number cut in silence, a package that points at a temporary value.
- Structures that hold pointers grow. Sizes that Symbian wrote as numbers follow (`6*sizeof(TAny*)`).

These packages are also compiled with the features of Symbian^3's own list
(`Symbian_OS_tb102sf.hrh`); [generate.py](../../symbian/buildtools/sbsv3/generate.py) names them and
those left out.

## Consequences

- The memory map is a promise now: a program may not get memory above 2 GB.
- Found this way so far: a resource file read from the ROM, whose address lost its upper half; and two
  old faults of Symbian that ARM hid, both a `TPckg` of a temporary value.
- An access to an address that is not a multiple of its size still stops the program (ADR 0024).
  Packed arrays (`CArrayPak`) and lists of files therefore align their entries to 8 bytes.
