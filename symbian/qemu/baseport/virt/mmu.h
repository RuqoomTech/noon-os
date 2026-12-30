// The MMU and the caches of QEMU's virt board, and where everything is mapped.

#ifndef NOON_VIRT_MMU_H
#define NOON_VIRT_MMU_H

#include <memmodel/epoc/flexible/aarch64/mmboot.h>

namespace virt {

// The memory types in MAIR_EL1. The numbers are Symbian's, from TMemoryType in
// memmodel/epoc/platform.h. The values are Arm's (docs/research/qemu-virt.md).
constexpr unsigned kMemoryStronglyOrdered = 0;  // for devices
constexpr unsigned kMemoryCached = 3;
constexpr TUint64 kTypeStronglyOrdered = 0x00;  // Device-nGnRnE
constexpr TUint64 kTypeCached = 0xFF;           // write-back, allocated on reads and writes

// Four chunks of 2 MB: the address a program uses, and the physical one. The areas are
// Symbian's (ADR 0023). virt.ld repeats the numbers for code and data.
constexpr TUint64 kCodeAddress = KRomLinearBase;                    // code and constants
constexpr TUint64 kCodePhysical = 0x40200000;
constexpr TUint64 kDataAddress = KKernelDataBase;                   // data and the stack
constexpr TUint64 kDataPhysical = 0x40400000;
constexpr TUint64 kInterruptAddress = KPrimaryIOBase;               // interrupt controller
constexpr TUint64 kInterruptPhysical = 0x08000000;
constexpr TUint64 kSerialAddress = KPrimaryIOBase + KChunkSize;     // serial port
constexpr TUint64 kSerialPhysical = 0x09000000;

}  // namespace virt

// Builds the page tables and switches the MMU and the caches on. start.S calls it once, before
// anything else: it needs a stack and a cleared .bss, both at their physical addresses.
extern "C" void MmuOn();

#endif
