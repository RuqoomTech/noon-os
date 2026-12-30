// The timer of QEMU's virt board: the core's own virtual timer.

#ifndef NOON_VIRT_TIMER_H
#define NOON_VIRT_TIMER_H

namespace virt {

constexpr unsigned kTickMicroseconds = 1000;    // Symbian's nanokernel tick

unsigned long TimerCount();                     // counts up all the time
unsigned long TimerFrequency();                 // counts per second

// Asks for interrupt kInterruptTimer once per period, the first after one period.
void TimerStart(unsigned microseconds);

// Call it once for each interrupt: stops this one and sets the time of the next. The times
// are a fixed distance apart, so a late call loses nothing: the missed ones follow at once.
void TimerNext();

void TimerStop();

}  // namespace virt

#endif
