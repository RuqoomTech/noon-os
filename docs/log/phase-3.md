# Noon OS — Phase 3 log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2026-12-31 — Task 3.42, the gate review. Phase 3 is done.
  - The review is in `PROGRESS.md`, and Phase 4 has its 20 tasks in `TASKS.md`.
  - The file server, the loader, the text window server and the shell have no assembly.
  - Next: Phase 4, task 4.1.
- 2026-12-31 — Tasks 3.35 to 3.37, 3.39 to 3.41 and 3.7b, the user library.
  - `euser.dll` compiles and links: 97 errors at first, all of them pointers cut to 32 bits, and
    `euser/epoc/aarch64/` has what was assembly ([ADR 0037](../decisions/0037-the-user-library.md)).
  - `user/hello.cpp` is now a normal program with `E32Main`. It prints its file name, the free
    memory and the time.
  - The heap of programs with its small and large blocks works in 64-bit (3.7b).
  - Symbian's own tests run: 43 programs of `kerneltest/e32test`, each on its own QEMU and four at
    a time, in about a minute. `kerneltest/programs.cpp` starts them, as there is no loader yet.
    `user/t_leave.cpp` adds what they do not ask: registers after a leave, nested traps, and the
    software numbers compared with the processor's.
  - Found by running: a fast system call lost its argument, so changing a thread's heap crashed the
    kernel; a heap with an alignment of 4 stopped the program.
  - The tests' changes: whole addresses, offsets in steps of 8 for links in queues, 16 for a heap's
    offset in a chunk, a shorter `t_heapstress`, and `t_messge` compared variables that nothing had
    set. `t_lex` sets the system's language settings itself, which a start-up program does later.
  - Check: all 44 pass in release and debug. The programs of before pass as they did, with 163
    checks of the full kernel. Of eight deliberate mistakes, seven were caught, four of them only
    after `t_leave` was made stricter. The eighth, 16 bytes too many after `RHeap::Reset`, makes
    no difference in any test. One build tool test changed: it lists the programs by name.
  - Not covered: `t_mqueue`, `t_property`, `t_condvar`, `t_buf` and others that need the loader or
    `hal.dll` wait for Phase 4. `t_mutex` and `t_hcomp` never end, so they are left out.
  - Next: task 3.42, the gate review.
- 2026-12-30 — Tasks 3.29 to 3.34 and 3.38, user mode.
  - Programs run in user mode, each in its own address space, and make system calls
    ([ADR 0036](../decisions/0036-user-mode.md)). Symbian's `exstart` starts the first process
    from the ROM: `user/hello.cpp`, which prints one line without `euser.dll`.
  - The build and the ROM builder know programs and DLLs in user space. `exe` was our name for
    programs without a ROM; those are now `standalone`. Two `.mmp` files with the same name
    stop the build, because their object files would mix.
  - `kerneltest` starts 21 processes from `user/usertest.cpp`. Pairs of them take turns for
    200 ms with different values in all registers and at the same addresses. Sixteen crash in
    different ways, and each ends alone, with Symbian's reason. No memory is left behind.
  - Check: `run.py kernel` prints the program's line; 163 checks pass in both builds. Leaving
    four floating-point registers or the thread register out of the switch is caught. Before
    the two programs of a pair really overlapped it was not: the test's own thread had a lower
    priority than they, so the first had ended when the second started.
  - Not covered: messages between programs and copying another program's memory (Phase 4).
  - Next: task 3.35, the user library.
- 2026-12-30 — Tasks 3.22 to 3.28, the full kernel starts.
  - `run.py kernel` starts the ROM and prints each step, to the idle loop. Memory model, first
    process, supervisor thread, timers, clock and extensions all start.
  - An exception in a kernel thread goes to Symbian's own handler, `Exc::Dispatch`, and any other
    stops the machine with a report: registers, thread, and the calls that led there, by name.
  - `run.py kerneltest` is an extension with checks of threads, exceptions, time, descriptors, heap,
    chunks, physical memory and hardware. `run.py kernelcrash` has five deliberate crashes.
  - Found by running, all 64-bit mistakes: a page's manager lost the top half of its address;
    objects of 68 bytes got addresses that a pointer may not have; comparing page table entries
    counted the permission bits above the address, also in the release build; `Kern::KUDesInfo`
    looked for a descriptor's fields in the wrong places.
  - The stacks of the kernel's first threads are 8 KB, before 4 KB: registers are twice as wide.
  - Check: 81 checks of the full kernel pass in release and debug, with all five crashes. The
    nanokernel programs pass as before: 33892 and 33926 checks, 15 crash cases, Symbian's tests.
    One build tool test changed: it lists the programs by name, and there are four more.
  - Not covered: user mode, more than one address space in use, paging, real caches.
  - Next: task 3.29, user mode.
