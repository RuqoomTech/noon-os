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
| Clock (PL031) | `0x09010000` | 4 KB | Device tree, `pl031@9010000` |
| Firmware configuration (`fw_cfg`) | `0x09020000` | 24 bytes | Device tree, `fw-cfg@9020000` |
| 32 places for virtio devices | `0x0A000000` to `0x0A003FFF` | 512 bytes each | Device tree, `virtio_mmio@a000000` and on |

QEMU promises only the start of RAM and of flash. The rest may move between machine
versions, so dump the device tree again when the machine version changes.

## Serial port registers

Arm PL011 manual [2]. Offsets are from Table 3-1, page 3-3.

| Register | Offset | Bits used |
| --- | --- | --- |
| UARTDR | `0x000` | Character to send |
| UARTFR | `0x018` | 3 BUSY, 5 TXFF (transmit FIFO full) |
| UARTLCR_H | `0x02C` | 4 FEN (FIFO on), 6:5 WLEN (`11` = 8 bits) |
| UARTCR | `0x030` | 0 UARTEN, 8 TXE (transmit on) |

## Interrupt controller

Arm's GICv2 specification [6]. Offsets are from tables 4-1 and 4-2.

| Register | Offset | Use |
| --- | --- | --- |
| GICD_CTLR | `0x000` | Bit 0: pass on group 0 interrupts (table 4-5) |
| GICD_ISENABLER0, GICD_ICENABLER0 | `0x100`, `0x180` | One bit per interrupt, 0 to 31: switch on, switch off |
| GICD_ISENABLERn, GICD_ICENABLERn | `0x100` + 4n, `0x180` + 4n | The same for interrupts 32n to 32n + 31 |
| GICD_ICPENDRn | `0x280` + 4n | One bit per interrupt: forget that it asked |
| GICD_ITARGETSRn | `0x800` + 4n | One byte per interrupt: which cores get it, one bit for each |
| GICC_CTLR | `0x000` | Bit 0: signal group 0 interrupts to the core (table 4-31) |
| GICC_PMR | `0x004` | Only a priority number below this one gets through (section 4.4.2) |
| GICC_IAR | `0x00C` | Bits 9:0: number of the interrupt taken; 1023 is none (section 4.4.4) |
| GICC_EOIR | `0x010` | Give that number back (section 4.4.5) |

Numbers 0 to 15 are software interrupts, 16 to 31 belong to one core, and devices start
at 32. In the device tree, `<1 n ...>` is number 16 + n and `<0 n ...>` is 32 + n.

## Timer

Arm's timer guide [7]. The core has a counter and several timers that compare with it.

| What | Value | Source |
| --- | --- | --- |
| Interrupt of the virtual timer | 27 | Device tree, `timer`: third entry, `<1 0x0b 0x104>`; [7], section 4.5 |
| CNTFRQ_EL0 | Counts per second. QEMU sets it: 62.5 MHz here | [7], section 4; read in QEMU |
| CNTVCT_EL0 | The counter | [7] |
| CNTV_CVAL_EL0 | The timer fires when the counter reaches this | [7], section 4 |
| CNTV_CTL_EL0 | Bit 0 on, bit 1 no interrupt, bit 2 has fired | [7], section 4.5; bits from the mirror [8] |
| ISR_EL1 | Bit 7: an IRQ is waiting, even when the core has IRQs switched off | Mirror [8]; seen in QEMU |

The timer keeps asking until its compare value is moved or it is switched off. That must
happen before GICC_EOIR, or the same interrupt comes again ([7], section 4.5).

## Clock

Arm's PL031 manual [10]. Interrupt 34 (`<0 2 4>` in the device tree). QEMU sets the clock to the
PC's time, in seconds since the start of 1970.

| Register | Offset | Use |
| --- | --- | --- |
| RTCDR | `0x000` | The time in seconds, read only |
| RTCMR | `0x004` | The clock interrupts when RTCDR reaches this |
| RTCLR | `0x008` | Write here to set the time |
| RTCIMSC | `0x010` | Bit 0: let the interrupt through |
| RTCICR | `0x01C` | Bit 0: the interrupt is handled |

