// Prints "Noon" and the current exception level on the serial port, then powers off.

#include <stdint.h>

#include "serial.h"

namespace {

unsigned CurrentExceptionLevel() {
    uint64_t value;
    asm volatile("mrs %0, CurrentEL" : "=r"(value));
    return (value >> 2) & 3;                    // the level is in bits 3:2
}

}  // namespace

extern "C" void BoardMain() {
    virt::SerialInit();
    virt::Print("Noon\nException level: EL");
    virt::PrintNumber(CurrentExceptionLevel());
    virt::PrintChar('\n');
    virt::PowerOff();
}