- 2026-12-30 — Tasks 3.16 to 3.21, the kernel links and gets a ROM.
  - The full kernel links with nothing missing, so the planned list of stubs is not needed.
  - `rombuild.py` makes a ROM from Symbian's `.oby` format, and the ordinary build runs it
    ([ADR 0035](../decisions/0035-the-rom-and-the-start-up.md)). It has 16 tests on the PC.
  - The bootstrap maps the ROM, devices and first memory, fills in the super page and enters the
    kernel.
  - The board library gives the kernel its serial output, interrupts, tick, clock and power off.
  - Not covered: user programs with variables of their own in the ROM.
- 2026-12-30 — Tasks 3.10 to 3.15, the full kernel compiles.
  - The generator reads `ekern.mmp`, `kc_exe.mmp` and `memmodel.mmp`. All 202 source files of the
    build compile in release and debug. The ordinary build includes them, so CI fails as soon as one
    does not; there is no separate count to keep.
  - The kernel, its library and the memory model have their AArch64 files
    ([ADR 0034](../decisions/0034-the-kernel-on-aarch64.md)): page tables, reading and writing a
    program's memory, faults, the context of a thread, the kernel's start and process switches.
  - Two groups of silent mistakes are fixed: the list of waiting threads and the search for free
    addresses both lost the top half of a kernel address.
  - One mistake of Symbian's own: `DProcess::SetPaging` tested one bit where it meant two.
  - `lp64.py` reads the real build and fails on a place nobody reviewed. It found nothing new.
  - `_UNICODE` is now defined for the kernel too, as in Symbian's build. Two tests of the build
    tools changed for it and for `DEFFILE`, which the generator now accepts.
  - `known-warnings.txt` has eight new kinds of warning about style, each only for the files where
    it was read. No pointer warning is among them.
  - Check: the self-test passes the same 33561 checks in release and 33595 in debug, and all else
    as before.
  - Not covered: none of the new code has run yet. It runs from 3.20 on.
  - Next: task 3.16, link it.
- 2026-12-30 — Tasks 3.8 and 3.9, the ROM format and the system call list.
  - Every address in the ROM's structures is 64-bit, and the header keeps its 512 bytes
    ([ADR 0033](../decisions/0033-rom-format-and-system-calls.md)). `TCodeSegCreateInfo`, which
    describes a program to the kernel, and `ReadExportDir` follow.
  - `symbian/buildtools/rom/romformat.py` describes the same structures for the ROM builder. Its
    `--check` compares 9 structures and 91 fields with the compiler, also in CI.
  - `genexec.py` replaces `genexec.pl`. The build runs it. All three files it writes are the same,
    byte for byte, as those of the Perl script: 44 fast calls and 271 slow ones.
  - `u32exec.h` and `execs.h` have the AArch64 instruction and tables. All 281 stubs that programs
    call compile, each to one `SVC` and a return.
  - Check: everything else passes as before.
  - Not covered: nothing answers a system call yet (stage H). The tables compile with the kernel
    in 3.13.
  - Next: task 3.10.
