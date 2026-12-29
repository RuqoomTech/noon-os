# How big are Phases 2 and 3?

An estimate made when Phase 1 closed, 2026-12-29 (task 1.5b). Nothing here was built or
run. Each number is marked **counted**, with its source, or **guess**, with its reason.
Paths are relative to `symbian/kernelhwsrv/kernel/eka/` unless they start with another
top-level folder.

## Summary

| | Phase 2 | Phase 3 | Both |
| --- | --- | --- | --- |
| New processor and board code, lines | 500 to 2,000 | 3,100 to 7,900 | 3,600 to 9,900 |
| Tasks | 7 to 12, middle 9 | 39 to 75, middle 55 | 46 to 87, middle 64 |
| Hours | 5 to 36, middle 14 | 26 to 225, middle 83 | 31 to 261, middle 96 |

All of these are guesses built on counted numbers. Phase 3 has about six times the tasks of
Phase 2, and its range is wide because nobody has yet run a line of it.

Weeks for both phases together:

| Hours a week for Noon OS | Low | Middle | High |
| --- | --- | --- | --- |
| 2.5 | 12 | 38 | 104 |
| 5 | 6 | 19 | 52 |
| 7.5 | 4 | 13 | 35 |
| 10 | 3 | 10 | 26 |
| 15 | 2 | 6 | 17 |

## From tasks to hours

Counted: the time between commits for the five tasks of Phase 1 that were built on one day,
2026-12-29. It covers planning, Omar's reading and approval, the work, and waiting.

| Task | Minutes |
| --- | --- |
| 1.3a | 40 |
| 1.3b | 59 |
| 1.4a | 40 |
| 1.4b, with a pause in the middle | 91 |
| 1.5a | 48 |

    git log --reverse --since=2026-12-29 --date=format:%H:%M --format="%ad %s"

Guess: a task in Phases 2 and 3 takes 40 minutes to 3 hours, with 1.5 hours as the middle.
The low end is the fastest above. The high end is twice the slowest, because Phase 1 only
had to compile and link. From here on the code must run, and finding out why a kernel hangs
is slower and less even.

## Phase 2: two threads take turns

Counted: 28 stubs to replace, plus the interrupt entry, the exception vectors, the interrupt
controller and the timer, which have not been started
([nanokernel-map.md](nanokernel-map.md), "Stubs").

The map gives three medium pieces of 100 to 400 lines (thread switch, interrupt entry, board
code) and eight small ones under 100 lines (groups 2, 3, 4, 6, 7, 8, 9 and 10). Group 11,
the entry code, is already real. That makes at most 2,000 lines. The low end, 500, is a
guess: 100 for each medium piece and 25 for each small one. For comparison, Symbian's x86
nanokernel has 1,898 lines of code, debugger support included (counted).

A likely split, as a guess:

| Work | Tasks |
| --- | --- |
| Memory, atomic, bit and interrupt on/off functions, kernel lock | 1 to 2 |
| Exception vectors that print what went wrong | 1 |
| Interrupt controller and timer on `virt` | 1 to 2 |
| Interrupt entry and `NKern::Init0` | 1 to 2 |
| Thread creation and exit | 1 |
| Thread switch | 1 to 3 |
| Two threads take turns; gate review | 1 |

Risks: the thread switch and the interrupt entry are where a mistake shows up somewhere
else. The MMU and caches are off today (`noon/baseport/virt/start.S`). Before writing the
atomic functions, check in Arm's manual what they need from memory in that state.

## Phase 3: a user program starts and prints

### Processor code

Counted: lines of code in Symbian's x86 and ARM versions, without blank lines and `//` or
`;` comments. x86 is the better guide, because it leaves more to the shared C++.

| Part | x86 | ARM | AArch64, guess |
| --- | --- | --- | --- |
| Start-up before the kernel, with page tables (`kernel/x86/boot*.asm`) | 2,606 | in the next row | 500 to 1,500 |
| The rest of `kernel/` | 2,022 | 10,279 | 1,000 to 2,000 |
| Flexible memory model | 970 | 2,097 | 900 to 2,000 |
| `common/` and `klib/` | 2,066 | 8,021 | 300 to 1,500 |
| `euser/epoc/`, without the next row | 903 | 6,243 with it | 400 to 900 |
| **Needed for the gate** | **8,567** | **26,640** | **3,100 to 7,900** |
| Extended floating point (`uc_realx.cia`) | 2,767 | in the row above | 600 to 2,800, after the gate |

