<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS (نون) — Project Guide for Claude Code

Noon OS keeps Symbian alive: the whole Symbian^3 system, rebuilt in 64-bit, simple and
fast on modest hardware. Omar builds it for himself, at his own pace.

- Plan and phases: `docs/PLAN.md`
- Status and open questions: `docs/PROGRESS.md`
- Task prompts for the current phase: `docs/TASKS.md`
- Decisions: `docs/decisions/`. ADR 0008 is the current direction and wins over older
  ADRs where they differ.

If these disagree, ask Omar.

## Principles

1. **Restore before redesigning.** When unsure, do what Symbian did.
2. **Clean 64-bit system.** No 32-bit code in the system itself.
3. **Small and fast.** A feature that makes it slower or busier stays out.
4. **QEMU first.** No phone work before Phase 7.
5. **No deadline, visible steps.** Every phase ends with something Omar can run.

## Confirmed decisions

| Topic | Decision |
| --- | --- |
| Bitness | All 64-bit (AArch64), kernel and user space. LP64. `TInt` stays 32-bit. |
| Target | QEMU `virt` board. The Galaxy A21s comes last (Phase 7). |
| Original apps | 32-bit .sis apps run inside an emulator app (Phase 6). No 32-bit support in the kernel. |
| UI | Original Avkon/S60, from released source plus the replacements in ADR 0007. New 360x800 layout drawn at 2x. |
| Executables | E32Image64: E32Image with 64-bit fields and an architecture field. |
| Compiler | Clang/LLVM only: `--target=aarch64-none-elf -ffreestanding` for the kernel. |
| Build | Python 3 generator: `bld.inf` + `.mmp` -> Ninja. No Raptor, Perl or Python 2. |
| Memory model | Port the flexible memory model; drop moving and multiple models. |
| Host | Native Windows 11, `D:\Work\NoonOs`. No WSL2, no Docker. CI builds on Windows and Linux. |
| Repo | One public monorepo, RuqoomTech GitHub org. No outside pull requests yet. |
| Pace | No weekly hours. Do not plan in hours or ask about them (ADR 0015). |

## Repo layout

```
symbian/          the system: all of Symbian^3's packages, updated in place (ADR 0027, 0050)
  kernelhwsrv/    imported: the kernel, user library, file server
  qemu/           ours: board support for QEMU, baseport/virt/
  buildtools/     ours: sbsv3/, the .mmp-to-Ninja build, and audit/; Symbian's old ones beside it
  components.txt  the parts of Symbian that the build uses
docs/
  PLAN.md         philosophy, phases, gates
  PROGRESS.md     status and open questions
  TASKS.md        prompts for the current phase
  SETUP.md        preparing the PC
  decisions/      ADRs
  research/       audits and inventories
  log/            finished-task log, one file per phase
  later/          work parked for a later phase
scripts/          helper scripts
assets/           logos and artwork
```

## Hard rules

1. **One task at a time.** Work only on the task Omar names. Size each task to fit one
   sitting; split larger work into lettered parts (1.3a, 1.3b).
2. **Plan, then build.** Restate the goal, list the files you will touch, wait for
   Omar's OK, then implement.
3. **No phone work before Phase 7.** Do not flash, unlock, reset or write to the phone.
   The full phone rules are in `docs/later/a21s.md` and apply from Phase 7.
4. **Update the original first.** Change Symbian's own file when there is one; add a file
   only when there is none. Mark every change to an original file with a `// NOON:`
   comment, so the port is easy to follow and compare.
5. **Provenance.** Every imported Symbian package records its upstream repo and commit
   in `symbian/<package>/UPSTREAM.md`.
6. **No guessing hardware facts.** Cite the source of every register or address (for
   `virt`: the device tree dumped from the pinned QEMU, or Arm's manuals). If unknown,
   write it down as an open question.
7. **Watch the disk.** Drive C: is nearly full. Ask before fetching more than 1 GB.
8. **Verify before done.** Build it, run it in QEMU where possible, and show the output.
9. **Keep the record.** At the end of each task, update `docs/PROGRESS.md`, add an entry
   to `docs/log/phase-N.md`, write a short ADR for any decision, and commit.

## Commits

- Conventional commits: `feat(baseport): ...`, `build: ...`, `docs: ...`.
- One task = one or a few focused commits. Never commit secrets, phone backups or
  firmware images. Private material stays in `D:\Work\noon-private\`, outside the repo.

## Windows notes

- New text files use LF line endings (`.gitattributes`); upstream Symbian files are kept
  as they are, mostly CRLF.
- Run Python as `py -3`. On this PC, `python` points at another tool's private venv.
- Scripts that CI runs are Python, so they work on Windows and Linux.

## Style

- Short, direct writing in docs. No emojis.
- C/C++: match the surrounding style in Symbian's packages; modern C++17 in
  `symbian/qemu/`.
- Assembly: GNU syntax `.S` files, comments on every non-obvious line.
- Python: 3.11+, type hints, no external dependencies unless agreed.
