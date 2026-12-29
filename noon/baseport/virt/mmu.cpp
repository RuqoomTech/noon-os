// Page tables for the start of every program, and the switch-on (ADR 0024).
//
// Each address maps to itself. Whatever is not listed here is not mapped, so using it is a
// crash. The ROM's bootstrap replaces these tables later in Phase 3.
//
// Addresses: docs/research/qemu-virt.md. Table entries: docs/research/memory-map.md.

#include "mmu.h"

#include <memmodel/epoc/flexible/aarch64/mmboot.h>

// virt.ld. All on a page boundary.
extern "C" const char __image_start[], __text_end[], __rodata_end[];

namespace {

constexpr TUint64 kDevices[] = {0x08000000, 0x09000000};    // interrupt controller, serial port
constexpr TUint64 kRam = 0x40000000;
constexpr TUint64 kRamSize = 128 * 1024 * 1024;             // -m in run.py

constexpr unsigned kEntries = KPagesInPDE;                  // in one table

// Level 1 covers 2 GB, 1 GB for each entry. The lower one has the devices, the upper one RAM.
alignas(KLevel1TableSize) TUint64 level1[KLevel1TableSize / sizeof(TUint64)];
alignas(KPageSize) TUint64 lowerGigabyte[kEntries];
alignas(KPageSize) TUint64 upperGigabyte[kEntries];
alignas(KPageSize) TUint64 imagePages[kEntries];               // the 2 MB that hold the program

constexpr TUint64 kDevice = TUint64(virt::kMemoryStronglyOrdered) << KA64PteAttrShift |
                            KA64PteValid | KA64PteAF | KA64PtePXN | KA64PteUXN;
constexpr TUint64 kCode = TUint64(virt::kMemoryCached) << KA64PteAttrShift |
                          KA64PteValid | KA64PteInnerShareable | KA64PteAF | KA64PteRO | KA64PteUXN;
constexpr TUint64 kConstants = kCode | KA64PtePXN;
constexpr TUint64 kData = kConstants & ~KA64PteRO;

// Fields of TCR_EL1.
constexpr TUint64 kHalfSize = 64 - KHalfAddressBits;
constexpr TUint64 kLowerHalf = kHalfSize |                  // T0SZ
                               1 << 8 | 1 << 10 |           // IRGN0, ORGN0: read tables cached,
                               3 << 12;                     // SH0: inner shareable. TG0 0: 4 KB
constexpr TUint64 kUpperHalf = kHalfSize << 16 |            // T1SZ
                               1 << 23 |                    // EPD1: nothing is mapped there yet
                               2ul << 30;                   // TG1: 4 KB
// The remaining fields are 0. IPS: physical addresses of 32 bits. AS: ASIDs of 8 bits.

// Bits of SCTLR_EL1.
constexpr TUint64 kMmu = 1 << 0;
constexpr TUint64 kAlignmentCheck = 1 << 1;
constexpr TUint64 kDataCache = 1 << 2;
constexpr TUint64 kInstructionCache = 1 << 12;

TUint64 AddressOf(const void* pointer) {
    return reinterpret_cast<TUintPtr>(pointer);
}

TUint64 PointTo(const void* table) {
    return AddressOf(table) | KA64PdeValid | KA64PdePageTable;
}

unsigned Index(TUint64 address, TInt shift) {
    return (address >> shift) & (kEntries - 1);
}

void BuildTables() {
    level1[0] = PointTo(lowerGigabyte);
    level1[1] = PointTo(upperGigabyte);
    for (TUint64 address : kDevices) {
        lowerGigabyte[Index(address, KChunkShift)] = address | kDevice;
    }
    for (TUint64 address = kRam; address < kRam + kRamSize; address += KChunkSize) {
        upperGigabyte[Index(address, KChunkShift)] = address | kData;
    }

    // The program's own 2 MB again, page by page.
    const TUint64 image = AddressOf(__image_start);
    upperGigabyte[Index(image, KChunkShift)] = PointTo(imagePages);
    for (TUint64 page = image; page < image + KChunkSize; page += KPageSize) {
        const TUint64 access = page < AddressOf(__text_end) ? kCode
                             : page < AddressOf(__rodata_end) ? kConstants : kData;
        imagePages[Index(page, KPageShift)] = page | access | KA64PtePage;
    }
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
        "msr ttbr1_el1, xzr\n"
        "tlbi vmalle1\n"                        // forget old translations
        "ic iallu\n"                            //   and old instructions
        "dsb sy\n"                              // the tables are in memory, and both are done
        "isb\n"
        "msr sctlr_el1, %3\n"
        "isb"                                   // the next instruction is fetched through them
        : : "r"(virt::kTypeStronglyOrdered << (8 * virt::kMemoryStronglyOrdered) |
                virt::kTypeCached << (8 * virt::kMemoryCached)),
            "r"(kLowerHalf | kUpperHalf), "r"(level1), "r"(control)
        : "memory");
}
