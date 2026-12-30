# 64-bit problems

What breaks when Symbian's 32-bit code is compiled for 64-bit, and how often. Task 1.4b,
2026-12-29. Nothing under `symbian/` was changed.

The type rules are in ADR 0013. Paths are relative to `symbian/kernelhwsrv/kernel/eka/`,
except those that start with `symbian/`. The number after a colon is the line.

## Summary

- The shared code is 164 files and 144,147 lines. Clang gives **699 pointer warnings** on
  624 lines of it. All of them must be dealt with, because a cut pointer stops our build.
- I read 40 of the 699, evenly spaced. **14 need a real change**, 17 are harmless and need
  only a cast, and 9 only shorten an address in a trace or log. For all 699 that suggests
  roughly 150 to 350 real changes.
- The compiler says nothing about another **276 suspicious places**. Reading them by kind
  leaves **12 real bugs**, 16 fields in the ROM format, and 126 shortened log lines.
- 80 more places do not compile at all, in the 11 groups below. They are small, and most have the
  same fix as in task 1.4a.
- Nine things need a new design. They, not the casts, are the main work of Phase 3.

## Fixed since

This page describes the code on the date above, except this section.

| Task | Fixed | Left in the count |
| --- | --- | --- |
| 3.4 | The arrays and handle tables, items 2 and 3 under "What needs a new design"; all three `half-view` bugs; `operator new` in 5 of 39 places | 670 warnings on 596 lines; 273 silent places |
| 3.4a | The memory functions in `common/mem.cpp` | 665 warnings on 592 lines; 273 silent places |
| 3.5 | Message arguments, item 1 under "What needs a new design", with the size of `RMessageK` ([ADR 0029](../decisions/0029-message-arguments.md)) | 636 warnings on 567 lines; 273 silent places |
| 3.7a | The heap, item 8 under "What needs a new design" ([ADR 0032](../decisions/0032-the-heap.md)), without the part that only programs use | 336 warnings on 313 lines; 260 silent places |

One thing here was wrong: `RPointerArray` could not be left alone. It cut addresses when it
sorted or searched in address order ([ADR 0026](../decisions/0026-arrays-and-handle-tables.md)).

## Making the numbers again

    py -3 symbian/buildtools/audit/lp64.py                    # every table on this page
    py -3 symbian/buildtools/audit/lp64.py --list half-mask   # every place of one kind
    py -3 symbian/buildtools/audit/lp64.py --sample 40        # the sample

It takes about half a minute. It copies the kernel to `out/lp64/`, changes that copy until
it parses, and reads each shared `.cpp` file as a debug and a release build. Clang gives the
warnings. `clang-query`, which comes with LLVM, searches by type for the silent kinds. A
place counts once, however many files include it. The script needs Perl, only to run
Symbian's own `genexec.pl`; Git for Windows includes it.

The numbers describe the code on the date above. They fall as code is fixed. The script
stops if a header it changes no longer looks as it expects.

## Kinds found in task 1.4a

| Kind | Example | Fix |
| --- | --- | --- |
| `long` is 64-bit | `TInt32` and `TUint32` were `long`: `include/e32def.h:555` | They are `int` on AArch64 |
| Address types | `TUintPtr` and `T_UintPtr` were 32-bit: `include/e32def.h:603` | 64-bit; `TLinAddr` follows |
| `operator new` | Took `TUint`: `include/e32cmn.h:6211` | Takes the new type `T_Size` |
| Overloads become the same | `TUint32` and `TUint` versions: `include/nkern/nkern.h:920` | Leave out the `TUint32` one on AArch64 |
| Address cut on purpose | Trace macros: `include/e32btrace.h:4068` | `BTRACE_WORD`, which says so |
| Pointer in a 32-bit argument | Trace handler's `a3`: `nkern/nkerns.cpp:364` | `T_UintPtr` |
| Atomics on pointers | The `_ptr` macros used the 32-bit functions: `include/e32atomics.h:305` | Use the 64-bit ones |
| Pointer changed through a 32-bit view, silent | `BTrace::NextRecord`: `include/e32btrace.h:5026` | Cast to `T_UintPtr*` |
| Only the low half written, silent | End of a long trace: `nkern/nkerns.cpp:391` | Assign the whole pointer |

## What the compiler reports

| Part | Files | Lines | Read without errors |
| --- | --- | --- | --- |
| `kernel/` | 45 | 43,184 | 43 |
| `euser/` | 73 | 49,888 | 73 |
| `common/` | 9 | 17,342 | 8 |
| `klib/` | 4 | 1,493 | 4 |
| Flexible memory model | 33 | 32,240 | 31 |

