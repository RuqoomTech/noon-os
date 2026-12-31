// QEMU's firmware configuration device.
//
// Source: QEMU, docs/specs/fw_cfg.rst. The address is in docs/research/qemu-virt.md.

#include "fwcfg.h"
#include "mmu.h"

#include <stdint.h>

namespace {

constexpr uintptr_t kFwCfg = virt::kSerialAddress + 0x20000;
constexpr uintptr_t kFwCfgData = 0;             // each read gives the next byte
constexpr uintptr_t kFwCfgSelector = 8;         // which item to read, the high byte first
constexpr uintptr_t kFwCfgDma = 16;             // where a request is in memory, the high byte first
constexpr uint16_t kFwCfgDirectory = 0x19;      // the item that lists the files
constexpr unsigned kNameSize = 56;

// A request for the device to copy memory itself. Every number has its high byte first.
struct Request {
    uint32_t control;                           // 0 when it is done
    uint32_t length;
    uint64_t address;                           // physical
};
constexpr uint32_t kSelect = 1 << 3;            // the item is in the high half of "control"
constexpr uint32_t kWrite = 1 << 4;
constexpr unsigned kRequestOffset = virt::kFwCfgWriteSize - sizeof(Request);

void Select(uint16_t item) {
    *reinterpret_cast<volatile uint16_t*>(kFwCfg + kFwCfgSelector) = __builtin_bswap16(item);
}

uint8_t NextByte() {
    return *reinterpret_cast<volatile uint8_t*>(kFwCfg + kFwCfgData);
}

uint32_t NextNumber(unsigned bytes) {           // the highest byte comes first
    uint32_t number = 0;
    while (bytes--) {
        number = number << 8 | NextByte();
    }
    return number;
}

// Returns the size of the file, or -1 if there is none.
int Find(const char* name, uint16_t& item) {
    Select(kFwCfgDirectory);
    for (uint32_t files = NextNumber(4); files; --files) {
        const uint32_t length = NextNumber(4);
        item = static_cast<uint16_t>(NextNumber(2));
        NextNumber(2);                          // reserved
        bool same = true;
        bool ended = false;
        for (unsigned i = 0; i < kNameSize; ++i) {
            const uint8_t c = NextByte();
            if (!ended) {
                same = same && c == static_cast<uint8_t>(name[i]);
                ended = !same || !c;
            }
        }
        if (same) {
            return static_cast<int>(length);
        }
    }
    return -1;
}

}  // namespace

namespace virt {

int FwCfgRead(const char* name, void* buffer, unsigned size) {
    uint16_t item;
    const int length = Find(name, item);
    if (length > 0) {
        Select(item);
        for (unsigned i = 0; i < size && i < static_cast<unsigned>(length); ++i) {
            static_cast<uint8_t*>(buffer)[i] = NextByte();
        }
    }
    return length;
}

bool FwCfgWrite(const char* name, void* memory, unsigned long physical, unsigned size) {
    uint16_t item;
    if (size > kRequestOffset || Find(name, item) != static_cast<int>(size)) {
        return false;
    }
    auto& request = *reinterpret_cast<volatile Request*>(static_cast<uint8_t*>(memory) + kRequestOffset);
    request.control = __builtin_bswap32(static_cast<uint32_t>(item) << 16 | kSelect | kWrite);
    request.length = __builtin_bswap32(size);
    request.address = __builtin_bswap64(physical);
    asm volatile("dsb sy" : : : "memory");      // the device must see the request
    *reinterpret_cast<volatile uint64_t*>(kFwCfg + kFwCfgDma) = __builtin_bswap64(physical + kRequestOffset);
    asm volatile("dsb sy" : : : "memory");
    return request.control == 0;                // QEMU does it at once
}

}  // namespace virt
