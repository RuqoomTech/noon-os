# ADR 0025 — Programs run in the top half

Date: 2026-12-30
Status: Accepted. Replaces the mapping of ADR 0024; its other decisions stay

Every program for the virt board is now linked at Symbian's addresses (ADR 0023) and jumps
there at start-up. The nanokernel's own code did not change.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Code and constants | At the start of the ROM area, `FFFFFFFF80000000` | Symbian's ROM template does this (`header.iby`, `romlinearbase`) |
| Data and the stack | At the start of kernel data, `FFFFFFFFC8000000` | The same (`kerneldataaddress`). Code already reaches data over the distance that the ROM will have |
| Devices | From `FFFFFFFFC6000000`, one chunk of 2 MB each | Symbian's area for devices |
| Physical memory | One chunk for code at `40200000`, one for data at `40400000` | Each has one page table and one fixed distance between the two addresses |
| Start-up code | `start.S` and `mmu.cpp` are linked at their physical address | They run before the MMU is on |
| Bottom half | Maps the two chunks to their physical addresses during the switch, then off | The processor needs the next instruction mapped. ARM Symbian does this too (`bootcpu.s`, "temporary identity mapping") |
| Everything else | Not mapped, including the rest of RAM | Later tasks map what they use |

## Consequences

- A physical address is no longer usable as a pointer. Code that has one needs a mapping.
- Code with constants, and data with the stack, get 2 MB each. The linker script checks it.
- `virt.ld` and `mmu.h` both hold the four addresses of code and data. If they differ, the
  program does not start or the self-test fails.
- `mmu.cpp` must not call other files: they are not mapped yet when it runs.
- The last page of the data chunk is kept free. `run.py` leaves the number of the crash there.
- The ROM's own bootstrap replaces this start-up in task 3.20.
