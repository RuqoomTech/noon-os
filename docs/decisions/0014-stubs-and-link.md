# ADR 0014 — Stubs, and how the nanokernel image is linked

Date: 2026-12-29
Status: Accepted

Task 1.5a links the nanokernel before its AArch64 code is written. Symbian did not release
the board file that did the final link (`nktest.mmp`), so the method is ours.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| A missing function | A stub that prints its own name and stops. None returns quietly | A quiet stub hides the bug until much later |
| Language | C++, with `__STUB` and `__STUB_STOP()` from `aarch64.h` | The compiler checks each stub against Symbian's header, and supplies the name |
| Place | The file where the real code will go | Phase 2 replaces a stub in place |
| List of stubs | Read from the image: they have their own section, `.text.stub`. CI compares it with the map | The list cannot go out of date |
| Program | `TARGETTYPE exe` and `STATICLIBRARY` in the board's `.mmp`, both Symbian keywords | No second build system |
| Libraries | Linked whole (`--whole-archive`) | A missing function always stops the link, even if nothing calls its caller yet |
| Memory layout | One script for each board, `<board>.ld` | Every program on the board starts the same way |
| Our own C++ | Files under `noon/` are compiled as C++17, with every warning an error | CLAUDE.md. Symbian's files stay C++98 |

## Consequences

- Whoever makes a stub real also removes its row from the map, or CI fails.
- Linking whole libraries makes the image larger. Look at this again when size matters.
- A stub needs a working serial port, so nothing before `HwInit0` may call one.
