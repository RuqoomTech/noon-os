# Noon OS — Phase 4 log

Newest first. One entry per finished task: date, task, what changed, what's next.

- 2026-12-31 — Tasks 4.6, 4.7 and 4.8, programs from a file (ADR 0038).
  - `elf2e32.py` writes program files in Symbian's format with 64-bit addresses. What it shares with
    `rombuild.py` is in `programs.py`.
  - `run.py e32ram` is new: the same tests as `e32test`, each with its DLLs as a file that the loader
    copies to memory and corrects. The list of tests is now in `rom/e32test.iby`, for both.
  - Of Symbian's loader tests these run now: `t_tdlla` (DLLs and a program that need each other),
    `t_nestedload`, `t_tdll12`, `t_tstart`, `t_import_ldd`, `t_tls`, and the data of DLLs,
    `t_wsd_tst_*`. The programs with versions in their names are built and wait for `t_xxver2`.
  - Found: the ROM builder gave two DLLs data in one block of the kernel's address allocator, so that
    a program could load only one of them; Clang removed a check of an address's lowest bit when the
    kernel sorted its loaded DLLs; the loader did not accept a file of our kind (`EABI`).
  - The build: `VERSION`, with `explicit`, and `{1.1}` in a library's name; `ARMFPU` has no effect.
  - Changed in Symbian's tests: `t_wsd_tst` compares whole addresses, and takes 8 bytes for one
    where it took 4. Changed expectations in ours: 182 programs, 114 before; user code has `-fPIE`.
  - Waiting: `t_loadfail`, `t_xxver2` and `t_path` copy files to C: (4.10); `t_platsecconfig` waits for
    a key at its end (4.15). `t_tls` wants a DLL that is unloaded, so it runs only from a file.
  - Not covered: `t_oe*`, prebuilt for 32-bit ARM; `t_dllwsd*` and `t_wsdextension`, for Windows;
    paging, so the paged and the unpaged programs of `t_wsd` do the same.
  - Check: 88 of 88 tests from the ROM and 89 of 89 from files, in release and in debug. A loaded
    program is compared byte by byte with what the linker makes for that address (`test_elf2e32.py`).
  - Next: task 4.9, a disk in memory.

- 2026-12-31 — Task 4.5b, a leave is a C++ exception (ADR 0040).
  - `TRAP` and `User::Leave` are now Symbian's own version for ARM. The runtime for AArch64 is new,
    in `compsupp/aarch64/`. The saved registers of ADR 0037 are gone: `uc_trp.cpp`, `uc_trap.S`.
  - The ROM builder keeps the compiler's tables of user programs and writes Symbian's list of them.
    The kernel does not know the DLLs of the first process by address, so the list is needed.
  - `t_svr5` passes, but for one check: a program that calls itself the window server must be stopped,
    and there is no window server yet. It is marked for task 4.15.
  - `t_leave` also tests: changed variables, destroyed objects, exceptions of eight types, throwing
    again, a leave out of an exception handler, and what nobody catches.
  - Changed expectations: none in Symbian's tests. The unit tests cover the new list and tables.
  - Check: 79 of 79 tests in release and in debug.
  - Not covered: exceptions through a program from a file (4.7); `dynamic_cast` and `typeid`.
  - Next: task 4.6, E32Image64.

