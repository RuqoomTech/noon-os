<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# symbian/

Upstream Symbian^3 packages from the Symbian Foundation release, with as few changes
as possible.

- Packages are stored byte-for-byte, mostly with CRLF line endings (`-text` in
  `.gitattributes`), so diffs against upstream show only Noon OS changes.
- Each package records its upstream repo and commit in `<package>/UPSTREAM.md`.
- Every Noon OS change to an upstream file is marked with a `// NOON:` comment.
- New Noon OS code does not go here; it goes in `noon/`.

This README is Noon OS documentation (Apache-2.0), not upstream content.
