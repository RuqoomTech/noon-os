// QEMU's virtio devices. The numbers are sections of the VIRTIO 1.2 specification; where the devices
// are is in docs/research/qemu-virt.md.

#include "virtio.h"

#include <kern_priv.h>

namespace {

// 32 places for devices, from the device tree. QEMU fills them from the last one down.
constexpr TPhysAddr kPlaces = 0x0A000000;
constexpr TInt kPlaceSize = 0x200;
constexpr TInt kPlaceCount = 32;
constexpr TInt kFirstInterrupt = 32 + 16;

// Registers, section 4.2.2.
constexpr TInt kMagic = 0x000;
constexpr TInt kVersion = 0x004;
constexpr TInt kDeviceId = 0x008;               // 0: nothing here
constexpr TInt kDeviceFeatures = 0x010;
constexpr TInt kDeviceFeaturesSelect = 0x014;   // which 32 of them
constexpr TInt kDriverFeatures = 0x020;
constexpr TInt kDriverFeaturesSelect = 0x024;
constexpr TInt kQueueSelect = 0x030;
constexpr TInt kQueueSizeMax = 0x034;
constexpr TInt kQueueSize = 0x038;
constexpr TInt kQueueReady = 0x044;
constexpr TInt kQueueNotify = 0x050;
constexpr TInt kInterruptStatus = 0x060;
constexpr TInt kInterruptAck = 0x064;
constexpr TInt kStatus = 0x070;
constexpr TInt kQueueDescriptors = 0x080;       // physical addresses, the low half first
constexpr TInt kQueueAvailable = 0x090;
constexpr TInt kQueueUsed = 0x0A0;
constexpr TInt kConfig = 0x100;

constexpr TUint32 kMagicValue = 0x74726976;
constexpr TUint32 kVersion1_0 = 2;              // 1 is the form from before the specification

// Bits of the status, section 2.1.
constexpr TUint32 kAcknowledge = 1;
constexpr TUint32 kDriver = 2;
constexpr TUint32 kDriverOk = 4;
constexpr TUint32 kFeaturesOk = 8;

constexpr TUint32 kFeatureVersion1 = 1;         // number 32, so the first of the second 32 (section 6)

// The three parts of a queue in one block of memory (section 2.7). They must start at a multiple
// of 16, 2 and 4.
constexpr TInt kAvailableOffset = virt::VirtioQueue::kSize * sizeof(virt::VirtioDescriptor);
constexpr TInt kUsedOffset = kAvailableOffset + 256;
constexpr TInt kUsedEntries = 4;                // after two 16-bit numbers
constexpr TInt kQueueMemory = kUsedOffset + 1024;
static_assert(6 + 2 * virt::VirtioQueue::kSize <= 256 && 6 + 8 * virt::VirtioQueue::kSize <= 1024);

// The device must see the memory before the number that says it is there, and the other way round.
void Barrier() {
    asm volatile("dsb sy" : : : "memory");
}

}  // namespace

