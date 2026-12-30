# ADR 0029 — Message arguments

Date: 2026-12-30
Status: Accepted

A program sends a message to a server with four arguments. Each is a number, a handle or a
pointer, and Symbian keeps it in 32 bits. This settles how `TIpcArgs`, `RMessage2` and the
kernel's `RMessageK` hold them in 64-bit.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Argument slots | `T_IntPtr`: 64 bits on AArch64, 32 elsewhere | A slot must hold a whole pointer |
| `Int0()` to `Int3()` | Still return a 32-bit `TInt` | Servers use them for numbers, and their source stays as it is |
| `Ptr0()` to `Ptr3()` | Return the whole address | They cut it before |
| The send system call | Copies five 64-bit words: four arguments, then the flags. The flags are the low half of the fifth | `TIpcArgs` is exactly that, 40 bytes, so it is copied as it is |
| Message handle | Stays 32 bits: the low half of the message's address | `RMessagePtr2` and every call that takes a handle stay as they are. The kernel adds the top half from the start of its message memory, after it checks the range |
| Mark of an accepted message | Holds whole addresses, of the message and of the server's process | Half an address could match another process |
| Kernel's message block | 256 bytes on AArch64, 128 elsewhere | `RMessageK` has 184 bytes, and the size must be a power of two |
| Spare field in `RMessage2` | Grows to 64 bits | Otherwise 4 bytes that nobody sets would show the program what was on the kernel's stack |

## Consequences

- A message takes twice the kernel memory it did. A page of 4 KB holds 16.
- A server that reads a pointer with `Int0()` and casts it gets half an address. The compiler
  stops on that cast. Such code must use `Ptr0()`.
- The system call list (task 3.9) must mark the send calls as passing five 64-bit words.
- `TDesHeader`, the kernel's copy of a descriptor's header, still keeps 32 bits of the text's
  address. It is used far beyond messages, so it is task 3.12. When it grows, `RMessageK` grows
  to 200 bytes and still fits its block.
- The build reads two more of Symbian's keywords, `OPTION` and `LINKEROPTION`, for Clang. The
  self-test uses them to leave out functions that nothing calls, so that it can compile a file
  of the full kernel before all of it can be linked.
