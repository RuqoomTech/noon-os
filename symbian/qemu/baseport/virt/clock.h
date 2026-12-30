// The clock of QEMU's virt board, which keeps the date and time.

#ifndef NOON_VIRT_CLOCK_H
#define NOON_VIRT_CLOCK_H

namespace virt {

// Seconds since the start of 2000, as Symbian counts them.
int ClockRead();
void ClockSet(int seconds);

}  // namespace virt

#endif
