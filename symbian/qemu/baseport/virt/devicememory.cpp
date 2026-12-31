// Memory that the processor and one of QEMU's devices share.

#include "devicememory.h"

#include <kern_priv.h>

namespace virt {

TInt DeviceMemory::Create(TInt size, TUint attributes) {
    size_ = static_cast<TInt>(Kern::RoundToPageSize(static_cast<TUint>(size)));
    TPhysAddr physical;
    TInt r = Epoc::AllocPhysicalRam(size_, physical);
    if (r != KErrNone) {
        return r;
    }
    r = DPlatChunkHw::New(chunk_, physical, size_, attributes);
    if (r != KErrNone) {
        Epoc::FreePhysicalRam(physical, size_);
        return r;
    }
    memclr(Address(), size_);
    return KErrNone;
}

void DeviceMemory::Close() {
    const TPhysAddr physical = Physical();
    chunk_->Close(nullptr);
    chunk_ = nullptr;
    Epoc::FreePhysicalRam(physical, size_);
}

}  // namespace virt
