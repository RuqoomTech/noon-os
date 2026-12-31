<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0049 — Avkon without the phone around it

Date: 2026-12-31. Status: Accepted. Tasks 5.18, 5.20 and 5.21.

## Context

Avkon, its skins and its servers link to parts of a whole phone: emergency calls, a lock app,
content protection, sockets, positions, sound. ADR 0007 planned nine empty libraries for them. With
everything compiled, a list of the functions that nothing provides came to about 40.

## Decision

- **Use Symbian's own code when a part of it stands alone.** `esock.dll` holds the socket addresses
  and `lbs.dll` the positions, compiled from the original files. `lockclient.dll` is the original,
  without its Qt service. The SVG engine reads base64 with `inetprotutil.dll` in place of the mail
  system's `imut.dll`.
- **Write a stand-in only for what is called.** `drmhelper.dll` (no file is protected) and
  `phoneclient.dll` (no number is an emergency number), in `symbian/qemu/stubs`.
- **Drop a library that nothing calls.** `browserengine`, `sbeclient`, `drmrights`, `oodmonitor` and
  `c32` go out of the `.mmp` files, with a mark. `bluetooth` and `dial` were not needed at all.
- Notes after a crash are Avkon's own again; the public source had moved them to Qt.
- **No RTTI.** The build has none, so the few `dynamic_cast`s are `static_cast`s, each looked at:
  the object has one possible type there, or a flag tells which.
- **Icons.** `mif.py` makes `.mif` files from Symbian's icon lists. Drawings stay plain SVG, as
  Nokia's compressor for them (`svgtbinencode`) was never released. `.nvg` icons are switched off:
  none exist in the source, and they need a graphics chip.
- **Features.** The list of phone features (`bldvariant.hrh`) comes before every file of a ported
  package, as in Symbian's build. Drawing by the graphics chip and split view are off in it.

## Consequences

- SVG text takes longer to read than Nokia's compressed form. If icons are slow, an own compressor
  is the first thing to try; the engine still reads that form.
- A real telephone, lock or DRM later replaces a stand-in without a change in Avkon.
