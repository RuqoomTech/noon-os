<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0004 — Copyright holder and asset license

Date: 2026-12-04
Status: Accepted

## Context

Task 0.1 puts license information on every file (REUSE). Two choices were open: who
holds the copyright on new files, and how the logos in `assets/` are licensed.

## Decisions

| Topic | Decision | Consequence |
| --- | --- | --- |
| Copyright holder | `2026 RuqoomTech` on all new files | Same line in every SPDX header and in REUSE.toml |
| Asset license | Logos and artwork are Apache-2.0, like the code | One license outside `symbian/`; `reuse lint` stays simple |
| Name and logo | Protected as trademarks in TRADEMARKS.md, not by the copyright license | Apache-2.0 section 6 grants no trademark rights; a fork cannot ship as "Noon OS" |
| Tags in prose | Docs that mention license tags name the license instead of writing the literal tag line | `reuse lint` does not read examples as real headers |

## Notes

- The `reuse` tool (6.3.0, with `charset-normalizer`) runs from a git-ignored `.venv`
  until task 0.2 picks the package manager.
- If RuqoomTech becomes a registered company under a different name, update the
  copyright line in one commit across all files.
