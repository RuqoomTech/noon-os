// The clock of QEMU's virt board (PL031).
//
// The source of every address and register below is in docs/research/qemu-virt.md.

#include "clock.h"
#include "mmu.h"

#include <stdint.h>

namespace {

constexpr uintptr_t kClock = virt::kSerialAddress + 0x10000;
constexpr uintptr_t kClockData = 0x000;         // RTCDR: seconds, counting up
constexpr uintptr_t kClockLoad = 0x008;         // RTCLR: the new value of RTCDR

constexpr uint32_t kSeconds1970To2000 = 946684800;  // QEMU counts from the start of 1970

volatile uint32_t& Register(uintptr_t offset) {
    return *reinterpret_cast<volatile uint32_t*>(kClock + offset);
}

}  // namespace

namespace virt {

int ClockRead() {
    return static_cast<int>(Register(kClockData) - kSeconds1970To2000);
}

void ClockSet(int seconds) {
    Register(kClockLoad) = static_cast<uint32_t>(seconds) + kSeconds1970To2000;
}

}  // namespace virt
