<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# symbian/

The whole system. Symbian^3 packages from the Symbian Foundation release are updated in
place, and new files are added only where Symbian has none (ADR 0027).

| Folder | Contents |
| --- | --- |
| `kernelhwsrv/` | Imported: the kernel, user library, file server and drivers |
| `qemu/` | Ours: board support for QEMU, in `baseport/virt/` |
| `buildtools/` | Ours: `sbsv3/`, the build from `bld.inf` and `.mmp` files to Ninja, and `audit/`, which checks the source |

- Imported packages are stored byte-for-byte, mostly with CRLF line endings (`-text` in
  `.gitattributes`), so diffs against upstream show only Noon OS changes.
- Each imported package records its upstream repo and commit in `<package>/UPSTREAM.md`.
- Every Noon OS change to an upstream file is marked with a `// NOON:` comment.
- Our own packages are normal text files, under the Apache License 2.0.

This README is Noon OS documentation (Apache-2.0), not upstream content.
