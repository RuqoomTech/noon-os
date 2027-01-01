<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS — Progress

Current phase: **5 — Avkon**. Gate: the Avkon home screen appears in QEMU. The 27 tasks are in
[TASKS.md](TASKS.md).
All code is under `symbian/`, and originals are updated in place
([ADR 0027](decisions/0027-one-source-tree.md)).
**The full kernel runs a normal Symbian program in QEMU**: `run.py kernel`. Symbian's own tests of
the user library pass: `run.py e32test`.
Symbian's file server starts, and its loader runs those tests, 98 of them, from the ROM or from
program files (`run.py e32ram`).
Drive C: is a FAT disk in memory; 63 of Symbian's tests of the file server pass on it
(`run.py f32test`).
A leave is a C++ exception, as in Symbian on ARM.
With an image on QEMU's command line, C: is a virtual disk whose files stay after a restart
(`run.py disk`).
QEMU also has a screen, a keyboard and a pointer (`run.py screen`, `run.py input`).
**Symbian starts to its text shell**: `run.py shell` opens it in a window, and `dir` lists a folder.
The services below the graphical system run and pass Symbian's tests: `run.py servicetest`.
**Symbian starts to its window server**: `run.py window` shows two programs' windows, with text in
English and Arabic, and they get keys and touches. Symbian's own drawing tests pass
(`run.py drawtest`).
**An app starts by its name**: `run.py app` lists the apps and starts one, which draws a text and
takes a touch. Symbian's own tests of its text layout pass (`run.py texttest`).
**Apps with the S60 look run**: `run.py avkon` starts two of S60's own test apps, with title, clock,
softkeys, menu, a list and a note, in the default theme and the touch layout of the Nokia N8.
**The services of Symbian^3's home screen run**: `run.py home` puts an item into the content server
and reads it back from its database. There is nothing to see yet.

## Where to pick up

2027-01-01. Stage D works, except for the size of the picture.

1. The rest of 5.19: the 360x800 layout, drawn at twice the size. The window server has a setting
   for it (`SCR_XSCALE1 2`, `SCR_YSCALE1 2` in `wsini.ini`). With it, touches and places are right,
   but the 32 bit drawing of the screen driver (`BMDRAW32.CPP`) never looks at it, as
   `BMDRAW16.CPP` does.
2. The home screen (5.24) is the one of the release line, as on the Nokia N8
   ([ADR 0053](decisions/0053-the-home-screen-of-the-release-line.md)). Its services are built and
   in a ROM (`home.oby`). Next:
   - `aifw.dll`, the frame of the home screen, which `homescreen.exe` waits for. It wants the
     library of the installer (`swiutils`).
   - The package `homescreen`: what draws the page, and the widgets' data for the N8's layout. Its
     text lists (`.dtd`) that stayed behind, we write ourselves.
   - The plug-ins of `homescreensrv` that are left out: the widget publisher (needs the C++
     standard library), the menu's content (messaging, DRM, Java, the installer), profiles, and the
     installer's part of the content harvester.
3. Small faults that Avkon survives: some icons that are not found (-19); two plug-ins of ECom that
   the apps ask for; `errorres.rsc` is not in the ROM, so an app's error note has no text; black
   edges round the softkeys while a menu is open. In the picture tables of the camera format (EXIF)
   there are still addresses in 32 bits.

Qt is ported after Avkon ([ADR 0050](decisions/0050-all-of-symbian-in-the-repo.md)); which phase
that is, `PLAN.md` does not say yet. Drive C: has little room left: the working copy leaves out
`symbian/adaptation/SimulatorGraphics/holdingarea`, 1.2 GB of ready-made LLVM libraries, which
`git sparse-checkout disable` brings back.

`run.py drawtest --debug` had two scripts that did not end (`gditest_linebreak`,
`bitgditest_alphablending`) while builds ran beside it. A second run was stopped before its end;
run it once with nothing else.

## Phase 5 tasks

