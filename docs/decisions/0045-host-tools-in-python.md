<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0045 — Symbian's resource and picture compilers, in Python

Date: 2026-12-31. Status: Accepted. Tasks 5.1 and 5.2.

## Context

An app's texts, menus and pictures are made on the PC by Symbian's `rcomp` and `bmconv`: C++ programs
of 1998, one of them with a yacc grammar. The build has no C++ compiler for the PC, and CI runs on
Windows and Linux.

## Decision

`symbian/buildtools/resources/rcomp.py` and `mbm.py` replace them. Python is there already, and
nothing has to be compiled first.

**The measure is Symbian's own program.** It was built once on this PC, outside the repo, and both were
given the same files:

| Tool | Files | Result |
| --- | --- | --- |
| `rcomp.py` | 2,786 resource files of the mirror | 2,224 the same, byte for byte. 561 fail in both, for want of a header. 1 text of 540 letters, whose length does not fit, is refused only by ours |
| `mbm.py` | 97 pictures in 9 depths | 873 of 873 the same |

The unit tests keep bytes that Symbian's programs made.

**Pictures are not compressed.** `bmconv` can; a file on Symbian then has to be unpacked at each start.
The ROM is in memory in QEMU, and a phone of today has the space.

## Consequences

- The rarer options of both programs are missing: palettes of one's own, ROM pictures, reading an
  `.mbm` file back. They can be added when a component asks for them.
- The same measure will serve `mifconv` (icons) and the layout compiler.
