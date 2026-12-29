// The serial port of QEMU's virt board, and power off.

#ifndef NOON_VIRT_SERIAL_H
#define NOON_VIRT_SERIAL_H

namespace virt {

void SerialInit();                      // call it before anything else here
void PrintChar(char c);
void Print(const char* text);
void PrintNumber(unsigned number);      // in decimal
void PrintHex(unsigned long number);    // 0x and all 16 digits

// Sends what is still waiting and switches the machine off.
[[noreturn]] void PowerOff();

}  // namespace virt

#endif