| # | Task | Status | Notes |
| --- | --- | --- | --- |
| 5.1 | The resource compiler | Done | [ADR 0045](decisions/0045-host-tools-in-python.md); `rcomp.py` |
| 5.2 | The picture compiler | Done | `mbm.py` |
| 5.3 | The build tool takes many packages | Done | [ADR 0044](decisions/0044-components-not-packages.md), [0046](decisions/0046-addresses-in-32-bits.md) |
| 5.4 | Symbian's application library | Done | `bafl.dll`, `estor.dll`; `run.py servicetest` |
| 5.5 | Plug-ins | Done | ECom; `t_listimplementation` |
| 5.6 | Letters and settings | Done | `t_letters`, `t_cenrep` |
| 5.7 | GDI | Done | `run.py drawtest`: six scripts, two of them with Arabic |
| 5.8 | Fonts | Done | Noto Sans, Noto Naskh Arabic UI; the picture of `run.py window` |
| 5.9 | The font and bitmap server | Done | `fbserv.exe`, `fbscli.dll`; `fbstest_ipctest` |
| 5.10 | Drawing on the screen | Done | BITGDI and Symbian's screen driver |
| 5.11 | The window server | Done | [ADR 0047](decisions/0047-windows-drawn-by-software.md); `run.py window` |
| 5.12 | The start-up with windows | Done | The window server starts the first program |
| 5.13 | The control environment | Done | `cone.dll`, FORM, ETEXT, TAGMA; `run.py texttest`: 38 scripts |
| 5.14 | The app architecture | Done | `apparc`, the view server; `run.py app` |
| 5.15 | Uikon | Done | Its core without Avkon ([ADR 0048](decisions/0048-apps-without-avkon-first.md)); the rest with 5.21 |
| 5.16 | Icons | Moved | Avkon's icon server draws them: with 5.20 |
| 5.17 | An app | Done | `symbian/qemu/apps/hello`; `run.py app` |
| 5.18 | The stand-ins of ADR 0007 | Done | `symbian/qemu/stubs`, ADR 0049 |
| 5.19 | Layouts | 360x640 done | [ADR 0052](decisions/0052-the-touch-layout-of-the-n8.md); 360x800, drawn at twice the size, is left |
| 5.20 | Skins and icons | Done | [ADR 0051](decisions/0051-the-first-avkon-apps.md); `skin.py`, with Symbian's own compiler |
| 5.21 | `avkon.dll` compiles and links | Done | With Uikon's controls and dialogs |
| 5.22 | The servers it asks for | Done | ADR 0051 lists those that are left out |
| 5.23 | An Avkon app | Done | `run.py avkon`: S60's `bctestlist` and `bctestnote` |

## Phase 4 tasks

| # | Task | Status | Notes |
| --- | --- | --- | --- |
| 4.1 | `hal.dll` | Done | `halcfg.py`; [log/phase-4.md](log/phase-4.md) |
| 4.2 | The file server compiles | Done | `efsrv.dll`, and `efile.exe` with the loader inside |
| 4.3 | The file server starts | Done | `run.py e32test t_files` |
| 4.4 | Messages between processes | Done | `t_svr`, `t_mqueue`, `t_property`, `t_ipccpy` and more; [ADR 0039](decisions/0039-stacks-twice-as-large.md) |
| 4.5 | Programs from the ROM | Done | Programs, DLLs and drivers; 79 of Symbian's tests pass |
| 4.5b | Leaves as C++ exceptions | Done | [ADR 0040](decisions/0040-leaves-as-exceptions.md); `run.py e32test t_leave` |
| 4.6 | E32Image64 | Done | [ADR 0038](decisions/0038-e32image64.md); `elf2e32.py` |
| 4.7 | Programs from a file | Done | `run.py e32ram`: 89 tests |
| 4.8 | The loader's tests | Done | Static data, versions, cycles |
| 4.9 | Drivers for storage | Done | `elocd.ldd` and `medint.pdd`, a disk in memory; it is drive C: |
| 4.10 | The FAT file system | Done | `efat32.fsy`; `run.py f32test`: 63 tests |
| 4.11 | QEMU's virtual disk | Done | [ADR 0041](decisions/0041-virtual-disk.md); `run.py disk` |
| 4.12 | The disk of the build | Done | `mkdisk.py`, FAT32 with long names |
| 4.13 | A screen | Done | [ADR 0042](decisions/0042-screen-and-input.md); `run.py screen` |
| 4.14 | A keyboard | Done | `run.py input` |
| 4.15 | The text window server | Done | `run.py shelltest` |
| 4.16 | The pointer | Done | `run.py input` |
| 4.17 | The start-up | Done | [ADR 0043](decisions/0043-the-shell.md) |
| 4.18 | The shell | Done | `run.py shell` |
| 4.19 | You type a command | Done | `run.py shelltest` |
| 4.20 | Gate review | Done | Below |

