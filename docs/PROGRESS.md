<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS — Progress

Current phase: **0 — Setup and audit**
Gate: kernel audited, platform inventory done, exception level known.

## Phase 0 tasks

| # | Task | Status | Notes |
| --- | --- | --- | --- |
| 0.1 | Repo foundation (layout, REUSE licensing, README, CONTRIBUTING, lint CI) | Done | Public at github.com/RuqoomTech/noon-os |
| 0.2 | Build environment (native Windows toolchain, env check, Windows + Linux CI) | Done | ADR 0005; LLVM 23.1 |
| 0.3a | Import kernelhwsrv | Done | ADR 0006; master 0c32086, byte-for-byte, EPL-1.0 |
| 0.3b | Audit kernelhwsrv (audit.py + report) | Done | docs/research/kernelhwsrv-audit.md; CI keeps it current |
| 0.3c-1 | Platform inventory, part 1: repo list, dependency walk, fetch size | Done | docs/research/platform-inventory.md; 38 packages, 2.70 GB |
| 0.3c-2 | Platform inventory, part 2: fetch, per-package status, replacements | Done | 43 packages fetched; 4 core gaps, 9 stubs for dropped features |
| 0.3c-3a | Platform inventory, part 3a: run-time plugins, fonts, codecs, artwork | Done | assets.py; gaps: FEP, font files, `svgtbinencode` |
| 0.3c-3b | Platform inventory, part 3b: Arabic support and the verdict | Done | ADR 0007; closes 0.3c |
| 0.4 | Syborg baseport and SymOS research | Not started | |
| 0.5 | Stock boot.img analysis, flashing and backup guide | Not started | Needs stock firmware; checks the arm64 Image header |
| 0.6 | CurrentEL test stub (QEMU virt + A21s image) | Not started | Needs unlocked bootloader and EFS backup; flash with Omar's OK |
| 0.7 | Driver, firmware and thermal sizing from Samsung kernel source | Not started | Needs Samsung source; reference only |
| 0.8 | Phase 0 wrap-up and first devlog | Not started | |

## Log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2026-12-06 — Task 0.3c-3b, platform inventory part 3b. Closes task 0.3c.
  - Added `noon/tools/audit/fontcheck.py` and `test_fontcheck.py`. The tool reads a
    font's `cmap` and checks it against the Arabic presentation forms GDI's shaping
    uses (read from GDI's own table).
  - `assets.py` gained a language-support section: locale DLLs, keymaps, translations,
    Arab region DLLs and mirrored layouts. Tests: 48 (was 43).
  - Fetched 12 Noto font files (4 MB, OFL) into `D:\Work\noon-private\fonts\`, pinned
    to commit `1849072f` of `notofonts/notofonts.github.io` (Omar's OK).
  - Findings:
    - GDI shapes Arabic itself with presentation forms (ICU is used only for Indic).
      Every Noto Arabic face maps all 174 forms it needs.
    - Bidi, mirrored layouts and the Arabic locale and collation are released.
    - Missing: Arabic UI text, region DLLs other than the UAE's, the FEP, and every
      on-screen keyboard.
  - Verdict (ADR 0007): Avkon is built from released source plus ten bounded
    replacements. The largest is a Noon OS FEP and an Arabic/English keyboard
    (Phase 7).
  - Font roles: Noto Sans linked with Noto Naskh Arabic UI for every Avkon text role.
    Its 1.36 em line height fits Latin-sized panes; Kufi is for display. CLAUDE.md
    notes this.
  - Check: unit tests pass; the four generated inventory sections pass `--check`; the
    kernelhwsrv audit `--check` passes; `reuse lint` passes.
  - Next: task 0.4 when Omar names it. The Phase 0 gate still needs the exception level
    (task 0.6).

- 2026-12-06 — Task 0.3c-3a, platform inventory part 3a. Task 0.3c-3 is split in two;
  0.3c-3b takes Arabic support and the verdict.
  - Added `noon/tools/audit/assets.py` and `test_assets.py`.
    - The tool finds what Avkon loads at run time. It resolves the interface UID of each
      ECom call in the reached sources and matches it with the registration files that
      implement it. It also covers DLLs loaded by name, fonts, images and the artwork
      tools.
    - `audit.py` now records each `.mmp`'s `START RESOURCE` files.
    - `deps.py` keeps its loaded index in the walk, and a report section ends at any
      tool's generated heading.
    - Tests: 43 (was 31).
  - Findings:
    - Avkon's run-time plugins are released except the front-end processor: only
      Nokia's stub FEP is there, and no prediction engine.
    - Image codecs are complete. Audio has formats, codecs and controllers, but no
      hardware device; that is a sound driver plus a small PCM device in Phase 8.
    - None of the Nokia font files is released. Noto goes under the Series 60 family
      names through linked typefaces.
    - Skins and icons are released as SVG, with the skin compiler. `svgtbinencode` is
      released only as prebuilt binaries; Phase 1 replaces it.
  - Check: unit tests pass; the three generated sections pass `--check`; the kernelhwsrv
    audit `--check` passes; `reuse lint` passes.
  - Next: task 0.3c-3b.

- 2026-12-05 — Task 0.3c-2, platform inventory part 2. Task 0.3c is now split in three;
  0.3c-3 takes fonts, artwork, Arabic and the verdict.
  - Fetched the 43 packages the core walk needs (Omar's OK: 2.70 GB, then 172 MB). The
    private mirror is 3.67 GB; every checkout is clean.
  - `audit.py` reads build files the way Raptor does: `.mmh` paths relative to the
    `.mmh`, `bld.inf` `#define` macros and `|` exports, backslash-continued lines, every
    `TARGET`, and (for `deps.py` only) `#if` branches evaluated for a device build.
    Unfound headers in the core walk fell from 1,192 to 398, each with a likely cause.
    The kernelhwsrv audit moved by two includes (819 to 821 unresolved).
  - `deps.py` adds package status, evidence for missing libraries, header causes, GitHub
    links at the indexed commit, `--stub` and `--check`. Tests: 31 (was 22).
  - Findings: 43 packages, 2.87 GB; 32 complete, 3 with an absent source file that does
    not matter, 8 needed only for headers. 17 libraries are built by nothing. Four are on
    Avkon's own path: `lockclient` (Qt code, rewrite), `hbcore` and `hbwidgets` (one
    Orbit dialog each, replace with Avkon notes), `instrumentationhandler` (test hook,
    compile out). Stubbing nine libraries of dropped features cuts the walk to 35
    packages, 21 with code to build.
  - Check: unit tests pass; both generated sections pass `deps.py --check`;
    kernelhwsrv audit `--check` passes; `reuse lint` passes.
  - Next: task 0.3c-3.

