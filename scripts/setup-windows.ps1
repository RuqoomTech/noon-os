# SPDX-FileCopyrightText: 2026 RuqoomTech
# SPDX-License-Identifier: Apache-2.0
#
# Prints the commands that set up a Windows PC for Noon OS (ADR 0005).
# It does not run them. Copy and run each one yourself, then run:
#     py -3 scripts\env-check.py

$commands = @(
    '# 1. LLVM 23.1.7 (clang, lld, llvm-objcopy, clang-tidy). Needs a UAC prompt.',
    'winget install --id LLVM.LLVM --version 23.1.7 --exact',
    '#    Low on space on C:? Unpack the same MSI elsewhere instead (no admin needed):',
    '#    msiexec /a LLVM-23.1.7-win64.msi /qn TARGETDIR=D:\Work\noon-tools\llvm',
    '#    SHA-256 of the MSI: cd0b22824b56c238f1049d87d62e849469b1cc8e8101b594e1d96d66d12ddbac',
    '',
    '# 2. Android platform-tools (adb) 37.0.3.',
    'winget install --id Google.PlatformTools --version 37.0.3 --exact',
    '',
    '# 3. Ninja 1.13.2 (skip if "ninja --version" already prints 1.11 or newer).',
    'winget install --id Ninja-build.Ninja --version 1.13.2 --exact',
    '',
    '# 4. QEMU, dtc and lz4 from MSYS2 (https://www.msys2.org), called by full path.',
    'C:\msys64\usr\bin\pacman.exe -S --needed mingw-w64-x86_64-qemu mingw-w64-x86_64-dtc mingw-w64-x86_64-lz4',
    '',
    '# 5. Python tools in the repo venv (run from the repo root).',
    'py -3 -m venv .venv',
    '.\.venv\Scripts\python.exe -m pip install -r scripts\requirements.txt',
    '',
    '# 6. Git long paths (Symbian paths are deep).',
    'git config --global core.longpaths true'
)

Write-Output 'Noon OS Windows setup. Run these yourself:'
Write-Output ''
$commands | ForEach-Object { Write-Output $_ }