## Phase 4 gate review

2026-12-31. **Passed.** Gate: you type a command in the shell and list a folder.

| Condition | Result | Evidence |
| --- | --- | --- |
| You type a command and see the answer | Yes, in QEMU's window | `py -3 symbian/qemu/baseport/virt/run.py shell` |
| `dir` lists a folder | Yes, of C: and of Z: | `run.py shelltest`, which reads the screen |
| It is Symbian's own start-up and shell | Yes, nothing replaced | [ADR 0043](decisions/0043-the-shell.md) |
| Files stay, and the PC can read them | Yes | `run.py disk`, `shelltest` |
| The kernel, the user library, the loader and the file server work | 98 + 63 + 9 of Symbian's tests, in both builds | `run.py e32test`, `f32test`, `shelltest`, `platsec` |

Not proven yet:
- Several programs with windows at once; Phase 5 has another window server.
- Compressed programs, demand paging, more than one core.
- Real hardware.

## Phase 3 gate review

2026-12-31. **Passed.** Gate: a user program starts and prints in QEMU.

| Condition | Result | Evidence |
| --- | --- | --- |
| A normal program starts from the ROM and prints | Yes, release and debug | `py -3 symbian/qemu/baseport/virt/run.py kernel` |
| It is linked with Symbian's own user library | Yes, `euser.dll`, without a stub | [ADR 0037](decisions/0037-the-user-library.md) |
| The user library works | Yes: 43 of Symbian's test programs and one of ours, in both builds | `run.py e32test` |
| The kernel works | Yes: 163 checks, and five deliberate crashes | `run.py kerneltest`, `kernelcrash` |
| A program that crashes ends alone | Yes, in 16 ways | `run.py kerneltest` |

Not proven yet:
- Messages between two processes, and copying another program's memory: Phase 4.
- Real hardware. QEMU does not imitate caches or exact timing.
- More than one core, demand paging and shared buffers.
- CI builds these programs on Windows and Linux but does not run them.

Phase 3 took 48 tasks for the planned 42, with the guess at 39 to 75. For Phase 4 the guess is 20.

## Phase 3 tasks

