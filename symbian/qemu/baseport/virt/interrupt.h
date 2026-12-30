// The interrupt controller of QEMU's virt board (GICv2).

#ifndef NOON_VIRT_INTERRUPT_H
#define NOON_VIRT_INTERRUPT_H

namespace virt {

constexpr unsigned kInterruptTimer = 27;        // the virtual timer of this core
constexpr unsigned kInterruptNone = 1023;       // nothing is waiting

// Switches the controller on. Each interrupt still needs InterruptEnable.
void InterruptInit();

// Only for the core's own interrupts, 0 to 31. Devices have higher numbers, and those also
// need a target core: that comes with the first device that needs an interrupt.
void InterruptEnable(unsigned id);
void InterruptDisable(unsigned id);

// Takes the most urgent waiting interrupt and returns its number, or kInterruptNone. Each
// number must be given back with InterruptEnd, after the device stopped asking.
unsigned InterruptAcknowledge();
void InterruptEnd(unsigned id);

}  // namespace virt

#endif
