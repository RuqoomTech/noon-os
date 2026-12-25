# ADR 0010 — QEMU virt machine settings

Date: 2026-12-25
Status: Accepted

Task 1.1 runs the first Noon OS program in QEMU. These settings apply to everything that
runs there until Phase 7. The facts behind them are in
[qemu-virt.md](../research/qemu-virt.md).

## Decisions

| Topic | Decision | Why |
| --- | --- | --- |
| Machine | `virt-11.1`, not `virt` | `virt` means the newest version, and device addresses may move between versions. `tools.toml` accepts any QEMU from 11.1 |
| CPU | `cortex-a55`, one core | The Exynos 850 in the A21s has Cortex-A55 cores (Linux, `exynos850.dtsi`). QEMU's default for `virt` is a 32-bit Cortex-A15, which refuses our program |
| Load address | `0x40200000` | QEMU puts a 1 MB device tree at the start of RAM and silently leaves it out if the program overlaps it |
| Early code | `-mgeneral-regs-only -mstrict-align` | Floating point is off at the start. With the MMU off, unaligned accesses fault |
| Stopping | PSCI `SYSTEM_OFF` | QEMU exits, so a finished program differs from a hung one |

## Consequences

- When the machine version changes, dump the device tree again and update qemu-virt.md.
- CI does not run QEMU yet. The first task that needs it there adds it.