| Warning | `kernel/` | `euser/` | `common/` | `klib/` | Memory model | Headers | Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `pointer-to-int-cast` | 56 | 24 | 137 | 0 | 19 | 24 | 260 |
| `void-pointer-to-int-cast` | 15 | 3 | 53 | 0 | 13 | 16 | 100 |
| `int-to-pointer-cast` | 40 | 21 | 2 | 0 | 5 | 8 | 76 |
| `int-to-void-pointer-cast` | 6 | 12 | 7 | 1 | 3 | 26 | 55 |
| `shorten-64-to-32` | 48 | 29 | 56 | 5 | 53 | 17 | 208 |
| All | 165 | 89 | 255 | 6 | 93 | 91 | 699 |

`common/` leads because of the heap's checking macros: each use casts two or three pointers
for a trace. Fixing the macros fixes them together.

### The sample

| Verdict | Count | Examples |
| --- | --- | --- |
| Harmless: a small number, a length, or only the low bits | 17 | `common/des8.cpp:746`, `kernel/power.cpp:200` |
| Trace or log shows half an address | 9 | `common/heap_hybrid.cpp:531` |
| Bug: wrong once an address passes 4 GB | 10 | below |
| Needs a new design | 4 | `include/e32cmn.inl:4671` and `6869`, `euser/us_des.cpp:135`, `kernel/exstart.cpp:46` |

The ten bugs, with the change each needs:

- An address kept in a `TUint` or `TInt`; use an address type: `euser/epoc/up_utl.cpp:201`,
  `kernel/smonitor.cpp:166`, `kernel/smonitor.cpp:372`, `include/heap_hybrid.h:357`.
- A 32-bit field holds a pointer; widen it: `kernel/sexec.cpp:2718` (a process's start-up
  data), `kernel/sshbuf.cpp:133`, `kernel/sutils.cpp:3827`, `kernel/sbtrace.cpp:894`.
- A function returns a pointer as `TInt`: `euser/us_exec.cpp:2748`, for language DLLs.
- A distance is cut before it is checked: `memmodel/epoc/flexible/mmu/mrom.cpp:286`. An
  address 4 GB away can pass as being in the ROM.

The estimate for all 699 is a 95% range from 14 in 40. The verdicts are one reading of the
code; none was tested by running it.

## What the compiler does not report

| Kind, as the script names it | `kernel/` | `euser/` | `common/` | `klib/` | Memory model | Headers | Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `half-mask` | 6 | 0 | 22 | 0 | 5 | 1 | 34 |
| `half-view` | 0 | 0 | 1 | 0 | 0 | 2 | 3 |
| `late-widening` | 25 | 0 | 3 | 0 | 54 | 9 | 91 |
| `unsigned-offset` | 1 | 0 | 1 | 0 | 0 | 0 | 2 |
| `four-byte-size` | 3 | 1 | 0 | 0 | 0 | 0 | 4 |
| `short-trace` | 34 | 0 | 0 | 0 | 90 | 2 | 126 |
| `file-layout` | 0 | 0 | 0 | 0 | 0 | 16 | 16 |
| All | 69 | 1 | 27 | 0 | 149 | 30 | 276 |

- **`half-mask`: the mask clears the top half.** In `address & ~mask`, an unsigned 32-bit
  `mask` becomes 64-bit with zeros on top. **9 of 34 are bugs**: five in
  `kernel/skernel.cpp` (`2074`, `2085`, `2099`, `2121`, `2146`), where the list of waiting
  threads loses its address, and four in `memmodel/epoc/flexible/mmu/mvalloc.cpp` (`713`,
  `774`, `794`, `805`). The rest mask sizes or test low bits. Fix: make the mask
  `T_UintPtr`.
- **`half-view`: a pointer used through a 32-bit type.** **All 3 are bugs.**
  `common/array.cpp:549` sorts an array of 8-byte entries as if they were 4 bytes each.
  `include/e32cmn.inl:5850` and `6316` return half of an entry as a `TInt&` or `TUint&`.
- **`late-widening`: a 32-bit sum overflows before it becomes 64-bit.** None of the 91 is
  wrong while each memory region stays under 2 GB. The 54 in the memory model matter if we
  allow larger ones. The 25 in `kernel/zlib/trees.cpp` are small numbers.
- **`unsigned-offset`: a negative step becomes 4 GB forward.** Both are fine: the step is
  never negative.
