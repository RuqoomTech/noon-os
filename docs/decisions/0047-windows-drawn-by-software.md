<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0047 — Windows are drawn by software

Date: 2026-12-31. Status: Accepted. Tasks 5.9 to 5.12.

## Context

Symbian^3 has two window servers. The new one composes its windows with OpenWF and draws with
OpenVG, on a graphics chip; Nokia did not release the drivers. The older one draws every window into
one screen in memory, with BITGDI. Symbian kept it for phones without such a chip.

QEMU's `ramfb` is a screen in memory (ADR 0042). A graphics chip in software would be slower than
BITGDI, and the Galaxy A21s would need its own driver (Phase 7).

## Decision

- We build the older window server, `wserv_nonnga.mmp` and its libraries. They get the plain names:
  `wserv.exe`, `ws32.dll`.
- OpenWF, OpenVG and EGL are not built. `sgresource.dll`, the library for a chip's pictures, is
  ours: it links, and every attempt to open it answers "not supported".
- The window server starts the first program, named by `STARTUP` in `wsini.ini`, and starts it again
  if it ends. The start-up starts the window server only.
- Two new keywords in ROM lists change a file on its way into the ROM. `text=` stores it as UTF-16,
  which Symbian's programs read. `bitmap=` widens a picture file in the layout of a ROM: it holds
  the members of a C++ object, and its pointers are 8 bytes now.
- Symbian's own drawing tests are scripts for TestExecute, so its programs are in the tree.

## Consequences

- One screen, one window server, no transparency by a chip. Transparent windows still work, drawn by
  software.
- The bitmap server reports that it cannot start its glyph atlas, which needs OpenVG. Letters are
  drawn without it.
- Programs that draw with OpenVG or OpenGL ES do not link. Avkon can do without both.
