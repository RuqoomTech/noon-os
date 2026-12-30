// Checks that the MMU and the caches are on, how addresses are mapped, and that the program
// runs in the top half (tasks 3.2 and 3.3).
//
// Two views: the processor's own answer (the AT instruction), and the table entry, read here
// step by step. AT does not say whether code may run. The crash program covers accesses that
// must fail.

#include "check.h"

#include "mmu.h"

extern "C" const char __code_start[], __text_end[], __rodata_end[];

namespace {

enum Kind { kDevice, kCode, kConstants, kData };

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

// The entry that maps an address in the top half, or 0. The tables are in the data area.
TUint64 Entry(TUint64 address) {
    TUint64 table;                              // no ASID in use: just the address
    asm volatile("mrs %0, ttbr1_el1" : "=r"(table));
    for (int shift = KLevel1Shift; ; shift -= 9) {
        const unsigned index = (address >> shift) & (shift == KLevel1Shift ? 1 : 511);
        const TUint64 entry = reinterpret_cast<const TUint64*>(
            table - virt::kDataPhysical + virt::kDataAddress)[index];
        if (!(entry & KA64PteValid)) {
            return 0;
        }
        if (shift == KPageShift || !(entry & KA64PdePageTable)) {
            return entry;
        }
        table = entry & KA64PdePageTableAddrMask;
    }
}

bool IsUnmapped(TUint64 address) {
    return (Ask(address, false) & kFailed) && (Ask(address, true) & kFailed);
}

bool IsMapped(TUint64 address, TUint64 physical, Kind kind) {
    const TUint64 read = Ask(address, false);
    const TUint64 write = Ask(address, true);
    const bool writable = kind == kDevice || kind == kData;
    const TUint64 noRun = kind == kCode ? KA64PteUXN : KA64PtePXN | KA64PteUXN;
    if ((read & kFailed) || !(write & kFailed) != writable || UserCanRead(address)) {
        return false;
    }
    if ((read & kPhysicalPage) != (physical & kPhysicalPage)) {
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
    CHECK((control & 63) == 33);                // the bottom half has 31 bits, 2 GB,
    CHECK(control & 1 << 7);                    //   and is switched off
    CHECK((control >> 16 & 63) == 33);          // the top half also has 2 GB,
    CHECK(!(control & 1 << 23));                //   and is on
    CHECK((control >> 24 & 63) == 0b110101);    // its tables are read through the caches

    asm volatile("mrs %0, ttbr0_el1" : "=r"(control));
    CHECK(control == 0);                        // start-up's temporary tables are forgotten

    // Where the program runs.
    TUint64 stack, code, vectors;
    asm volatile("mov %0, sp" : "=r"(stack));
    asm volatile("adr %0, ." : "=r"(code));
    asm volatile("mrs %0, vbar_el1" : "=r"(vectors));
    CHECK(stack - virt::kDataAddress < KChunkSize);
    CHECK(code - virt::kCodeAddress < KChunkSize);
    CHECK(vectors - virt::kCodeAddress < KChunkSize);

    // Code and constants: each page of the chunk.
    const TUint64 codeStart = address(__code_start);
    const TUint64 codeEnd = address(__text_end);
    const TUint64 constantsEnd = address(__rodata_end);
    CHECK(virt::kCodeAddress < codeStart && codeStart < codeEnd && codeEnd < constantsEnd);
    for (TUint64 offset = 0; offset < KChunkSize; offset += KPageSize) {
        const TUint64 page = virt::kCodeAddress + offset;
        if (page < codeStart || page >= constantsEnd) {
            CHECK(IsUnmapped(page));
        } else {
            CHECK(IsMapped(page, virt::kCodePhysical + offset, page < codeEnd ? kCode : kConstants));
        }
    }

    // Data and the stack: the whole chunk.
    for (TUint64 offset = 0; offset < KChunkSize; offset += KPageSize) {
        CHECK(IsMapped(virt::kDataAddress + offset, virt::kDataPhysical + offset, kData));
    }

    static const TUint32 constant = 1;
    static TUint32 variable;
    CHECK(reinterpret_cast<TUintPtr>(&TestMapping) - codeStart < codeEnd - codeStart);
    CHECK(address(&constant) - codeEnd < constantsEnd - codeEnd);
    CHECK(address(&variable) - virt::kDataAddress < KChunkSize);

    // Devices: the distributor and the CPU interface of the interrupt controller, serial port.
    CHECK(IsMapped(virt::kInterruptAddress, 0x08000000, kDevice));
    CHECK(IsMapped(virt::kInterruptAddress + 0x10000, 0x08010000, kDevice));
    CHECK(IsMapped(virt::kSerialAddress, 0x09000000, kDevice));

    // Nothing else, in particular not the physical addresses that start-up used.
    const TUint64 nothing[] = {
        0, KUserLocalDataBase, 0x08000000, 0x09000000, 0x40000000, 0x40200000, 0x40400000,
        0x7FFFF000, 0x80000000, 0xC8000000,                         // bottom half, and above it
        KGlobalMemoryBase - KPageSize, KGlobalMemoryBase + KChunkSize, KPrimaryIOBase - KPageSize,
        virt::kSerialAddress + KChunkSize, KKernelDataBase - KPageSize, KKernelDataBase + KChunkSize,
        KSuperPageLinAddr, KPageTableEnd, ~TUint64(KPageMask)};
    for (TUint64 page : nothing) {
        CHECK(IsUnmapped(page));
    }
}
