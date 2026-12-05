<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0007 — Avkon from released source plus replacements

Date: 2026-12-06
Status: Accepted

Task 0.3c found what Avkon needs and what was never released
([platform inventory](../research/platform-inventory.md), parts 1 to 3b). This ADR
records the verdict and the replacements it implies.

## Decisions

| Topic | Decision |
| --- | --- |
| Verdict | Avkon is built from released Symbian^3 source plus the Noon OS replacements below. No unreleased Nokia code is needed |
| Core gaps | `lockclient` is rewritten without Qt; Orbit dialogs (`hbcore`, `hbwidgets`) become Avkon global notes; `instrumentationhandler` becomes an empty header and library |
| Dropped features | Nine libraries become stubs built from their released `.def` files: `bluetooth`, `browserengine`, `dial`, `drmhelper`, `drmrights`, `imut`, `lbs`, `phoneclient`, `sbeclient` |
| Font roles | Noon OS keeps the Series 60 family names Avkon asks for. "Series 60 Sans" links Noto Sans (Latin) with Noto Naskh Arabic UI (Arabic) in the same weight: Regular for Secondary, Bold for Primary and PrimarySmall, SemiBold for Title. "Series 60 ZDigi" maps to Noto Sans. Noto Kufi Arabic is for display use outside Avkon's text roles (first boot, branding). This refines the font row of ADR 0003 |
| Arabic shaping | GDI's released presentation-form shaping (`GlyphSelector_Arabic`) is used as is; every Noto Arabic face maps the 174 forms it needs. Moving Arabic to the ICU shaper is optional work after 1.0 |
| Text input | Noon OS writes its own FEP and one on-screen keyboard (a pen input layout plugin) with Arabic and English QWERTY layouts, no prediction in 1.0. Phase 7 |
| Arabic text and locale | Noon OS translates the strings 1.0 shows, and writes region DLLs for the Arab countries 1.0 ships (only the UAE's is released). Phase 7 |
| Artwork tools | `svgtbinencode` (released only as binaries) is replaced in Phase 1, by a Noon OS encoder or by plain SVG if the icon server accepts it. The other tools are built from source. No prebuilt Nokia tool is used |
| Audio | Released formats, codecs and controllers are used; Noon OS writes the PCM hardware device over the A21s sound driver. Phase 8 |
| Fonts storage | Noto files stay in `D:\Work\noon-private\fonts\` (pinned to a commit of `notofonts/notofonts.github.io`) until the phase that ships them imports them with their OFL license |

## Consequences

- Phase 5 adds the stubs, `lockclient`, the instrumentation header, the font linking
  and `mw.mmmw` (audio controllers) to the build.
- Phase 7 carries the largest new UI work: the FEP and keyboard, Arabic text, and the
  mirrored 360x800 layout.
- Avkon text panes are sized for Latin glyphs; Naskh Arabic UI fits them (1.36 em, from
  its OS/2 metrics). Kufi (2.16 em) would be clipped or shrunk there.
- `deps.py`, `assets.py` and `fontcheck.py` keep the inventory's generated sections
  checkable; rerun them when the mirror or the fonts change.
