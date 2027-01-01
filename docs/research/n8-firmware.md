<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# What the Nokia N8 tells us

A study of the last software of the Nokia N8, to guide Noon OS towards the newest Symbian.
2027-01-01.

The firmware is Nokia's and closed. This file holds facts only: names, versions, sizes, and which
features exist. Nothing from it is in this repo, no program was run, and none was taken apart. The
full lists and the tools that made them are in `D:\Work\noon-private\`, outside the repo.

Done since, on the same day: the first two steps of the proposed order, the backslashes and the QHD
touch layout ([ADR 0052](../decisions/0052-the-touch-layout-of-the-n8.md)). The text below is from
before that.

Every statement is a fact read from the files, unless it says **(guess)** or **(known)**. "Known"
means general knowledge that the files do not show.

## In short

1. **We are close.** Of the 147 libraries that we run and could compare, 114 offer as many
   functions as on the N8, and most of the rest differ by a few.
2. **The N8's home screen is in a branch that we did not import.** It is not written in Qt. It is
   plain C++ on Avkon, and most of its source is public, in the branch `RCL_3` of the same
   repositories. Our repo holds the branch `master`, where Nokia had replaced it with one in Qt.
3. **The N8 uses another 360x640 layout than we do**: `10283389.dll`, "QHD touch". We run
   `2001cb93.dll`. The source of the N8's is already in our repo.
4. **Qt is not needed for the system.** On the N8 only 9 of 462 programs in the system images use
   it.
5. **The look of Belle is closed**: its widgets, its new menu and its pull-down panel. We can write
   our own.

## The firmware

| What | Value |
| --- | --- |
| Phone | Nokia N8-00, type RM-596 |
| Software | 111.040.1511, dated 2012-07-28. Its own name: "Nokia Belle Refresh" |
| Built | Most programs 2012-08-08, the system image 2012-08-09 |
| Platform version in the files | 101 (so 10.1). Avkon is 10.271 |
| Original package | `Nokia_N8-00_RM-596_059D355_111.040.1511_V028.zip`, with a set for Kazakhstan and one for France |
| The "MIRA" package | The German set, packed again by a download site. The checksums in Nokia's own list match, and the system image is the same byte for byte |

All sets share one system. They differ in languages and in what the operator or country adds.

| Part | Files | Holds |
| --- | --- | --- |
| Core ROM | 1,814 | Kernel, drivers, the base of the system |
| ROFS1 | 5,100 | The rest of the system |
| ROFS2 | 7,847 (Europe) | Languages, settings |
| ROFS3 | 2 to 3 | Version names only |
| User disk | 8,091 to 8,506 | Apps that can be updated: store, maps, web runtime |

## Compared with our source

The N8 has 4,740 different programs and libraries. They were matched with the source by name, so
the numbers are close, not exact. A few that count as "neither" only have another name in the
source.

| Where | On the N8 | In our repo | Only in `RCL_3` | In neither |
| --- | --- | --- | --- | --- |
| Core ROM and ROFS1 | 4,218 | 2,554 | 616 | 1,048 |
| ROFS2 | 207 | 29 | 8 | 170 |
| User disk | 315 | 0 | 2 | 313 |

We run 229 programs and libraries in QEMU, and 211 of them are on the N8 too. The others are our
own board files, stand-ins and tests, and a few parts of Symbian^4.

Functions that libraries offer, N8 against our source: `avkon` 4,638 and 4,577, `eikcoctl` 33 more
on the N8, `euser` 18 more, `efsrv` 10 more, `aknskins` 2 more. Belle added to Symbian; it did not
replace it. A program for Belle that uses one of the added functions will not start on ours.

## The two branches

The public repositories have two lines:

| Branch | Is | Last changes |
| --- | --- | --- |
| `master` | The way to Symbian^4. The apps were being written again in Qt. This is what we have (ADR 0050) | 2010, mostly earlier |
| `RCL_3` (also `BRANCH_RCL_3`) | The release line of Symbian^3. The N8 was sold with this | Mostly December 2010 |

97 packages of ours have this branch. 17 more have files only there; ADR 0050 left them out as
empty. Together that is 280,000 files and 4.6 GB, much of it the same as what we have. Nothing was
downloaded: only the lists of names were read.

What the N8 has, and only `RCL_3` has the source of:

| Package | What we would gain |
| --- | --- |
| `homescreen`, 9 MB | The home screen, the menu with its folders, the task switcher |
| `homescreensrv`, 10 MB | The servers behind them: widgets, content, shortcuts |
| `serviceapifw`, 1 MB | The link between widgets and services. The home screen needs it |
| `classicui`, 83 MB | The themes app, the cover flow control, touch gestures |
| `contacts`, `phone`, `commonemail` | Contacts, call log, telephone, e-mail |
| `musicplayer`, `photos`, `files`, `voicerec` | Music, photos, file manager, recorder |
| `inputmethods` | The keyboards on the screen |
| `profile`, `screensaver`, `utils` | Profiles, screen saver, calculator |

`RCL_3` stops in December 2010. Belle came a year later, so the N8 is newer than both branches.

## What matters for the next tasks

### The home screen (5.24)

- `ailaunch.exe` is the home screen. It loads the page drawing library (`xn3...`), the widget
  server `hspsthemeserver.exe`, and the data feeds (`aifw`). None of them uses Qt.
- `RCL_3` has all of these parts, with pages drawn for 360x640 touch. They use the same plug-in
  numbers as the pages on the N8.
- There are 395 files of page data, for more than one screen size. They are public source, so we
  need nothing from the firmware.
- Belle went further. Its menu is drawn inside the home screen (`menurenderer.dll`), and it has
  about 47 widget packages: clocks, switches for radio and sound, notes, weather. Their source is
  not public.

This corrects `PROGRESS.md`, which says that the released home screen is written in Qt. That is
true of `master` only.

### The layout (5.19)

| | N8 | Noon OS now |
| --- | --- | --- |
| Screen | 360x640, and turned to 640x360 | 360x640 |
| Layout library | `10283389.dll` (QHD touch) | `2001cb93.dll` (nHD, 4 inch) |
| `S60_SCR_STYLE_NAME` in `wsini.ini` | `QHDTOUCH` | Not set |
| Size of the screen in twips | 2492x4422 (3.5 inch) | Not set |
| Clear a window before drawing | Off (`AUTOCLEAR 0`) | On |
| Drawing | Graphics chip | Software |

- The source of `10283389.dll` is in `uiresources/layouts/aknlayout2/generated/Qhd_touch_akn_app`.
- `classicui` has a sample `wsini.ini` with these settings:
  `uifw/AvKon/AknExtendedFader/rom/wsini_tube_extendedfader.ini`.
- The pages of the home screen were drawn for this layout.
- No 360x800 layout exists, on the N8 or in either branch. That one is ours to make. Starting from
  QHD touch gives 160 more lines in height and the same width.
- The N8 never draws at twice the size. The fault in `BMDRAW32.CPP` is ours to repair.

### Themes and icons

- The system image has one theme, the same "Series 60" theme that we build. Nokia's is newer and
  has more pictures. The setting for the active theme names another one, `0x20034632`, which is in
  none of the images. It may be on the phone's mass memory **(guess)**.
- Our icons are SVG text. 9,449 of the N8's 10,068 icons are in NVG, a compact form made for a
  graphics chip. The source has a decoder that draws it by software too
  (`svgt/svgtopt/nvgdecoder`, `NVGDecoder_SW`). Avkon's icon library can use it, but we switched
  that off in `AknIcon.mmp`. Whether it reads the icons of 2012 is not tried.
- Two more complete themes are in our source: "haze", dark with about 1,700 pictures, and "jing",
  red and gold with about 1,600. Both are in `uiresources/skins/AknSkinContent/srcdata`, under the
  Eclipse licence. We do not build them yet.
- The N8 has 117 files of moving effects for opening apps, menus and pages. Their engine is in
  `uiaccelerator`, which we have, but it needs a graphics chip or a fast software stand-in.

### The status bar

Belle's bar with its pull-down panel is part of Avkon itself: no separate program was found. Our
Avkon has the older bar, which has signal, battery, clock and title. It works for a start. The
pull-down panel would be our own work, in `akncapserver` **(guess)**.

### The start-up order

The N8 uses Symbian's own state manager, with 14 start-up lists. The order between the lists is
partly inferred:

1. The window server.
2. Services without a screen: disk reserve, system agent, system monitor.
3. Services for the screen: accessories, lights and vibration, mediator, time zones, contacts
   database.
4. The self-test, then the security check (PIN and lock code).
5. The clock server, **the home screen** and the telephone.
6. Calendar, sound profiles, system supervisor (`sysap`).
7. Everything that can wait: lock screen, search, Java, updates.

We start one test app from `wsini.ini`. We already have the source of almost every server in steps
2 to 6. The ones we do not run yet and will want first are `sysap`, `tzserver`, `clockserver` and
`sysmon`.

### Settings

The N8 has about 500 settings files. We ship 30, and compared them key by key. These differences
matter (values as stored):

| Setting | N8 | Ours |
| --- | --- | --- |
| Time between two steps of scrolling (`aknphysics`, `KFrameDelay`) | 1 | 17 |
| Distance before a touch counts as a drag (`aknphysics`) | 15 | 20 |
| Moving theme backgrounds | Off | On |
| Search with a smaller keyboard (Avkon) | Off | On |
| Suggest words while typing | On | Off |
| Screen saver after | 1 | 15 |
| Automatic key lock after | 60 | 120 |
| Hardware lock key | Yes | No |

**A fault of ours came out of this.** Settings that hold a path come out with too many backslashes:
we write `Z:\\\\Data`, the N8 has `Z:\\Data`. Symbian's `.confml` files already double them, and
`crml.py` doubles them again. 67 values of the sound profiles and the touch feedback are affected.
Nothing fails today, because we have no sounds yet.

### Qt

| | N8 | Our repo |
| --- | --- | --- |
| Qt | 4.8.0 | 4.7.0 |
| Qt Mobility | 1.2.2 | 1.0.3 |
| Qt Quick Components | 1.0 and 1.1 | None |
| Orbit (`hb`), the toolkit of Symbian^4 | Not there | There |

Qt served apps: the store, accounts, web TV, weather. So it can stay after the home screen, and its
goal should be the N8's level. Nokia published these newer versions as open source **(known)**;
where, and under which licence, must be checked before they are used. Only the apps of `master`
need Orbit.

### Arabic (5.25)

- Our sets have no Arabic: they have European, Russian and Central Asian languages. Traces show
  that it was supported, such as an Arabic number pad for the telephone and a right-to-left style
  for help.
- Nokia's own fonts hold Arabic with all 125 ready-made letter forms. This agrees with ADR 0007,
  which has Symbian pick those forms.
- The code is there: the shaping engine with ICU, the locales, and a place for one keyboard layout
  per language. The source is in `textandloc` and `inputmethods`.
- Missing are the Arabic texts of S60. A firmware for the Middle East would show which texts Nokia
  translated, but they could not be copied. We write our own.
- Predictive typing (T9 and XT9) is closed.

## Where each thing stands

| Thing | Stands |
| --- | --- |
| QHD touch layout, state manager, servers, effects engine, shaping of Arabic, two more themes | Source is in our repo |
| Home screen, menu, task switcher, themes app, contacts, music, photos, files, keyboards | Source is public, in `RCL_3` |
| Qt 4.8, Mobility 1.2, Quick Components | Public elsewhere **(known)** |
| 360x800 layout, Belle-style widgets and clocks, pull-down panel, Arabic texts, lock screen look | Write our own |
| Sounds, Nokia's fonts, pictures and newer theme | Closed. Use free ones |
| Belle's menu, its compositor, Flash, Java engine, media engine, T9, maps, store, Quickoffice, Exchange mail | Closed. Not possible, or something else in its place |
| Drivers for its chips, radio, camera, NFC | Closed, and of no use on our hardware |

## Proposed order of work

1. **Repair the backslashes in `crml.py`.** Small, and it makes later faults easier to find.
2. **Change to the QHD touch layout**, with its name in `wsini.ini`. The source is here, and
   everything that follows was drawn for it. Doing it later means checking every screen twice.
3. **Decide on `RCL_3`** with an ADR. Proposal: keep `master` for the kernel and the system, as ADR
   0006 says, and take `homescreen`, `homescreensrv` and `serviceapifw` from `RCL_3` now: 20 MB.
   Take other packages when their app is next. They need a place beside the Qt versions.
4. **The servers and the start-up order.** Let the state manager start the home screen, in place of
   the line in `wsini.ini`.
5. **The home screen at 360x640**, with one page and a clock. Then the menu, then the task
   switcher. This is the gate of Phase 5.
6. **360x800 at twice the size.** After the home screen works, because then there is something to
   compare it with. If Omar wants the large picture first, this can move before step 3.
7. **Arabic.** The home screen and menu must exist before they can be turned right to left.
8. **Themes app, settings, files, contacts** from `RCL_3`. The "haze" theme can come at any time:
   it needs only the theme tools that we have.
9. **The look of Belle**, our own: clocks, switches, pull-down panel.
10. **Qt**, for apps, at the level of 4.8.

Risk: parts of `RCL_3` may expect older versions of libraries that we took from `master`. How much
that is shows only when they are built. Try `homescreensrv` first.

## What could not be read

- **The mass memory** (`emmc`). The packages do not include it, so themes, maps and extra apps that
  came on it are unknown.
- **The firmware of the radio, sound and graphics chips.** It was listed but not opened. It is of
  no use to us.
- **The Arabic version.** No package here has it.
- **How closed programs work inside.** That was left alone on purpose.
- **Exact matches.** `RCL_3` was compared by file names only, and a function count does not show
  whether the functions themselves changed.