- 2026-12-30 — Task 3.7a, the kernel's heap.
  - Cells are aligned to 16 bytes and block sizes keep 32 bits
    ([ADR 0032](../decisions/0032-the-heap.md)). The changes are in Symbian's own `heap_hybrid.cpp`,
    `heap_hybrid.h`, `dla.h`, `debugfunction.cpp`, `alloc.cpp` and `e32cmn.h`.
  - Two bugs that the compiler says nothing about: a leftover too small to be a block, and a heap
    that kept one page too many when it shrank.
  - `selftest/kernelheap.cpp` is new: the size of every cell from 0 to 600 bytes, 20,000 random
    requests, growing and shrinking, limits, the mutex, trace records, damage that must stop the
    kernel, and the debug build's help. `Attempt` in `registers.S` lets a test go on after a fault.
  - Check: the self-test passes 33561 checks in release and 33595 in debug, and everything else as
    before. Of 43 deliberate mistakes 37 were caught, three of them only after a test was added.
    The other six change nothing in the kernel's heap: another check covers the same case, or only
    the heap for programs uses the line.
  - `lp64.py` counts 336 warnings, before 509.
  - Not covered: a real chunk and a real mutex (3.24, 3.25). A fixed heap that is full stops the
    kernel, as in Symbian.
  - Next: task 3.8. The heap for programs, 3.7b, moves behind 3.28, because the kernel boots
    without it. Omar asked to go straight through to the boot, without a stop for each plan.
- 2026-12-30 — Task 3.6b, text formatting.
  - `euser/us_des.cpp` reads its arguments with `VA_ARG`, on every processor, and no longer walks
    through memory ([ADR 0031](../decisions/0031-text-formatting.md)). `include/gcc.h` has a new
    macro, `VA_COPY`.
  - `Kern::AppendFormat` in `kernel/sutils.cpp` prints 16 digits for `%M`, `%m`, `%T` and `%G`.
  - `selftest/format.cpp` and `kernelformat.cpp` are new: every letter of both formatters, padding,
    widths from the arguments, arguments out of order, up to 40 arguments, a text that is too
    long, and wrong formats. What the user-code tests share is now in `text.h`.
  - Found: Clang refuses to pass a `TRealX` to `Format` in Symbian's own C++98 files. Noted for
    task 3.36.
  - Check: the self-test passes 31715 checks in release and 31729 in debug; Symbian's nanokernel
    tests pass as before. Of 63 deliberate mistakes the test caught 59. The other four change no
    text: one only costs time, one reads a number in a wider slot, and two cut a pointer to 32
    bits, which every address of our memory map survives.
  - `lp64.py` counts 509 warnings, before 516.
  - Not covered: `%G`, which only the kernel for several cores has; the ARM and x86 builds; and
    real numbers as decimals (Phase 4 or 5). The kernel's test uses the text classes built as user
    code until task 3.11.
  - Next: task 3.7, the heap.
- 2026-12-30 — Task 3.6a, Symbian's text classes as user code.
  - The build makes libraries of user code, `TARGETTYPE lib`
    ([ADR 0030](../decisions/0030-user-code.md)).
  - The headers that every program includes compile for AArch64: `e32std`, `e32base`, `u32std.h`,
    `d32locd` and `u32exec.h`, the last one without the system calls.
  - `des8.cpp`, `des16.cpp`, `us_lex8.cpp`, `us_lex16.cpp` and the Unicode tables compile. The
    tables were not in the plan. With them the test uses Symbian's own upper and lower case.
  - `selftest/text.cpp` and `text.mmp` are new: searching, matching, editing, numbers, text on
    the heap, `TLex`, characters of two 16-bit units, and `new` in all its forms.
  - Found: three compiler settings were missing. Clang left out the test for a full heap after
    `new`, made wide characters of 4 bytes, and called a `delete` that Symbian does not have.
  - Found: `LocateReverseF2` in Symbian folds the text but not the character it looks for. It is
    left as it is.
  - Check: the self-test passes 31588 checks in release and 31602 in debug; Symbian's nanokernel
    tests pass as before. Of 90 deliberate mistakes, the test caught 84, two of them only in the
    debug build, and the compiler stopped 3. The other three are in code that user programs do
    not reach.
  - `lp64.py` counts 516 warnings, before 636.
  - Not covered: collation, the sorting of text by a country's rules (3.11), and the kernel's own
    build of the text classes (3.11). The heap, panics and some character functions stand in for
    the user library's.
  - Next: task 3.6b.
