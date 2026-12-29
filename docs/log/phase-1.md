# Noon OS — Phase 1 log

Newest first. One entry per finished task: date, task, what changed, what's next.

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
