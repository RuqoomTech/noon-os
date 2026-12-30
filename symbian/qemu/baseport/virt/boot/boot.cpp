// The bootstrap of QEMU's virt board (ADR 0035). It follows Symbian's, in
// kernel/eka/kernel/arm/bootmain.s and bootutils.s, and does what that one promises the kernel:
//
// - The ROM, the devices, the super page, and the areas that the memory model manages (page
//   tables, page directory, page information) are mapped at the addresses in mmboot.h.
// - The kernel's variables, its first stack and its heap are mapped; .data has its values.
// - The super page says where everything is and how much RAM there is.
//
// Everything here runs with the MMU off, so addresses are physical, and "linear" is the other
// kind. It runs in the ROM, so it has no variables: what it needs to remember is in Boot.

#include <e32cmn.h>
#include <e32rom.h>
#include <kernel/kernboot.h>

#include "boot.h"
#include "mmu.h"
#include "serial.h"

namespace {

constexpr TUint32 kRomPhysical = virt::kCodePhysical;
constexpr TUint64 kMemorySections = KPagesInPDE;            // entries in one table

// The same values as Mmu::BlankPte gives the kernel (memmodel/epoc/flexible/mmu/aarch64/xmmu.cpp).
constexpr TUint64 kCached = TUint64(virt::kMemoryCached) << KA64PteAttrShift | KA64PteInnerShareable |
                            KA64PteValid | KA64PteAF;
constexpr TUint64 kKernelData = kCached | KA64PteUXN | KA64PtePXN;
constexpr TUint64 kRom = kCached | KA64PteUser | KA64PteRO; // everyone reads it and runs it
constexpr TUint64 kDevice = TUint64(virt::kMemoryStronglyOrdered) << KA64PteAttrShift |
                            KA64PteValid | KA64PteAF | KA64PtePXN | KA64PteUXN;

// Fields of TCR_EL1, as in mmu.cpp.
constexpr TUint64 kHalfSize = 64 - KHalfAddressBits;
constexpr TUint64 kTableAccess = 1 << 0 | 1 << 2 | 3 << 4;  // read tables cached, inner shareable
constexpr TUint64 kTranslation = kHalfSize | kTableAccess << 8 |            // the lower half
                                 kHalfSize << 16 | kTableAccess << 24 |     // the upper half
                                 2ul << 30;                                 // its pages: 4 KB

// Bits of SCTLR_EL1: MMU, alignment check, data cache, instruction cache.
constexpr TUint64 kSwitchOn = 1 << 0 | 1 << 1 | 1 << 2 | 1 << 12;

// The heap at the start: 48 KB plus RAM / 2048 in Symbian. Here both are doubled, for pointers of
// 8 bytes. The heap can grow later.
constexpr TUint32 kSmallestHeap = 0x18000;
constexpr TInt kHeapRamShift = 10;

template <typename T> T* At(TUint64 physical) {
    return reinterpret_cast<T*>(physical);
}

constexpr TUint64 RoundUp(TUint64 value, TUint64 step) {
    return (value + step - 1) & ~(step - 1);
}

[[noreturn]] void Stop(const char* reason) {
    virt::Print("Bootstrap: ");
    virt::Print(reason);
    virt::PrintChar('\n');
    virt::PowerOff();
}

// MMU off means device memory: no unaligned access, and nothing for the compiler to replace by
// a call to memset.
void Fill(TUint64 physical, TUint64 bytes, TUint64 value) {
    volatile TUint64* word = At<volatile TUint64>(physical);
    for (TUint64 i = 0; i < bytes / sizeof(TUint64); ++i) {
        word[i] = value;
    }
}

// --- The device tree: where the RAM is -----------------------------------------------
// Format: Devicetree Specification, chapter 5 "Flattened Devicetree (DTB) Format".
class DeviceTree {
public:
    explicit DeviceTree(TUint64 base) : base_(base) {
        if (Word(base) != 0xD00DFEED) {
            Stop("no device tree");
        }
    }

