<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0053 — The home screen comes from Symbian^3's release line

Date: 2027-01-01. Status: Accepted, by Omar's decision. Adds to ADR 0050. Task 5.24.

## Context

Our sources come from the branch `master`, which was on its way to Symbian^4. Its home screen is
written in Qt. The phones with Symbian^3, such as the N8, had another one: plain C++ on Avkon. Most
of its source is public, in the branch `BRANCH_RCL_3` of the same repositories
([study of the N8](../research/n8-firmware.md)).

## Decision

- **The home screen is the one of the release line.** We take three packages from there:
  `homescreen`, `homescreensrv` and `serviceapifw`.
- They are in `symbian/rcl3/<package>/`, because the same packages from `master` are here too.
  `package.py --line RCL_3` brings them, and `UPSTREAM.md` in each names its branch and commit.
- **Everything else stays on `master`**, the kernel above all (ADR 0006). Another package of the
  release line comes when its app is next, by a decision of its own.
- 41 files stay behind. Their own headers say that they hold confidential information: pages' text
  lists (`.dtd`), most of them for tests. What the home screen needs of them, we write ourselves.

## Consequences

- Programs of the release line meet libraries that are a little newer. What does not fit is changed
  in the home screen, not in the library.
- A service of the release line may give a yes or no as a number: `TBool` and `TInt32` are one type
  in 64 bits (ADR 0013), so `TLiwVariant` cannot tell them apart. What asks for the kind of a value
  must accept both. `homescreen` does so in five places.
- 3,300 files, 20 MB.
