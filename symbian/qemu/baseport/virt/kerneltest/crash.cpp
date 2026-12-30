// Crashes the whole kernel on purpose, to check the report. run.py gives the number with
// -fw_cfg and knows what each report must say. Keep KERNEL_CASES there in the same order.

#include "kerneltest.h"

namespace {

constexpr TUintPtr kNowhere = 0x50000000;

// Keeps a function among the callers: without it, Clang turns its last call into a jump.
inline void StayHere() { asm volatile(""); }

[[gnu::noinline]] void CrashKernelFault() {
    Kern::Fault("Test", 42);
    StayHere();
}

// Nobody can handle an exception while the kernel is locked.
[[gnu::noinline]] void CrashKernelLocked() {
    NKern::Lock();
    *reinterpret_cast<volatile TUint32*>(kNowhere) = 1;
}

[[gnu::noinline]] TInt Deeper(TInt depth) {
    volatile TUint8 space[256];
    space[0] = static_cast<TUint8>(depth);
    return depth < 1000000 ? Deeper(depth + 1) + space[0] : 0;
}

// The report must not need the stack that is full.
[[gnu::noinline]] void CrashKernelStack() {
    Deeper(0);
}

void InterruptHandler(TAny*) {
    *reinterpret_cast<volatile TUint32*>(kNowhere) = 1;
}

[[gnu::noinline]] void CrashKernelInterrupt() {
    NTimer timer(&InterruptHandler, nullptr);
    timer.OneShot(2);
    NKern::Sleep(100);
}

// The system cannot go on without the kernel's own threads.
[[gnu::noinline]] void CrashKernelThread() {
    *reinterpret_cast<volatile TUint32*>(kNowhere) = 1;
}

void (*const cases[])() = {CrashKernelFault, CrashKernelLocked, CrashKernelStack,
                           CrashKernelInterrupt, CrashKernelThread};

}  // namespace

void Crash(TInt number) {
    if (TUint(number) < sizeof(cases) / sizeof(cases[0])) {
        cases[number]();
    }
}