    // The "reg" property of the memory node, with addresses and sizes of two cells each.
    SRamBank Memory() const {
        const TUint64 strings = base_ + Word(base_ + 12);
        TUint64 at = base_ + Word(base_ + 8);
        bool inMemory = false;
        for (;;) {
            const TUint32 token = Word(at);
            at += 4;
            if (token == kBeginNode) {
                inMemory = StartsWith(at, "memory@");
                while (*At<const char>(at)) {
                    ++at;
                }
                at = RoundUp(at + 1, 4);
            } else if (token == kProperty) {
                const TUint32 length = Word(at);
                const TUint64 name = strings + Word(at + 4);
                at += 8;
                if (inMemory && StartsWith(name, "reg") && length == 16) {
                    const TUint64 end = TUint64(Word(at + 4)) + Word(at + 12);
                    if (Word(at) || Word(at + 8) || end > 0xFFFFF000) {
                        Stop("RAM above 4 GB");
                    }
                    return {Word(at + 4), Word(at + 12)};
                }
                at = RoundUp(at + length, 4);
            } else if (token == kEnd) {
                Stop("no memory in the device tree");
            }
        }
    }

private:
    static constexpr TUint32 kBeginNode = 1, kProperty = 3, kEnd = 9;

    static TUint32 Word(TUint64 at) {                       // the highest byte comes first
        return __builtin_bswap32(*At<const volatile TUint32>(at));
    }

    static bool StartsWith(TUint64 at, const char* text) {
        for (const char* c = At<const char>(at); *text; ++c, ++text) {
            if (*c != *text) {
                return false;
            }
        }
        return true;
    }

    TUint64 base_;
};

// --- Memory and page tables ----------------------------------------------------------
class Boot {
public:
    Boot(TUint32 firstFree, TUint32 end) : next_(firstFree), end_(end) {
        directory_ = Allocate(KPageDirectorySize);
        level1_ = Allocate(KLevel1TablesSize);
        firstTable_ = Allocate(KPageSize);                  // maps the page tables, itself too
        AddTable(KPageTableBase, firstTable_);

        MapNew(KPageDirectoryBase, KPageDirectorySize, directory_);
        MapNew(KLevel1TableBase, KLevel1TablesSize, level1_);
        PointTo(KKernelOsAsid, 0);
        PointTo(KLevel1SharedTable, KLevel1LocalEntries);
    }

    // Cleared pages, one after the other.
    TUint32 Allocate(TUint64 bytes) {
        const TUint32 start = next_;
        bytes = RoundUp(bytes, KPageSize);
        if (bytes > end_ - next_) {
            Stop("not enough RAM");
        }
        next_ += static_cast<TUint32>(bytes);
        Fill(start, bytes, 0);
        return start;
    }

    // Maps pages for the kernel's data.
    void MapNew(TLinAddr linear, TUint64 bytes, TUint32 physical) {
        for (TUint64 offset = 0; offset < bytes; offset += KPageSize) {
            TUint64& entry = Directory(linear + offset);
            if (entry == KPdeUnallocatedEntry) {
                AddTable(linear + offset, Allocate(KPageSize));
            }
            const TUint64 index = ((linear + offset) & KChunkMask) >> KPageShift;
            At<TUint64>(entry & KA64PdePageTableAddrMask)[index] =
                (physical + offset) | kKernelData | KA64PtePage;
        }
    }

    TUint32 New(TLinAddr linear, TUint64 bytes) {
        const TUint32 physical = Allocate(bytes);
        MapNew(linear, bytes, physical);
        return physical;
    }

    // Maps whole chunks of 2 MB, for the ROM and the devices.
    void MapChunks(TLinAddr linear, TUint64 bytes, TUint32 physical, TUint64 attributes) {
        for (TUint64 offset = 0; offset < bytes; offset += KChunkSize) {
            Directory(linear + offset) = (physical + offset) | attributes;
        }
    }

    TUint64 Level1(TInt number) const {
        return level1_ + (TUint64(number) << KLevel1TableShift);
    }

private:
    TUint64& Directory(TLinAddr linear) {
        return At<TUint64>(directory_)[(linear & 0xFFFFFFFF) >> KChunkShift];
    }

    // The kernel expects the page tables one after the other from KPageTableBase, in the order
    // in which their physical pages were taken (Mmu::Init2Common).
    void AddTable(TLinAddr linear, TUint32 table) {
        Directory(linear) = table | KA64PdeValid | KA64PdePageTable;
        At<TUint64>(firstTable_)[tables_++] = table | kKernelData | KA64PtePage;
    }