- 2026-12-30 — Task 3.5, message arguments with 64 bits.
  - `TIpcArgs`, `RMessage2` and the kernel's `RMessageK` hold whole pointers
    ([ADR 0029](../decisions/0029-message-arguments.md)). Changed in place: `e32cmn.h`,
    `e32cmn.inl`, `kern_priv.h` and `kernel/sipc.cpp`.
  - `selftest/messages.cpp` is new. It compiles Symbian's `sipc.cpp` and follows arguments from
    `TIpcArgs` to the server's `RMessage2`. It checks descriptors, a disconnection, the spare
    field, and which handles are refused.
  - The build reads `OPTION CLANG` and `LINKEROPTION CLANG` in an `.mmp` file. Only the self-test
    uses them, to leave out functions that nothing calls.
  - The three exceptions for `e32cmn.inl` in `known-warnings.txt` are gone. `lp64.py` counts 636
    warnings, before 665.
  - `.gitignore` leaves out Python's `__pycache__` folders again. Since the move to `symbian/`,
    git had shown them as new files.
  - Check: the self-test passes 31368 checks in release and 31381 in debug; Symbian's nanokernel
    tests pass as before. Of 27 deliberate mistakes, the compiler stopped 8 and the test 17. The
    other two change nothing: every kernel address has the same top half, and `RMessage2` has
    the same layout with a 32-bit spare field.
  - Not covered: the system call itself (3.30), and a message between two programs (Phase 4).
    The functions around the kernel stand in for the real ones in the test. Descriptors of
    16-bit text are only compiled in user programs, so the test does not reach them.
  - Found: `TDesHeader` keeps half of a text's address. That is now part of task 3.12.
  - Next: task 3.6.
- 2026-12-30 — Task 3.4d, Symbian's DFC and pipe tests and benchmarks.
  - `testdfc.cpp`, `fastbuf.cpp` and `benchmark.cpp` are updated in place. That finishes
    Symbian's nanokernel tests for one core. No fault was found in the nanokernel.
  - Faults in the tests, now fixed. A wrong order of DFCs was printed but not counted as a
    failure. One wait read a value only once, because it was not `volatile`. The compiler removed
    the loop of the first benchmark, which then never ended. The pipe's reader could wait for
    ever at the end.
  - On one core: the pipe's threads take turns by timeslice, the pipe has 32 entries and carries
    about 65,000 values, so that it fills and empties often. After `RawAdd` from a thread, the
    test unlocks the kernel: only the kernel for several cores promises to run the DFC at once.
  - The benchmarks check nothing. With the clock of ADR 0028 they count instructions, 16 ns for
    each; `run.py nktest --show` prints them.
  - `OneCoreTests` in `threadbasic.cpp` is new and closes the three gaps of 3.4c.
  - Our self-test lost what these tests cover: two mutex checks, the kill tests and one DFC
    check.
  - Check: 173109 checks pass in release and 187916 in debug; the self-test has 31293 and 31306.
    All 25 deliberate mistakes were caught, 9 of them mistakes that the removed checks were for.
  - Not covered: Symbian's DFC stress test, which needs the kernel for several cores. The tests
    for spin locks, tied events and interrupts between cores are built, but do nothing on one
    core. `diag.cpp`, a crash debugger, is left out.
  - Next: task 3.5.
- 2026-12-30 — Task 3.4c, Symbian's thread and fast mutex tests.
  - `threadbasic.cpp` and `fastmutex.cpp` are updated in place and run in `run.py nktest`.
    No fault was found in the nanokernel.
  - The tests run on a clock that counts instructions
    ([ADR 0028](../decisions/0028-steady-clock-for-tests.md)). `run.py` prints a summary;
    `--show` prints everything.
  - Four faults in the tests, fixed for one core. One test waited for ever for a thread that
    only a kernel for several cores has. The main thread slept and waited while it held a fast
    mutex, which Symbian's kernel forbids and its debug build stops. Timeslices were measured
    from the middle of a tick. The suspend and kill tests always interrupted the same places; a
    random delay of up to one round now spreads them evenly.
  - Left out on one core: 15 tests that move a thread to another core, the parts that need a
    second core, one check of a dead thread's core, and four checks of an inherited priority
    number. Symbian's single-core kernel runs the holder of a mutex without changing its number.
  - Fewer rounds on one core, because each takes a tick or more: 1000 in each suspend and kill
    test, not 100000, and shorter waits in the priority inheritance test.
  - Check: 106780 checks pass in release and 121608 in debug. Of 20 deliberate mistakes in the
    thread switch, timeslices, mutexes, suspend and kill, 16 were caught. One changed nothing.
  - Not covered, for 3.4d: raising a thread's priority above the caller's; killing a thread and
    releasing a mutex in one step; a new timeslice after a wait. All three are Symbian's own code.
  - Next: task 3.4d.
