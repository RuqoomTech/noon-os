// Crashes on purpose, to check the exception report.
//
// run.py writes the number of the crash to kCasePhysical before the program starts, and
// knows what each report must say. Keep CASES in run.py in the same order.

#include <aarch64.h>

#include "interrupt.h"
#include "mmu.h"
#include "serial.h"
#include "timer.h"

namespace {

// The last page of the data area. virt.ld keeps it free.
constexpr TUint64 kCasePhysical = 0x405ff000;
constexpr TUintPtr kCaseAddress = kCasePhysical - virt::kDataPhysical + virt::kDataAddress;

constexpr TUintPtr kNowhere = 0x50000000;       // in the bottom half, where nothing is mapped
constexpr TUintPtr kDeviceGap = virt::kSerialAddress + 0x100000;    // mapped, but nothing is there

TUint64 number = 0x1122334455667788;
TUint32 instruction = 0xD65F03C0;               // ret, in memory for data
extern const TUint32 constant = 1;              // extern, so that Clang assumes nothing

[[gnu::noinline]] void CrashWrite() {
    *reinterpret_cast<volatile TUint32*>(kNowhere + 0x10) = 1;
}

[[gnu::noinline]] void CrashRead() {
    static_cast<void>(*reinterpret_cast<volatile TUint32*>(kNowhere + 0x20));
}

// Alignment checking is on, as on Symbian (ADR 0024).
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

[[gnu::noinline]] void CrashNull() {
    TUintPtr null = 0;
    asm("" : "+r"(null));                       // hide the 0 from Clang
    static_cast<void>(*reinterpret_cast<volatile TUint32*>(null));
}

[[gnu::noinline]] void CrashWriteConstant() {
    *const_cast<volatile TUint32*>(&constant) = 2;
}

[[gnu::noinline]] void CrashWriteCode() {
    *reinterpret_cast<volatile TUint32*>(&CrashNull) = 0;
}

[[gnu::noinline]] void CrashRunData() {
    asm volatile("blr %0" : : "r"(&instruction) : "x30");
}

// Where the program is in RAM. Start-up used this address, then switched the bottom half off.
[[gnu::noinline]] void CrashBottomHalf() {
    static_cast<void>(*reinterpret_cast<volatile TUint32*>(virt::kCodePhysical));
}

[[gnu::noinline]] void CrashNoDevice() {
    static_cast<void>(*reinterpret_cast<volatile TUint32*>(kDeviceGap));
}

void (*const cases[])() = {CrashWrite, CrashRead, CrashUnaligned, CrashJump, CrashJumpUnaligned,
                           CrashStack, CrashBreakpoint, CrashRegisters, CrashInterrupt,
                           CrashNull, CrashWriteConstant, CrashWriteCode, CrashRunData,
                           CrashBottomHalf, CrashNoDevice};

}  // namespace

extern "C" void KernelMain() {
    const TUint32 which = *reinterpret_cast<volatile TUint32*>(kCaseAddress);
    if (which < sizeof(cases) / sizeof(cases[0])) {
        cases[which]();
    }
    virt::Print("No crash\n");
    virt::PowerOff();
}