    // Two entries, for two of the four pages of the page directory.
    void PointTo(TInt number, TInt firstPage) {
        for (TInt i = 0; i < KLevel1LocalEntries; ++i) {
            At<TUint64>(Level1(number))[i] =
                (directory_ + TUint64(firstPage + i) * KPageSize) | KA64PdeValid | KA64PdePageTable;
        }
    }

    TUint32 next_;                      // the first free byte of RAM, and the end of it
    TUint32 end_;
    TUint32 directory_ = 0;
    TUint32 level1_ = 0;
    TUint32 firstTable_ = 0;
    TInt tables_ = 0;
};

// SPageInfo for every page of a bank, and the map of the pages that hold them.
void MapPageInformation(Boot& boot, const SRamBank& bank) {
    constexpr TInt kRamShift = KPageShift + KPageShift - KPageInfoShift;    // RAM for one page of them
    const TUint32 first = bank.iBase >> kRamShift;
    const TUint32 last = (bank.iBase + bank.iSize - 1) >> kRamShift;
    volatile TUint8* const map = At<volatile TUint8>(boot.New(KPageInfoMap, KPageSize));
    for (TUint32 page = first; page <= last; ++page) {
        map[page >> 3] = static_cast<TUint8>(map[page >> 3] | 1 << (page & 7));
    }
    boot.New(KPageInfoLinearBase + (TUint64(first) << KPageShift), TUint64(last - first + 1) << KPageShift);
}

struct Handover {                       // start.S reads these in this order
    TUint64 memoryTypes;
    TUint64 translation;
    TUint64 temporaryTables;
    TUint64 lowerTables;
    TUint64 upperTables;
    TUint64 control;
    TUint64 toLinear;
    TUint64 entry;
    TUint64 stack;
    TUint64 romHeader;
    TUint64 superPage;
};

}  // namespace

extern "C" [[noreturn]] void EnterKernel(const Handover* handover);