- 2026-12-30 — Task 3.4b, Symbian's own nanokernel tests run, semaphores first.
  - `py -3 symbian/qemu/baseport/virt/run.py nktest` runs them. The tests are Symbian's files in
    `kerneltest/e32test/nkernsa`, changed in place. New are an `aarch64` folder there, beside
    `arm` and `x86`, and the board's `nktest.mmp`, which was not in Symbian's release.
  - The tests only printed a failure and went on. They now count checks and failures, and
    `run.py` reads the count.
  - A mistake in Symbian's tests, not in the port: `WaitWithTimeout` returned the result of an
    earlier wait when the semaphore was already signalled. Three checks failed because of it.
    By reading, ARM has the same problem: only a file that they all share resets the field. Fixed.
  - The tests' heap assumed blocks of at least 16 bytes, but a free block takes 32 on 64-bit.
    Three deliberate mistakes there went unnoticed, so the heap now has a short test of its own
    that uses Symbian's `ConsistencyCheck`, which nothing called.
  - New in the nanokernel: 11 atomic functions, `NKern::FastCounter` and `BTrace::OutBig`.
  - Our programs that do without Symbian's `KPrintf` get a stand-in from `standin.cpp`.
  - Check: 1060 checks pass in release and in debug, with a million semaphore waits. The
    self-test has 31323 and 31336. Demo, hello and all 15 crash cases pass. All 26 deliberate
    mistakes were caught.
  - Not covered: the order that the atomic functions promise, which one core cannot show, and
    `__e32_memory_barrier` and `__e32_io_completion_barrier`, which nothing calls yet. The `arm`
    and `x86` versions of the changed test files are not built.
  - Next: task 3.4c, the thread and fast mutex tests.
- 2026-12-30 — Task 3.4a, the memory functions move into Symbian's own file.
  - `common/aarch64/cmem.cpp` is gone. The nanokernel builds Symbian's `common/mem.cpp`, so it
    also gets `memcpy`, `memmove` and `memcompare`, which we had not written
    ([ADR 0027](../decisions/0027-one-source-tree.md)).
  - Changes to `mem.cpp`: it builds without the full kernel, its alignment checks look at whole
    addresses, and `memset` still fills 8 bytes at a time, as ours did.
  - Without the full kernel there are no panics, so in the debug build a wrong call to `wordmove`
    or `memcompare` stops the processor, much as Symbian's ARM version does.
  - The other files in the `aarch64` folders stay. Symbian keeps one folder for each processor,
    and there is no original that ours could go into.
  - Check: 31292 checks pass in release and 31305 in debug, with the demo, hello and all 15
    crash cases. New tests copy between every pair of positions, overlapping or not. All 13
    deliberate mistakes were caught.
  - Also fixed: `assets.py --check` failed now and then, because two plugins share a name and
    came out in either order (noted in the Phase 1 log). The UID now decides.
  - Not covered: `mem.cpp` in the full kernel and in `euser`, which do not build yet.
  - Next: Symbian's own nanokernel tests, if Omar agrees, or task 3.5.
- 2026-12-30 — One source tree. Not a numbered task; Omar asked for it.
  - The `noon/` folder is gone: the QEMU board is in `symbian/qemu/baseport/virt/`, the build in
    `symbian/buildtools/sbsv3/` and the audit scripts in `symbian/buildtools/audit/`.
  - New rule: change Symbian's own file when there is one, and add a file only when there is none
    ([ADR 0027](../decisions/0027-one-source-tree.md)).
  - Check: all 8 programs, release and debug, are the same as before, except for one file name
    inside the debug self-test. The demo, self-test, hello, crash cases, script tests and audits
    pass from the new places.
  - Next: task 3.5.
