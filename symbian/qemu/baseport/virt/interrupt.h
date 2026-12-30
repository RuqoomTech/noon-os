// The interrupt controller of QEMU's virt board (GICv2).

#ifndef NOON_VIRT_INTERRUPT_H
#define NOON_VIRT_INTERRUPT_H

namespace virt {

constexpr unsigned kInterruptTimer = 27;        // the virtual timer of this core
constexpr unsigned kInterruptNone = 1023;       // nothing is waiting
constexpr unsigned kInterruptCount = 288;       // the core's own 32, and 256 for devices

// Switches the controller on. Each interrupt still needs InterruptEnable.
void InterruptInit();

void InterruptEnable(unsigned id);
void InterruptDisable(unsigned id);
void InterruptClear(unsigned id);               // forget that the device asked

// Takes the most urgent waiting interrupt and returns its number, or kInterruptNone. Each
// number must be given back with InterruptEnd, after the device stopped asking.
unsigned InterruptAcknowledge();
void InterruptEnd(unsigned id);

}  // namespace virt

#endif
