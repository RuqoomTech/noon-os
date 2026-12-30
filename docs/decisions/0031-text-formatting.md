# ADR 0031 — How text formatting reads its arguments

Date: 2026-12-30
Status: Accepted

`TDes8::Format`, `TDes16::Format` and their relatives share one piece of code, `euser/us_des.cpp`.
It took the address of the argument list and walked through memory, by each argument's size and
alignment. On AArch64 the first arguments are in registers, real numbers in registers of their
own, and the list is a structure with a place in each area. The walk cannot work.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Reading | `VA_ARG`, on every processor. The walk is gone | It is the only way that works on AArch64, and it works on the others too |
| What is kept for each argument | Its type, one of five, in place of its size and alignment | A size does not say which registers hold it |
| Arguments out of order (`%$2$d`) | As before, a second pass over the format. It copies the list, steps over the arguments before the wanted one and reads it | A list can only be read forwards |
| `VA_COPY` | Added to `include/gcc.h`, beside `VA_START` and `VA_ARG` | Symbian had no way to copy a list |
| `%M`, `%m`, `%T` and `%G` in the kernel | Print all the digits of an address: 16 here | They printed 8 |
| `%x` | Reads 32 bits, as before. A whole address needs `%Lx` in user code and `%lx` in the kernel | Its argument is a `TUint` |

## Consequences

- The 126 trace lines that print an address with `%08x` show its low half. No two valid addresses
  share one (ADR 0023), so they stay.
- `%F`, `%E` and `%G` take a `TRealX`. Clang refuses to pass one in the C++98 that Symbian's files
  use, because the class has constructors. Such calls stop the build and need a `TReal` and the
  small letter instead. Task 3.36 deals with those in `euser`.
- ARM and x86 use the same new code, but nothing builds it for them here.
- Real numbers become decimals in Phase 4 or 5, with `TRealX`. Until then the self-test checks
  their bits.
