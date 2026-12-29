# Noon OS — Phase 1 log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2026-12-29 — Task 1.5b, Phase 1 is closed. Documents only.
  - Gate review in `PROGRESS.md`: passed. The nanokernel links, release and debug, and all
    28 stubs are listed.
  - `docs/research/port-size.md` estimates Phase 2 at 7 to 12 tasks and Phase 3 at 39 to
    75. Counted numbers name their source; the rest are marked as guesses.
  - Findings:
    - The loader is part of the file server, and the kernel starts its first program from
      the ROM without it. Moving it to Phase 4 is an open question.
    - Five Phase 1 tasks took 40 to 91 minutes each between commits.
  - Check: the build, the stub list and every command in the estimate were run again.
  - Next: Omar decides the hours. Then a short ADR, the pace row in `CLAUDE.md`, and the
    Phase 2 tasks in `TASKS.md`.
- 2026-12-29 — Task 1.5a, the nanokernel links. Task 1.5 is split: 1.5b closes Phase 1.
  - The image `_virt_nanokernel.elf` holds the whole nanokernel, release and debug. 28
    functions are stubs, which print their name and stop. The map lists them. Method: ADR
    0014.
  - New AArch64 files under `symbian/kernelhwsrv/kernel/eka/`, and four Symbian build files
    changed; `UPSTREAM.md` lists both.
  - `hello` now shares `start.S`, the linker script, the serial code and `run.py` with the
    nanokernel, and the generator builds both. `run.py` moved up to `noon/baseport/virt/`.
  - `generate.py` links programs. CI builds everything with no missing files allowed,
    compares the map's stub table with the image, and runs the new tests of `run.py`.
  - `lp64.py` leaves out our AArch64 folders, so the numbers in `lp64-notes.md` still hold.
    The kernelhwsrv audit counts our new files; its report is regenerated.
  - Findings:
    - The first stub is `memclr`, called by the scheduler's constructor.
    - Clang turned the clearing of a structure into a call to `memset`, which only the full
      link showed.
  - Check: in QEMU both builds print "Stub: ... memclr" and power off, and `hello` prints
    "Noon". In a scratch copy, a removed stub, a wrong signature, a fault, an exception and
    an outdated map were each caught.
  - Not covered: CI does not run QEMU. An exception hangs the machine until Phase 2 writes
    the vectors. Nothing past the first stub has run in the committed image.
  - Next: task 1.5b.
- 2026-12-29 — Task 1.4b, notes on 64-bit problems.
  - Added `docs/research/lp64-notes.md` and `noon/tools/audit/lp64.py`, which prints every
    number in it. The script works on a copy in `out/lp64/`; nothing under `symbian/`
    changed.
  - Beyond the task: `klib/` and the flexible memory model are counted too, since Phase 3
    needs them. Problems the compiler does not report are searched by type with
    `clang-query`, not by text as first planned.
  - Findings:
    - 699 pointer warnings in 164 files. From a sample of 40, roughly 150 to 350 need a
      real change; the rest are casts.
    - 12 bugs that no warning shows. The worst: the kernel's list of waiting threads would
      lose its address, and `RPointerArray` would sort 8-byte entries as 4-byte ones.
    - Nine things need a new design, message arguments and handle tables among them.
    - The heap has its own 32-bit `size_t`, so it compiles without a word.
  - Check: two runs give the same output. Every table row in the notes matches the script,
    and every line reference was looked up. Each kind of problem is planted in a test and
    found, and correct code is left alone. 80 tests pass. The kernelhwsrv audit is
    unchanged.
  - Fixed after the first push: CI failed on Windows, because `lp64.py` did not recognise
    the short name of GitHub's temporary folder (`RUNNER~1`). A test now covers it.
  - Not covered: five files are read only in part. The memory model was read with ARM's
    page-table headers. `drivers/` is not counted. CI runs the tests but not the count, and
    skips the tests that need `clang-query` where it is missing.
  - Next: task 1.5.
- 2026-12-29 — Task 1.4a, the shared nanokernel code compiles for AArch64. Task 1.4 is
  split: 1.4b writes the notes on 64-bit problems.
  - Types, trace records and pointer warnings: ADR 0013.
  - New header `include/nkern/aarch64/nk_plat.h`. Eleven Symbian files changed, listed in
    `UPSTREAM.md`.
  - `generate.py` gained `--debug`, which writes `out/virt-debug/`. A cut pointer stops the
    build, except in the files listed in `noon/build/known-warnings.txt`. CI now compiles
    the shared files, release and debug, where it only did a dry run before.
  - Findings:
    - The trace code passed a data pointer through a 32-bit argument.
    - Two places changed only the low half of a pointer, through a cast that no warning
      catches: `BTrace::NextRecord`, and the last part of a long trace in `nkerns.cpp`.
    - `gcc.h` defined `__i386` for every processor. It no longer does on AArch64.
    - `SSecureId` and `SVendorId` in `e32cmn.inl` return a reference to a temporary, in
      32-bit builds too. Symbian's own bug; left for Phase 3.
  - Check: the six files compile, release and debug, with no other warnings. They lack 26
    and 30 symbols, as the map says. For 32-bit x86 the 12 object files are the same byte
    for byte before and after. For ARM the preprocessed text differs only in the lines
    changed on purpose, whose types are the same there. Eleven deliberate breakages each
    stop the build. 70 tests pass. The kernelhwsrv audit was regenerated: one more header
    and one more export.
  - Not covered: no AArch64 code has run yet, and the ARM files were not compiled.
  - Next: task 1.4b.
