// Checks that the MMU and the caches are on, and how addresses are mapped (task 3.2).
//
// Two views: the processor's own answer (the AT instruction), and the table entry, read here
// step by step. AT does not say whether code may run. The crash program covers accesses that
// must fail.

#include "check.h"

#include <memmodel/epoc/flexible/aarch64/mmboot.h>

extern "C" const char __image_start[], __text_end[], __rodata_end[], __stack_top[];

namespace {

enum Kind { kUnmapped, kDevice, kCode, kConstants, kData };

// PAR_EL1, which holds the answer of AT.
constexpr TUint64 kFailed = 1;
constexpr unsigned kTypeShift = 56;             // memory type, as in MAIR_EL1
constexpr TUint64 kInnerShareable = 3 << 7;
constexpr TUint64 kPhysicalPage = 0x0000FFFFFFFFF000;

TUint64 Ask(TUint64 address, bool write) {
    TUint64 answer;
    if (write) {
        asm volatile("at s1e1w, %1\nisb\nmrs %0, par_el1" : "=r"(answer) : "r"(address));
    } else {
        asm volatile("at s1e1r, %1\nisb\nmrs %0, par_el1" : "=r"(answer) : "r"(address));
    }
    return answer;
}

bool UserCanRead(TUint64 address) {
    TUint64 answer;
    asm volatile("at s1e0r, %1\nisb\nmrs %0, par_el1" : "=r"(answer) : "r"(address));
    return !(answer & kFailed);
}

// The entry that maps an address in the lower half, or 0. Tables are where their physical
// address says, because every address maps to itself.
TUint64 Entry(TUint64 address) {
    TUint64 table;                              // no ASID in use: just the address
    asm volatile("mrs %0, ttbr0_el1" : "=r"(table));
    for (int shift = KLevel1Shift; ; shift -= 9) {
        const TUint64 entry = reinterpret_cast<const TUint64*>(table)[(address >> shift) & 511];
        if (!(entry & KA64PteValid)) {
            return 0;
        }
        if (shift == KPageShift || !(entry & KA64PdePageTable)) {
            return entry;
        }
        table = entry & KA64PdePageTableAddrMask;
    }
}

bool IsMapped(TUint64 address, Kind kind) {
    const TUint64 read = Ask(address, false);
    const TUint64 write = Ask(address, true);
    if (kind == kUnmapped) {
        return (read & kFailed) && (write & kFailed);
    }
    const bool writable = kind == kDevice || kind == kData;
    const TUint64 noRun = kind == kCode ? KA64PteUXN : KA64PtePXN | KA64PteUXN;
    if ((read & kFailed) || !(write & kFailed) != writable || UserCanRead(address)) {
        return false;
    }
    if ((read & kPhysicalPage) != (address & kPhysicalPage)) {
        return false;
    }
    if ((Entry(address) & (KA64PtePXN | KA64PteUXN)) != noRun) {
        return false;
    }
    if (kind == kDevice) {
        return read >> kTypeShift == 0;
    }
    return read >> kTypeShift == 0xFF && (read & kInnerShareable) == kInnerShareable;
}

}  // namespace

void TestMapping() {
    const auto address = [](const void* p) { return TUint64(reinterpret_cast<TUintPtr>(p)); };

    TUint64 control;
    asm volatile("mrs %0, sctlr_el1" : "=r"(control));
    CHECK(control & 1 << 0);                    // MMU
    CHECK(control & 1 << 1);                    // unaligned accesses are errors
    CHECK(control & 1 << 2);                    // data cache
    CHECK(control & 1 << 12);                   // instruction cache
    asm volatile("mrs %0, tcr_el1" : "=r"(control));
    CHECK((control & 63) == 33);                // the lower half has 31 bits, 2 GB
    CHECK((control >> 16 & 63) == 33);          //   and so has the upper half,
    CHECK(control & 1 << 23);                   //   which has no tables yet
    CHECK((control >> 8 & 63) == 0b110101);     // tables are read through the caches

    // Programs. Each page of the image, so that both boundaries are covered.
    const TUint64 image = address(__image_start);
    CHECK(address(__text_end) > image && address(__rodata_end) > address(__text_end));
    for (TUint64 page = image; page < address(__stack_top); page += KPageSize) {
        CHECK(IsMapped(page, page < address(__text_end) ? kCode
                           : page < address(__rodata_end) ? kConstants : kData));
    }
    static const TUint32 constant = 1;
    static TUint32 variable;
    CHECK(IsMapped(reinterpret_cast<TUintPtr>(&TestMapping), kCode));
    CHECK(IsMapped(address(&constant), kConstants));
    CHECK(IsMapped(address(&variable), kData));

    // RAM, 128 MB from 0x40000000, in pieces of 2 MB, and what is just outside.
    CHECK(IsMapped(0x3FFFF000, kUnmapped));
    for (TUint64 chunk = 0x40000000; chunk < 0x48000000; chunk += KChunkSize) {
        CHECK(chunk == image || IsMapped(chunk, kData));
        CHECK(IsMapped(chunk + KChunkMask, kData));
    }
    CHECK(IsMapped(0x48000000, kUnmapped));

    // Devices.
    CHECK(IsMapped(0x08000000, kDevice));       // interrupt controller, distributor
    CHECK(IsMapped(0x08010000, kDevice));       //   and CPU interface
    CHECK(IsMapped(0x09000000, kDevice));       // serial port

    // Everything else: the null pointer, the end of the lower half, no half, the upper half.
    CHECK(IsMapped(0, kUnmapped));
    CHECK(IsMapped(0x07FFF000, kUnmapped));
    CHECK(IsMapped(0x7FFFF000, kUnmapped));
    CHECK(IsMapped(0x80000000, kUnmapped));
    CHECK(IsMapped(KGlobalMemoryBase, kUnmapped));
    CHECK(IsMapped(KPageTableEnd, kUnmapped));
}
