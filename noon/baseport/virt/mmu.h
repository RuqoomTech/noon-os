// The MMU and the caches of QEMU's virt board.

#ifndef NOON_VIRT_MMU_H
#define NOON_VIRT_MMU_H

#include <e32def.h>

namespace virt {

// The memory types in MAIR_EL1. The numbers are Symbian's, from TMemoryType in
// memmodel/epoc/platform.h. The values are Arm's (docs/research/qemu-virt.md).
constexpr unsigned kMemoryStronglyOrdered = 0;  // for devices
constexpr unsigned kMemoryCached = 3;
constexpr TUint64 kTypeStronglyOrdered = 0x00;  // Device-nGnRnE
constexpr TUint64 kTypeCached = 0xFF;           // write-back, allocated on reads and writes

}  // namespace virt

// Builds the page tables and switches the MMU and the caches on. Every address stays what it
// was. start.S calls it once, before anything else: it needs a stack and a cleared .bss.
extern "C" void MmuOn();

#endif
