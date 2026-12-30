# ADR 0032 — The heap: 16-byte cells, 32-bit sizes

Date: 2026-12-30
Status: Accepted

Symbian's heap aligns cells to 8 bytes, as 32-bit ARM's rules ask, and keeps block sizes in 32
bits. AArch64's rules ask for 16 (AAPCS64: `long double`, `__int128` and 128-bit vectors), and
our board stops on a misaligned access (ADR 0024).

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Alignment | 16 bytes on 64-bit, for the kernel and programs. `ECellAlignment` is twice a pointer, so it stays 8 on 32-bit | Clang already assumes it of `new`, and so does every other 64-bit ARM system. Going from 8 to 16 later is easy; going back is not |
| Block sizes | 32 bits, as before | A request is always less than 1 GB, and a heap's length is a `TInt`. 64 bits would only add 4 bytes to every block |
| Debug header | 16 bytes, was 8. The new space comes first, so `((SDebugCell*)cell)[-1]` still finds the fields | The cell behind it must be aligned too |
| Smallest block | 32 bytes, was 16 | Two pointers and two sizes, rounded up |

## Cost

Measured in QEMU: 2053 cells of 8 to 96 bytes take 150 KB, against 145 KB with 8-byte
alignment. A mixed load showed no cost.

## Consequences

- Symbian skipped a check when sizes have 4 bytes, because then no leftover could be too small.
  With 8-byte pointers it can, and the heap broke. The check now always runs.
- The shrinking rule measured from the end of the heap object, but the first block now starts up
  to 8 bytes later. The heap kept a page too many. It now measures from the first block.
- Trace records keep 32 bits of an address, which still name it (ADR 0023).
- Programs' small blocks have an allocator of their own, with cells of 16, 32 and 48 bytes
  (task 3.7b, ADR 0037). A page of them starts with 32 bytes of administration, before 16.
