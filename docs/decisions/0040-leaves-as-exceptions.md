# ADR 0040 — A leave is a C++ exception

Date: 2026-12-31. Status: Accepted. Task 4.5b. Replaces "Leaves jump back" in ADR 0037.

## Context

A leave jumped back to its `TRAP` with the registers that were saved there (ADR 0037). Then a
variable that the trapped code changed could have its old value again. Symbian's own server
framework, `CServer2`, counts on the new one: it lost a session at each failed connection.
Symbian^3 on ARM uses C++ exceptions, and its sources have both ways behind one macro,
`__LEAVE_EQUALS_THROW__`.

## Decision

**User mode does what Symbian does on ARM.** `User::Leave` throws an `XLeaveException` and `TRAP`
is a `try` with a `catch`. All of that is Symbian's own code. The kernel has no exceptions.

**The runtime is ours, in `kernel/eka/compsupp/aarch64/`.** Symbian's reads the tables of 32-bit
ARM, and Clang writes others for AArch64. It has 1100 lines: `unwind.cpp` reads the tables,
`unwind_regs.S` saves and loads the registers, and `cxxabi.cpp` has what the compiler calls. It
looks for the handler and cleans up in one pass, not two.

**It lives in `euser.dll`,** not in a DLL of its own as on ARM (`drtaeabi.dll`). Each would need
the other, and every program has `euser.dll` anyway.

**The tables are in the ROM,** with the code. The ROM's header leads to a list of the programs by
address, and each program's header to its tables, as in Symbian. A program from a file is found
through the kernel.

**A leave needs no memory from the heap.** Each thread has room for four small exceptions on its
stack.

**The compiler's addresses in `.data`.** Clang puts them there although they never change, which
would give almost every DLL a data page in each process. User code is compiled with
`-fdata-sections`, so that `.data` has nothing else, and the ROM builder puts it with the code. It
refuses a program that has a variable there.

## Alternatives

- `volatile` where it matters: nobody can say where that is.
- LLVM's libunwind and libc++abi: several times as large, and made for a system with C++ headers.
- No optimisation of variables around a `TRAP`: Clang has no such option.

## Consequences

- A local C++ object is destroyed when a leave passes over it, as on ARM.
- `try`, `throw` and `catch` work for every type. `dynamic_cast` and `typeid` still do not: code
  is compiled without them (`-fno-rtti`).
- The tables add 8 % to the code in the ROM of the tests. A `TRAP` without a leave costs less than
  before.
- A leave costs more than a jump: the tables are read for each function on the way. Not measured.
- An exception cannot pass a function written in assembly without `.cfi` lines. The thread ends
  then.
- An exception that nobody catches ends the thread with `KErrAbort`, and a leave without a `TRAP`
  with the panic USER 175, both as on ARM.
