<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0052 — The layout is the one of the Nokia N8: QHD touch

Date: 2027-01-01. Status: Accepted. Part of task 5.19.

## Context

Symbian has two layouts for a screen of 360x640. The first Avkon apps used `2001cb93.dll` ("nHD4").
The study of the [N8's software](../research/n8-firmware.md) shows that the last Symbian phones used
`10283389.dll` ("QHD touch"), and that the home screen's pages were drawn for it. Its source is in
our repo.

## Decision

- **We use QHD touch**, and leave the other one out of the build and the ROM.
- `wsini_avkon.ini` names it (`S60_SCR_STYLE_NAME1 QHDTOUCH`), gives its size in twips, and turns
  off `AUTOCLEAR`. The values are those of Symbian's own `wsini_tube_extendedfader.ini`. The N8 has
  a slightly larger size in twips (2492x4422), for its own screen of 3.5 inches.
- We switch before the home screen, so that no screen has to be checked twice.

## Consequences

- Rows, text and softkeys are about a quarter larger, made for a finger. Fewer rows fit, and a long
  name in a menu is cut sooner.
- The five pictures of `run.py avkon` are new.
- The 360x800 layout will start from this one: the same width, and 160 more lines.
