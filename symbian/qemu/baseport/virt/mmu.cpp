// Page tables for the start of every program, and the switch-on (ADR 0024, ADR 0025).
//
// They map the four chunks in mmu.h. Whatever is not listed there is not mapped, so using it
// is a crash. The ROM's bootstrap replaces these tables later in Phase 3.
//
// This file runs with the MMU off, so virt.ld links it at its physical address. It must not
// call other files, and it finds its own tables with Physical().
//
// Addresses: docs/research/qemu-virt.md. Table entries: docs/research/memory-map.md.

#include "mmu.h"

// virt.ld. All on a page boundary, in the top half.
extern "C" const char __code_start[], __text_end[], __rodata_end[];

namespace {

constexpr unsigned kEntries = KPagesInPDE;                  // in one table
constexpr unsigned kLevel1Entries = KLevel1TableSize / sizeof(TUint64);

// The top half. Level 1 covers 2 GB, 1 GB for each entry: the first has the ROM area, the
// second the devices and kernel data.
alignas(KLevel1TableSize) TUint64 topLevel1[kLevel1Entries];
alignas(KPageSize) TUint64 romGigabyte[kEntries];
alignas(KPageSize) TUint64 kernelGigabyte[kEntries];
alignas(KPageSize) TUint64 codePages[kEntries];
alignas(KPageSize) TUint64 dataPages[kEntries];

// The bottom half maps code and data to their physical addresses, so that the processor can go
// on when the MMU comes on. start.S switches it off after the jump to the top half.
alignas(KLevel1TableSize) TUint64 temporaryLevel1[kLevel1Entries];
alignas(KPageSize) TUint64 temporaryGigabyte[kEntries];

constexpr TUint64 kDevice = TUint64(virt::kMemoryStronglyOrdered) << KA64PteAttrShift |
                            KA64PteValid | KA64PteAF | KA64PtePXN | KA64PteUXN;
constexpr TUint64 kCode = TUint64(virt::kMemoryCached) << KA64PteAttrShift |
                          KA64PteValid | KA64PteInnerShareable | KA64PteAF | KA64PteRO | KA64PteUXN;
constexpr TUint64 kConstants = kCode | KA64PtePXN;
constexpr TUint64 kData = kConstants & ~KA64PteRO;

// Fields of TCR_EL1.
constexpr TUint64 kHalfSize = 64 - KHalfAddressBits;
constexpr TUint64 kTableAccess = 1 << 0 | 1 << 2 |          // IRGN, ORGN: read tables cached,
                                 3 << 4;                    // SH: inner shareable
constexpr TUint64 kBottomHalf = kHalfSize | kTableAccess << 8;          // T0SZ. TG0 0: 4 KB
constexpr TUint64 kTopHalf = kHalfSize << 16 | kTableAccess << 24 |     // T1SZ
                             2ul << 30;                                 // TG1: 4 KB
// The remaining fields are 0. IPS: physical addresses of 32 bits. AS: ASIDs of 8 bits.

// Bits of SCTLR_EL1.
constexpr TUint64 kMmu = 1 << 0;
constexpr TUint64 kAlignmentCheck = 1 << 1;
constexpr TUint64 kDataCache = 1 << 2;
constexpr TUint64 kInstructionCache = 1 << 12;

TUint64 AddressOf(const void* pointer) {
    return reinterpret_cast<TUintPtr>(pointer);
}

TUint64 Physical(const void* data) {
    return AddressOf(data) - virt::kDataAddress + virt::kDataPhysical;
}

TUint64 PointTo(const void* table) {
    return Physical(table) | KA64PdeValid | KA64PdePageTable;
}

unsigned Index(TUint64 address, TInt shift) {
    const unsigned entries = shift == KLevel1Shift ? 2 : kEntries;
    return (address >> shift) & (entries - 1);
}

// The entry for an address in one of the tables above, where it can be written now.
TUint64& Entry(TUint64* table, TUint64 address, TInt shift) {
    return reinterpret_cast<TUint64*>(Physical(table))[Index(address, shift)];
}

void BuildTables() {
    using namespace virt;
    Entry(topLevel1, kCodeAddress, KLevel1Shift) = PointTo(romGigabyte);
    Entry(topLevel1, kDataAddress, KLevel1Shift) = PointTo(kernelGigabyte);
    Entry(romGigabyte, kCodeAddress, KChunkShift) = PointTo(codePages);
    Entry(kernelGigabyte, kDataAddress, KChunkShift) = PointTo(dataPages);
    Entry(kernelGigabyte, kInterruptAddress, KChunkShift) = kInterruptPhysical | kDevice;
    Entry(kernelGigabyte, kSerialAddress, KChunkShift) = kSerialPhysical | kDevice;

    // The pages before __code_start hold this file and start.S. They are not mapped.
    for (TUint64 page = AddressOf(__code_start); page < AddressOf(__rodata_end); page += KPageSize) {
        const TUint64 access = page < AddressOf(__text_end) ? kCode : kConstants;
        Entry(codePages, page, KPageShift) =
            (page - kCodeAddress + kCodePhysical) | access | KA64PtePage;
    }
    for (TUint64 offset = 0; offset < KChunkSize; offset += KPageSize) {
        Entry(dataPages, kDataAddress + offset, KPageShift) =
            (kDataPhysical + offset) | kData | KA64PtePage;
    }

    Entry(temporaryLevel1, kCodePhysical, KLevel1Shift) = PointTo(temporaryGigabyte);
    Entry(temporaryGigabyte, kCodePhysical, KChunkShift) = kCodePhysical | kCode;
    Entry(temporaryGigabyte, kDataPhysical, KChunkShift) = kDataPhysical | kData;
}

}  // namespace

extern "C" void MmuOn() {
    BuildTables();

    TUint64 control;
    asm("mrs %0, sctlr_el1" : "=r"(control));
    control |= kMmu | kAlignmentCheck | kDataCache | kInstructionCache;
    asm volatile(
        "msr mair_el1, %0\n"
        "msr tcr_el1, %1\n"
        "msr ttbr0_el1, %2\n"
        "msr ttbr1_el1, %3\n"
        "tlbi vmalle1\n"                        // forget old translations
        "ic iallu\n"                            //   and old instructions
        "dsb sy\n"                              // the tables are in memory, and both are done
        "isb\n"
        "msr sctlr_el1, %4\n"
        "isb"                                   // the next instruction is fetched through them
        : : "r"(virt::kTypeStronglyOrdered << (8 * virt::kMemoryStronglyOrdered) |
                virt::kTypeCached << (8 * virt::kMemoryCached)),
            "r"(kBottomHalf | kTopHalf), "r"(Physical(temporaryLevel1)),
            "r"(Physical(topLevel1)), "r"(control)
        : "memory");
}
