// Stands in for what Symbian's test program supplies, in our programs that do without it.
// The originals are in kerneltest/e32test/nkernsa, init.cpp and kprintf.cpp.

#include <aarch64.h>

extern "C" {

TLinAddr RomHeaderAddress;
TLinAddr SuperPageAddress;

}  // extern "C"

// Which debug messages to print. Symbian reads this from the ROM header; without one, none.
EXPORT_C TBool KDebugNum(TInt /*aBitNum*/) {
    return EFalse;
}

// A test feature that keeps every priority at 0 or 1. Off, as in Symbian's test program.
TInt KCrazySchedulerEnabled() {
    return 0;
}

__STUB EXPORT_C void KPrintf(const char* /*aFmt*/, ...) {
    __STUB_STOP();
}
