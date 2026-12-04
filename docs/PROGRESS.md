# Noon OS — Progress

Current phase: **0 — Setup and audit**
Gate: source audited, exception level known.

## Phase 0 tasks

| # | Task | Status | Notes |
| --- | --- | --- | --- |
| 0.1 | Repo foundation (layout, REUSE licensing, README, lint CI) | Not started | Push to GitHub after this task |
| 0.2 | Build environment (native Windows toolchain, env check, Windows + Linux CI) | Not started | Picks the package manager |
| 0.3 | Import kernelhwsrv and audit it | Not started | Confirms the EPL version |
| 0.4 | Syborg baseport and SymOS research | Not started | |
| 0.5 | Stock boot.img analysis, flashing and backup guide | Not started | Needs stock firmware |
| 0.6 | CurrentEL test stub (QEMU virt + A21s image) | Not started | Needs unlocked bootloader and EFS backup; flash with Omar's OK |
| 0.7 | Driver sizing from Samsung kernel source | Not started | Needs Samsung source |
| 0.8 | Phase 0 wrap-up and first devlog | Not started | |

## Log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2026-12-04 — Orientation review and design discussion. Repo initialized with git
  (branch `main`). ADR 0002 records: native Windows host, phone access with an OK per
  flash, 32-bit apps after 1.0 with design hooks from Phase 2, QEMU `virt`, upstream
  EPL version kept, push after 0.1, devlog on GitHub Pages. CLAUDE.md, SETUP.md and
  KICKOFF.md updated to match. Next: task 0.1.
- 2026-11-20 — Starter kit added. Next: task 0.1.

## Open questions

- Which open-source Symbian apps to port first as proof.
- Formal trademark search for "Noon OS" before any commercial use.
- License for `assets/` (logos): Apache-2.0 like code, or a separate artwork license.
- Does the Exynos 850 CPU core support AArch32 at EL0? Needed for the post-1.0
  32-bit layer. Cite Arm's technical reference manual.
- Flash tool Claude drives on Windows: Heimdall or Odin. Decide in task 0.5.
- Anti-rollback revision of the firmware on Omar's phone.
- Does a Samsung USB-UART jig give a serial console on the A21s?
- Bootloader is still locked (2026-12-04). Omar unlocks it before task 0.6.
