# QEMU virt board

Hardware facts for the board Noon OS runs on until Phase 7. Task 1.1, 2026-12-25.

- QEMU 11.1.1 (MSYS2), machine `virt-11.1`, CPU `cortex-a55`, one core, 128 MB of RAM.
- Settings and reasons: ADR 0010.

## Addresses

| What | Address | Size | Source |
| --- | --- | --- | --- |
| RAM | `0x40000000` | 128 MB (`-m`) | Device tree, `memory@40000000`; QEMU docs [1] |
| Device tree in memory | `0x40000000` | 1 MB | QEMU docs [1]; `info roms` |
| Serial port (PL011) | `0x09000000` | 4 KB | Device tree, `pl011@9000000` |
| Interrupt controller (GICv2), distributor | `0x08000000` | 64 KB | Device tree, `intc@8000000` |
| Interrupt controller (GICv2), CPU interface | `0x08010000` | 64 KB | Device tree, `intc@8000000` |

QEMU promises only the start of RAM and of flash. The rest may move between machine
versions, so dump the device tree again when the machine version changes.

The interrupt controller is listed for Phase 2. No code uses it yet.

## Serial port registers

Arm PL011 manual [2]. Offsets are from Table 3-1, page 3-3.

| Register | Offset | Bits used |
| --- | --- | --- |
| UARTDR | `0x000` | Character to send |
| UARTFR | `0x018` | 3 BUSY, 5 TXFF (transmit FIFO full) |
| UARTLCR_H | `0x02C` | 4 FEN (FIFO on), 6:5 WLEN (`11` = 8 bits) |
| UARTCR | `0x030` | 0 UARTEN, 8 TXE (transmit on) |

## Power off

PSCI `SYSTEM_OFF`: function `0x84000008` in `x0`, does not return ([3], sections 5.1.9
and 5.10). The device tree's `psci` node says to call it with `hvc`.

## State at the first instruction

Seen in QEMU's monitor, and by the hello program:

- the program starts at EL1, with floating point off;
- `x0` is 0. QEMU passes no device tree pointer to an ELF file; the tree is at the start
  of RAM [1].

## Exceptions

| Fact | Source |
| --- | --- |
| Offsets of the 16 vectors, 32 instructions each | Arm's exception guide [4], section 5.1.3, table 5-4 |
| Reason codes and fault codes in `ESR_EL1` | Arm's register reference [5], read through a mirror because Arm's page did not load |

`run.py crash` causes these on purpose, and QEMU gives the codes that the reference lists:
data abort (reading, writing, unaligned), instruction abort, unaligned jump, breakpoint and
undefined instruction. The other names in `noon/baseport/virt/exception.cpp` have not been
seen in practice.

**A null pointer does not crash.** Address 0 is flash memory on this board, so reading it
works while the MMU is off. Phase 3 can leave that page unmapped.

## Where a program can be loaded

The device tree takes the first 1 MB of RAM. If the program overlaps it, QEMU leaves the
tree out and prints no warning. Checked with `info roms`:

| Program at | Device tree in memory |
| --- | --- |
| `0x40080000` | Missing |
| `0x40200000` | Present at `0x40000000` |

## Dump the device tree again

```
C:\msys64\ucrt64\bin\qemu-system-aarch64.exe -machine virt-11.1,dumpdtb=virt.dtb -cpu cortex-a55 -m 128M -display none
C:\msys64\ucrt64\bin\dtc.exe -q -I dtb -O dts -o virt.dts virt.dtb
```

## Sources

1. QEMU, `docs/system/arm/virt.rst`, "Hardware configuration information for bare-metal
   programming": <https://www.qemu.org/docs/master/system/arm/virt.html>
2. Arm DDI 0183G, PrimeCell UART (PL011) Technical Reference Manual, r1p5:
   <https://developer.arm.com/documentation/ddi0183/latest>
3. Arm DEN 0022D.b, Power State Coordination Interface:
   <https://developer.arm.com/documentation/den0022/latest>
4. Arm 102412, version 1.3, Learn the architecture - AArch64 Exception Model:
   <https://documentation-service.arm.com/static/63a065c41d698c4dc521cb1c>
5. Arm DDI 0601, A-profile Architecture Registers, "ESR_EL1". Mirror:
   <https://arm.jonpalmisc.com/latest_sysreg/AArch64-esr_el1>
