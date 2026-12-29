# ADR 0016 — Atomic instructions before the MMU is on

Date: 2026-12-29
Status: Accepted

Phase 2 runs with the MMU off, and Phase 3 turns it on. The nanokernel's atomic functions
are needed now.

With the MMU off, a processor treats all data as device memory [1]. Symbian says its atomics
are for normal memory only (`include/e32atomics.h`). We found no Arm source that says what
a Cortex-A55 does with atomic instructions in that state.

## Decision

Use the processor's atomic instructions now, through Clang's built-ins, and rely on QEMU
accepting them with the MMU off. The self-test checks that it does.

The other choice was to switch interrupts off around each operation. That is safe on one
core, but user programs cannot do it, so it would be thrown away in Phase 3.

## Consequences

- On a real processor, turn the MMU on before the first atomic function runs. Phase 3's
  start-up does that, and no real hardware is used before Phase 7.
- If QEMU ever stops accepting them, `run.py selftest` fails.

[1]: Arm, "Learn the architecture - AArch64 memory attributes and properties", version 2.0.
