<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# Noon OS — One-Time Setup (Windows)

Do these steps yourself, once. Noon OS builds natively on Windows 11 (ADR 0002).
Exact tool versions are pinned in `tools.toml` and checked by `scripts/env-check.py`.

## 1. Windows long paths

Symbian source has deep paths. In PowerShell as Administrator:

```
New-ItemProperty -Path HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force
```

Then, as your normal user:

```
git config --global core.longpaths true
```

`core.longpaths` is already set in this repo's own config.

## 2. Build tools

The pinned versions live in `tools.toml`; ADR 0005 explains the choices.

| Tool | Version | From |
| --- | --- | --- |
| LLVM (clang, lld, llvm-objcopy, llvm-readobj, clang-tidy) | 23.1.7 | winget `LLVM.LLVM` |
| adb (Android platform-tools) | 37.0.3 | winget `Google.PlatformTools` |
| Ninja | 1.11 or newer | winget, Scoop or MSYS2 |
| g++ | 11 or newer | MSYS2, `mingw-w64-ucrt-x86_64-gcc`; it builds Symbian's own compiler of themes |
| QEMU, dtc, lz4 | 11.1+, 1.8.1, 1.10.0 | MSYS2, called by full path |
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

## 4. Private folder (never committed)

`D:\Work\noon-private\` holds the upstream Symbian mirror and the fonts. It stays outside
the repo.

It is not a GitHub repository. To download it again (about 3.7 GB):

- **Symbian mirror, `upstream\`:** run `scripts/fetch-upstream.py` with
  `--dest D:\Work\noon-private\upstream`, in this order: `list`;
  `index --layers os mw adapt app --extra oss.API_REF.Public_API`; `fetch` with the 43
  packages under "Packages needed" in `docs/research/platform-inventory.md`.
- **All of Symbian, `full\`:** only for `symbian/buildtools/import/package.py` (ADR 0050), whose
  work is done. For each package a bare repository `NAME.git`, filled with
  `git fetch --depth 1 URL COMMIT`, and the commit named `refs/heads/up`. 1.8 GB.
- **Fonts, `fonts\noto-1849072fd17c\`:** the hinted Regular, SemiBold and Bold `.ttf` of
  NotoSans, NotoKufiArabic, NotoNaskhArabic and NotoNaskhArabicUI, from
  `notofonts/notofonts.github.io` at commit `1849072f`.

The audit tools look for `noon-private` beside the repo. If it is elsewhere, pass
`--upstream` (`deps.py`, `assets.py`), or `--fonts` and `--shape-table` (`fontcheck.py`).

## 5. Disk space

Drive C: is nearly full. Keep tools and downloads on D:, and free space on C: before
installing anything new.

## 6. Start

Open `D:\Work\NoonOs` in Claude Code and paste the next task from `docs/TASKS.md`.
