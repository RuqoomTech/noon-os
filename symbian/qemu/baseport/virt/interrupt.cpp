// The interrupt controller of QEMU's virt board (GICv2).
//
// The source of every address and register below is in docs/research/qemu-virt.md.

#include "interrupt.h"
#include "mmu.h"

#include <stdint.h>

namespace {

// The distributor decides which interrupts are on.
constexpr uintptr_t kDistributor = virt::kInterruptAddress;
constexpr uintptr_t kDistControl = 0x000;       // GICD_CTLR
constexpr uintptr_t kDistEnable = 0x100;        // GICD_ISENABLERn: write 1 to switch on
constexpr uintptr_t kDistDisable = 0x180;       // GICD_ICENABLERn: write 1 to switch off
constexpr uintptr_t kDistClear = 0x280;         // GICD_ICPENDRn: write 1 to forget
constexpr uintptr_t kDistTargets = 0x800;       // GICD_ITARGETSRn: a byte for each interrupt

// The CPU interface hands them to the core.
constexpr uintptr_t kCpuInterface = virt::kInterruptAddress + 0x10000;
constexpr uintptr_t kCpuControl = 0x000;        // GICC_CTLR
constexpr uintptr_t kCpuPriorityMask = 0x004;   // GICC_PMR
constexpr uintptr_t kCpuAcknowledge = 0x00C;    // GICC_IAR
constexpr uintptr_t kCpuEnd = 0x010;            // GICC_EOIR

// Every interrupt starts in group 0, which arrives as an IRQ. The same bit in both controls.
constexpr uint32_t kEnableGroup0 = 1u << 0;
constexpr uint32_t kAllowAll = 0xFF;            // let every priority above the lowest through
constexpr uint32_t kIdMask = 0x3FF;

volatile uint32_t& Register(uintptr_t base, uintptr_t offset) {
    return *reinterpret_cast<volatile uint32_t*>(base + offset);
}

}  // namespace

namespace virt {

// Priorities stay at their start value, 0, the most urgent: no interrupt interrupts another.
void InterruptInit() {
    for (unsigned id = 32; id < kInterruptCount; id += 4) {
        Register(kDistributor, kDistTargets + id) = 0x01010101;     // devices interrupt core 0
    }
    Register(kCpuInterface, kCpuPriorityMask) = kAllowAll;
    Register(kCpuInterface, kCpuControl) = kEnableGroup0;
    Register(kDistributor, kDistControl) = kEnableGroup0;
}

void InterruptEnable(unsigned id) {
    Register(kDistributor, kDistEnable + id / 32 * 4) = 1u << id % 32;
}

void InterruptDisable(unsigned id) {
    Register(kDistributor, kDistDisable + id / 32 * 4) = 1u << id % 32;
}

void InterruptClear(unsigned id) {
    Register(kDistributor, kDistClear + id / 32 * 4) = 1u << id % 32;
}

unsigned InterruptAcknowledge() {
    return Register(kCpuInterface, kCpuAcknowledge) & kIdMask;
}

void InterruptEnd(unsigned id) {
    // The device was told to stop asking. That must have happened before the controller
    // looks again, or the same interrupt comes twice.
    asm volatile("dsb sy" : : : "memory");
    Register(kCpuInterface, kCpuEnd) = id;
}

}  // namespace virt