- 2026-12-29 — Task 1.3b, the build generator.
  - `noon/build/generate.py` reads the board's `bld.inf` and the nanokernel's `.mmp` files
    and writes `out/virt/build.ninja`. A missing source stops it, unless `--allow-missing`
    is given; then the Ninja target `ready` builds only the sources that exist.
  - `symbuild.py` gained an exact reader beside the audit's: it follows macros, takes one
    branch of each `#if`, and stops with file and line at anything it does not know.
  - `noon/baseport/virt/` gained `bld.inf` and `variant.mmh`, as every Symbian board had.
  - First changes to Symbian files: AArch64 branches in `nkern.mmp`, `nk_exe.mmp` and
    `nkern_int.mmh`, listed in `UPSTREAM.md`.
  - `llvm-ar` is now pinned in `tools.toml`. CI generates the build and dry-runs it.
  - Findings:
    - The kernel exports 301 headers. The audit's reader counts 321, because it also
      counts 20 that only the documentation build exports.
    - In `nkern.mmp` the AArch64 branch sits before the Windows emulator's. After it, the
      audit, which reads every branch, would lose two emulator files.
  - Check: 67 tests pass (48 before). Read for ARM, x86 and win32, the `.mmp` files give
    exactly the sources in the map; for AArch64, the six shared files and three files still
    to be written. Eight deliberate breakages each fail the tests. The kernelhwsrv audit
    and both `deps.py` audits are unchanged. `assets.py --check` failed this time: same
    data, but two plugin UIDs that share the name `KAppSidCheckerInterfaceUid` came out in
    the other order. Not from this task: the tool sorts by name only, and the tie falls to
    Python's set order, which changes from run to run. To fix separately.
  - Not covered: nothing compiles yet. A trial build stops at `gcc.h`, `operator new` and
    the missing `nk_plat.h`, which is task 1.4. Compiler warnings are also set in 1.4.
  - Next: task 1.4.
- 2026-12-29 — Task 1.3a, share the `.mmp` reader. Task 1.3 is split: 1.3a moves the
  reader, 1.3b writes the generator.
  - Moved the code that reads `bld.inf`, `.mmp` and `.mmh` files from `audit.py` to
    `noon/build/symbuild.py`, with its tests. The audit tools now import it.
  - What stays in `audit.py`: following `#include` lines, and the audit itself.
  - CI runs the tests in `noon/build` as well.
  - Check: 48 tests pass, as before (7 moved, 41 stayed). A syntax-tree comparison with the
    old files found every definition unchanged, except the report line that names the
    table's file. The kernelhwsrv audit and the four mirror audits pass `--check`, and the
    mirror audits print exactly what they printed before.
  - Next: task 1.3b.
- 2026-12-29 — Private folder downloaded on this PC.
  - `D:\Work\noon-private\` holds the Symbian mirror (150 packages indexed, 43 in full)
    and the 12 Noto fonts. SETUP.md section 4 says how to repeat it.
  - ADR 0012: a Symbian package joins the repo when the phase that builds it starts.
  - Check: all 43 packages are at the recorded commits, with every one of their 161,367
    files on disk and `git status` clean. The four generated sections of the platform
    inventory pass `--check` against the new copy.
- 2026-12-26 — Task 1.2, map the nanokernel.
  - Finished `docs/research/nanokernel-map.md`: source files, headers, one row for each
    function and macro, what the board supplies, sizes, and 64-bit problems.
  - Added ADR 0011 as Proposed: start from `nkern`, with AArch64 files beside the ARM and
    x86 ones.
  - Set up the tools on this PC: LLVM 23.1.7 and adb in `D:\Work\noon-tools`, QEMU 11.1.1
    and dtc 1.8.1 in MSYS2 ucrt64. `tools.toml` and the setup script now match.
  - Findings:
    - The shared files need 26 symbols from outside in a release build and 30 in a debug
      build. Only the thread switch is hard.
    - With scratch copies of the headers, all six shared files compile for AArch64.
    - ARM has no `NKIdle` in the nanokernel; the full kernel supplies it. Ours must.
  - Check: a throwaway script compared the map with the `.mmp` files, the compiler's header
    lists, the missing symbols and 479 line references, and found no problems. Five broken
    copies of the map all failed it.
  - Not covered: sizes are estimates, and the ARM files were read but not compiled.
  - Omar accepted ADR 0011 on 2026-12-29.
  - Next: task 1.3.
- 2026-12-25 — Task 1.1, print "Noon" in QEMU.
  - Added `noon/baseport/virt/hello/`: startup code, linker script, one C++ file and
    `run.py`, which builds, runs and checks the program.
  - Added `docs/research/qemu-virt.md` (addresses and their sources) and ADR 0010
    (machine settings).
  - Findings:
    - The program starts at EL1 with floating point off.
    - QEMU silently leaves out its device tree if the program overlaps the first 1 MB of
      RAM. The program loads at `0x40200000` for that reason.
  - Check: `run.py` prints "Noon" and "Exception level: EL1" and exits with 0. Four broken
    copies all fail as they should: wrong text, no power-off, a build error, and a crash
    before the first character.
  - Not covered: CI does not run it, because QEMU is not installed there.
  - Next: task 1.2.
