<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0043 — Symbian's own start-up, and its text shell

Date: 2026-12-31. Status: Accepted. Tasks 4.15 and 4.17 to 4.19.

## Context

Until now our own runner stood in the place of Symbian's start-up program. The gate of Phase 4
needs the real order: file server, `estart`, domain manager, text window server, shell.

## Decision

**Nothing is replaced.** `e32strt.exe`, `domainsrv.exe`, `ewsrv.exe`, `econs.dll`, `ektran.dll`,
`edisp.dll` and `eshell.exe` are Symbian's, with whole addresses where they were cut.

**`rom/estart.txt` says which drive has which file system.** That is Symbian's own way for a board
to say it. C: is formatted only if it cannot be read, and D:, in memory, at each start.

**A ROM is made of parts:** `base.iby` has the kernel, the drivers and the file server;
`testsystem.iby` adds our runner; `shell.iby` adds Symbian's start-up and shell.

**`run.py shelltest` types and reads the screen.** Symbian's text screen has 90 x 160 letters of
8 x 10 pixels. The check compares each one with the font in Symbian's screen driver, so it sees what
a person sees. Symbian's tests that need a window or the shell run there too.

**`run.py shell` opens a window** and keeps its drive C: in `out/virt/rom/shell.img`. Its
screen has 960 lines in place of 1600, which a PC's screen has no room for at full size
(`-fw_cfg name=opt/noon/lines,string=960`).

## Found on the way

- The day count in a ROM's header was 12 days short. Symbian has a leap year every four years until
  1600; Python does not.
- A DLL without a `.def` file exported its own entry point as number 1. Text notifiers have none, and
  are looked up by number.
- Symbian's reader of dates looked at entries of a list that nothing had set, and its answer depended
  on what was in memory.

## Consequences

- Programs of Symbian's can now be typed by name, and print in a window.