Reasons for the ranges:
- Start-up: x86's also talks to the PC's BIOS and hardware. Ours only fills page tables and
  jumps, and `start.S` exists.
- Memory model: ARM's is the high end, because 64-bit page tables have more levels.
- `common/` and `klib/`: much of it has a C++ version or a compiler built-in.
- Floating point: a program that prints text does not need it. It can start as stubs, by
  the method of ADR 0014. Symbian has no plain C++ version: the emulator's is inline x86
  assembly.

To count again, from the repo root in Git Bash:

    E=symbian/kernelhwsrv/kernel/eka
    for d in nkern kernel memmodel/epoc/flexible memmodel/epoc/flexible/mmu common klib euser/epoc; do
      for cpu in x86 arm; do
        echo $d $cpu $(cat $(find $E/$d/$cpu -type f -regex '.*\.\(cia\|cpp\|h\|s\|asm\)') | grep -vcE '^\s*(//|;|$)')
      done
    done
    cat $E/kernel/x86/boot*.asm | grep -vcE '^\s*(//|;|$)'
    grep -vcE '^\s*(//|;|$)' $E/euser/epoc/x86/uc_realx.cia

### 64-bit fixes

Counted in [lp64-notes.md](lp64-notes.md): 699 warnings, of which roughly 150 to 350 need a
real change (a guess from a sample of 40); 80 places that do not compile; 12 silent bugs;
9 parts that need a new design.

### Tools

Counted: Symbian's `elf2e32` has 93 source files and 544,496 bytes, about 18,000 lines at
the 30 bytes a line of our own import. `rombuild` with `e32image` has 180,206 bytes, about
6,000 lines.

    gh api "repos/SymbianSource/oss.FCL.sf.os.buildtools/git/trees/7b35cd3?recursive=1" --jq '[.tree[] | select(.path|test("e32tools/elf2e32/source/")) | .size] | "\(length) files, \(add) bytes"'
    gh api "repos/SymbianSource/oss.FCL.sf.os.buildtools/git/trees/7b35cd3?recursive=1" --jq '[.tree[] | select(.path|test("e32tools/(rombuild|e32image)/.*(cpp|h|inl)$";"i")) | .size] | "\(length) files, \(add) bytes"'

Ours should be far smaller: one processor, one format, no compression at first. Guess: 500
to 1,500 lines of Python. For comparison, `generate.py` and `symbuild.py` have 1,156 lines
together (counted with `wc -l`).

### Tasks

All guesses, from the numbers above.

| Work | Tasks |
| --- | --- |
| Generator: kernel and `euser` `.mmp` files, system call list, DLL exports | 3 to 5 |
| ROM builder and E32Image64 | 3 to 5 |
| 64-bit fixes, part by part | 5 to 8 |
| The nine new designs. Some, such as language DLLs, can wait | 7 to 14 |
| Start-up with page tables | 2 to 4 |
| Kernel processor code: system calls, user mode, exceptions, message copying | 4 to 8 |
| Memory model with 64-bit page tables | 5 to 10 |
| `common/`, `klib/` and `euser/` processor code | 3 to 6 |
| Board code for the full kernel | 2 to 4 |
| Getting from the first boot to the first user program | 4 to 10 |
| Gate review | 1 |
| **Total** | **39 to 75** |

The largest risks are the memory model, whose 64-bit numbers are the least certain in
`lp64-notes.md`, and the new design of message arguments, which changes the system calls.

## The loader does not have to be in Phase 3

`docs/PLAN.md` puts the loader in Phase 3 and the file server in Phase 4. Symbian's loader
is part of the file server: `userlibandfileserver/fileserver/sfile/sf_ldr.cpp`.

The gate does not need it. The kernel starts its first user program straight from the ROM:
`kernel/exstart.cpp:40` reads its address from the ROM header (`iSecondaryFile`) and creates
the process itself. Symbian starts the file server, `efile.exe`, this way. We can put a
small test program there instead.

Suggestion: move the loader to Phase 4 with the file server. The estimate above assumes
this. `elf2e32` could follow it: if the ROM builder reads ELF files directly, nothing needs
an E32Image64 file before the loader exists. Both are for Omar to decide when Phase 3 is
planned.

## What this leaves out

- Drivers. The 64-bit count did not read `drivers/`, and the gate needs only serial output.
- Symbian's own kernel tests. Running them would add tasks, and find mistakes earlier.
- SymOS, an EKA2-based system for the Raspberry Pi. If its source can be reused, both
  phases could shrink. Nobody has checked (`docs/PROGRESS.md`, open questions).
