# ADR 0024 — The MMU and caches at start-up

Date: 2026-12-30
Status: Accepted. ADR 0025 replaces the mapping: what is mapped, and where

Every program for the virt board now switches the MMU and the caches on before any Symbian
code runs, as ADR 0016 asked. Each address maps to itself until task 3.3.

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Where | `noon/baseport/virt/mmu.cpp`, called by `start.S` | C++ can use the constants of the memory map (ADR 0023) |
| What is mapped | RAM and the devices in use. Nothing else | A null pointer or a wild address stops the program |
| Code | Read and run, never written | A stray write is reported where it happens |
| Constants | Read only | The same |
| Data, stacks and the rest of RAM | Read and written, never run | The same |
| Devices | Strongly ordered, never run | Symbian's template board does this (`template.s:597`) |
| Unaligned access | Still an error | ARM Symbian also switches alignment checking on (`bootcpu.inc`, `MMUCR_A`) |
| Upper half | Switched off | Nothing lives there before task 3.3 |

## Consequences

- The build keeps `-mstrict-align`. `MmuOn` itself needs it too, because it runs with the MMU
  off.
- Code and constants are on separate pages, so an image can be up to 4 KB larger.
- A program, with its data and stack, must fit in 2 MB. The linker script checks it.
- RAM is fixed at 128 MB, the same as `-m` in `run.py`.
- On a real processor, old contents of the caches may have to be cleared before this. That
  depends on the processor and on what ran before, and QEMU cannot show it. It is a question
  for Phase 7 (`later/a21s.md`).
