// The serial port of QEMU's virt board, and power off.
//
// The source of every address and register below is in docs/research/qemu-virt.md.

#include "serial.h"
#include "mmu.h"

#include <stdint.h>

namespace {

// PL011 serial port.
#ifdef __BOOTSTRAP__
constexpr uintptr_t kUartBase = virt::kSerialPhysical;     // the MMU is still off
#else
constexpr uintptr_t kUartBase = virt::kSerialAddress;
#endif
constexpr uintptr_t kUartData = 0x000;          // UARTDR
constexpr uintptr_t kUartFlags = 0x018;         // UARTFR
constexpr uintptr_t kUartLineControl = 0x02C;   // UARTLCR_H
constexpr uintptr_t kUartControl = 0x030;       // UARTCR

constexpr uint32_t kFlagBusy = 1u << 3;         // still sending
constexpr uint32_t kFlagTxFull = 1u << 5;       // no room for another character
constexpr uint32_t kLineFifoEnable = 1u << 4;
constexpr uint32_t kLine8Bits = 3u << 5;
constexpr uint32_t kControlEnable = 1u << 0;
constexpr uint32_t kControlTxEnable = 1u << 8;

// PSCI functions that switch the machine off, and off and on again.
constexpr uint32_t kPsciSystemOff = 0x84000008;
constexpr uint32_t kPsciSystemReset = 0x84000009;

volatile uint32_t& UartRegister(uintptr_t offset) {
    return *reinterpret_cast<volatile uint32_t*>(kUartBase + offset);
}

[[noreturn]] void CallPsci(uint64_t function) {
    while (UartRegister(kUartFlags) & kFlagBusy) {
    }
    register uint64_t x0 asm("x0") = function;
    asm volatile("hvc #0" : "+r"(x0) : :
                 "x1", "x2", "x3", "x4", "x5", "x6", "x7", "x8", "x9", "x10", "x11",
                 "x12", "x13", "x14", "x15", "x16", "x17", "memory");
    for (;;) {                                  // it failed: run.py reports a timeout
        asm volatile("wfe");
    }
}

}  // namespace

namespace virt {

// The baud rate is left alone: QEMU ignores it, and this board only exists there.
void SerialInit() {
    UartRegister(kUartControl) = 0;
    UartRegister(kUartLineControl) = kLine8Bits | kLineFifoEnable;
    UartRegister(kUartControl) = kControlEnable | kControlTxEnable;
}

void PrintChar(char c) {
    while (UartRegister(kUartFlags) & kFlagTxFull) {
    }
    UartRegister(kUartData) = static_cast<unsigned char>(c);
}

void Print(const char* text) {
    for (; *text; ++text) {
        PrintChar(*text);
    }
}

void PrintNumber(unsigned number) {
    if (number >= 10) {
        PrintNumber(number / 10);
    }
    PrintChar(static_cast<char>('0' + number % 10));
}

void PrintHex(unsigned long number) {
    Print("0x");
    for (int shift = 60; shift >= 0; shift -= 4) {
        PrintChar("0123456789abcdef"[(number >> shift) & 0xF]);
    }
}

void PowerOff() {
    CallPsci(kPsciSystemOff);
}

void Restart() {
    CallPsci(kPsciSystemReset);
}

}  // namespace virt
