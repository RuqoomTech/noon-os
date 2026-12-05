<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS — Claude Code Prompts for Phase 0

How to use this file:

1. Finish `SETUP.md` first (Windows long paths, private folder, phone prep).
2. Open `D:\Work\NoonOs` in Claude Code. The repo is already initialized.
3. Paste **Prompt 0** once. Then paste one task prompt at a time, in order.
4. After each task: review the diff, run the check yourself, then move on.
   `CLAUDE.md` and `docs/PROGRESS.md` carry the context forward between sessions.

---

## Prompt 0 — Orientation (paste once)

```
Read CLAUDE.md, docs/PROGRESS.md and docs/decisions/0001-foundational-decisions.md.

Then reply with:
1. A five-line summary of Noon OS in your own words.
2. The Phase 0 task list from docs/PROGRESS.md, in order.
3. Anything in these files that is unclear or contradicts itself.

Do not create or change any files yet.
```

---

## Task 0.1 — Repo foundation

```
Phase 0, task 0.1: repo foundation. Follow CLAUDE.md, including "Plan, then build".

Goal: turn this repo into the clean Noon OS monorepo skeleton.

Deliver:
- The directory layout from CLAUDE.md, with a short README.md in each top-level
  directory explaining what goes there.
- REUSE-compliant licensing: LICENSES/Apache-2.0.txt (use `reuse download`) and
  REUSE.toml so everything outside symbian/ is Apache-2.0 by default. The EPL text is
  added in task 0.3, once the real upstream headers show which EPL version it is.
- SPDX headers (or REUSE.toml coverage) for every existing starter file, including
  assets/logo/ (see the open question on the assets license in PROGRESS.md).
- Root README.md based on the starter README: logo from assets/logo/, one-paragraph
  description, status line, "not affiliated with Nokia or the Symbian Foundation".
- .gitignore (build outputs, firmware files, *.img, *.tar, *.md5, *.lz4).
- .gitattributes: `* text=auto eol=lf`, so Git for Windows' autocrlf does not turn
  sources into CRLF; binary assets marked binary. Renormalize the existing files.
- .editorconfig.
- CONTRIBUTING.md: the repo is public to read, outside pull requests are not accepted
  yet (ADR 0003); issues are welcome.
- A CI workflow .github/workflows/lint.yml that runs `reuse lint` on push and PR.

Check: `reuse lint` passes locally and `git ls-files --eol` shows LF in the index.
Show the tree (depth 2) and the lint output. Update docs/PROGRESS.md and commit.
Then I create the empty RuqoomTech/noon-os repo and we push.
```

---

## Task 0.2 — Build environment

```
Phase 0, task 0.2: build environment. Follow CLAUDE.md.

Goal: a pinned, native Windows build environment, checked the same way on Windows
and Linux CI (ADR 0002).

Deliver:
- A short comparison of winget, Scoop and MSYS2 for: clang, lld, llvm-objcopy,
  clang-tidy, ninja, python 3.11+, qemu-system-aarch64, dtc, lz4, reuse, adb.
  For each: available, can the version be pinned, does it put one clean copy on PATH.
  Note what is already installed (SETUP.md has the state on 2026-12-04). Recommend
  one and wait for my OK.
- tools.toml at the repo root: the pinned version of every tool above.
- scripts/env-check.py (stdlib only, uses tomllib): prints the found version of every
  tool, compares it with tools.toml, and fails loudly on a missing or wrong tool.
  Works on Windows and Linux.
- scripts/setup-windows.ps1: prints (does not run) the install commands for the chosen
  package manager.
- .github/workflows/build.yml: installs the pinned tools and runs env-check.py on
  windows-latest and ubuntu-latest.
- A "Build environment" section in docs/PROGRESS.md.

Check: run `py -3 scripts/env-check.py` locally and show the output; show the
workflow file. Update docs/PROGRESS.md, record the package manager and LLVM version
choice as an ADR, commit.
```

---

## Task 0.3a — Import the kernel source (done, ADR 0006)

```
Phase 0, task 0.3a: import kernelhwsrv. Follow CLAUDE.md.

Deliver:
- symbian/kernelhwsrv/ imported byte-for-byte from
  https://github.com/SymbianSource/oss.FCL.sf.os.kernelhwsrv (master), with
  symbian/kernelhwsrv/UPSTREAM.md.
- EPL-1.0 in LICENSES/ and REUSE.toml; third-party upstream files labelled.

Check: every blob hash matches upstream; reuse lint passes.
```

---

## Task 0.3b — Audit the kernel source

