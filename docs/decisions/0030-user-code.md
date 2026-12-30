# ADR 0030 — How user code is built

Date: 2026-12-30
Status: Accepted

Until task 3.6a we compiled only kernel code. Symbian's text classes are the first part of the
user library that we build and run. This settles how the build treats such code, and two compiler
settings that Symbian's source depends on.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| `TARGETTYPE lib` | A library of user code, as in Symbian. `klib` stays the one for the kernel | An `.mmp` file already says which kind it is |
| Floating point | User code may use the floating-point registers. Kernel code may not (`-mgeneral-regs-only`) | Without them the compiler refuses to pass a `TReal`. The compiler also uses them to copy text faster |
| `_UNICODE` | Set for user code, not for kernel code | `TDesC`, `TLex` and `_L` are the 16-bit ones in Symbian's user code and the 8-bit ones in its kernel |
| `-fshort-wchar` | For all C++ code | `_L`, `_S` and `_LIT` divide the size of `L"..."` by 2. Clang's own wide characters have 4 bytes here |
| `-fcheck-new` | For all C++ code | See below |
| `-fno-sized-deallocation` | For our own C++17 files | C++14 and later call a `delete` that takes a size. Symbian has none |

## Why `-fcheck-new`

Symbian reports a full heap by returning NULL from `new`, and builds objects with
`new(User::Alloc(size)) HBufC8(0)`. The constructor must not run on a NULL address. Today's C++
lets the compiler assume that such a `new` never gives NULL, and Clang then leaves out the test.
`HBufC8::New` wrote to address 0 when the heap was full, and code that tests the result of a
`new` could lose that test too. The flag restores what Symbian expects, in the kernel as well.

## Consequences

- The self-test turns the floating-point registers on while it runs user code. Saving them for
  each thread is task 3.38. Until then only one thread may use them.
- User code cannot make system calls yet: `u32exec.h` leaves out the list of calls on AArch64
  until task 3.9. Code that needs one does not compile.
- `include/u32std.h`: `TPlatSecDiagnostic` keeps whole addresses in its two arguments.