- **`four-byte-size`: `n*4` where an entry may now be 8 bytes.** All 4 are fine: the
  entries really are 4 bytes, or the size is not of an array.
- **`short-trace`: an address printed with `%08x`.** Harmless, but logs show only the low
  half. Pointers passed directly, such as `this`, are not counted.
- **`file-layout`: address fields in the ROM format.** See the ROM header below.

How to search new code: add its folder to `PARTS` in the script, then use `--list` for each
kind. Every kind has a planted example in `symbian/buildtools/audit/test_lp64.py`.

The search cannot see everything. It misses a mask or cast reached through a variable of
another type, and assembly. Code that copies a structure by a fixed number of words is
found only when the size is written as `n*4` or `n<<2`.

## What does not compile

| Problem | Places | Note |
| --- | --- | --- |
| `operator new` takes `TUint` | 39 | All of `eka/`, drivers included |
| `ReadExportDir` uses `TUint32*`, its system call `TLinAddr*` | 13 | Older memory models included |
| `RHashMap` defaults for `TInt32` and `TInt` are the same | 12 | `include/e32hashtab.h` |
| `TLex::Val` for `TInt32` and `TInt` are the same | 8 | `include/e32std.h`, `.inl` |
| Text formatting reads the argument list as a 32-bit pointer | 2 | `euser/us_des.cpp:207`, `236` |
| `TRomHeader` has a fixed size | 1 | 592 bytes, 512 allowed |
| `RMessageK` has a fixed size | 1 | 160 bytes, 128 allowed |
| `SPageTableInfo` has a fixed size | 1 | 24 bytes, 16 allowed |
| `RArray` with an offset fits two constructors | 1 | `kernel/sprocess.cpp:35` |
| Trace handler's `a3` is `TUint32` | 1 | `kernel/sbtrace.cpp`, ADR 0013 |
| Its own 32-bit `size_t` | 1 | `kernel/array_eabi.cpp:32` |

## What needs a new design

1. **Message arguments.** `TIpcArgs`, `RMessage2` and the kernel's `RMessageK` keep each
   argument in a `TInt`, and an argument can be a pointer. They need 64-bit slots. This
   changes the system calls. `RMessageK` already outgrows its 128-byte block, and Symbian
   needs a power of two, so the block becomes 256 bytes.
2. **`RArray<TInt>` and `RArray<TUint>`.** They store numbers as pointers, 8 bytes each, and
   hand out references to half an entry. Give them their own 4-byte array, and leave
   `RPointerArray` alone.
3. **Handle tables.** Each slot keeps an object's address, with flags in its low bits, in a
   `TUint32`: `include/kernel/kern_priv.h:306`. The slot must grow.
4. **The ROM header and ROM files.** 13 address fields make `TRomHeader` too large, and
   ROM entries hold 32-bit addresses. Decide this with the ROM builder and E32Image64.
5. **Page tables and page information.** `SPageTableInfo` outgrows its 16 bytes, and
   `memmodel/epoc/flexible/mmu/mmu.cpp:35` keeps a table for all of a 32-bit physical
   memory. 64-bit page tables replace much of this anyway.
6. **Text formatting.** `euser/us_des.cpp` walks the argument list by hand. On AArch64 the
   list is a structure with separate register areas, so the walk must use `va_arg`.
7. **Saved registers.** The exception states in `kern_priv.h:101` and `113` and in
   `monitor.h:46` hold 32-bit registers, and the count is the processor's.
8. **The heap.** It defines its own 32-bit `size_t` (`include/dla.h:40`), so it compiles
   without a word, with block sizes in 32 bits and addresses in 64. That may be fine, but it
   must be a choice. It also aligns blocks to 8 bytes, and AArch64 has types that need 16.
   Settle both before `euser` is built.
9. **Language DLLs.** They return pointers through functions declared to return `TInt`.

## Not counted, or not fully

- Five files still have errors, so lines near the error may be missing from the count:
  `common/mem.cpp`, `kernel/crashlog_gzip.cpp` and `kernel/kdebug.cpp`, for reasons other
  than 64-bit; and in the memory model `mmu.cpp`, which has the fixed table above, and
  `mpager.cpp`, which has no AArch64 branch.
- The memory model was read with the ARM page-table headers in place of AArch64's. Its
  numbers are the least certain.
- Not read: `drivers/` (many of its files need headers we do not have), the older
  memory models, the multiprocessor kernel, and all processor-specific code.
- Nothing was run. "Harmless" means harmless by reading.
