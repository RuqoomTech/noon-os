<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS — One-Time Setup (Windows)

Do these steps yourself, once. Noon OS builds natively on Windows 11 (ADR 0002).
Task 0.2 pins exact tool versions and adds `scripts/env-check.py` to verify them;
this file only gets the machine ready.

## 1. Windows long paths

Symbian source has deep paths. In PowerShell as Administrator:

```
New-ItemProperty -Path HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force
```

Then, as your normal user:

```
git config --global core.longpaths true
```

State on 2026-12-04: `LongPathsEnabled` is already 1; `core.longpaths` is not set yet.

## 2. Build tools

The pinned versions live in `tools.toml`; ADR 0005 explains the choices.

| Tool | Version | From |
| --- | --- | --- |
| LLVM (clang, lld, llvm-objcopy, llvm-readobj, clang-tidy) | 23.1.7 | winget `LLVM.LLVM` |
| adb (Android platform-tools) | 37.0.3 | winget `Google.PlatformTools` |
| Ninja | 1.11 or newer | winget, Scoop or MSYS2 |
| QEMU, dtc, lz4 | 11.1+, 1.8.1, 1.10.0 | MSYS2, called by full path |
| reuse | 6.3.0 | pip, into the repo's `.venv` |
| Python | 3.11 or newer | python.org, run as `py -3` |

`scripts\setup-windows.ps1` prints every install command; it does not run them:

```
powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1
```

Then check the machine:

```
py -3 scripts\env-check.py
```

It prints each tool's version and location, warns about extra copies on PATH, and
builds a tiny AArch64 program with the kernel's compiler flags.

Use `py -3` for Noon OS scripts: on this PC, `python` on PATH points at another
tool's private venv.

## 3. Claude Code

Claude Code runs in the Claude desktop app on Windows, with `D:\Work\NoonOs` as the
working folder.

## 4. Git repo

The repo already exists locally at `D:\Work\NoonOs` (branch `main`). It is pushed to
GitHub after task 0.1:

1. In the RuqoomTech GitHub org, create an empty public repo `noon-os`
   (no README, no license).
2. After task 0.1 is committed, add it as `origin` and push.

## 5. Private folder (never committed)

```
New-Item -ItemType Directory -Force D:\Work\noon-private\stock, D:\Work\noon-private\backup, D:\Work\noon-private\samsung-kernel
```

Stock firmware, boot images, phone backups and Samsung's kernel source live here.

## 6. Phone prep (before task 0.5)

- Note the exact firmware version on the phone (Settings > About phone > Software
  information > Baseband and Build number).
- Download the matching stock firmware for SM-A217F, same region and same or newer
  anti-rollback revision, and keep a full copy in `D:\Work\noon-private\stock\`.
- Back up anything on the phone you care about. Unlocking the bootloader wipes it.
- Install the Samsung USB drivers.
- Unlock the bootloader yourself, by hand, following the guide from task 0.5.
- After unlocking, take the EFS/IMEI backup (steps in the task 0.5 guide) before any
  other flash.

## 7. Start

Open `D:\Work\NoonOs` in Claude Code and name the next task from `KICKOFF.md`.
