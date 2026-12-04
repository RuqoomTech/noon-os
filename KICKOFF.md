# Noon OS — Claude Code Prompts for Phase 0

How to use this file:

1. Finish `SETUP.md` first (WSL2, Docker, Claude Code, the empty repo).
2. Copy this starter kit's files into the repo root and start Claude Code there.
3. Paste **Prompt 0** once. Then paste one task prompt per session, in order.
4. After each task: review the diff, run the check yourself, then move on.
   Use `/clear` between tasks so each one starts clean; `CLAUDE.md` and
   `docs/PROGRESS.md` carry the context forward.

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
- REUSE-compliant licensing: LICENSES/Apache-2.0.txt and LICENSES/EPL-2.0.txt
  (use `reuse download`), plus REUSE.toml so symbian/** is EPL-2.0 and everything
  else is Apache-2.0 by default.
- Root README.md based on the starter README: logo from assets/logo/, one-paragraph
  description, status line, "not affiliated with Nokia or the Symbian Foundation".
- .gitignore (build outputs, firmware files, *.img, *.tar, *.md5, *.lz4),
  .gitattributes (LF line endings; binary assets marked binary).
- .editorconfig.
- A CI workflow .github/workflows/lint.yml that runs `reuse lint` on push and PR.

Check: `reuse lint` passes locally. Show the tree (depth 2) and the lint output.
Then update docs/PROGRESS.md and commit.
```

---

## Task 0.2 — Build environment

```
Phase 0, task 0.2: build environment. Follow CLAUDE.md.

Goal: a reproducible Docker build environment that runs under WSL2.

Deliver:
- docker/Dockerfile: Ubuntu 24.04 base with clang, lld, llvm (incl. llvm-objcopy),
  clang-tidy, ninja-build, python3, python3-venv, qemu-system-arm (aarch64),
  device-tree-compiler, git, git-lfs, lz4, xxd, file. Pin the LLVM major version.
- scripts/dev.sh: builds the image if needed and opens a shell in it with the repo
  mounted at /work.
- scripts/env-check.sh: prints versions of every tool above and fails loudly if one
  is missing. Runs inside the container.
- scripts/mk-casefold-volume.sh: creates an ext4 image with case folding
  (`mkfs.ext4 -O casefold`), mounts it, and marks a directory case-insensitive
  (`chattr +F`). First check whether the running WSL2 kernel supports casefolding;
  if it does not, explain clearly and stop. Do not run anything with sudo yourself:
  print the commands for me to run.
- A "Build environment" section in docs/PROGRESS.md.

Check: run scripts/dev.sh then scripts/env-check.sh and show the output.
Update docs/PROGRESS.md, record the LLVM version choice as an ADR, commit.
```

---

## Task 0.3 — Import the kernel source and audit it

```
Phase 0, task 0.3: import the Symbian kernel and audit it. Follow CLAUDE.md.

Goal: get the EKA2 kernel package into symbian/ with provenance, and measure
what the 64-bit port is up against.

Deliver:
- symbian/kernelhwsrv/ imported from https://github.com/SymbianSource/oss.FCL.sf.os.kernelhwsrv
  (tell me the download size first and wait for my OK if it is over 1 GB).
  Record repo URL and commit hash in symbian/kernelhwsrv/UPSTREAM.md.
- noon/tools/audit/audit.py (Python 3, no external deps) that reports:
  * counts of .mmp, bld.inf, .cpp, .h, .s/.cia files;
  * every #include that does not resolve case-sensitively but does case-insensitively;
  * every #include that does not resolve at all (missing headers, by package);
  * occurrences of __NAKED__, asm blocks and other RVCT-only syntax;
  * occurrences of TLinAddr / TPhysAddr / casts between pointers and TInt/TUint32.
- docs/research/kernelhwsrv-audit.md with the numbers and the top 20 problem files.

Check: run the audit and show the summary. Update docs/PROGRESS.md, commit.
Do not modify any file under symbian/ in this task.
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

I will place the stock firmware's boot.img (extracted from the AP tar, lz4 decompressed)
at ~/noon-private/stock/boot.img. Never copy it into the repo.

Deliver:
- noon/tools/bootimg/inspect.py: parses an Android boot image (header v0-v4),
  prints header version, page size, kernel/ramdisk/second/dtb sizes and load
  addresses, cmdline and OS version. No external deps.
- noon/tools/bootimg/pack.py: builds a boot.img from a raw kernel binary using
  the same header version, page size and addresses as a reference image.
- Extract the DTB (from the dtb section or appended to the kernel) and decompile it
  with dtc to ~/noon-private/stock/ (not the repo).
- docs/hardware/a21s-boot.md: header facts, memory nodes, reserved-memory regions,
  and the display/framebuffer node with its address and size, quoting the DTB path
  of each fact. List anything still unknown as open questions.
- docs/hardware/a21s-flashing.md: step-by-step, for me to do by hand: back up stock
  firmware, unlock bootloader, what vbmeta handling the A21s needs to accept a custom
  boot image (check the LineageOS a21s install guide and cite it), how to pack a
  boot.img into a tar for Odin, and how to restore stock.

Check: inspect.py output on the stock image; pack.py round-trips the stock kernel
into an image whose header matches. Update docs/PROGRESS.md, commit.
```

---

## Task 0.6 — Exception-level test stub

```
Phase 0, task 0.6: the CurrentEL test. Follow CLAUDE.md. Never flash anything.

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
Update docs/PROGRESS.md, commit. I will flash it myself and report the color.
```

---

## Task 0.7 — Driver sizing from Samsung's kernel source

```
Phase 0, task 0.7: size the hard drivers. Follow CLAUDE.md.

I will download Samsung's kernel source for SM-A217F from opensource.samsung.com and
unpack it at ~/noon-private/samsung-kernel/. Never copy it into the repo.

Deliver docs/hardware/driver-sizing.md covering audio (Exynos 850 ABOX and the codec),
power management / charger / fuel gauge, touchscreen, display (DECON/DSIM and panel),
eMMC and USB device mode. For each: source files involved, lines of code, which
mainline Linux drivers exist for the same block (cite paths), firmware blobs required,
and a size estimate (S/M/L/XL) with one line of reasoning.

Check: every file path cited exists. Update docs/PROGRESS.md, commit.
```

---

## Task 0.8 — Phase 0 wrap-up and first devlog

```
Phase 0, task 0.8: close Phase 0. Follow CLAUDE.md.

Deliver:
- docs/devlog/0001-hello-noon-os.md: first devlog post (600-900 words): what Noon OS
  is, why Symbian, the plan, what Phase 0 found (audit numbers, exception level,
  driver sizing). Plain, direct tone. No emojis.
- docs/devlog/0001-x-thread.md: a 4-6 post X thread drafted from the devlog.
- Phase 0 gate review in docs/PROGRESS.md: is "source audited, exception level known"
  met? List anything that changes the plan for Phase 1.

Check: I review both drafts. Update docs/PROGRESS.md, commit.
```
