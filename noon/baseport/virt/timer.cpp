// The timer of QEMU's virt board: the core's own virtual timer.
//
// The source of every register below is in docs/research/qemu-virt.md.

#include "timer.h"

#include <stdint.h>

namespace {

constexpr uint64_t kEnable = 1u << 0;           // CNTV_CTL_EL0. Bit 1 clear: ask for interrupts

uint64_t period;                                // in counts

// Each write is followed by isb, so that it is done before the next instruction.
void SetControl(uint64_t value) {
    asm volatile("msr cntv_ctl_el0, %0\n isb" : : "r"(value));
}

void SetCompare(uint64_t value) {
    asm volatile("msr cntv_cval_el0, %0\n isb" : : "r"(value));
}

}  // namespace

namespace virt {

unsigned long TimerCount() {
    uint64_t count;
    asm volatile("isb\n mrs %0, cntvct_el0" : "=r"(count));     // isb: do not read it early
    return count;
}

unsigned long TimerFrequency() {
    uint64_t frequency;
    asm volatile("mrs %0, cntfrq_el0" : "=r"(frequency));
    return frequency;
}

void TimerStart(unsigned microseconds) {
    period = TimerFrequency() * microseconds / 1000000;
    SetCompare(TimerCount() + period);
    SetControl(kEnable);
}

void TimerNext() {
    uint64_t compare;
    asm volatile("mrs %0, cntv_cval_el0" : "=r"(compare));
    SetCompare(compare + period);
}

void TimerStop() {
    SetControl(0);
}

}  // namespace virt
