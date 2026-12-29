// Symbian's tick on QEMU's virt board.

#ifndef NOON_VIRT_TICK_H
#define NOON_VIRT_TICK_H

namespace virt {

// Starts the timer, whose interrupt calls NTimerQ::Tick. Call NTimerQ::Init1 with
// kTickMicroseconds first, and have a current thread: Tick counts down its time slice.
void TickStart();

}  // namespace virt

// The board's interrupt handler, which TickStart gives to the nanokernel.
extern "C" void BoardInterrupt();

#endif