| # | Task | Status | Notes |
| --- | --- | --- | --- |
| 3.1 | The memory map | Done | [memory-map.md](research/memory-map.md); [ADR 0023](decisions/0023-memory-map.md); [log/phase-3.md](log/phase-3.md) |
| 3.2 | MMU and caches on | Done | [ADR 0024](decisions/0024-mmu-on.md); [log/phase-3.md](log/phase-3.md) |
| 3.3 | The nanokernel in the top half | Done | [ADR 0025](decisions/0025-programs-in-the-top-half.md); [log/phase-3.md](log/phase-3.md) |
| 3.4 | Arrays and handle tables | Done | [ADR 0026](decisions/0026-arrays-and-handle-tables.md); [log/phase-3.md](log/phase-3.md) |
| 3.4a | Memory functions merged into Symbian's file | Done | [ADR 0027](decisions/0027-one-source-tree.md); [log/phase-3.md](log/phase-3.md) |
| 3.4b | Symbian's nanokernel tests: heap and semaphores | Done | `run.py nktest`; [log/phase-3.md](log/phase-3.md) |
| 3.4c | Symbian's thread and fast mutex tests | Done | [ADR 0028](decisions/0028-steady-clock-for-tests.md); [log/phase-3.md](log/phase-3.md) |
| 3.4d | Symbian's DFC and pipe tests and benchmarks; our own tests that they cover are gone | Done | [log/phase-3.md](log/phase-3.md) |
| 3.5 | Message arguments | Done | [ADR 0029](decisions/0029-message-arguments.md); [log/phase-3.md](log/phase-3.md) |
| 3.6a | Text classes compile as user code | Done | [ADR 0030](decisions/0030-user-code.md); [log/phase-3.md](log/phase-3.md) |
| 3.6b | Text formatting | Done | [ADR 0031](decisions/0031-text-formatting.md); [log/phase-3.md](log/phase-3.md) |
| 3.7a | The kernel's heap | Done | [ADR 0032](decisions/0032-the-heap.md); [log/phase-3.md](log/phase-3.md) |
| 3.8 | The ROM format | Done | [ADR 0033](decisions/0033-rom-format-and-system-calls.md); `romformat.py --check`; [log/phase-3.md](log/phase-3.md) |
| 3.9 | System call list | Done | `genexec.py`; [ADR 0033](decisions/0033-rom-format-and-system-calls.md); [log/phase-3.md](log/phase-3.md) |
| 3.10 | The full kernel's file list | Done | [log/phase-3.md](log/phase-3.md) |
| 3.11 to 3.15 | The full kernel compiles | Done | [ADR 0034](decisions/0034-the-kernel-on-aarch64.md); [log/phase-3.md](log/phase-3.md) |
| 3.16 | The full kernel links | Done | No stubs; [log/phase-3.md](log/phase-3.md) |
| 3.17 to 3.21 | ROM builder, bootstrap, board library | Done | [ADR 0035](decisions/0035-the-rom-and-the-start-up.md); [log/phase-3.md](log/phase-3.md) |
| 3.22 to 3.28 | The full kernel starts and idles | Done | `run.py kernel`, `kerneltest`, `kernelcrash`; [log/phase-3.md](log/phase-3.md) |
| 3.29 to 3.34 | User mode, system calls, processes, programs that crash | Done | [ADR 0036](decisions/0036-user-mode.md); `run.py kerneltest`; [log/phase-3.md](log/phase-3.md) |
| 3.38 | Floating point in programs | Done | Before 3.35, because the compiler needs it; [ADR 0036](decisions/0036-user-mode.md) |
| 3.35 to 3.37, 3.39 | `euser.dll` compiles and links, with leaves | Done | [ADR 0037](decisions/0037-the-user-library.md); [log/phase-3.md](log/phase-3.md) |
| 3.7b | The heap for programs | Done | [ADR 0032](decisions/0032-the-heap.md); [log/phase-3.md](log/phase-3.md) |
| 3.40 | The first normal program | Done | `run.py kernel` |
| 3.41 | A user self-test | Done | 43 of Symbian's own test programs and one of ours: `run.py e32test` |
| 3.42 | Gate review, and the tasks of Phase 4 | Done | Above; [TASKS.md](TASKS.md) |

## Phase 2 gate review

2026-12-29. **Passed.** Gate: two Symbian threads take turns in QEMU.

| Condition | Result | Evidence |
| --- | --- | --- |
| Two threads of equal priority take turns by semaphore | Yes, release and debug | `py -3 symbian/qemu/baseport/virt/run.py` prints it and checks it |
| They take turns because the timer interrupts them | Yes, every 20 ms, though neither gives way | The same |
| No stub that the demo can reach | Yes. 1 stub of 28 is left, `KPrintf` | `run.py --check-map`; [nanokernel-map.md](research/nanokernel-map.md) says why nothing reaches it |
| The parts work alone | Yes: 4761 checks in release, 4774 in debug | `run.py selftest`, and `run.py crash` for nine kinds of crash |

Not proven yet:
- Real hardware. QEMU does not imitate caches or exact timing, and the MMU is still off.
- User mode, system calls and address spaces: Phase 3.
- More than one core. The port starts from Symbian's single-core nanokernel (ADR 0011).
- Switching a trace category on: the functions for it are not written.
- CI builds these programs on Windows and Linux but does not run them.

Phase 2 took 7 tasks, at the low end of the guess of 7 to 12. For Phase 3 the guess is 39 to
75 tasks ([port-size.md](research/port-size.md)).

## Phase 2 tasks

| # | Task | Status | Notes |
| --- | --- | --- | --- |
| 2.1 | The small functions | Done | 12 stubs left; [ADR 0016](decisions/0016-atomics-before-the-mmu.md); [log/phase-2.md](log/phase-2.md) |
| 2.2 | Exceptions say what went wrong | Done | [ADR 0017](decisions/0017-fatal-exceptions.md); [log/phase-2.md](log/phase-2.md) |
| 2.3 | Interrupt controller and timer | Done | [ADR 0018](decisions/0018-timer.md); [log/phase-2.md](log/phase-2.md) |
| 2.4 | Interrupts | Done | [ADR 0019](decisions/0019-interrupt-entry.md); [log/phase-2.md](log/phase-2.md) |
| 2.5 | Threads can be created | Done | 5 stubs left; [ADR 0020](decisions/0020-thread-stack-frame.md); [log/phase-2.md](log/phase-2.md) |
| 2.6 | The thread switch | Done | 2 stubs left; [ADR 0021](decisions/0021-thread-switch.md); [log/phase-2.md](log/phase-2.md) |
| 2.7 | Two threads take turns | Done | 1 stub left; [log/phase-2.md](log/phase-2.md) |

