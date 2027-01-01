<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0051 — The first Avkon apps: Symbian's own tools, services and test apps

Date: 2027-01-01. Status: Accepted. Tasks 5.20, 5.22 and 5.23.

## Context

An Avkon app needs a theme, icons, settings files and about ten servers before its first window.
Some of that was made by tools or services that are not in the public source. Omar asked to use
Symbian's own code wherever it exists, and to add all of its services at once.

## Decision

- **The theme is made by Symbian's own compiler** (`AknSkins/sdcsrc`), built for the PC with `g++`.
  `skin.py` only unpacks the icons that it names and packs its list with `mif.py`. Clang cannot
  build it here, as it has no C++ library for Windows of its own.
- **Icons are drawn by software**, with the OpenVG 1.1 that Symbian released. `_NGATESTING` is off:
  it makes commands for a graphics chip out of each icon, and QEMU has none.
- **Its colours are worked out with plain arithmetic.** It called `pow()` twice for each pixel, and
  ours works with 128 bits in software: icons took minutes. Now it takes roots by Newton's method.
  The largest error is under one part in a million.
- **Settings come from S60's newer files.** `crml.py` turns `.crml` and `.confml` into the text that
  the settings server reads, and `features.py` makes the list of the phone's features. Nokia's
  Configuration Engine did both, and was not released.
- **The lights and vibration server is Symbian's**, with the stand-in plug-ins that Symbian has for
  phones without the hardware (`hwrmstubplugins`). Key tones are silent: there is no sound yet.
- **The first apps are S60's own test apps**, `bctestlist` and `bctestnote`. They show what Avkon
  promised to apps, so they also test us.

## Left out

| Service | Why | When |
| --- | --- | --- |
| `AknAlarmService` | Needs the calendar, the sound profiles and the context framework | With the clock |
| `AknPictographImpl` | Letters with pictures for two Japanese networks; the pictures were not released | Not planned |
| Plug-ins of the state manager for the clock chip, the SIM and emergency calls | Need Nokia's parts | With a telephone |
| `hwvg`, `pseudovg` | Need a graphics chip | Not before Phase 7 |
| `atsoundserverclient.dll`, `vuivoicerecognition.exe`, `ssmmapperutilstub.dll` | Not in the public source | Never, or ours |

Avkon asks for these, gets an error, and goes on.

## Consequences

- A PC that builds Noon OS needs `g++`. CI's machines have it.
- Apps are 360x640 in the corner of a screen of 720x1600. Symbian's setting for a picture twice as
  large works in its 8 and 16 bit screens, but its 32 bit drawing does not know it: every second
  line stays black. That comes with the 360x800 layout (5.19).
