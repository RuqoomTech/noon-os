<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# kernelhwsrv — upstream record

The Symbian^3 kernel and hardware services package (EKA2 kernel, nanokernel, memory
models, F32 file server, HAL, template baseport, kernel tests). Imported
unchanged on 2026-12-04; what Noon OS has changed since is listed at the end.

## Source

| Field | Value |
| --- | --- |
| Repository | https://github.com/SymbianSource/oss.FCL.sf.os.kernelhwsrv |
| Branch | `master` (feature contribution line) |
| Commit | `0c3208650587ac0230aed8a74e9bddb5288023eb` |
| Commit date | 2010-11-02T15:42:21Z |
| Commit subject | `201043_12` |
| Upstream tree | `902585f500145cb44c25b7d9f55ea4cd6268daa7` |
| Files | 5982 (82.1 MB) |
| License | Eclipse Public License v1.0 (file headers), except the third-party files below |

Alternative not imported: `BRANCH_RCL_3`, the Symbian^3 release-candidate line,
commit `75a20cd9979f9fd1ecf7b693ca45bcaf8f63b434` (2010-12-16, `Revision: 201050`).
On 2026-12-04 `master` was 48 commits ahead of it and 18 behind, mostly in
`baseapitest/` and `bsptemplate/`.

## Import

| Field | Value |
| --- | --- |
| Date | 2026-12-04 |
| Task | 0.3a (ADR 0006) |
| Method | `git -c core.autocrlf=false archive 0c32086` from a shallow clone, unpacked here |
| Line endings | Kept byte-for-byte (`symbian/** -text` in `.gitattributes`); most files are CRLF |
| Pre-checks | No paths that differ only in case; longest path 144 characters from the repo root's parent |

Verify: every file except this one and those under "Noon OS changes" has the same Git
blob hash as in the upstream tree.

```
git ls-tree -r HEAD symbian/kernelhwsrv      # compare with: git ls-tree -r 0c32086 in the upstream clone
```

## Third-party files (not EPL)

Kept unchanged by Omar's decision (ADR 0006). Noon OS does not build, run or ship them,
and grants no rights to them. Their status must be settled before any commercial use.

| Path | What it is | REUSE license |
| --- | --- | --- |
| `kernel/eka/compsupp/rt_2_2.zip`, `rt_3_1.zip`, `rt_4_0.zip` | Prebuilt ARM RVCT runtime libraries and DLLs | `LicenseRef-Upstream-ThirdParty` |
| `kerneltest/e32test/usb/t_usb_win/bin_distribution/devcon.exe` | Microsoft DevCon (Microsoft-signed) | `LicenseRef-Upstream-ThirdParty` |
| `kerneltest/e32test/usb/t_usb_win/bin_distribution/tusbwin.sys` | Thesycon USBIO Windows driver | `LicenseRef-Upstream-ThirdParty` |
| `kernel/eka/compsupp/aehabi/` and `ARM EABI LICENCE.txt` | ARM exception-handling specimen code (ARM and Nokia copyright) | `LicenseRef-ARM-EABI` |

Task 0.3b scans every file header for other non-EPL code.

## Noon OS changes

Every change to a file here is marked with a `// NOON:` comment and listed in this
section.

