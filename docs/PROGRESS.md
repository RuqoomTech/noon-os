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
| 0.2 | Build environment (native Windows toolchain, env check, Windows + Linux CI) | Not started | Picks the package manager |
| 0.3 | Import kernelhwsrv and audit it | Not started | Confirms the EPL version |
| 0.3b | Platform inventory (everything Avkon needs: source, binary-only, missing) | Not started | Fonts, codecs, artwork, Arabic support |
| 0.4 | Syborg baseport and SymOS research | Not started | |
| 0.5 | Stock boot.img analysis, flashing and backup guide | Not started | Needs stock firmware; checks the arm64 Image header |
| 0.6 | CurrentEL test stub (QEMU virt + A21s image) | Not started | Needs unlocked bootloader and EFS backup; flash with Omar's OK |
| 0.7 | Driver, firmware and thermal sizing from Samsung kernel source | Not started | Needs Samsung source; reference only |
| 0.8 | Phase 0 wrap-up and first devlog | Not started | |

## Log

Newest first. One entry per finished task: date, task, what changed, what's next.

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
  no outside PRs yet, tasks sized for under 5 hours a week. Task 0.3b added.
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
- Emulator ABI on Windows x64 (MSVC or MinGW). Decide in Phase 1.
- Bootloader is still locked (2026-12-04). Omar unlocks it before task 0.6.
