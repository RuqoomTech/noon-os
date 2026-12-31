# ADR 0012 — When Symbian packages join the repo

Date: 2026-12-29
Status: Replaced by [ADR 0050](0050-all-of-symbian-in-the-repo.md)

## Decision

A Symbian package is copied into `symbian/` when the phase that builds it starts, not
before. Until then it stays in the private mirror, `D:\Work\noon-private\upstream\`.

The method does not change: ADR 0006 for the copy, `UPSTREAM.md` for the source and
commit, `// NOON:` for every change.

## Why

- Avkon's 43 packages hold 161,000 files and 3.0 GB. The repo's `.git` is 32 MB today.
- Phases 1 to 4 do not build the UI packages.
- Clones and CI stay quick, and a package added to a public repo stays in its history.

## Consequences

- `kernelhwsrv` is the only package in the repo for now. It is all Phase 1 needs.
- The mirror can be downloaded again at any time. `docs/SETUP.md` section 4 says how.