| File in `kernel/eka/` | Task | Change |
| --- | --- | --- |
| `nkern/nkern.mmp` | 1.3b, 1.5a, 2.2, 2.5, 2.6 | AArch64 branch: processor files come from `nkern/aarch64/` and `common/aarch64/` |
| `nkern/nkern_sa.mmp` | 1.5a, 3.4a | AArch64 branch: adds `common/mem.cpp` |
| `common/mem.cpp` | 3.4a | Builds without the full kernel; alignment checks on whole addresses; `memset` fills 8 bytes at a time |
| `nkern/nk_exe.mmp` | 1.3b | AArch64 branch: the entry code is `nkern/aarch64/nk_entry.S` |
| `nkern/nkern_int.mmh` | 1.3b | AArch64 branches: include folders `nkern/aarch64` and `kernel/aarch64` |
| `bld.inf` | 1.4a, 1.5a, 3.1 | Exports the new `nk_plat.h`, `aarch64.h` and `mmboot.h` |
| `include/e32def.h` | 1.4a | AArch64 types; new type `T_Size` (ADR 0013) |
| `include/cpudefs.h` | 1.4a | AArch64 branches: C++ versions only, `__crash` |
| `include/gcc.h` | 1.4a | Accepts AArch64, and does not define `__i386` there |
| `include/e32atomics.h` | 1.4a | AArch64 pointer atomics use the 64-bit functions |
| `include/e32btrace.h` | 1.4a | Trace words through `BTRACE_WORD`; the handler's `a3` and `NextRecord` keep whole pointers |
| `include/e32cmn.h`, `include/e32cmn.inl`, `include/nkern/nklib.h` | 1.4a | `operator new` takes `T_Size` |
| `include/kernel/klib.h`, `include/heap_hybrid.h` | 3.4 | `operator new` takes `T_Size` |
| `include/e32cmn.h`, `include/e32cmn.inl`, `include/e32std.inl` | 3.4 | `RArray<TInt>` and `RArray<TUint>` have 4-byte entries; `RPointerArray` compares whole addresses (ADR 0026) |
| `common/array.cpp` | 3.4 | One number sort for every type; whole addresses; aligned sort buffer (ADR 0026) |
| `include/kernel/kern_priv.h`, `kernel/objectix.cpp` | 3.4 | Handle table slots hold whole addresses (ADR 0026) |
| `include/e32cmn.h`, `include/e32cmn.inl`, `include/kernel/kern_priv.h`, `kernel/sipc.cpp` | 3.5 | Message arguments have 64-bit slots; a kernel message has 256 bytes on AArch64 (ADR 0029) |
| `include/e32std.h`, `include/e32std.inl`, `include/e32base.h`, `include/e32base.inl` | 3.6a | `operator new` takes `T_Size`; `TLex::Val` for `TInt` and `TUint` left out on AArch64, where `TInt32` and `TUint32` are the same types |
| `include/u32std.h`, `kernel/ssecure.cpp` | 3.6a | `TPlatSecDiagnostic` keeps whole addresses |
| `include/u32exec.h` | 3.6a | AArch64 branch, without the system call list until task 3.9 (ADR 0030) |
| `include/d32locd.h`, `include/d32locd.inl` | 3.6a | Numbers passed as pointers are widened first |
| `common/des8.cpp`, `common/des16.cpp`, `euser/us_lex8.cpp`, `euser/us_lex16.cpp`, `euser/unicode/Compare.cpp`, `euser/unicode/CompareImp.inl` | 3.6a | Distances in a text are cut to 32 bits on purpose; alignment checks on whole addresses |
| `euser/unicode/FoldDecomp.inl`, `euser/unicode/perl/FoldAndDecompTables.pl` | 3.6a | A table of `unsigned long` is now `unsigned int`: 16 KB, not 32 |
| `euser/us_des.cpp`, `include/gcc.h` | 3.6b | Text formatting reads its arguments with `VA_ARG`; new macro `VA_COPY` (ADR 0031) |
| `include/dla.h`, `include/heap_hybrid.h`, `include/e32cmn.h`, `common/heap_hybrid.cpp`, `common/debugfunction.cpp`, `common/alloc.cpp` | 3.7a | The heap: cells aligned to 16 bytes on 64-bit, block sizes stay 32-bit; whole addresses; two bug fixes (ADR 0032) |
| `include/e32rom.h`, `include/e32ldr_private.h`, `include/e32svr.h`, `include/kernel/kern_priv.h`, `include/memmodel/epoc/*/memmodel.h`, `kernel/scodeseg.cpp`, `memmodel/epoc/pcodeseg.cpp`, `memmodel/epoc/*/mcodeseg.cpp` | 3.8 | Addresses in the ROM's structures and in the description of a program are 64-bit (ADR 0033) |
| `include/u32exec.h`, `include/kernel/execs.h`, `include/cpudefs.h` | 3.9 | System call instruction and tables for AArch64; naked functions |
| `bld.inf`, `kernel/ekern.mmp`, `kernel/kc_exe.mmp`, `kernel/kern_ext.mmh`, `kernel/kern_int.mmh`, `memmodel/memmodel.mmp` | 3.10 | AArch64 branches: file lists and include folders; exports the new headers |
| `include/cpudefs.h`, `include/nkern/nk_cpu.h`, `include/kernel/cache_maintenance.inl` | 3.10 | What an AArch64 processor has: memory management, caches, page tables read through the cache |
| `common/des8.cpp`, `klib/bma.cpp`, `klib/dbase.cpp`, `klib/kdes8.cpp` | 3.11 | Distances are cut to 32 bits on purpose; a text's address is read whole |
| `include/e32cmn.h`, `include/u32std.h`, `include/kernel/kernel.h`, `include/kernel/kern_priv.h`, `include/kernel/klib.h`, `include/kernel/smap.h`, `include/memmodel/epoc/plat_priv.h` | 3.12 | Fields and arguments that hold addresses are widened |
| `kernel/`: `byte_pair`, `object`, `power`, `sbtrace`, `scodeseg`, `sexec`, `sinit`, `skernel`, `smap`, `sprocess`, `sproperty`, `ssecure`, `ssharedio`, `sshbuf`, `sthread` and `sutils.cpp` | 3.12, 3.13 | The same; masks that cut the address of a waiting thread; the test in `DProcess::SetPaging` |
| `kernel/`: `ekern`, `edev`, `eext`, `evar` and `ekll.mmp`; `compsupp/symcpp/rtopnew.cpp`, `rtopdel.cpp` | 3.16, 3.26 | AArch64 branches: entry points, `new` and `delete`; a larger first stack |
| `klib/kdes8.cpp`, `drivers/power/binary/bpower.cpp`; in `memmodel/epoc/flexible/mmu/`: `mm.cpp`, `mmu.cpp`, `mslaballoc.h` | 3.21 to 3.28 | A descriptor's fields by name; whole addresses; page table entries compared without their permission bits; objects aligned to 8 bytes; a larger supervisor stack |
| `memmodel/epoc/`: `pcodeseg`, `pglobals` and `putils.cpp`, `mmubase/ramalloc.cpp`; `flexible/`: `mchunk`, `mcodeseg`, `minit`, `mprocess` and `mshbuf.cpp`; `include/memmodel/epoc/mmubase/mmubase.h` | 3.14 | The same; a paged program's relocations are 8 bytes |
| `memmodel/epoc/flexible/mmu/`: `maddrcont`, `maddressspace`, `mcodepaging`, `mdatapaging`, `mm`, `mmapping`, `mmu`, `mpagearray`, `mpager`, `mpdalloc`, `mptalloc`, `mrom`, `mslaballoc` and `mvalloc.cpp`, `mm.h`, `mmu.h` | 3.15 | The same; page table entries have flags above the address; level 1 tables; 64-byte page information (ADR 0034) |
| `include/u32std.h`, `include/e32btrace.h` | 3.30 | Two structures padded, so that a system call can copy them as 64-bit words (ADR 0036) |
| `common/`: `gcchelp`, `heap_hybrid` and `mem.cpp`; `include/`: `slab.h`, `e32hashtab.h`, `e32wins.h` | 3.35, 3.7b | The user library in 64-bit: whole addresses; `new` takes `T_Size`; small blocks of 16, 32 and 48 bytes; `RHeap::Reset` measures from the first block; a small alignment becomes 16 |
| `euser/`: `euser.mmh`, `eexe.mmp`, `edll.mmp` | 3.35, 3.37, 3.39, 4.5b | AArch64 branches: file lists |
| `include/gcc.h` | 4.5b | A leave is a C++ exception (ADR 0040) |
| `euser/`: `us_decode`, `us_exec`, `us_func`, `us_htab`, `us_ksvr`, `us_regn`, `cbase/ub_act`, `ub_array`, `ub_circ`, `ub_cln`, `ub_cons`, `ub_obj`, `epoc/up_utl`, `maths/um_dtor` and `unicode/collate.cpp` | 3.35, 3.36 | Whole addresses; distances are cut to 32 bits on purpose |
| `euser/us_test.cpp`, `include/e32test.h` | 3.35, 3.41, 4.3 | Whole addresses; `RTest` prints to the debug port without a console, looks for it once, and goes on without a loader |
| `include/e32ldr_private.h` | 4.6 | `KAdrpRelocType`, a new kind of relocation (ADR 0038) |
| `drivers/locmedia/locmedia.cpp`, `drivers/locmedia/dmasupport.cpp`, `include/drivers/locmedia.h` | 4.9 | Buffer addresses are whole; `BaseRead` and `BaseWrite` take a `TLinAddr` |
| `include/e32cmn.h`, `include/e32cmn.inl` | 4.10 | `Min` and `Max` of two `TUint`s; an identity is no longer a reference to a value that is gone |
| `kernel/scodeseg.cpp` | 4.7 | The compiler may not take an address with a mark in its lowest bit for an aligned one |
| `kernel/scodeseg.cpp` | 4.3 | The search by address uses an aligned stand-in object, because the compiler removes a check for an odd address |
| `memmodel/epoc/flexible/mprocess.cpp`, `mkernel.cpp` | 4.4 | Reading a descriptor of 16 bytes; stacks are doubled (ADR 0039) |
| `euser/edll.mmp`, `epoc/up_std.h`, `epoc/up_dll_tls.cpp`, `include/d32comm.inl` | 4.4 | The entry point of a DLL as `Dll::Tls` needs it; whole addresses |
| `include/gcc.h`, `include/e32def.h` | 4.1 | `IMPORT_D` without `dllimport`; `_FOFF` is a `TInt` again |
| `euser/us_htab.cpp` | 4.1 | A set of pointers no longer writes past its element |
| `kernel/sutils.cpp` | 3.6b | `Kern::AppendFormat` prints whole addresses |
| `include/nkern/nkern.h` | 1.4a | Two overloads left out on AArch64, where they would clash |
| `nkern/nkerns.cpp` | 1.4a | Trace data and two alignment checks keep whole pointers |
| `nkern/nkern_ext.mmh` | 1.5a | AArch64 branches, as in `nkern_int.mmh` |
| `include/memmodel/epoc/flexible/mmtypes.h` | 3.1 | Page table entries are 64-bit on AArch64 (ADR 0023) |
| `include/nkern/nk_cpu.h` | 3.4c | `__chill` for AArch64: a short pause in a waiting loop |
| `include/nkern/nk_priv.h` | 3.4b | A thread's spare field `iSpare8` can hold an address: the tests keep the thread's name there |
| `euser/us_parse.cpp` | 4.15 | The list of a date's parts starts empty: later code reads past what was filled |
| `ewsrv/ws_main.cpp`, `drivers/edisp/epoc/generic/wd_generic.cpp`, `include/d32video.inl` | 4.15 | Whole addresses |

