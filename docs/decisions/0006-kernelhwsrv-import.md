<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0006 — Importing upstream Symbian packages (kernelhwsrv)

Date: 2026-12-04
Status: Accepted

## Decisions

| Topic | Decision |
| --- | --- |
| Branch | kernelhwsrv from `master` (feature line, commit `0c32086`, 2010-11-02), not `BRANCH_RCL_3` (release line, `75a20cd`). It has the latest kernel work, including SMP |
| Fidelity | Packages are copied byte-for-byte with `git -c core.autocrlf=false archive`, stored with `-text` (no line-ending conversion), and checked blob-for-blob against upstream |
| Ignore rules | `.gitignore` re-includes `symbian/**`, so upstream test images and binaries are kept |
| License | EPL-1.0, confirmed from file headers. `LICENSES/EPL-1.0.txt`; `REUSE.toml` covers `symbian/**` |
| Third-party files | Imported as-is by Omar's decision: ARM RVCT runtime zips, Microsoft devcon.exe, Thesycon tusbwin.sys, ARM EABI specimen code. Labelled `LicenseRef-Upstream-ThirdParty` / `LicenseRef-ARM-EABI` in REUSE.toml. Not built, run or shipped by Noon OS |
| Long paths | `core.longpaths` set in the repo config. Longest kernelhwsrv path is 144 characters, so not needed yet |
| Task split | Task 0.3 is split: 0.3a import, 0.3b audit, 0.3c platform inventory (was 0.3b) |

## Consequences

- `git diff` against upstream shows only Noon OS changes, each marked `// NOON:`.
- Upstream files are mostly CRLF in the working copy and in the repo; Clang and the
  assembler accept that.
- Later Symbian packages follow the same import method and record it in their
  `UPSTREAM.md`.
