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
constexpr uint16_t kFwCfgDirectory = 0x19;      // the item that lists the files
constexpr unsigned kNameSize = 56;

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

}  // namespace

namespace virt {

int FwCfgRead(const char* name, void* buffer, unsigned size) {
    Select(kFwCfgDirectory);
    for (uint32_t files = NextNumber(4); files; --files) {
        const uint32_t length = NextNumber(4);
        const uint16_t item = static_cast<uint16_t>(NextNumber(2));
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
            Select(item);
            for (unsigned i = 0; i < size && i < length; ++i) {
                static_cast<uint8_t*>(buffer)[i] = NextByte();
            }
            return static_cast<int>(length);
        }
    }
    return -1;
}

}  // namespace virt