namespace virt {

TInt VirtioMemory::Create(TInt size) {
    size = Kern::RoundToPageSize(size);
    TPhysAddr physical;
    TInt r = Epoc::AllocPhysicalRam(size, physical);
    if (r != KErrNone) {
        return r;
    }
    r = DPlatChunkHw::New(chunk_, physical, size, EMapAttrSupRw | EMapAttrCachedMax);
    if (r != KErrNone) {
        Epoc::FreePhysicalRam(physical, size);
        return r;
    }
    memclr(Address(), size);
    return KErrNone;
}

void VirtioQueue::Offer(TInt first) {
    available_[2 + offered_ % kSize] = static_cast<TUint16>(first);
    Barrier();
    available_[1] = ++offered_;
    Barrier();
}

TBool VirtioQueue::Finished(VirtioUsed& used) {
    if (*reinterpret_cast<volatile TUint16*>(used_ + 2) == taken_) {
        return EFalse;
    }
    Barrier();
    const volatile auto* const entries = reinterpret_cast<volatile VirtioUsed*>(used_ + kUsedEntries);
    used.id = entries[taken_ % kSize].id;
    used.length = entries[taken_ % kSize].length;
    ++taken_;
    return ETrue;
}

volatile TUint32& VirtioDevice::Register(TInt offset) const {
    return *reinterpret_cast<volatile TUint32*>(registers_ + static_cast<TUint>(offset));
}

void VirtioDevice::AddStatus(TUint32 bit) {
    Register(kStatus) = Register(kStatus) | bit;
}

// Sections 3.1.1 and 4.2.3.1.
TInt VirtioDevice::Find(TUint kind, TInt which, TUint32 wanted) {
    DPlatChunkHw* chunk = nullptr;
    TInt r = DPlatChunkHw::New(chunk, kPlaces, kPlaceSize * kPlaceCount, EMapAttrSupRw | EMapAttrFullyBlocking);
    if (r != KErrNone) {
        return r;
    }
    TInt place = kPlaceCount - 1;
    for (; place >= 0; --place) {
        registers_ = chunk->LinearAddress() + static_cast<TUint>(place * kPlaceSize);
        if (Register(kMagic) == kMagicValue && Register(kVersion) == kVersion1_0 &&
            Register(kDeviceId) == kind && which-- == 0) {
            break;
        }
    }
    if (place < 0) {
        chunk->Close(nullptr);
        return KErrNotFound;
    }
    interrupt_ = kFirstInterrupt + place;

    Register(kStatus) = 0;                      // reset
    AddStatus(kAcknowledge);
    AddStatus(kDriver);
    Register(kDeviceFeaturesSelect) = 0;
    features_ = Register(kDeviceFeatures) & wanted;
    Register(kDriverFeaturesSelect) = 0;
    Register(kDriverFeatures) = features_;
    Register(kDriverFeaturesSelect) = 1;
    Register(kDriverFeatures) = kFeatureVersion1;
    AddStatus(kFeaturesOk);
    return Register(kStatus) & kFeaturesOk ? KErrNone : KErrNotSupported;
}

// Section 4.2.3.2.
TInt VirtioDevice::CreateQueue(TInt number, VirtioQueue& queue) {
    Register(kQueueSelect) = static_cast<TUint32>(number);
    if (Register(kQueueSizeMax) < static_cast<TUint32>(VirtioQueue::kSize)) {
        return KErrNotSupported;
    }
    const TInt r = queue.memory_.Create(kQueueMemory);
    if (r != KErrNone) {
        return r;
    }
    queue.descriptors_ = reinterpret_cast<VirtioDescriptor*>(queue.memory_.Address());
    queue.available_ = reinterpret_cast<TUint16*>(queue.memory_.Address(kAvailableOffset));
    queue.used_ = queue.memory_.Address(kUsedOffset);
    Register(kQueueSize) = VirtioQueue::kSize;
    const auto set = [this](TInt offset, TPhysAddr address) {
        Register(offset) = static_cast<TUint32>(address);
        Register(offset + 4) = static_cast<TUint32>(TUint64(address) >> 32);
    };
    set(kQueueDescriptors, queue.memory_.Physical());
    set(kQueueAvailable, queue.memory_.Physical(kAvailableOffset));
    set(kQueueUsed, queue.memory_.Physical(kUsedOffset));
    Barrier();
    Register(kQueueReady) = 1;
    return KErrNone;
}

TInt VirtioDevice::Start(TIsr isr, TAny* argument) {
    TInt r = Interrupt::Bind(interrupt_, isr, argument);
    if (r == KErrNone) {
        r = Interrupt::Enable(interrupt_);
    }
    if (r == KErrNone) {
        AddStatus(kDriverOk);
    }
    return r;
}

void VirtioDevice::Notify(TInt queue) {
    Register(kQueueNotify) = static_cast<TUint32>(queue);
}

void VirtioDevice::InterruptDone() {
    Register(kInterruptAck) = Register(kInterruptStatus) & 3;   // the two reasons that exist
    Barrier();
}

TUint8 VirtioDevice::Config8(TInt offset) const {
    return *reinterpret_cast<volatile TUint8*>(registers_ + static_cast<TUint>(kConfig + offset));
}

TUint32 VirtioDevice::Config32(TInt offset) const {
    return Register(kConfig + offset);
}

void VirtioDevice::SetConfig8(TInt offset, TUint8 value) {
    *reinterpret_cast<volatile TUint8*>(registers_ + static_cast<TUint>(kConfig + offset)) = value;
}

}  // namespace virt
