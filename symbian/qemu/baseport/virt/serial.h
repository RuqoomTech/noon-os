// The serial port of QEMU's virt board, power off and restart.

#ifndef NOON_VIRT_SERIAL_H
#define NOON_VIRT_SERIAL_H

namespace virt {

void SerialInit();                      // call it before anything else here
void PrintChar(char c);
void Print(const char* text);
void PrintNumber(unsigned number);      // in decimal
void PrintHex(unsigned long number);    // 0x and all 16 digits

// Send what is still waiting, then switch the machine off, or off and on again.
[[noreturn]] void PowerOff();
[[noreturn]] void Restart();

}  // namespace virt

#endif
