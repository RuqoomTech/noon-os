<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0009 — Drop the license process

Date: 2026-12-25
Status: Accepted
Changes: the license rows and rules of ADR 0001, 0003, 0004, 0006 and 0008.

## Decision

Noon OS is a personal project, so it no longer runs a license process. The repo stays
public.

| Dropped | Was |
| --- | --- |
| License header on every new file | CLAUDE.md rule 4 |
| `reuse lint`, `REUSE.toml` and the `lint` workflow | Task 0.1 |
| Keeping Symbian-derived code out of `noon/` | CLAUDE.md rule 4 |
| Samsung source as reference only; no third-party firmware | ADR 0003 |

## What stays

- `LICENSES/` and the headers already in the files. They cost no work.
- `// NOON:` marks and `UPSTREAM.md`, because they help follow the port.

## Known consequence

The repo is public, so the licenses of the code in it still apply. Samsung's kernel source
is GPL-2.0, which conflicts with Symbian's EPL-1.0 when the two are combined and
published. Omar accepted dropping the rule knowing this.
