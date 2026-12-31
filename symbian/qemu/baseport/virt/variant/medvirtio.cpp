// The driver of QEMU's virtual disk (virtio-blk), the kernel's local drive 0. Without a disk on
// QEMU's command line there is no such drive.
//
// Source: VIRTIO 1.2, section 5.2. It follows Symbian's drivers of a disk in memory
// (kernel/eka/drivers/medint/iram.cpp) and of memory cards (medmmc.cpp). ADR 0041.

#include <kpower.h>
#include <partitions.h>

#include "locmedia.h"
#include "variantmediadef.h"
#include "virtio.h"

namespace {

constexpr TInt kSector = 512;                   // always, in the protocol
constexpr TInt kSectorShift = 9;
constexpr TInt kBufferSize = 64 * 1024;         // the most in one request
constexpr TInt kHeaderOffset = kBufferSize;     // of the same memory: a request's first and last part
constexpr TInt kAnswerOffset = kBufferSize + 64;
constexpr TInt kThreadPriority = 27;            // as Symbian's other disks: above every program

constexpr TUint32 kFeatureReadOnly = 1u << 5;
constexpr TUint32 kFeatureFlush = 1u << 9;
constexpr TInt kConfigCapacity = 0;             // 64 bits, in sectors

struct Header {
    TUint32 type;
    TUint32 reserved;
    TUint64 sector;
};
enum TRequestType : TUint32 { kRead = 0, kWrite = 1, kFlush = 4 };

// --- The device ----------------------------------------------------------------------
// One request at a time. The disk's own thread waits for it.
class Disk {
public:
    TInt Create();                              // KErrNotFound: there is no disk
    TInt64 Size() const { return size_; }
    TBool ReadOnly() const { return device_.Has(kFeatureReadOnly); }
    TUint8* Buffer() const { return memory_.Address(); }
    // Whole sectors between the disk and the buffer.
    TInt Transfer(TRequestType type, TInt64 position, TInt length, TInt offset = 0);
    TInt Flush() { return device_.Has(kFeatureFlush) ? Transfer(kFlush, 0, 0) : KErrNone; }

private:
    static void Interrupted(TAny* self);
    static void Done(TAny* self);