```
Phase 0, task 0.3b: audit kernelhwsrv. Follow CLAUDE.md.

Goal: measure what the 64-bit port is up against.

Deliver:
- noon/tools/audit/audit.py (Python 3, no external deps) that reports:
  * counts of .mmp, bld.inf, .cpp, .h, .s/.cia files;
  * every #include that does not resolve case-sensitively but does case-insensitively
    (these build on Windows but fail on the Linux CI runner);
  * every #include that does not resolve at all (missing headers, by package);
  * occurrences of __NAKED__, asm blocks and other RVCT-only syntax;
  * occurrences of TLinAddr / TPhysAddr / casts between pointers and TInt/TUint32;
  * files whose license header is missing or is not EPL-1.0 (list only).
- docs/research/kernelhwsrv-audit.md with the numbers and the top 20 problem files.

Check: run the audit and show the summary. Update docs/PROGRESS.md, commit.
Do not modify any file under symbian/ in this task.
```

---

## Task 0.3c — Platform inventory

Split in four parts, because the fetch needs Omar's OK in between and the rest is too big
for one sitting:
- **0.3c-1 (done):** repo list, build-file index, `deps.py`, dependency walk and fetch
  size (part 1 of `docs/research/platform-inventory.md`).
- **0.3c-2 (done):** fetch the needed packages, fix how the walk reads build files,
  rerun it with headers followed in every package, and write part 2: per-package status,
  missing libraries, and a replacement plan for each gap (stubs for dropped features).
- **0.3c-3a (done):** part 3a of the inventory: the ECom plugins and DLLs Avkon loads at
  run time, fonts, codecs, skins, icons and the tools that build them (`assets.py`).
- **0.3c-3b (done):** part 3b: Arabic support (bidi, shaping, fonts with
  `fontcheck.py`, input methods, including the missing FEP) and the verdict (ADR 0007).
  Closes 0.3c.

```
Phase 0, task 0.3c: platform inventory. Follow CLAUDE.md.

Goal: find out, before any UI work, whether everything Avkon needs exists as source.
Parts of Symbian^3 were never released as source (ADR 0003).

Deliver:
- A list of the SymbianSource GitHub repos (use `gh api`), with size, last commit and
  a one-line description of each package.
- noon/tools/audit/deps.py (Python 3, stdlib only): starting from the Avkon package,
  follows LIBRARY lines in .mmp files and #include paths to find every package Avkon
  needs, directly or indirectly. Maps each library and header to the package that
  provides it.
- Fetch only the repos the dependency walk needs, shallow, into
  D:\Work\noon-private\upstream\ (not the repo). Tell me the total size first and
  wait for my OK if it is over 1 GB.
- docs/research/platform-inventory.md:
  * every package in Avkon's dependency chain, marked: source present,
    binary-only / stub, or missing;
  * for each missing or binary-only part: what needs it, and a replacement plan;
  * fonts: which fonts Symbian^3 expected, which are absent, and the Noto replacement
    (Noto Sans, Noto Kufi Arabic, Noto Naskh Arabic) for each;
  * codecs, themes, icons and other artwork that are absent;
  * Arabic support in the source: bidi, shaping, input methods; what exists and what
    is missing;
  * a short verdict: can Avkon be built from released source plus replacements?

Check: deps.py runs and its summary matches the inventory doc; every package claim
cites a repo URL and path. Update docs/PROGRESS.md, commit.
Do not import packages into symbian/ in this task.
```

---

## Task 0.4 — Syborg baseport and SymOS research

```
Phase 0, task 0.4: reference material. Follow CLAUDE.md.

Goal: find the best existing references before writing our own baseport.

Deliver:
- docs/research/syborg.md: where the Syborg (Symbian QEMU) baseport source lives,
  which files implement bootstrap, interrupts, timer and framebuffer, and how they
  map to the template BSP in symbian/kernelhwsrv/bsptemplate.
- docs/research/symos.md: what SymOS (dev.to write-up "SymOS", GitHub org
  symos-project) actually is. Answer: does it run EKA2 in AArch64 or AArch32? Is the
  source public and under what license? Which parts could Noon OS reuse? If you cannot
  verify something, say so plainly; do not guess.
- A recommendation at the end of each file: use it, study it, or ignore it.

Check: both files cite every source by URL. Update docs/PROGRESS.md, commit.
```

---

## Task 0.5 — Stock boot.img analysis