- 2026-12-30 — Task 3.4, arrays and handle tables.
  - `RArray<TInt>` and `RArray<TUint>` have 4-byte entries again. `RPointerArray` and the handle
    table keep whole addresses ([ADR 0026](../decisions/0026-arrays-and-handle-tables.md)).
  - Two bugs that the 64-bit notes did not list: the size limit of a pointer array was twice
    what the heap accepts, and sorting an `RArray` could keep an entry with a pointer at an
    address that is not a multiple of 8.
  - Two missing AArch64 functions, `__e32_atomic_cas_rlx32` and `__e32_bit_count_32`.
    `operator new` takes a 64-bit size in 5 more places, which the kernel's headers need.
  - The self-test compiles Symbian's `array.cpp` and `objectix.cpp` and compares them with
    plain lists, using addresses that share their low half. It fills the largest handle table,
    and changes a table in the middle of its copy to a larger one.
  - Check: 14889 checks pass in release and 14902 in debug, with the demo, hello and all 15
    crash cases. All 26 deliberate mistakes were caught, one by the compiler and two only after
    a test was added for each.
  - Not covered: the kernel's own heap, mutex and objects, which do not build yet. The test has
    stand-ins, and one thread, so real concurrent use of a handle table is not tested.
  - Next: task 3.5.
- 2026-12-30 — Task 3.3, the nanokernel in the top half. Stage A is done.
  - Every program runs at Symbian's addresses: code in the ROM area, data and the stack in
    kernel data, devices in the device area
    ([ADR 0025](../decisions/0025-programs-in-the-top-half.md)).
  - `start.S` jumps to the top half and switches the bottom half off. The nanokernel's own code
    did not change.
  - The self-test checks every page of code and data, where the program runs, and that the
    physical addresses no longer work. The crash case for the top half became one for the
    bottom half.
  - Check: 5824 checks pass in release and 5837 in debug, with the demo, hello and all 15 crash
    cases. Of 40 deliberate mistakes, 38 were caught, one of them by the linker script and one
    only after a check of TTBR0_EL1 was added. The other two, not dropping old translations and
    not clearing `.bss`, make no difference in QEMU.
  - Not covered: real caches, as in 3.2.
  - Next: task 3.4.
- 2026-12-30 — Task 3.2, MMU and caches on.
  - `noon/baseport/virt/mmu.cpp` builds the tables and switches on. `start.S` calls it before
    anything else ([ADR 0024](../decisions/0024-mmu-on.md)).
  - A null pointer now crashes, and so do writing to code or constants and running data.
  - The self-test asks the processor how every page of the program, all RAM and the devices
    are mapped, and compares it with the tables. It also reads the control registers.
  - Six new crash cases. Four old ones now say "not mapped": the address after the end of RAM
    has no table entry any more.
  - Check: 4944 checks pass in release and 4959 in debug, with the demo, hello and all 15
    crash cases. Of 31 deliberate mistakes, 29 were caught, three of them only after a check
    of TCR_EL1 was added. The other two, not clearing old translations and leaving out the
    last barrier, make no difference in QEMU.
  - Not covered: real caches. QEMU does not imitate them, so a missing cache operation would
    not show.
  - Next: task 3.3.
- 2026-12-29 — Task 3.1, the memory map.
  - The AArch64 `mmboot.h`: Symbian's own ARM map, 2 GB for each program and 2 GB shared,
    with the shared addresses moved to the top of the 64-bit space
    ([ADR 0023](../decisions/0023-memory-map.md)). Page table entries are 64-bit, and
    physical addresses stay 32-bit.
  - The task list's first idea, 4 GB each, does not work for programs in the ROM: the linker
    refuses code and data that far apart.
  - The page directories and the page records changed places, because the records doubled in
    size.
  - Check: [memory-map.md](../research/memory-map.md) covers every constant of the x86 and ARM
    headers; a script compared the names. The self-test's new file checks the map when it is
    compiled, and refused all 36 deliberate mistakes. The demo, self-test (4761 checks in
    release, 4774 in debug) and crash checks still pass.
  - Not covered: no program uses the map yet, so nothing here has run.
  - Next: task 3.2.
- 2026-12-29 — The task list for Phase 3.
  - 42 tasks in 8 stages, in `docs/TASKS.md`. The estimate was 39 to 75.
  - The loader, `elf2e32` and messages between processes move to Phase 4
    ([ADR 0022](../decisions/0022-phase-3-scope.md)).
  - Next: task 3.1.
