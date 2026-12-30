# ADR 0013 — Types and pointers in 64-bit code

Date: 2026-12-29
Status: Accepted

Noon OS is LP64: `long` and pointers are 64-bit, `int` is 32-bit. Symbian's `TInt32`,
`TUint32` and `TUintPtr` were all `long`. Task 1.4a had to separate them.

## Decision 1: the types on AArch64

| Type | 32-bit Symbian | AArch64 |
| --- | --- | --- |
| `TInt`, `TUint` | `int` | `int`, 32-bit |
| `TInt32`, `TUint32` | `long` | `int`, still 32-bit |
| `TIntPtr`, `TUintPtr`, `TLinAddr` | `long`, 32-bit | `long`, 64-bit |
| `T_Size`, new: the first parameter of `operator new` | `int` | `long`, 64-bit |

- `TUintPtr` is `long`, not `long long`, because the compiler's own `size_t` and pointer
  integers are `long` here. It is therefore not the same type as `TUint64`, so passing one
  by pointer where the other is expected needs a cast.
- `TUint32` and `TUint` become one type. Overloads that differ only in these clash, and the
  `TUint32` one is left out on AArch64.
- ARM, x86 and the emulator keep their types.

## Decision 2: trace records keep 32-bit words

A trace record holds the low half of an address. That tells objects apart as long as kernel
memory fits in one 4 GB window. If the memory model breaks that rule, this decision must be
looked at again. Full addresses would change the format, and every tool that reads it.

The trace handler's `a3` argument is different: it can be a pointer to the data. It is now
`T_UintPtr`, so a handler written for AArch64 must use that type.

## Decision 3: a cut pointer is a build error

Clang stops the build when a pointer or 64-bit number is cut to 32 bits, or a 32-bit number
becomes a pointer. Exceptions are listed, by file, in `noon/build/known-warnings.txt`. A
deliberate cut is written `(TUint32)(T_UintPtr)p`.

The compiler cannot see a pointer changed through a cast such as `*(TUint*)&p`. Those must
be searched for by hand in each new part.

## Consequences

- `e32cmn.inl` is on the list for now. Its 24 casts are in message arguments and arrays,
  which Phase 3 must redesign for 64-bit. (Gone since task 3.5: ADR 0026 and ADR 0029.)
- C++ is compiled with `-fno-strict-aliasing`, because Symbian code often reads an object
  through another type.
- `include/kernel/aarch64/` is created in task 1.5, not 1.4 as ADR 0011 said. The shared
  files do not need it.