## Phase 1 gate review

2026-12-29. **Passed.**

| Condition | Result | Evidence |
| --- | --- | --- |
| The standalone nanokernel links for AArch64 | Yes, release and debug | `py -3 symbian/qemu/baseport/virt/run.py`, and CI on Windows and Linux |
| Every stubbed function is listed | Yes, 28 | [nanokernel-map.md](research/nanokernel-map.md), "Stubs"; `run.py --check-map` compares the list with the image, also in CI |

Not proven yet:
- Nothing past the first stub, `memclr`, had run then. Most of the shared code only compiles.
- The interrupt entry, exception vectors, interrupt controller and timer are not started.
  They are not stubs, because nothing names them yet; the map lists them.
- CI does not run QEMU.

Size of what comes next: [port-size.md](research/port-size.md). Phase 2 is 7 to 12 tasks and
Phase 3 is 39 to 75, both guesses.

## Phase 1 tasks

| # | Task | Status | Notes |
| --- | --- | --- | --- |
| 1.1 | Print "Noon" in QEMU | Done | EL1; ADR 0010; [log/phase-1.md](log/phase-1.md) |
| 1.2 | Map the nanokernel | Done | [nanokernel-map.md](research/nanokernel-map.md). Start from `nkern`: [ADR 0011](decisions/0011-aarch64-nanokernel.md) |
| 1.3a | Share the `.mmp` reader | Done | `symbian/buildtools/sbsv3/symbuild.py`; [log/phase-1.md](log/phase-1.md) |
| 1.3b | Build generator for one library | Done | `symbian/buildtools/sbsv3/generate.py`; [log/phase-1.md](log/phase-1.md) |
| 1.4a | Shared nanokernel code compiles | Done | Release and debug; [ADR 0013](decisions/0013-lp64-types.md); [log/phase-1.md](log/phase-1.md) |
| 1.4b | Notes on 64-bit problems, and how big Phase 3 is | Done | [lp64-notes.md](research/lp64-notes.md); [log/phase-1.md](log/phase-1.md) |
| 1.5a | Stub the rest and link | Done | 28 stubs; [ADR 0014](decisions/0014-stubs-and-link.md); [log/phase-1.md](log/phase-1.md) |
| 1.5b | Close Phase 1: gate review and size estimate | Done | [port-size.md](research/port-size.md); [log/phase-1.md](log/phase-1.md) |

## Finished

| Phase | Result | Log |
| --- | --- | --- |
| 0 | Repo, toolchain, kernel import, kernel audit, Avkon inventory | [log/phase-0.md](log/phase-0.md) |
| 1 | The nanokernel links for AArch64, with 28 listed stubs | [log/phase-1.md](log/phase-1.md) |
| 2 | Two Symbian threads take turns in QEMU | [log/phase-2.md](log/phase-2.md) |
| 3 | A normal Symbian program runs in QEMU, on the full kernel | [log/phase-3.md](log/phase-3.md) |

## Open questions

**Before Phase 5**
- Is there code that needs `dynamic_cast` or `typeid`? User code is compiled without them (ADR 0040).

**Later phases**
- What does SymOS (an EKA2-based system for the Raspberry Pi) really contain, and can its
  source be reused? It was never verified. Worth one short look before Phase 3.
- Does Avkon's icon server accept plain SVG in `.mif` files, or only binary SVG-T?
  Phase 5.
- Which product feature flags (`RD_*`, `__*_FEATURE`) are on? Phase 5.
- Which Arab countries' region DLLs to write? Only the UAE's is released. Phase 5.
- Write the app emulator, or reuse an existing one such as EKA2L1? Phase 6.
- What does "1.0" mean now: the full system in QEMU, or on the phone?

Phone questions are in [later/a21s.md](later/a21s.md).
