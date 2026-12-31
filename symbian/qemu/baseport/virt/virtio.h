// QEMU's virtio devices on the virt board: finding one, starting it, and its queues.
//
// Source: "Virtual I/O Device (VIRTIO) Version 1.2", OASIS; the numbers in virtio.cpp are its
// sections. ADR 0041.

#ifndef NOON_VIRT_VIRTIO_H
#define NOON_VIRT_VIRTIO_H

#include <assp.h>
#include <platform.h>

namespace virt {

// Kinds of devices (section 5).
constexpr TUint kVirtioDisk = 2;
constexpr TUint kVirtioInput = 18;

// The memory of a queue. The device reads and writes it too (section 2.7).
struct VirtioDescriptor {
    TUint64 address;                            // physical
    TUint32 length;
    TUint16 flags;
    TUint16 next;
};
constexpr TUint16 kDescriptorNext = 1;          // "next" is the following part of the same request
constexpr TUint16 kDescriptorWrite = 2;         // the device writes this part, and does not read it

struct VirtioUsed {
    TUint32 id;                                 // the first descriptor of the finished request
    TUint32 length;                             // how many bytes the device wrote
};

// Memory that a device can use: whole pages, one after the other, in the processor's cache. QEMU
// keeps the cache and its devices in step ("dma-coherent" in the device tree).
class VirtioMemory {
public:
    TInt Create(TInt size);
    TUint8* Address(TInt offset = 0) const { return reinterpret_cast<TUint8*>(chunk_->LinearAddress()) + offset; }
    TPhysAddr Physical(TInt offset = 0) const { return chunk_->PhysicalAddress() + static_cast<TUint>(offset); }

private:
    DPlatChunkHw* chunk_ = nullptr;
};

class VirtioQueue {
public:
    static constexpr TInt kSize = 64;           // descriptors, a power of two

    VirtioDescriptor& operator[](TInt i) { return descriptors_[i]; }
    void Offer(TInt first);                     // gives the device the request that starts there
    TBool Finished(VirtioUsed& used);           // takes the next request that the device is done with

private:
    friend class VirtioDevice;
    VirtioMemory memory_;
    VirtioDescriptor* descriptors_ = nullptr;
    volatile TUint16* available_ = nullptr;
    volatile TUint8* used_ = nullptr;
    TUint16 offered_ = 0;
    TUint16 taken_ = 0;
};

class VirtioDevice {
public:
    // Looks for a device of this kind, the first with 0, and accepts those of the wanted features
    // that it has. KErrNotFound: QEMU was started without it.
    TInt Find(TUint kind, TInt which, TUint32 wanted);
    TBool Has(TUint32 feature) const { return (features_ & feature) != 0; }

    TInt CreateQueue(TInt number, VirtioQueue& queue);
    // From here the device works, and calls the function in an interrupt.
    TInt Start(TIsr isr, TAny* argument);
    void Notify(TInt queue);                    // there is something new in the queue
    void InterruptDone();                       // call it first in the function

    TUint8 Config8(TInt offset) const;
    TUint32 Config32(TInt offset) const;
    void SetConfig8(TInt offset, TUint8 value);

private:
    volatile TUint32& Register(TInt offset) const;
    void AddStatus(TUint32 bit);

    TLinAddr registers_ = 0;
    TInt interrupt_ = 0;
    TUint32 features_ = 0;
};

}  // namespace virt

#endif