- 2026-12-04 — Task 0.3c-1, platform inventory part 1. Task 0.3c is split into 0.3c-1
  and 0.3c-2, because the fetch needs Omar's OK in between.
  - Added:
    - `scripts/fetch-upstream.py` (`list`, `index`, `fetch`; private mirror in
      `D:\Work\noon-private\upstream\`);
    - `noon/tools/audit/deps.py` and `test_deps.py` (8 tests);
    - `docs/research/symbiansource-repos.md` (all 216 repos);
    - part 1 of `docs/research/platform-inventory.md`.
  - `audit.py` now uses the real build macros from `platform_paths.hrh`
    (`os.deviceplatformrelease` @ `b7c8389`). They confirm every 0.3b assumption, and no
    kernelhwsrv number changed. It also parses `TARGET`, `LIBRARY`, `PRJ_MMPFILES` and
    generated `.rsg`/`.mbg` headers.
  - Findings:
    - The core Avkon walk reaches 38 packages, 2.70 GB checked out.
    - 18 libraries have no `.mmp` that builds them: Orbit (`hbcore`, `hbwidgets`, built
      by qmake), Phonebook, `lockclient`, DRM helpers.
    - Six `mw` repos are empty at HEAD.
  - Check: 22 unit tests pass; the index covers 150 repos with none failed; both walks
    run.
  - Next: task 0.3c-2, after Omar's OK for the 2.70 GB fetch.

- 2026-12-04 — Task 0.3b, kernelhwsrv audit. Added `noon/tools/audit/audit.py`
  (stdlib only), its tests (`test_audit.py`, 14 tests), and
  `docs/research/kernelhwsrv-audit.md`.
  - How it works: the tool rebuilds the virtual `epoc32/include` tree from 654 bld.inf
    exports and resolves includes through each of the 1,290 `.mmp` files. Letter case
    is checked against real directory listings.
  - Findings:
    - `kernel/eka` has ~23,000 ARM32 `asm` statements and 2,786 naked functions. Most
      user-side ones have C++ fallbacks behind `__MINIMUM_MACHINE_CODE__`. The
      nanokernel, vectors, exec dispatch and MMU code do not.
    - Pointer-sized types are `TUint32` (`e32def.h:589`).
    - The emulator has 2,759 MSVC `_asm` statements.
    - All 162 case-only and 17 backslash includes are in `kerneltest/`; `kernel/eka`
      has none.
  - Check: audit runs (summary in the report); unit tests pass. The build workflow now
    runs the tests and `audit.py --check` on both runners, so the report cannot go
    stale.
  - Next: task 0.3c, the platform inventory.

- 2026-12-04 — Task 0.3a, kernelhwsrv import. `symbian/kernelhwsrv/` from
  SymbianSource oss.FCL.sf.os.kernelhwsrv `master` @ `0c32086` (2010-11-02): 5982
  files, 82 MB, mostly CRLF, stored byte-for-byte. License confirmed EPL-1.0. Upstream
  third-party files (ARM RVCT runtime zips, Microsoft devcon.exe, Thesycon tusbwin.sys,
  ARM EABI specimen code) kept as-is and labelled in REUSE.toml. Task 0.3 split into
  0.3a/0.3b/0.3c. Check: all 5982 blob hashes match upstream; `reuse lint` compliant
  (6014 files). Next: task 0.3b, the audit.
- 2026-12-04 — Task 0.2, build environment. Added `tools.toml` (pinned tools),
  `scripts/env-check.py` (checks each pin, reports where every tool came from and any
  extra copies on PATH, then builds a tiny AArch64 program with the kernel's flags),
  `scripts/setup-windows.ps1` (prints install commands), `scripts/requirements.txt`
  and `.github/workflows/build.yml` (windows-2025 and ubuntu-24.04). ADR 0005: winget
  first, MSYS2 only for QEMU/dtc/lz4 by full path, LLVM 23.1. The first two CI runs
  found three real issues, all fixed: LLVM 23 ld.lld rejects `-Ttext` below its image
  base (now a linker script), the Windows MSI has no `llvm-readelf.exe` (now
  `llvm-readobj`), and the header check expected the wrong text. Drive C: was full
  (0.22 GB), so LLVM on the dev PC is unpacked to `D:\Work\noon-tools\llvm`.
  Check: env-check passes locally (12 tools + smoke build) and on both CI runners
  (build run 47399090204, lint run 47399090008). Next: task 0.3.
- 2026-12-04 — Task 0.1, repo foundation. Added the top-level layout with READMEs,
  LICENSES/Apache-2.0.txt, REUSE.toml, SPDX headers on every file, .gitattributes (LF
  in the repo), .gitignore, .editorconfig, CONTRIBUTING.md, TRADEMARKS.md, a new
  README and a `reuse lint` CI workflow (actions pinned to commit hashes). ADR 0004:
  copyright "2026 RuqoomTech", assets under Apache-2.0, name and logo as trademarks.
  Check: `reuse lint` compliant (24/24 files), `git ls-files --eol` all `i/lf`.
  `reuse` 6.3.0 runs from a git-ignored `.venv` until task 0.2.
  Pushed to https://github.com/RuqoomTech/noon-os (public); the `lint` workflow passed
  on the first push (run 47390998769). Next: task 0.2.
- 2026-12-04 — Second design discussion. ADR 0003 records: kernel work plus a 64-bit
  Windows emulator in one combined phase list (phases 0-9), E32Image64, 360x800 layout
  at 2x, Noto fonts, Samsung GPL source reference only, our own firmware, one phone,
  no outside PRs yet, tasks sized for under 5 hours a week. Task 0.3b (now 0.3c) added.
  CLAUDE.md and KICKOFF.md updated. Next: task 0.1.
- 2026-12-04 — Orientation review and design discussion. Repo initialized with git
  (branch `main`). ADR 0002 records: native Windows host, phone access with an OK per
  flash, 32-bit apps after 1.0 with design hooks from Phase 2, QEMU `virt`, upstream
  EPL version kept, push after 0.1, devlog on GitHub Pages. CLAUDE.md, SETUP.md and
  KICKOFF.md updated to match. Next: task 0.1.
- 2026-11-20 — Starter kit added. Next: task 0.1.

## Open questions

- Which open-source Symbian apps to port first as proof.
- An earlier public milestone before 1.0, for example "Noon OS 0.1 = Avkon on the
  emulator" (end of phase 7).
- Formal trademark search for "Noon OS" before any commercial use.
- Does the Exynos 850 CPU core support AArch32 at EL0? Needed for the post-1.0
  32-bit layer. Cite Arm's technical reference manual.
- Flash tool Claude drives on Windows: Heimdall or Odin. Decide in task 0.5.
- Anti-rollback revision of the firmware on Omar's phone.
- Does a Samsung USB-UART jig give a serial console on the A21s?
- Which hardware blocks need host-loaded firmware, and is writing our own practical for
  each? Answer in task 0.7.
- What protects the phone from overheating and overcharging before our own thermal and
  charger drivers exist? Answer in task 0.7.
- Emulator ABI on Windows x64 (MSVC or MinGW). Decide in Phase 1. The old emulator
  has 2,759 MSVC `_asm` statements, and 64-bit MSVC has no inline assembler (audit,
  finding 3).
- AArch64 nanokernel: start from `nkern` (single core) or `nkernsmp`? Phase 9 needs SMP
  on the phone. Decide in Phase 2.
- Does A21s RAM sit above 4 GB physical, so `TPhysAddr` must be 64-bit? Answer in task
  0.7 from the device tree.
- Which Arab countries' region DLLs (date, time and currency formats) does 1.0 ship?
  Only the UAE's is released (ADR 0007).
- Does Avkon's icon server accept plain SVG in `.mif` files, or only binary SVG-T? This
  decides whether Phase 1 writes an `svgtbinencode` replacement (its source was never
  released; the format's decoder is, in `mw.svgt`).
- Which product feature flags (`RD_*`, `__*_FEATURE`) does Noon OS 1.0 turn on? The walk
  keeps both branches of each; Phase 5 needs one product variant `.hrh`.
- Bootloader is still locked (2026-12-04). Omar unlocks it before task 0.6.
- Drive C: on the dev PC is nearly full. Free space before tasks that download or
  cache a lot (Python packages, Windows updates).