- 2026-12-31 — Tasks 4.4 and 4.5, messages between processes, and programs from the ROM.
  - 28 more of Symbian's tests pass, 79 in all: sessions, message queues, properties, condition
    variables, copying another program's memory, chunks, and programs that start other programs.
    The ROM has their helper programs, DLLs and drivers.
  - Found in our own work:
    - The ROM builder sorted names with capitals. The file server searches with small letters, where
      `_` comes first: `t_property.exe` was not found next to `t_prop_ldd.ldd`.
    - The kernel read a descriptor of another program wrongly when 12 bytes of it were left to read.
    - 64-bit code needs larger stacks: the kernel doubles them (ADR 0039).
    - A DLL without data of its own could not keep a value for each thread (`Dll::Tls`).
  - The build: `edllstub.lib` for every DLL; `NOSTRICTDEF`; drivers get their second UID when the
    `.mmp` file does not say it; no locks around the first use of a static object, as on ARM.
  - `runner.cpp` sets the language settings, as Symbian's start-up program does. `t_time` and `t_lex`
    no longer do it themselves.
  - Changed expectations in Symbian's tests, all for 64-bit sizes: `t_stacksize` (stacks are
    doubled), `t_ipccpy` and `t_svr` (a `TPtr8` has 16 bytes), `t_securerng` (a heap of 8 KB, not
    2.25 KB). In ours: the ROM's order of names; 114 programs of `e32test`, 49 before.
  - Found and not fixed yet: `t_svr5` stops, because after a leave a variable has its old value
    (4.5b).
  - Waiting, marked in `rom/e32test.oby`: `t_tls` and `t_platsecconfig` load files from outside the
    ROM (4.7); `t_sobject` wants a physical device (4.9); `t_sserver`, `t_polsvr`, `t_sprocess`,
    `t_sthread`, `t_capsup` and `t_env` want a drive C: (4.10); `t_msgtxt`, `t_tparse` and
    `t_textnotifier` want the text window server (4.15).
  - Check: 79 of 79 tests in release and in debug.
  - Next: task 4.5b.

- 2026-12-31 — Tasks 4.2 and 4.3, the file server compiles and starts, and a part of 4.5.
  - `efsrv.dll` and `efile.exe`, with the loader inside, are built from Symbian's own files. The ROM
    starts the file server as its first program, and the file server starts `estart.exe`.
  - The tests no longer need our starter inside the kernel, `programs.cpp`: it is gone. For the tests,
    `estart.exe` is `user/runner.cpp`. It asks the loader for the test that `run.py` names, and says
    how it ended. `options.dll` in the kernel hands QEMU's option to it as a property.
  - `t_files`, ours: it lists the ROM, reads `euser.dll` in parts and compares it with the memory,
    and asks for files that are not there.
  - Found: Clang removed the kernel's check for an odd address, so that the kernel stopped when the
    loader asked for a program's code; two places read a number at an address that is not a multiple of
    its size; every line that a test printed asked the loader for the console again, and `t_memcpy`
    took four times as long.
  - The power manager wants a device: the serial port is one now, and a program can switch off.
  - The build: files of type `FSY`; a program with exports; the numbers of the exports are found
    without a `DEFFILE` line, so `euser.dll` has Symbian's own numbers; two features that Symbian^3 has
    are on (files over 2 GB, notes about changes); Clang keeps checks of `this`.
  - Changed expectations: the build tool's tests list the four programs `efsrv`, `efile`, `t_files` and
    the runner and the extension `options.dll`, and use `ani` as the type that is not supported.
  - Check: 51 programs pass in release and debug, all started by Symbian's loader.
  - Not covered: the parts of the loader for files outside the ROM (4.6, 4.7); drives other than Z.
  - Next: task 4.4, messages between processes.

- 2026-12-31 — Task 4.1, `hal.dll`.
  - `halcfg.py` writes the board's settings as C++, as Symbian's `halcfg.pl` did. For the template
    board both give the same tables. The settings of our board are in `virt/hal/`.
  - Six more of Symbian's tests run: `t_buf`, `t_hashtab`, `t_time`, `t_semutx`, `t_timer`, `t_inf`.
    `run.py e32test` takes several names.
  - Found by `t_hashtab`: a set of pointers wrote 8 bytes into the next element, because a size was
    compared with 12, three pointers of 4 bytes. It is fixed, and the rest of the kernel and the user
    library has no other comparison like it.
  - Found by reading: setting the click volume asked for the loudest value and gave the address 0 to
    put it in, a mistake of Symbian's.
  - Tests changed: `t_time` sets the language settings itself, as `t_lex`; `t_timer` stops Clang from
    reading a status only once; `t_buf` hands `TRealX` to `Format` as plain bytes. The build tool's
    own test lists seven programs more.
  - Check: 50 programs pass in release and debug.
  - Not covered: `t_chunk`, `t_svr` and `t_atomic` need the loader (4.5). Attributes of the screen,
    keyboard and mouse answer "not supported" until there are drivers.
  - Next: task 4.2, the file server compiles.