| File in `kerneltest/e32test/nkernsa/` | Task | Change |
| --- | --- | --- |
| `nktest_lib.mmp` | 3.4b to 3.4d | AArch64 branch, without `diag.cpp` |
| `main.cpp` | 3.4b to 3.4d | Tests the heap first; prints how many checks failed |
| `utils.h`, `testutils.cpp` | 3.4b | The `TEST_RESULT` macros count checks and failures |
| `nkutils.cpp` | 3.4b | Whole address for the thread's name. Fixes `WaitWithTimeout`, which returned the result of an earlier wait when it did not have to wait |
| `tlsf.cpp` | 3.4b | Whole addresses; smallest block of 32 bytes on 64-bit; the board gives the heap on AArch64; new `TestMemoryAllocator` |
| `kprintf.cpp` | 3.4b | Whole addresses; no ROM header on AArch64; the print buffer is aligned, as trace data must be |
| `init.cpp`, `fastsem.cpp` | 3.4b | Whole addresses |
| `threadbasic.cpp` | 3.4c, 3.4d | New `OneCoreTests`. Whole addresses. With one core: timeslices are measured from a tick, no waiting while holding a fast mutex, no checks that need a second core or an inherited priority number |
| `testdfc.cpp` | 3.4d | Whole addresses; a wrong order of DFCs counts as a failure; a wait reads its value every time; with one core, the kernel is unlocked after `RawAdd` from a thread |
| `fastbuf.cpp` | 3.4d | The reader cannot wait for ever at the end; the pipe is freed. With one core: timeslices, a small pipe, fewer values |
| `benchmark.cpp` | 3.4d | The compiler cannot remove the loop that is timed |
| `fastmutex.cpp` | 3.4c | Whole addresses. With one core: no wait for a thread that does not exist, a random delay before each interruption, fewer rounds, no tests that move a thread to another core |

