<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS — Tasks for Phase 4

Written on 2026-12-31. The prompts of Phases 2 and 3 are in the git history.

**Gate:** you type a command in the shell and list a folder.

**Current goal** (Omar, 2026-12-30): the Symbian screen shows in QEMU, the end of Phase 5, with
every task on the way done. Work straight through to it: no stop for a plan or an OK, take the
recommended option for each decision and write it in an ADR, commit locally, do not push. Phase 5
gets its task list when this one ends.

How to use this file: open the repo in Claude Code and name the next task. `CLAUDE.md` and
`PROGRESS.md` carry the context between sessions.

## The method

Compile a program of Symbian's, run it, and run Symbian's own tests of it. There is no assembly
in the file server, the loader, the text window server or the shell, so most of the work is
pointers in 32-bit fields, and the drivers.

Every task also:

- keeps everything before it passing: `run.py`, `selftest`, `crash`, `kerneltest`, `e32test`,
  release and debug;
- tries deliberate mistakes against its own checks;
- is split into lettered parts if it grows too large for one sitting.

A task marked **decide** ends with an ADR.

## What you can see, stage by stage

| Stage | Tasks | At the end |
| --- | --- | --- |
| A. The file server | 4.1 to 4.4 | A program lists the files of the ROM |
| B. The loader | 4.5 to 4.8 | One program starts another, from the ROM and from a file |
| C. A disk | 4.9 to 4.12 | A file is still there after a restart |
| D. Screen and keyboard | 4.13 to 4.16 | Text on a screen, and keys that arrive |
| E. The gate | 4.17 to 4.20 | You type `dir` in Symbian's shell |

20 tasks, a guess like the one for Phase 3, which took 48 with its lettered parts, for 42.

---

## Stage A — The file server

**4.1 `hal.dll`.** What a program asks about the machine. Symbian makes two of its files with a
Perl script, `halcfg.pl`, from the board's settings: write that in Python (`halcfg.py`).
Check: Symbian's tests that need `hal.lib`, such as `t_buf`, `t_hashtab` and `t_chunk`, join
`run.py e32test`.

**4.2 The file server compiles.** `efsrv.dll`, 17,000 lines, and `efile.exe`, 45,000 lines with the
loader inside.
Check: as for 3.11 to 3.15. The 64-bit check (`lp64.py`) covers them too.

**4.3 The file server starts.** It is the first process of the ROM. It steps through the ROM's
folders by 4, which must be 8 (ADR 0033).
Check: another program connects and lists `z:\sys\bin`. This is the first message between two
processes (ADR 0029).

**4.4 Messages between processes.** Symbian's tests of sessions, message queues and copying
another program's memory, with two processes.
Check: `t_messge` and its relatives, `t_mqueue`, `t_property`, `t_condvar`.

## Stage B — The loader

**4.5 Programs from the ROM.** `RProcess::Create` and `RLibrary::Load` for files in the ROM.
Check: our own runner, `kerneltest/programs.cpp`, is no longer needed for tests: a program starts
them, and `RTest` finds its console or goes on without.

**4.5b Leaves as C++ exceptions (decide).** After a leave, a variable that the trapped code changed
may have its old value (ADR 0037). Symbian's `CServer2` loses a session that way. Do what Symbian
does on ARM: a leave is a C++ exception, in user programs only.
Check: `t_svr5` and `t_leave`, and every test again.

**4.6 E32Image64 (decide).** The header with 64-bit fields and an architecture field, and
`elf2e32.py`, which makes such a file from Clang's ELF file (ADR 0003, ADR 0022).
Check: a round trip in Python, and the structures compared with C++ as in `romformat.py`.

**4.7 Programs from a file.** The loader reads an E32Image64, places it and corrects its
addresses.
Check: a program that is not in the ROM format runs, with its own DLL.

**4.8 The loader's tests.** Symbian's own, `kerneltest/e32test/dll`, as far as they apply.
Check: they pass, in release and debug.

## Stage C — A disk

**4.9 Drivers for storage.** Symbian's general one, `elocd.ldd`, and its RAM disk, `medint.pdd`.
Check: a RAM disk can be formatted, written and read. It needs the FAT file system, `efat32.fsy`.

**4.10 The FAT file system in 64-bit.** 21,000 lines.
Check: Symbian's tests in `kerneltest/f32test` that need one drive.

**4.11 QEMU's virtual disk (decide).** A media driver for virtio-blk. Sources: the virtio 1.2
specification and the device tree (`research/qemu-virt.md`).
Check: a file written before a restart is there after it. The PC can read the disk's image.

**4.12 The disk of the build.** `mkdisk.py` makes a FAT image with files in it, without help from
Windows.
Check: Symbian's file server and the PC both read it.

## Stage D — Screen and keyboard

**4.13 A screen (decide).** A display driver for the simplest device that QEMU has: `ramfb`, one
picture in memory. Sources: QEMU's `docs/specs`. The same driver must serve Phase 5: 720x1600
(360x800 at 2x).
Check: a picture taken by QEMU shows what a program drew.

**4.14 A keyboard.** A driver for virtio-keyboard, and Symbian's key table, `ekdata.dll`.
Check: keys sent by QEMU arrive as Symbian's events.

**4.15 The text window server.** `ewsrv.exe`, `econs.dll` and `ektran.dll`, 6,300 lines.
Check: `RTest` prints in a window, and QEMU's picture shows the text.

**4.16 The mouse or a finger.** virtio-tablet, as Symbian's pen events. Phase 5 needs it.
Check: positions sent by QEMU arrive.

## Stage E — The gate

**4.17 The start-up.** `e32strt.exe` and the domain manager: drives, file systems and the
language settings, then the first program.
Check: `C:` is the disk and `Z:` the ROM, and `t_lex` needs no help any more.

**4.18 The shell.** `eshell.exe`.
Check: it starts on the screen and prints its prompt.

**4.19 You type a command.** `dir` lists a folder.
Check: `run.py shell` types it through QEMU and reads the answer, release and debug. Omar can type
in QEMU's own window.

**4.20 Gate review.** In `PROGRESS.md`, with the task list of Phase 5.

---

## Left for later

| What | When | Why |
| --- | --- | --- |
| Demand paging | When a small phone needs it | QEMU has enough memory |
| Paging files, compressed programs | When the disk is full | The loader can read them plain |
| Leaves by C++ exceptions | Before Phase 5 | ADR 0037 |
| Language DLLs | Phase 5 | Default texts are enough |
| USB, MMC, sound | Phase 5 to 7 | Nothing needs them yet |
| More than one core | Phase 7 | ADR 0011 |
