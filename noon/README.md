<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# noon/

All new Noon OS code, under the Apache License 2.0. No EPL code is copied or adapted
here, and no code from Samsung's GPL kernel source.

| Folder | Contents |
| --- | --- |
| `baseport/` | Board support: QEMU `virt` first, the Galaxy A21s in Phase 7 |
| `build/` | Python generator: `bld.inf` + `.mmp` to Ninja |
| `tools/` | Audit tools; later elf2e32 (E32Image64) and the ROM builder |

Folders are created by the first task that needs them.
