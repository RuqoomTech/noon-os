# ADR 0026 — Arrays and handle tables

Date: 2026-12-30
Status: Accepted. Replaces what `lp64-notes.md` proposed for arrays

Symbian keeps numbers as pointers in some arrays, and object addresses in 32-bit fields. Both
break in 64-bit. This settles how `RArray<TInt>`, `RArray<TUint>`, `RPointerArray` and the
handle table `RObjectIx` store their entries.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| `RArray<TInt>`, `RArray<TUint>` | Built on `RArrayBase` with 4-byte entries, not on `RPointerArrayBase` | An array over existing numbers must be 4 bytes each. `RArrayBase` already does everything needed, so there is no new class and no new export |
| `RPointerArray` in address order | Stores, compares and sorts whole addresses | It cut them to 32 bits. The notes said to leave this class alone; that was wrong |
| `...Signed` and `...Unsigned` functions of `RPointerArrayBase` | Take `T_IntPtr` and `T_UintPtr` | The same names and count as before |
| Largest pointer array | The size in bytes must fit a `TInt` | The old limit counted 4 bytes for each pointer |
| Sorting `RArray` | The entry being moved is kept in 8-byte aligned memory | It may hold a pointer. With 4-byte entries, the plain number sort runs, as in Symbian's ARM code (`carray.cia`) |
| Handle table | A slot holds the whole address, and grows from 8 to 16 bytes | A 32-bit offset would keep 8 bytes, but ties the table to the memory map of ADR 0023 and rebuilds the address in every lookup |

## Consequences

- A full handle table, 32,768 handles, takes 512 KB instead of 256 KB. The smallest takes 128
  bytes instead of 64. The handles themselves look as before.
- `RArray<T>` still compares a key of 4 bytes, as Symbian documents. An array of pointers
  searched this way compares low halves only. The kernel does this in three places, among them
  `iDynamicCode`. It works while each half of the memory map is 2 GB, because no two addresses
  in it share a low half.
- `kernel/sprocess.cpp:35` still needs a cast before it compiles. That is task 3.12.
