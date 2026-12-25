// Prints "Noon" and the current exception level on the serial port, then powers off.
//
// The source of every address and register below is in docs/research/qemu-virt.md.

#include <stdint.h>

namespace {

// PL011 serial port.
constexpr uintptr_t kUartBase = 0x09000000;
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

// PSCI function that switches the machine off.
constexpr uint32_t kPsciSystemOff = 0x84000008;

volatile uint32_t& UartRegister(uintptr_t offset) {
    return *reinterpret_cast<volatile uint32_t*>(kUartBase + offset);
}

// The baud rate is left alone: QEMU ignores it, and this program only runs there.
void UartInit() {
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

void UartFlush() {
    while (UartRegister(kUartFlags) & kFlagBusy) {
    }
}

unsigned CurrentExceptionLevel() {
    uint64_t value;
    asm volatile("mrs %0, CurrentEL" : "=r"(value));
    return (value >> 2) & 3;                    // the level is in bits 3:2
}

// Returns only if the call fails.
void PowerOff() {
    register uint64_t x0 asm("x0") = kPsciSystemOff;
    asm volatile("hvc #0" : "+r"(x0) : :
                 "x1", "x2", "x3", "x4", "x5", "x6", "x7", "x8", "x9", "x10", "x11",
                 "x12", "x13", "x14", "x15", "x16", "x17", "memory");
}

}  // namespace

extern "C" void HelloMain() {
    UartInit();
    Print("Noon\nException level: EL");
    PrintChar(static_cast<char>('0' + CurrentExceptionLevel()));
    PrintChar('\n');
    UartFlush();
    PowerOff();
}
