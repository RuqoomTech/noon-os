// Memory that the processor and one of QEMU's devices share: whole pages, one after the other.
// QEMU keeps the processor's cache and its devices in step ("dma-coherent" in the device tree), so
// the memory can be cached.

#ifndef NOON_VIRT_DEVICEMEMORY_H
#define NOON_VIRT_DEVICEMEMORY_H

#include <platform.h>

namespace virt {

// For memory that only the kernel uses.
constexpr TUint kDeviceMemoryAttributes = EMapAttrSupRw | EMapAttrCachedMax;

class DeviceMemory {
public:
    // Filled with zeros. The attributes are those of DPlatChunkHw::New.
    TInt Create(TInt size, TUint attributes);
    void Close();
    TUint8* Address(TInt offset = 0) const { return reinterpret_cast<TUint8*>(chunk_->LinearAddress()) + offset; }
    TPhysAddr Physical(TInt offset = 0) const { return chunk_->PhysicalAddress() + static_cast<TUint>(offset); }

private:
    DPlatChunkHw* chunk_ = nullptr;
    TInt size_ = 0;
};

}  // namespace virt

#endif