extern "C" [[noreturn]] void BootMain() {
    virt::SerialInit();

    // The ROM's structures hold linear addresses.
    const TRomHeader& rom = *At<const TRomHeader>(kRomPhysical);
    const auto inRom = [](TLinAddr linear) { return linear - KRomLinearBase + kRomPhysical; };
    if (rom.iRomBase != KRomLinearBase || rom.iUserDataAddress != KUserLocalDataEnd) {
        Stop("this ROM is for another memory map");
    }
    const TRomEntry& kernelFile = *At<const TRomEntry>(inRom(rom.iPrimaryFile));
    const TRomImageHeader& kernel = *At<const TRomImageHeader>(inRom(kernelFile.iAddressLin));

    // RAM for the kernel starts after the ROM.
    const SRamBank memory = DeviceTree(DEVICE_TREE).Memory();
    const TUint32 romSize = static_cast<TUint32>(RoundUp(static_cast<TUint32>(rom.iUncompressedSize), KChunkSize));
    const TUint32 ramStart = kRomPhysical + romSize;
    const TUint32 ramEnd = (memory.iBase + memory.iSize) & ~KPageMask;
    if (memory.iBase != DEVICE_TREE || ramEnd <= ramStart) {
        Stop("the RAM is not where the ROM is");
    }
    const SRamBank bank = {ramStart, ramEnd - ramStart};
    Boot boot(ramStart, ramEnd);

    boot.MapChunks(KRomLinearBase, romSize, kRomPhysical, kRom);
    boot.MapChunks(virt::kInterruptAddress, KChunkSize, virt::kInterruptPhysical, kDevice);
    boot.MapChunks(virt::kSerialAddress, KChunkSize, virt::kSerialPhysical, kDevice);
    boot.New(KPageTableInfoBase, KPageSize);
    boot.New(KPageArraySegmentBase, KPageSize);
    MapPageInformation(boot, bank);

    // The super page, and after it a page with the lists of RAM and ROM.
    const TUint32 superPagePhysical = boot.New(KSuperPageLinAddr, 2 * KPageSize);
    SSuperPageBase& superPage = *At<SSuperPageBase>(superPagePhysical);
    SRamBank* const banks = At<SRamBank>(superPagePhysical + KPageSize);
    banks[0] = bank;                    // [1] ends the list, and [2] is the empty list of
    SRomBank* const romBanks = At<SRomBank>(superPagePhysical + KPageSize + 4 * sizeof(SRamBank));  // reserved ones
    romBanks[0].iBase = kRomPhysical;
    romBanks[0].iSize = romSize;
    romBanks[0].iWidth = 5;
    romBanks[0].iType = ERomTypeRamAsRom;
    romBanks[0].iLinBase = static_cast<TUint32>(KRomLinearBase);

    // The kernel's variables, its first stack and its heap, one after the other.
    const TUint64 data = RoundUp(static_cast<TUint32>(rom.iTotalSvDataSize), KPageSize);
    const TUint64 stack = RoundUp(static_cast<TUint32>(kernel.iStackSize), KPageSize);
    TUint64 heap = RoundUp(kSmallestHeap + (bank.iSize >> kHeapRamShift), KPageSize);
    if (heap < TUint32(kernel.iHeapSizeMin)) {
        heap = RoundUp(TUint32(kernel.iHeapSizeMin), KPageSize);
    }
    heap = RoundUp(data + stack + heap, 0x10000) - data - stack;
    const TUint32 kernelData = boot.New(rom.iKernDataAddress, data + stack + heap);
    Fill(kernelData + data, stack, ~TUint64(0));            // to see later how much was used
    const volatile TUint8* const from = At<const volatile TUint8>(inRom(kernel.iDataAddress));
    volatile TUint8* const to = At<volatile TUint8>(kernelData + kernel.iDataBssLinearBase - rom.iKernDataAddress);
    for (TInt i = 0; i < kernel.iDataSize; ++i) {
        to[i] = from[i];
    }

    superPage.iTotalRomSize = static_cast<TInt>(romSize);
    superPage.iTotalRamSize = static_cast<TInt>(bank.iSize);
    superPage.iPageDir = KPageDirectoryBase;
    superPage.iRamBootData = KSuperPageLinAddr + KPageSize;
    superPage.iRomBootData = KSuperPageLinAddr + KPageSize + 4 * sizeof(SRamBank);
    superPage.iBootFlags = KBootFlagRunFromRAM;
    superPage.iMachineData = KMachineConfigLinAddr;
    superPage.iActiveVariant = 0x01000000;                  // compatible with every program
    superPage.iPrimaryEntry = rom.iPrimaryFile;
    superPage.iInitialHeapSize = static_cast<TInt>(heap);
    superPage.iDebugPort = rom.iDebugPort;
    superPage.iRootDirList = rom.iRomRootDirectoryList;
    superPage.iRomHeaderPhys = kRomPhysical;
    superPage.iSmrData = KSuperPageAddressFieldUndefined;
    TUint64 processor;
    asm("mrs %0, midr_el1" : "=r"(processor));
    superPage.iCpuId = static_cast<TUint>(processor);

    // The code goes on at its physical address for a moment when the MMU comes on.
    TUint64* const level1 = At<TUint64>(TEMPORARY_TABLES);
    TUint64* const level2 = At<TUint64>(TEMPORARY_TABLES + KPageSize);
    Fill(TEMPORARY_TABLES, 2 * KPageSize, 0);
    level1[kRomPhysical >> KLevel1Shift] = (TEMPORARY_TABLES + KPageSize) | KA64PdeValid | KA64PdePageTable;
    level2[(kRomPhysical >> KChunkShift) % kMemorySections] = kRomPhysical | (kRom & ~KA64PteUser);

    Handover handover = {};
    // The types in the order of TMemoryType: strongly ordered, device, normal not cached, cached.
    handover.memoryTypes = virt::kTypeStronglyOrdered | 0x04ul << 8 | 0x44ul << 16 | virt::kTypeCached << 24;
    handover.translation = kTranslation;
    handover.temporaryTables = TEMPORARY_TABLES;
    handover.lowerTables = boot.Level1(KKernelOsAsid);
    handover.upperTables = boot.Level1(KLevel1SharedTable);
    asm("mrs %0, sctlr_el1" : "=r"(handover.control));
    handover.control |= kSwitchOn;
    handover.toLinear = KRomLinearBase - kRomPhysical;
    handover.entry = kernel.iEntryPoint;
    handover.stack = rom.iKernDataAddress + data + stack;
    handover.romHeader = KRomLinearBase;
    handover.superPage = KSuperPageLinAddr;
    EnterKernel(&handover);
}
