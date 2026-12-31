<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# ADR 0044 — Only the components that are built join the repo

Date: 2026-12-31. Status: Accepted. Task 5.3. Refines ADR 0012.

## Context

ADR 0012 copies a whole package when the phase that builds it starts. Phase 5 needs parts of 43
packages with 161,000 files and 3 GB. Most of it is tests, documents, emulator files and features
that Noon OS has not planned.

## Decision

A **component** is copied: the folder that Symbian's own `bld.inf` files describe, such as
`graphics/graphicsdeviceinterface/gdi`. It is copied when the first program needs it, byte for byte,
at its own place under `symbian/<package>/`.

- `symbian/buildtools/import/component.py` copies from the mirror and writes the package's
  `UPSTREAM.md`: repository, commit, components.
- Tests, documents and tools of a component come along only where they are built.
- A component's import is a commit of its own, before the first change to it, so that `git diff`
  shows the port.
- Everything else of ADR 0006 and ADR 0012 stays.

## Consequences

- The repo grows by tens of megabytes, not by gigabytes.
- `UPSTREAM.md` is the list of what is there. What is missing is in the mirror.
