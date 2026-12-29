// What the nanokernel needs from QEMU's virt board, and its first program.
//
// Start-up: start.S, BoardMain, _E32Startup (Symbian's entry point), HwInit0, the global
// constructors, KernelMain.

#include <aarch64.h>

#include "serial.h"

extern "C" {

void _E32Startup(TLinAddr aRomHeader, TLinAddr aSuperPage);
extern char __stack_base[], __stack_top[];      // from virt.ld

TLinAddr RomHeaderAddress;
TLinAddr SuperPageAddress;

// Called by start.S. There is no ROM and no super page yet: Phase 3 brings both.
void BoardMain() {
    _E32Startup(0, 0);
}

void HwInit0() {
    virt::SerialInit();
    virt::Print("Noon nanokernel\n");
}

// The first thread uses the stack that the machine started on.
void KernelMain() {
    alignas(NThread) static char initialThread[sizeof(NThread)];

    NKern::Init0(nullptr);
    NTimerQ::Init1(1000);                       // one tick is 1000 microseconds

    SNThreadCreateInfo info = {};
    info.iStackBase = __stack_base;
    info.iStackSize = static_cast<TInt>(__stack_top - __stack_base);
    NKern::Init(reinterpret_cast<NThread*>(initialThread), info);

    for (;;) {
        NKern::Idle();
    }
}

// --- Stopping ------------------------------------------------------------------------
void NKStub(const char* aName) {
    virt::Print("Stub: ");
    virt::Print(aName);
    virt::PrintChar('\n');
    virt::PowerOff();
}

EXPORT_C void NKFault(const char* aFile, TInt aLine) {
    virt::Print("Fault: ");
    virt::Print(aFile);
    virt::Print(", line ");
    virt::PrintNumber(static_cast<unsigned>(aLine));
    virt::PrintChar('\n');
    virt::PowerOff();
}

// Nothing calls it until Phase 2 writes the exception vectors.
void ExcFault(TAny* /*aExcInfo*/) {
    virt::Print("Exception\n");
    virt::PowerOff();
}

}  // extern "C"

// --- Debug output --------------------------------------------------------------------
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