## Firmware configuration

QEMU's `fw_cfg` device [11] gives a program files from the command line, `-fw_cfg
name=opt/...,string=...`. Data is at offset 0 and the selector at offset 8, high byte first.
Item `0x19` lists the files.

## Virtio devices

QEMU's disk, keyboard and pointer are devices on this bus. It has 32 places; QEMU fills them from
the last one down, so a driver must look at all of them.

| Value | Meaning | Source |
| --- | --- | --- |
| `0x0A000000`, 32 times `0x200` bytes | The places | device tree `virtio_mmio@a000000` and on |
| 48 + place | The interrupt: shared interrupt 16 + place, by edge | device tree, `interrupts = <0 16 1>` |
| `dma-coherent` | The devices see the cache, so their memory can be cached | device tree |

Registers, 32 bits each, from source 12, section 4.2.2:

| Offset | Name | Offset | Name |
| --- | --- | --- | --- |
| `0x000` | Magic value, `0x74726976` | `0x044` | Queue ready |
| `0x004` | Version, 2 | `0x050` | Queue notify |
| `0x008` | Kind of device: 0 none, 2 disk, 18 input | `0x060` | Interrupt status |
| `0x010`, `0x014` | Device features, and which 32 | `0x064` | Interrupt acknowledge |
| `0x020`, `0x024` | Driver features, and which 32 | `0x070` | Status |
| `0x030` | Queue select | `0x080`, `0x084` | Descriptors, low and high half |
| `0x034` | Largest queue size | `0x090`, `0x094` | Available ring |
| `0x038` | Queue size | `0x0A0`, `0x0A4` | Used ring |
| | | `0x100` | The device's own settings |

Version is 1, an older form, unless QEMU gets `-global virtio-mmio.force-legacy=false`.

Keyboard and pointer (kind 18), source 12, section 5.8. The driver keeps empty buffers of 8 bytes in
queue 0, and the device fills one for each event: kind (16 bits), code (16 bits), value (32 bits),
with the numbers of Linux (source 13). The settings are a question and its answer:

| Offset | Meaning |
| --- | --- |
| 0, 1 | The question: `0x11`, which codes of a kind of event; `0x12`, the range of an axis |
| 2 | How many bytes the answer has; 0 means no |
| 8 | The answer; for an axis the smallest and the largest value, 32 bits each |

QEMU's tablet answers for kind 3, positions, and its keyboard does not. Its positions go from 0 to
32767.

## Screen

`-device ramfb` adds the file `etc/ramfb` to the firmware configuration. Writing it tells QEMU where
the picture is (source 14). It has 28 bytes, each number with its high byte first: address (64
bits), format, flags, width, height, bytes per line (32 bits each). QEMU ignores a request it does
not like, without a word.

| Value | Meaning | Source |
| --- | --- | --- |
| `0x34325258`, "XR24" | 32 bits per pixel; in memory blue, green, red, unused | source 15 |
| 16 x 16 to 16000 x 12000 | The sizes that QEMU takes | source 14 |

A file is written by a request in memory (source 11, "Guest-side DMA Interface"): control, length
(32 bits) and address (64 bits), high byte first. Control has the file's number in its high half and
bit 3, select, and bit 4, write. Writing the request's own address to offset 16 of the registers
starts it. Control is 0 when it is done; bit 0 means it failed.

## Power off

PSCI `SYSTEM_OFF`: function `0x84000008` in `x0`, does not return ([3], sections 5.1.9
and 5.10). `SYSTEM_RESET`: `0x84000009` (sections 5.1.10 and 5.11). The device
tree's `psci` node says to call it with `hvc`.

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
undefined instruction. The other names in `symbian/qemu/baseport/virt/exception.cpp` have not been
seen in practice.

**A null pointer crashes only with the MMU on.** Address 0 is flash memory on this board, so
reading it works until then. `mmu.cpp` leaves it unmapped.

## MMU and caches

Set by `symbian/qemu/baseport/virt/mmu.cpp` (ADR 0024, ADR 0025). Table entries are in
[memory-map.md](memory-map.md). Section numbers are of the Arm manual, DDI 0487 N.a [9].

| Register | Value | Meaning |
| --- | --- | --- |
| MAIR_EL1, D24.2.128 | Type 0: `0x00`; 1: `0x04`; 2: `0x44`; 3: `0xFF` | Strongly ordered (Device-nGnRnE); device (Device-nGnRE); normal, not cached; cached, write-back. The numbers are Symbian's `TMemoryType` |
| TCR_EL1, D24.2.200 | T0SZ and T1SZ 33 | 2 GB for each half |
| | TG0 `00`, TG1 `10` | 4 KB pages |
| | IRGN `01`, ORGN `01`, SH `11`, for both halves | Tables are read through the caches |
| | EPD0 0, then 1 | `start.S` switches the bottom half off after the jump to the top half |
| | IPS 0, AS 0 | 32-bit physical addresses, 8-bit ASIDs |
| SCTLR_EL1, D24.2.181 | Bits 0, 1, 2 and 12 | MMU, alignment check, data cache, instruction cache |

`AT S1E1R` and `AT S1E1W` ask the processor to translate an address for reading or writing,
and PAR_EL1 holds the answer. QEMU also gives the memory type there. The self-test uses this.

A device address where no device is, such as physical `0x09100000`, gives "nothing at that
address".

| What | Address in the program | Physical |
| --- | --- | --- |
| Code and constants | `0xFFFFFFFF80000000` | `0x40200000` |
| Data and the stack | `0xFFFFFFFFC8000000` | `0x40400000` |
| Interrupt controller | `0xFFFFFFFFC6000000` | `0x08000000` |
| Serial port | `0xFFFFFFFFC6200000` | `0x09000000` |

QEMU loads an ELF file at its physical addresses and starts it at `_start`, which is linked at
its physical address too.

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
6. Arm IHI 0048B.b, Generic Interrupt Controller Architecture Specification, version 2.0:
   <https://documentation-service.arm.com/static/5f8ff196f86e16515cdbf969>
7. Arm 102379, version 1.3, Learn the architecture - Generic Timer:
   <https://documentation-service.arm.com/static/65fac6957bcc0c1c661b36c0>
8. Arm DDI 0601, "CNTV_CTL_EL0" and "ISR_EL1". Mirror:
   <https://arm.jonpalmisc.com/latest_sysreg/AArch64-cntv_ctl_el0>,
   <https://arm.jonpalmisc.com/latest_sysreg/AArch64-isr_el1>
9. Arm DDI 0487, version N.a, Architecture Reference Manual for A-profile architecture:
   <https://developer.arm.com/documentation/ddi0487/na>
10. Arm DDI 0224, PrimeCell Real Time Clock (PL031) Technical Reference Manual:
    <https://developer.arm.com/documentation/ddi0224/latest>
11. QEMU, `docs/specs/fw_cfg.rst`: <https://www.qemu.org/docs/master/specs/fw_cfg.html>
12. OASIS, Virtual I/O Device (VIRTIO) Version 1.2:
    <https://docs.oasis-open.org/virtio/virtio/v1.2/csd01/virtio-v1.2-csd01.html>
13. Linux, `include/uapi/linux/input-event-codes.h`:
    <https://github.com/torvalds/linux/blob/master/include/uapi/linux/input-event-codes.h>
14. QEMU 11.1, `hw/display/ramfb.c` and `include/hw/display/bochs-vbe.h`:
    <https://gitlab.com/qemu-project/qemu/-/blob/v11.1.0/hw/display/ramfb.c>
15. Linux, `include/uapi/drm/drm_fourcc.h`:
    <https://github.com/torvalds/linux/blob/master/include/uapi/drm/drm_fourcc.h>