| File in `halservices/hal/` | Task | Change |
| --- | --- | --- |
| `inc/hal_data.h` | 4.1 | Names for AArch64 and for Noon OS |
| `src/hal_main.cpp`, `src/userhal.cpp` | 4.1 | Numbers in the place of addresses are widened; the click volume's limit is read |

| File in `userlibandfileserver/fileserver/` | Task | Change |
| --- | --- | --- |
| `sfile/`: `Sf_plugin_util`, `sf_dir`, `sf_file`, `sf_file_cache`, `sf_fmt`, `sf_local`, `sf_nbs`, `sf_obj`, `sf_plugin`, `sf_plugin_ops`, `sf_raw`, `sf_request` and `sf_svr.cpp`, `sf_std.h` and `.inl`; `inc/F32plugin.h` | 4.2 | A request's own value, 64 bits, held two halves of 32: it now holds two whole values |
| `sfile/`: `sf_cache`, `sf_cache_man`, `sf_dat`, `sf_debug`, `sf_ext`, `sf_inflate`, `sf_ldr`, `sf_memory_man`, `sf_notifier` and `sf_ses.cpp`, `sf_cache.h`; `sfsrv/cl_ftext.cpp`; `inc/`: `f32file.h`, `f32fsys.h` and `.inl` | 4.2 | Whole addresses |
| `inc/f32image.h`, `sfile/sf_image.h`, `sfile/sf_lepoc.cpp` | 4.2 | The format of a program file on AArch64: 64-bit addresses in the header, the export directory, the imports and the relocations |
| `inc/f32image.h`, `sfile/sf_lepoc.cpp` | 4.6, 4.7 | The new kind of relocation; the common ABI is accepted (ADR 0038) |
| `fs_utils/bit_vector.h`, `sfat32/`: `common_constants.h`, `inc/sl_std.h`, `fat_table32.cpp`, `ram_fat_table32.cpp`, `sl_fatcache.cpp`, `sl_mnt.cpp` | 4.10 | Whole addresses; `operator new` takes `T_Size` |
| `sfile/sf_utl.cpp`, `sfsrv/cl_notification.cpp` | 4.2 | No reading of more bytes at once than the address allows (ADR 0024) |
| `srom/sr_rom.cpp`, `sfile/sf_lepoc.cpp` | 4.3 | Entries of a ROM folder end at a multiple of 8 (ADR 0033) |
| `estart/estart.cpp`, `etshell/ts_edshl.cpp` | 4.17, 4.18 | Whole addresses |

