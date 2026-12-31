<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0048 — The app framework, first without Avkon

Date: 2026-12-31. Status: Accepted. Tasks 5.13 to 5.17.

## Context

An app on Symbian^3 stands on four layers: the control environment (`cone.dll`) with the text layout
libraries, the app architecture (`apparc`), Uikon, and Avkon. In Symbian^3 the upper two use each
other: Uikon's controls and dialogs link to `avkon.dll` and to `uiklaf.dll`, its look, which is
Avkon's too. Icons (`.mif`) are drawn by Avkon's icon server.

Some services that these layers ask for at their start are far from a first screen: the installer,
sound, content protection, and the system state manager with its plug-ins.

## Decision

- Stage C ends below Avkon. `eikcore.dll` and `eiksrvc.dll` compile; Uikon's controls, dialogs and
  servers, and the icons, are built together with Avkon in stage D.
- The first app, `symbian/qemu/apps/hello`, uses the control environment alone. It is listed by its
  registration file and started by its name through the app server, like every app.
- The installer's headers are in the tree, its programs are not: apps come from the ROM.
- The sound library (`mediaclientaudio.dll`) is ours, in `symbian/qemu/mmaudio`. It links, and
  answers "not supported"; key clicks are silent.
- Symbian's state manager is not started yet. The first program tells the domain manager that the
  system is in its normal state, which the view server asks for.
- Headers that the public source takes from the parts that Nokia did not release are in
  `symbian/qemu/headers`, from Symbian's own reference of its public API.
- A ROM with apps needs a drive C:, because the settings server keeps its files there.

## Consequences

- An app without Avkon has no title, menu or softkeys. It exists to test the layers alone.
- Letters: an app names a font for Arabic. One font for both, as S60 had, comes with stage D.
- Whoever starts the state manager later (stage E) takes that step out of the first program.
