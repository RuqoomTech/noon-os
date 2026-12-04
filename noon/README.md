<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# noon/

All new Noon OS code, under the Apache License 2.0. No EPL code is copied here, and
no code from Samsung's GPL kernel source.

| Folder | Contents |
| --- | --- |
| `baseport/` | Exynos 850 and Galaxy A21s baseport; QEMU `virt` and the Windows x64 emulator |
| `build/` | Python generator: `bld.inf` + `.mmp` to Ninja |
| `tools/` | elf2e32 (E32Image64), ROM builder, porting kit, audit tools |
| `apps/` | New built-in apps |

Folders are created by the first task that needs them.