| File in `kerneltest/e32test/` | Task | Change |
| --- | --- | --- |
| `active/`: `t_cact`, `t_ctimer`; `buffer/`: `ANY_PTR_ARR`, `t_farray`, `t_huff`, `t_lex`; `heap/`: `t_heap`, `t_heap2`, `t_heappagealloc`, `t_heapstress`; `prime/`: `t_rwlock`, `t_sem`; `system/t_trap`, `thread/t_thread.cpp` | 3.41 | Whole addresses |
| `buffer/bin_srch.cpp` | 3.41 | An array of `TInt64`: `TInt32` is `TInt` here, and that array lacks what is tested |
| `buffer/t_que.cpp`, `t_sque.cpp` | 3.41 | Links at offsets in steps of a pointer's size |
| `buffer/t_buf`, `t_hashtab`, `bench/t_svr`, `mmu/t_chunk.cpp`, `mmu/d_gobble.h`, `freeram.h` | 4.1 | Whole addresses; `TRealX` goes to `Format` as plain bytes |
| `datetime/t_time.cpp`, `prime/t_timer.cpp` | 4.1 | A status is read again in each turn of a loop |
| `bench/`: `t_svr`, `t_svr2`, `t_svr5`; `buffer/t_match`, `dll/t_staticdata`; `misc/`: `d_ipccpy`, `t_cputime`, `t_destruct_slave`; `mmu/d_gobble`; `secure/`: `d_sldd`, `t_ipcsafety`, `t_smessage`, `t_sobject`, `t_sserver`, `t_sthread`; `system/`: `d_kucopy`, `t_kucopy` | 4.4 | Whole addresses |
| `misc/t_ipccpy.cpp`, `bench/t_svr.cpp`, `random/t_securerng.cpp`, `stack/t_stacksize.cpp` | 4.4 | Sizes on 64-bit: descriptors, a small heap, doubled stacks |
| `dll/`: `d_export`, `d_import`, `d_ldrtst` (`.cpp` and `.h`); `mmu/t_wsd_dl3.cpp`, `t_wsd_tst.cpp` | 4.8 | Whole addresses |
| `dll/t_xxver2.cpp`, `misc/testexclusions.h`, `secure/t_suser.cpp` | 4.10 | Versions on AArch64; a copy from the ROM is read-only; whole addresses |
| `../f32test/`: `ext/t_testext.cpp`, `manager/t_proc.cpp`, `server/`: `t_blockmap`, `t_corruptlog`, `t_dcallcaps`, `t_file`, `t_fman`, `t_scan`, `t_sysbin` | 4.10 | Whole addresses; what an empty disk and a read-only ROM answer |
| `heap/t_heap.cpp`, `t_heapstress.cpp` | 3.41 | A heap starts at a multiple of 16; a tenth of the time |
| `group/t_messge.mmp` | 3.41 | Local variables start at zero: the test compares some that nothing has set |
| `../f32test/server/t_misc.cpp` | 4.18 | Whole addresses of files in the ROM |