    virt::VirtioDevice device_;
    virt::VirtioQueue queue_;
    virt::DeviceMemory memory_;
    TInt64 size_ = 0;
    TDfc done_{&Done, this};
    NFastSemaphore wait_;
};

TInt Disk::Create() {
    TInt r = device_.Find(virt::kVirtioDisk, 0);
    if (r == KErrNone) {
        r = device_.Begin(kFeatureReadOnly | kFeatureFlush);
    }
    if (r == KErrNone) {
        r = device_.CreateQueue(0, queue_);
    }
    if (r == KErrNone) {
        r = memory_.Create(kBufferSize + kSector, virt::kDeviceMemoryAttributes);
    }
    if (r == KErrNone) {
        size_ = MAKE_TINT64(device_.Config32(kConfigCapacity + 4), device_.Config32(kConfigCapacity)) << kSectorShift;
        r = device_.Start(&Interrupted, this);
    }
    return r;
}

void Disk::Interrupted(TAny* self) {
    Disk& disk = *static_cast<Disk*>(self);
    disk.device_.InterruptDone();
    disk.done_.Add();                           // an interrupt cannot signal a thread itself
}

void Disk::Done(TAny* self) {
    NKern::FSSignal(&static_cast<Disk*>(self)->wait_);
}

TInt Disk::Transfer(TRequestType type, TInt64 position, TInt length, TInt offset) {
    auto& header = *reinterpret_cast<Header*>(memory_.Address(kHeaderOffset));
    volatile TUint8& answer = *memory_.Address(kAnswerOffset);
    header = {type, 0, static_cast<TUint64>(position >> kSectorShift)};
    answer = 0xFF;

    TInt part = 0;
    queue_[part] = {memory_.Physical(kHeaderOffset), sizeof(Header), virt::kDescriptorNext, 1};
    ++part;
    if (length) {
        const TInt flags = virt::kDescriptorNext | (type == kRead ? virt::kDescriptorWrite : 0);
        queue_[part] = {memory_.Physical(offset), static_cast<TUint32>(length), static_cast<TUint16>(flags), 2};
        ++part;
    }
    queue_[part] = {memory_.Physical(kAnswerOffset), 1, virt::kDescriptorWrite, 0};

    NKern::FSSetOwner(&wait_, nullptr);         // this thread waits
    queue_.Offer(0);
    device_.Notify(0);
    virt::VirtioUsed used;
    do {
        NKern::FSWait(&wait_);
    } while (!queue_.Finished(used));
    return answer == 0 ? KErrNone : KErrGeneral;
}

// --- Symbian's driver ----------------------------------------------------------------
Disk* theDisk;

class DiskDriver : public DMediaDriver {
public:
    explicit DiskDriver(TInt mediaId) : DMediaDriver(mediaId) {}
    TInt Create();
    TInt Request(TLocDrvRequest& request) override;
    TInt PartitionInfo(TPartitionInfo& info) override;
    void NotifyPowerDown() override {}          // DiskPower does it
    void NotifyEmergencyPowerDown() override {}

private:
    TInt Caps(TLocDrvRequest& request);
    TInt Copy(TLocDrvRequest& request);
};

TInt DiskDriver::Create() {
    SetTotalSizeInBytes(theDisk->Size());
    // Media drivers are ready once this is called, here or later.
    OpenMediaDriverComplete(KErrNone);
    return KErrNone;
}

TInt DiskDriver::Request(TLocDrvRequest& request) {
    TInt r = KErrNotSupported;
    switch (request.Id()) {
    case DLocalDrive::ECaps:
        r = Caps(request);
        break;
    case DLocalDrive::EWrite:
    case DLocalDrive::EFormat:
        r = theDisk->ReadOnly() ? KErrAccessDenied : Copy(request);
        break;
    case DLocalDrive::ERead:
        r = Copy(request);
        break;
    }
    return r == KErrNone ? KErrCompletion : r;  // KErrNone would mean "still at work"
}

TInt DiskDriver::Caps(TLocDrvRequest& request) {
    TLocalDriveCapsV6& caps = *static_cast<TLocalDriveCapsV6*>(request.RemoteDes());
    caps.iType = EMediaHardDisk;
    caps.iConnectionBusType = EConnectionBusInternal;
    caps.iDriveAtt = KDriveAttLocal | KDriveAttInternal;
    caps.iMediaAtt = KMediaAttFormattable;
    if (theDisk->ReadOnly()) {
        caps.iMediaAtt |= KMediaAttWriteProtected;
    }
    caps.iFileSystemId = KDriveFileSysFAT;
    caps.iPartitionType = request.Drive()->iPartitionType;
    caps.iSize = request.Drive()->iPartitionLen;
    caps.iHiddenSectors = static_cast<TUint>(request.Drive()->iPartitionBaseAddr >> kSectorShift);
    caps.iBlockSize = kSector;
    SetTotalSizeInBytes(caps);
    return KErrNone;
}

// Reads, writes, and formats, which is writing zeros. A request can start and end anywhere, so the
// sectors at both ends are read before they are written.
TInt DiskDriver::Copy(TLocDrvRequest& request) {
    const TInt id = request.Id();
    TInt64 position = request.Pos();
    TInt64 left = request.Length();
    if (position < 0 || left < 0 || position + left > theDisk->Size()) {
        return KErrArgument;
    }
    TUint8* const buffer = theDisk->Buffer();
    TInt done = 0;
    while (left > 0) {
        const TInt skip = static_cast<TInt>(position & (kSector - 1));
        const TInt64 start = position - skip;
        const TInt count = static_cast<TInt>(Min(left, TInt64(kBufferSize - skip)));
        const TInt whole = (skip + count + kSector - 1) & ~(kSector - 1);
        TInt r = KErrNone;
        if (id == DLocalDrive::ERead) {
            r = theDisk->Transfer(kRead, start, whole);
            if (r == KErrNone) {
                const TPtrC8 text(buffer + skip, count);
                r = request.WriteRemote(&text, done);
            }
        } else {
            if (skip) {
                r = theDisk->Transfer(kRead, start, kSector);
            }
            const TInt last = whole - kSector;
            if (r == KErrNone && (skip + count) % kSector && (last || !skip)) {
                r = theDisk->Transfer(kRead, start + last, kSector, last);
            }
            if (r == KErrNone && id == DLocalDrive::EWrite) {
                TPtr8 text(buffer + skip, count);
                r = request.ReadRemote(&text, done);
            } else if (r == KErrNone) {
                memclr(buffer + skip, count);
            }
            if (r == KErrNone) {
                r = theDisk->Transfer(kWrite, start, whole);
            }
        }
        if (r != KErrNone) {
            return r;
        }
        position += count;
        left -= count;
        done += count;
    }
    return KErrNone;
}

// The first FAT partition, or all of the disk when it has no list of partitions.
TInt DiskDriver::PartitionInfo(TPartitionInfo& info) {
    const TInt r = theDisk->Transfer(kRead, 0, kSector);
    if (r != KErrNone) {
        return r;
    }
    info.iMediaSizeInBytes = theDisk->Size();
    info.iPartitionCount = 1;
    TPartitionEntry& entry = info.iEntry[0];
    entry.iPartitionBaseAddr = 0;
    entry.iPartitionLen = theDisk->Size();
    entry.iPartitionType = KPartitionTypeFAT12;
    const TUint8* const sector = theDisk->Buffer();
    if (sector[KMBRSignatureOffset] == 0x55 && sector[KMBRSignatureOffset + 1] == 0xAA) {
        for (TInt i = 0; i < KMBRMaxPrimaryPartitions; ++i) {
            TMBRPartitionEntry partition;       // its place in the sector is not a multiple of 4
            memcpy(&partition, sector + KMBRFirstPartitionOffset + i * TInt(sizeof(partition)), sizeof(partition));
            const TInt64 start = TInt64(partition.iFirstSector) << kSectorShift;
            const TInt64 length = TInt64(partition.iNumSectors) << kSectorShift;
            if ((partition.IsValidDosPartition() || partition.IsValidFAT32Partition()) && start > 0 &&
                start + length <= theDisk->Size()) {
                entry.iPartitionBaseAddr = start;
                entry.iPartitionLen = length;
                entry.iPartitionType = partition.iPartitionType;
                break;
            }
        }
    }
    return KErrCompletion;
}

class DiskFactory : public DPhysicalDevice {
public:
    DiskFactory() {
        iUnitsMask = 1;
        iVersion = TVersion(KMediaDriverInterfaceMajorVersion, KMediaDriverInterfaceMinorVersion,
                            KMediaDriverInterfaceBuildVersion);
    }
    TInt Install() override {
        _LIT(kName, "Media.Virtio");
        return SetName(&kName);
    }
    void GetCaps(TDes8&) const override {}
    TInt Create(DBase*& channel, TInt mediaId, const TDesC8*, const TVersion& version) override {
        if (!Kern::QueryVersionSupported(iVersion, version)) {
            return KErrNotSupported;
        }
        auto* const driver = new DiskDriver(mediaId);
        channel = driver;
        return driver ? driver->Create() : KErrNoMemory;
    }
    TInt Validate(TInt deviceType, const TDesC8*, const TVersion& version) override {
        return Kern::QueryVersionSupported(iVersion, version) && deviceType == DISK_MEDIA && theDisk ? KErrNone
                                                                                                    : KErrNotSupported;
    }
    TInt Info(TInt function, TAny*) override {
        return function == EPriority ? TInt(KMediaDriverPriorityNormal) : KErrNotSupported;
    }
};

// QEMU keeps what is written in the PC's memory until it is told to put it on the PC's disk. That
// happens before the machine switches off, on the disk's own thread.
class DiskPower : public DPowerHandler {
public:
    explicit DiskPower(TDfcQue* queue) : DPowerHandler(_L("Disk")), flush_(&Flush, this, queue, 1) { Add(); }
    void PowerDown(TPowerState) override { flush_.Enque(); }
    void PowerUp() override { PowerUpDone(); }

private:
    static void Flush(TAny* self) {
        theDisk->Flush();
        static_cast<DiskPower*>(self)->PowerDownDone();
    }
    TDfc flush_;
};

TInt StartDisk() {
    auto* const disk = new Disk;
    if (!disk) {
        return KErrNoMemory;
    }
    TInt r = disk->Create();
    if (r == KErrNotFound) {
        return KErrNone;
    }
    auto* const media = new DPrimaryMediaBase;
    if (r == KErrNone && !media) {
        r = KErrNoMemory;
    }
    if (r == KErrNone) {
        _LIT(kThreadName, "Disk");
        r = Kern::DfcQCreate(media->iDfcQ, kThreadPriority, &kThreadName);
    }
    if (r == KErrNone) {
        theDisk = disk;
        const TInt drives[] = {DISK_DRIVELIST};
        _LIT(kDriveName, "Disk");
        r = LocDrv::RegisterMediaDevice(DISK_MEDIA, DISK_DRIVECOUNT, drives, media, DISK_NUMMEDIA, kDriveName);
    }
    if (r == KErrNone) {
        media->iMsgQ.Receive();
        r = new DiskPower(media->iDfcQ) ? KErrNone : KErrNoMemory;
    }
    return r;
}

}  // namespace

DECLARE_EXTENSION_PDD() {
    return new DiskFactory;
}

DECLARE_STANDARD_EXTENSION() {
    NKern::ThreadEnterCS();
    const TInt r = StartDisk();
    NKern::ThreadLeaveCS();
    return r;
}
