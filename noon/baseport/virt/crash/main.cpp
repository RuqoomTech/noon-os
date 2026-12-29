// Crashes on purpose, to check the exception report.
//
// run.py writes the number of the crash to kCaseAddress before the program starts, and
// knows what each report must say. Keep CASES in run.py in the same order.

#include <aarch64.h>

#include "interrupt.h"
#include "serial.h"
#include "timer.h"

namespace {

constexpr TUintPtr kCaseAddress = 0x47000000;   // RAM that the program does not use
constexpr TUintPtr kNowhere = 0x50000000;       // after the end of RAM (128 MB)

TUint64 number = 0x1122334455667788;

[[gnu::noinline]] void CrashWrite() {
    *reinterpret_cast<volatile TUint32*>(kNowhere + 0x10) = 1;
}

[[gnu::noinline]] void CrashRead() {
    static_cast<void>(*reinterpret_cast<volatile TUint32*>(kNowhere + 0x20));
}

// The MMU is off, so an unaligned access is not allowed.
[[gnu::noinline]] void CrashUnaligned() {
    TUint64 value;
    asm volatile("ldr %0, [%1]" : "=r"(value) : "r"(reinterpret_cast<TUintPtr>(&number) + 1));
}

[[gnu::noinline]] void CrashJump() {
    asm volatile("blr %0" : : "r"(kNowhere) : "x30");
}

[[gnu::noinline]] void CrashJumpUnaligned() {
    asm volatile("blr %0" : : "r"(kNowhere + 2) : "x30");
}

// The report must not need the stack that went wrong.
[[gnu::noinline]] void CrashStack() {
    asm volatile("mov sp, %0\n"
                 "str xzr, [sp, #-16]!" : : "r"(kNowhere + 0x100));
}

[[gnu::noinline]] void CrashBreakpoint() {
    asm volatile("brk #255");                   // what Symbian's __crash() does
}

// Every byte of a register holds the register's number, so that a mixed-up one shows.
[[gnu::noinline]] void CrashRegisters() {
    asm volatile(
        ".irp n, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, "
        "21, 22, 23, 24, 25, 26, 27, 28, 29, 30\n"
        "ldr x\\n, =(\\n * 0x0101010101010101)\n"
        ".endr\n"
        "udf #0\n"
        ".ltorg");
}

// The board has not given the nanokernel an interrupt handler. The entry looks for one, and
// must put back the registers that it used.
[[gnu::noinline]] void CrashInterrupt() {
    virt::InterruptInit();
    virt::InterruptEnable(virt::kInterruptTimer);
    virt::TimerStart(virt::kTickMicroseconds);
    asm volatile(
        ".irp n, 0, 1, 2, 3\n"
        "ldr x\\n, =((\\n + 1) * 0x0101010101010101)\n"
        ".endr\n"
        "msr daifclr, #2\n"
        "1: b 1b\n"
        ".ltorg" : : : "x0", "x1", "x2", "x3");
}

void (*const cases[])() = {CrashWrite, CrashRead, CrashUnaligned, CrashJump, CrashJumpUnaligned,
                           CrashStack, CrashBreakpoint, CrashRegisters, CrashInterrupt};

}  // namespace

extern "C" void KernelMain() {
    const TUint32 which = *reinterpret_cast<volatile TUint32*>(kCaseAddress);
    if (which < sizeof(cases) / sizeof(cases[0])) {
        cases[which]();
    }
    virt::Print("No crash\n");
    virt::PowerOff();
}