New files, by Noon OS:

| File in `kernel/eka/` | Task | What it is |
| --- | --- | --- |
| `include/nkern/aarch64/nk_plat.h` | 1.4a, 2.4, 2.5 | The AArch64 part of the nanokernel's headers; the saved registers of a thread (ADR 0020) |
| `include/kernel/aarch64/aarch64.h` | 1.5a, 2.2, 2.4 | Processor header; the stub macro (ADR 0014); saved registers; interrupt handler |
| `include/memmodel/epoc/flexible/aarch64/mmboot.h` | 3.1 | The memory map and table entries (ADR 0023) |
| `nkern/aarch64/nk_entry.S`, `ncglob.cpp` | 1.5a, 2.2, 2.4 | Entry code and global data |
| `nkern/aarch64/ncthrd.cpp`, `ncthrd.S` | 1.5a, 2.5, 2.6, 3.38 | Thread creation and exit |
| `nkern/aarch64/ncutils.cpp` | 1.5a, 2.4 to 2.7, 3.4b | First setup, `SetIrqHandler`, `BTrace::Out`, `BTrace::OutX`, `BTrace::OutBig`, `NKern::FastCounter`, idle |
| `nkern/aarch64/ncsched.cpp`, `ncsched.S` | 1.5a, 2.1, 2.4, 2.6, 2.7, 3.38 | Interrupts off and on, kernel lock, start and end of an interrupt, thread switch (ADR 0021), floating-point registers |
| `nkern/aarch64/vectors.S`, `vectors.cpp` | 2.2, 2.4, 2.7, 3.22, 3.30, 3.38, 3.41 | Exception vectors (ADR 0017), interrupt entry (ADR 0019), exceptions of threads, system calls (ADR 0036) |
| `kernel/aarch64/entry.inl`, `v_entry.cpp`, `x_entry.cpp`, `d_entry.cpp`, `l_entry.cpp` | 3.16, 3.18 | Entry points of the variant, extensions, drivers and kernel libraries |
| `compsupp/aarch64/`: `cppabi.h`, `cxxabi.cpp`, `unwind.cpp`, `unwind_regs.S` | 4.5b | C++ exceptions, which leaves are made of (ADR 0040) |
| `euser/epoc/aarch64/`: `uc_exe`, `uc_dll`, `uc_i64`, `uc_realx`, `uc_exec`, `uc_utl.cpp`, `uc_start.S`, `uc_dllentry.S`, `statics.inl` | 3.35 to 3.39, 4.4, 4.5b, 4.6 | The user library's processor files: entry points, 64-bit and software numbers, system calls (ADR 0037) |
| `common/aarch64/atomics.cpp` | 1.5a, 2.1, 3.2, 3.4, 3.4b, 3.35 | Atomic and bit functions |
| `../../kerneltest/e32test/nkernsa/aarch64/aarch64utils.cpp` | 3.4b to 3.4d | What the nanokernel tests need from the processor |
