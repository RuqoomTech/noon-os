// Checks of the AArch64 memory map (task 3.1). The compiler does them all: nothing here runs.
//
// The map is include/memmodel/epoc/flexible/aarch64/mmboot.h, explained in
// docs/research/memory-map.md. Where the memory model has its own check, it is named here.

#include <e32def.h>
#include <memmodel/epoc/flexible/aarch64/mmboot.h>

#include "mmtypes.h"

namespace {

constexpr TUint64 kMB = 1024 * 1024;
constexpr TUint64 kGB = 1024 * kMB;

// --- The areas -----------------------------------------------------------------------

struct Area {
    TLinAddr base;
    TLinAddr end;
    TUint64 alignment;
};

// From the lowest address to the highest.
constexpr Area kAreas[] = {
    {KUserLocalDataBase, KUserLocalDataEnd, KChunkSize},
    {KIPCAlias, KIPCAlias + KIPCAliasAreaSize, KChunkSize},
    {KRomLinearBase, KUserMemoryLimit, KChunkSize},     // and the global user area
    {KKernelSectionBase, KPrimaryIOBase, KChunkSize},
    {KPrimaryIOBase, KPrimaryIOEnd, KChunkSize},        // maddressspace.cpp:103
    {KKernelDataBase, KKernelSectionEnd, KChunkSize},
    {KSuperPageLinAddr, KSuperPageLinAddr + KPageSize, KPageSize},
    // One bit for each page of SPageInfo, and 4 GB of memory.
    {KPageInfoMap, KPageInfoMap + ((4 * kGB >> KPageShift << KPageInfoShift >> KPageShift) / 8),
     KPageSize},
    {KLevel1TableBase, KLevel1TableEnd, KPageSize},
    {KTempAddr, KTempAddrEnd, KPageSize},
    {KPageTableInfoBase, KPageTableInfoEnd, KChunkSize},
    {KPageArraySegmentBase, KPageArraySegmentEnd, KChunkSize},
    {KPageDirectoryBase, KPageDirectoryEnd, KChunkSize},
    {KPageInfoLinearBase, KPageInfoLinearEnd, KChunkSize},
    {KPageTableBase, KPageTableEnd, KChunkSize},
};

constexpr bool AreasFit() {
    TLinAddr last = 0;
    for (const Area& area : kAreas) {
        if (area.base < last || area.end <= area.base) {
            return false;
        }
        if ((area.base & (area.alignment - 1)) != 0) {
            return false;
        }
        if (area.alignment == KChunkSize && (area.end & KChunkMask) != 0) {
            return false;
        }
        last = area.end;
    }
    return true;
}
static_assert(AreasFit(), "areas overlap, are out of order or start in the wrong place");

// The upper half is everything that all processes share, and starts where Symbian's does.
constexpr TLinAddr kUpperHalf = ~TLinAddr(0) << KHalfAddressBits;
static_assert(KGlobalMemoryBase == kUpperHalf && KRomLinearBase == kUpperHalf);
static_assert(KIPCAlias + KIPCAliasAreaSize == TLinAddr(1) << KHalfAddressBits);
static_assert(KUserMemoryLimit == KKernelSectionBase && KPrimaryIOEnd == KKernelDataBase);

// Every address is a 32-bit one with bit 31 copied upwards, so its low half says which it is
// (ADR 0013), and a pointer kept in a TInt comes back whole.
constexpr bool IsSignExtended(TLinAddr address) {
    return address == static_cast<TLinAddr>(static_cast<TInt64>(static_cast<TInt>(address)));
}
constexpr bool AllSignExtended() {
    for (const Area& area : kAreas) {
        if (!IsSignExtended(area.base) || !IsSignExtended(area.end - 1)) {
            return false;
        }
    }
    return true;
}
static_assert(AllSignExtended());

// A program in the ROM finds its data relative to its code. Clang's normal code reaches 4 GB,
// and the distance counts round the end of the address space. This is the longest one.
static_assert(KUserLocalDataEnd - KRomLinearBase < 4 * kGB);

// --- Tables --------------------------------------------------------------------------

static_assert(sizeof(TPde) == 8 && sizeof(TPte) == 8);
static_assert(KPageTableSize == KPagesInPDE * sizeof(TPte) && KPageTableSize == KPageSize);
static_assert(KPageDirectorySize == (4 * kGB >> KChunkShift) * sizeof(TPde));
static_assert(KChunkSize == 2 * kMB && KPtClusterSize == 1);

// The processor's index into each level (Arm DDI 0487, tables D8-16 and D8-18), and Symbian's.
constexpr TUint64 Level1Index(TLinAddr a) { return (a >> 30) & 1; }
constexpr TUint64 Level2Index(TLinAddr a) { return (a >> 21) & 511; }
constexpr TUint64 DirectoryIndex(TLinAddr a) {
    return (a >> KChunkShift) & (KPageDirectorySize / sizeof(TPde) - 1);
}
// Where a level 1 table for either half must point: its half of the page directory.
constexpr TUint64 kLevel2Entries = 512;
constexpr bool SameEntry(TLinAddr a) {
    const TUint64 half = a >= kUpperHalf ? 2 * kLevel2Entries : 0;
    return DirectoryIndex(a) == half + Level1Index(a) * kLevel2Entries + Level2Index(a);
}
constexpr bool AllSameEntry() {
    for (const Area& area : kAreas) {
        if (!SameEntry(area.base) || !SameEntry(area.end - 1)) {
            return false;
        }
    }
    return true;
}
static_assert(AllSameEntry());
static_assert(kLevel2Entries * sizeof(TPde) == KPageSize);
static_assert(KLevel1Shift == KChunkShift + 9);

// Processes keep the lower half of a page directory, and share the kernel's upper half
// (mpdalloc.cpp:174).
static_assert(DirectoryIndex(KGlobalMemoryBase) * sizeof(TPde) == KPageDirectorySize / 2);

// --- Room for the records --------------------------------------------------------------

constexpr TUint64 kPageTableInfoSize = 32;  // SPageTableInfo and SPageInfo, once 64-bit
constexpr TUint64 kPageInfoSize = 64;       // (docs/research/memory-map.md)
static_assert((kPageTableInfoSize << KPtBlockShift) == KPageSize);                  // mmu.cpp:124
static_assert(kPageInfoSize == 1 << KPageInfoShift);                                // mmu.cpp:38
static_assert((KPageInfoLinearEnd - KPageInfoLinearBase) / kPageInfoSize ==
              1 << (32 - KPageShift));                                              // mmu.cpp:35
static_assert((KPageTableInfoEnd - KPageTableInfoBase) / kPageTableInfoSize >=
              (KPageTableEnd - KPageTableBase) / KPageTableSize);                   // mmu.cpp:120
// mpdalloc.cpp:26 and 37
static_assert(KNumOsAsids <= (KPageDirectoryEnd - KPageDirectoryBase) / KPageDirectorySize);
static_assert((KPageDirectoryBase & (31 * KPageDirectorySize)) == 0);

// SPageInfo::PhysAddr() shifts the record's own address, and the area's start must vanish.
static_assert(static_cast<TUint32>(KPageInfoLinearBase << (KPageShift - KPageInfoShift)) == 0);

// One level 1 table for each process, and one for the upper half.
static_assert(KLevel1TableSize >= 2 * static_cast<TInt>(sizeof(TPde)) && KLevel1TableSize == 64);
static_assert((KNumOsAsids + 1) * KLevel1TableSize <= KLevel1TableEnd - KLevel1TableBase);

// What the bootstrap fills in before the memory model runs shares one page table.
static_assert(KSuperPageLinAddr >> KChunkShift == (KTempAddrEnd - 1) >> KChunkShift);
static_assert(KMachineConfigLinAddr - KSuperPageLinAddr < static_cast<TUint64>(KPageSize));

// --- Entries --------------------------------------------------------------------------

constexpr TUint64 kPageBits[] = {
    KA64PteValid,         KA64PtePage, KA64PteAttrMask, KA64PteUser, KA64PteRO,
    KA64PteShareableMask, KA64PteAF,   KA64PteNG,       KA64PtePXN,  KA64PteUXN,
    KA64PtePageAddrMask,
};
constexpr TUint64 kTableBits[] = {
    KA64PdeValid,    KA64PdePageTable,      KA64PdePageTableAddrMask, KA64PdePXNTable,
    KA64PdeUXNTable, KA64PdeAPTableNoUser,  KA64PdeAPTableRO,
};
template <unsigned N>
constexpr bool Apart(const TUint64 (&bits)[N]) {
    TUint64 seen = 0;
    for (TUint64 bit : bits) {
        if (bit == 0 || (seen & bit) != 0) {
            return false;
        }
        seen |= bit;
    }
    return true;
}
static_assert(Apart(kPageBits) && Apart(kTableBits));
static_assert((KA64PteAttrMask >> KA64PteAttrShift) == 7);
static_assert(KA64PdeSectionAddrMask == (KA64PtePageAddrMask & ~TUint64(KChunkMask)));

}  // namespace