```
Phase 0, task 0.5: analyze the stock A21s boot image. Follow CLAUDE.md.

I will place the stock firmware in D:\Work\noon-private\stock\. Extract boot.img from
the AP tar (lz4 decompressed) to D:\Work\noon-private\stock\boot.img. Never copy
firmware into the repo.

Deliver:
- noon/tools/bootimg/inspect.py: parses an Android boot image (header v0-v4),
  prints header version, page size, kernel/ramdisk/second/dtb sizes and load
  addresses, cmdline and OS version. No external deps.
- Find out what the Samsung bootloader expects at the start of the kernel: does the
  stock kernel carry a Linux arm64 Image header (magic, text_offset, image_size)?
  Record the stock values; our kernel and the 0.6 stub must match what is required.
- noon/tools/bootimg/pack.py: builds a boot.img from a raw kernel binary using
  the same header version, page size and addresses as a reference image.
- Extract the DTB (from the dtb section or appended to the kernel) and decompile it
  with dtc to D:\Work\noon-private\stock\ (not the repo).
- docs/hardware/a21s-boot.md: header facts, memory nodes, reserved-memory regions,
  and the display/framebuffer node with its address and size, quoting the DTB path
  of each fact. List anything still unknown as open questions.
- docs/hardware/a21s-flashing.md, step by step:
  * check the firmware version and anti-rollback revision on the phone, and confirm
    the stock firmware in D:\Work\noon-private\stock\ matches;
  * unlock the bootloader (I do this by hand; it wipes the phone);
  * back up the EFS/IMEI partition to D:\Work\noon-private\backup\ and verify the copy;
  * what vbmeta handling the A21s needs to accept a custom boot image (check the
    LineageOS a21s install guide and cite it);
  * how to pack a boot.img into a tar for Odin, and the Heimdall equivalent;
  * how to restore stock.
- A recommendation: Heimdall or Odin as the tool Claude drives for flashing, with
  reasons. Record the choice as an ADR.

Check: inspect.py output on the stock image; pack.py round-trips the stock kernel
into an image whose header matches. Update docs/PROGRESS.md, commit.
```

---

## Task 0.6 — Exception-level test stub

```
Phase 0, task 0.6: the CurrentEL test. Follow CLAUDE.md, including hard rule 3:
no flash without my OK for that flash and the three preconditions.

Goal: one flash tells us the exception level our kernel gets on the A21s.

Deliver:
- noon/baseport/a21s/elstub/: a freestanding AArch64 program (GNU-syntax .S plus a
  linker script) that:
  * reads CurrentEL;
  * fills the framebuffer found in task 0.5 with one solid color per level
    (EL1 = blue, EL2 = green, EL3 = red, anything else = white);
  * then loops forever with interrupts masked.
- A QEMU variant of the same logic (qemu-system-aarch64 -M virt, start at EL1 and at
  EL2 with virtualization=on) that prints the level on the PL011 UART, to prove the
  logic before the phone.
- Ninja or a small Python build script producing elstub-qemu.elf and
  elstub-a21s.img (via pack.py) plus an Odin-ready tar.
- docs/hardware/a21s-elstub.md: what each color means, exact flashing steps for me,
  and how to restore the stock boot image afterwards.

Check: both QEMU runs print the expected level. Show the build output and image sizes.
Update docs/PROGRESS.md, commit. Then ask me to OK the flash (with the restore steps
in the request); we flash it and I report the color.
```

---

## Task 0.7 — Driver sizing from Samsung's kernel source

```
Phase 0, task 0.7: size the hard drivers. Follow CLAUDE.md.

I will download Samsung's kernel source for SM-A217F from opensource.samsung.com and
unpack it at D:\Work\noon-private\samsung-kernel\. Never copy it into the repo.

The Samsung source is GPL-2.0 and reference only (CLAUDE.md rule 4): cite facts by
file and line, never copy or translate code.

Deliver docs/hardware/driver-sizing.md covering audio (Exynos 850 ABOX and the codec),
power management / charger / fuel gauge, thermal, touchscreen, display (DECON/DSIM and
panel), eMMC and USB device mode. For each: source files involved, lines of code, which
mainline Linux drivers exist for the same block (cite paths), and a size estimate
(S/M/L/XL) with one line of reasoning.

Firmware (Noon OS writes its own, ADR 0003). For each block also record:
- does the host load firmware into it, or does it keep firmware in its own flash/ROM;
- what processor runs that firmware and whether any documentation exists;
- what works without it, and a size estimate for writing our own.

Also answer: what keeps the phone safe from overheating and overcharging before Noon OS
has its own thermal and charger drivers? Cite the source for each claim.

Check: every file path cited exists. Update docs/PROGRESS.md, commit.
```

---

## Task 0.8 — Phase 0 wrap-up and first devlog

```
Phase 0, task 0.8: close Phase 0. Follow CLAUDE.md.

Deliver:
- docs/devlog/0001-hello-noon-os.md: first devlog post (600-900 words): what Noon OS
  is, why Symbian, the plan, what Phase 0 found (audit numbers, exception level,
  driver sizing, platform inventory). Plain, direct tone. No emojis.
- docs/devlog/0001-x-thread.md: a 4-6 post X thread drafted from the devlog.
- GitHub Pages setup for docs/ (ADR 0002): the minimal config and the repo setting
  I need to turn on.
- Phase 0 gate review in docs/PROGRESS.md: is "kernel audited, platform inventory
  done, exception level known" met? List anything that changes the plan for Phase 1,
  including what the inventory means for the emulator phases (3, 5, 7).

Check: I review both drafts. Update docs/PROGRESS.md, commit.
```
