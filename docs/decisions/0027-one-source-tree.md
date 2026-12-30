# ADR 0027 — One source tree, and update the original first

Date: 2026-12-30
Status: Accepted. Replaces the `noon/` folder of ADR 0001, and the plan to keep new code apart

Noon OS is Symbian, brought up to date. Its code therefore lives in Symbian's own tree, not
beside it.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Where code goes | Everything is under `symbian/`. There is no `noon/` folder | Omar's choice |
| Original or new | Change Symbian's own file when there is one. Add a file only when there is none | The result stays one system, not two |
| Marks | Changes to original files keep their `// NOON:` comment and their line in `UPSTREAM.md` | The port stays easy to compare with the original |
| The QEMU board | `symbian/qemu/baseport/virt/` | Symbian's Qemu package has its board in `baseport/syborg/` |
| The build system | `symbian/buildtools/sbsv3/` | Symbian's build tools package has version 1 in `sbsv1_os/`; Raptor was version 2 |
| The audit scripts | `symbian/buildtools/audit/` | They read the source and are not part of the system |
| Old build tools | Our build replaces Raptor and Perl. It reads the same `bld.inf` and `.mmp` files, and those are updated in place | One build for everything. Each old script is replaced by the task that needs it, first `genexec.pl` (3.9) |

## Consequences

- Only `kernelhwsrv` is imported so far. `qemu` and `buildtools` hold our files only. If parts of
  Symbian's packages of that name join later, they go beside ours, with an `UPSTREAM.md`.
- `.gitattributes` keeps upstream files byte for byte and treats our three folders as normal
  text. A new folder of ours needs a line there.
- The build uses C++17 and stricter warnings for our own code. It finds that code by its folder,
  in `OWN_CODE` in `generate.py`, no longer by the name `noon/`.
- Our files stay under the Apache License 2.0, Symbian's under the Eclipse Public License 1.0.
- The log and older decisions keep the old paths.
- Task 3.17 planned a new ROM builder in Python. Whether to update Symbian's own, `romkiteka2`,
  is decided when that task is planned.
