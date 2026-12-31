<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS — Tasks for Phase 5

Written on 2026-12-31. The prompts of the phases before are in the git history.

**Gate:** the Avkon home screen appears in QEMU.

**Current goal** (Omar, 2026-12-30): the Symbian screen shows in QEMU, the end of Phase 5, with
every task on the way done. Work straight through to it: no stop for a plan or an OK, take the
recommended option for each decision and write it in an ADR, commit locally, do not push.

How to use this file: open the repo in Claude Code and name the next task. `CLAUDE.md` and
`PROGRESS.md` carry the context between sessions.

## The method

The whole chain under Avkon is 1.4 million lines in 43 packages
([platform-inventory.md](research/platform-inventory.md)). Three things keep it small:

- Only the components that are built come into the repo
  ([ADR 0044](decisions/0044-components-not-packages.md)).
- Each stage ends with something on the screen, so a stage takes only what its picture needs.
- What the first screen does not need (telephony, Bluetooth, web, effects) is a stub, as in ADR 0007.

Every task also:

- keeps the checks before it passing, in release and debug;
- tries deliberate mistakes against its own checks;
- is split into lettered parts if it grows too large for one sitting.

A task marked **decide** ends with an ADR.

## What you can see, stage by stage

| Stage | Tasks | At the end |
| --- | --- | --- |
| A. Tools and services | 5.1 to 5.6 | A program reads its texts from a resource file |
| B. Pictures and windows | 5.7 to 5.12 | Two windows with text, in English and Arabic |
| C. The app framework | 5.13 to 5.17 | An app with a window of its own, started by name |
| D. Avkon | 5.18 to 5.23 | An app with the S60 look: title, softkeys, a list |
| E. The gate | 5.24 to 5.27 | Symbian's home screen |

27 tasks, a guess. Phase 3 took 48 for 42.

---

## Stage A — Tools and services

**5.1 The resource compiler (decide).** `rcomp.py`, in place of Symbian's `rcomp.exe`.
Check: the same bytes as Symbian's for every resource file in the mirror.

**5.2 The picture compiler.** `mbm.py`, in place of `bmconv.exe`.
Check: the same bytes as Symbian's, for each depth.

**5.3 The build tool takes many packages (decide).** Headers from every package, resources and
pictures from `.mmp` files, plug-ins.
Check: unit tests, and the programs of Phase 4 come out unchanged.

**5.4 Symbian's application library.** `bafl.dll`, and the stores, `estor.dll`.
Check: a program reads a text from a resource file, and Symbian's own tests of both.

**5.5 Plug-ins.** ECom, Symbian's server that finds and loads them.
Check: Symbian's own tests, with a plug-in in the ROM.

**5.6 Letters and settings.** `charconv.dll`, and the central repository.
Check: UTF-8 there and back; a setting is still there after a restart.

## Stage B — Pictures and windows

**5.7 GDI.** Colours, fonts and bidirectional text, without a screen.
Check: Symbian's own tests, with the Arabic ones.

**5.8 Fonts.** The font store and FreeType with Noto Sans and Noto Naskh Arabic (ADR 0007).
Check: the shapes of a line of text, compared with a picture.

**5.9 The font and bitmap server.** `fbserv.exe` and `fbscli.dll`.
Check: two programs use one picture.

**5.10 Drawing on the screen.** BITGDI and Symbian's screen driver, over our screen.
Check: a picture taken by QEMU.

**5.11 The window server (decide).** `wserv.exe` and `ws32.dll`, drawn by software.
Check: two windows, one over the other; a key and a touch reach the right one.

**5.12 The start-up with windows.** `estart` starts the graphical system in place of the text one.
Check: `run.py window`.

## Stage C — The app framework

**5.13 The control environment.** `cone.dll`, and the layout of texts: FORM, ETEXT, TAGMA.
**5.14 The app architecture.** `apparc`: which apps there are, and how one starts.
**5.15 Uikon.** `eikcore`, with the services it asks for. `eikcoctl` and `eikdlg` need Avkon: 5.21.
**5.16 Icons.** Moved to 5.20: Avkon's icon server draws them (ADR 0048).
**5.17 An app.** A small one of ours, on the screen.
Check: it draws a text, and a touch reaches it: `run.py app`.

## Stage D — Avkon

**5.18 The stubs of ADR 0007.** `lockclient`, the instrumentation header, and the dropped libraries.
**5.19 Layouts.** Symbian's layout tables, with 360x640 first and 360x800 after it.
**5.20 Skins and icons.** The skin server and the default theme; `.mif` files and SVG pictures.
**5.21 `avkon.dll` compiles and links**, with Uikon's controls and dialogs.
**5.22 The servers it asks for at start.**
**5.23 An Avkon app.** Title, softkeys, a list and a note.
Check: a picture of each.

## Stage E — The gate

**5.24 The home screen (decide).** Symbian's own if its chain allows it, or the plainest of Symbian's
menus.
**5.25 Arabic.** The system in Arabic, from right to left.
**5.26 Your turn.** `run.py phone` opens a window that you use with the mouse and the keyboard.
**5.27 Gate review.** In `PROGRESS.md`, with the task list of Phase 6.

---

## Left for later

| What | When | Why |
| --- | --- | --- |
| Drawing by the graphics chip (OpenWF, OpenVG, OpenGL ES) | Phase 7 | QEMU's `virt` board has none |
| Sound | Phase 7 | The first screen is silent |
| Telephony, Bluetooth, USB, web | Not planned (`PLAN.md`) | |
| An on-screen keyboard | After the gate | A PC has a keyboard (ADR 0007) |
| Demand paging, compressed programs, more than one core | Phase 7 | As before |
