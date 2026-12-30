// What the nanokernel needs from QEMU's virt board. Shared by every program that contains
// the nanokernel; each brings its own KernelMain.
//
// Start-up: start.S, MmuOn, BoardMain, _E32Startup (Symbian's entry point), HwInit0, the global
// constructors, KernelMain.

#include <aarch64.h>

#include "serial.h"

extern "C" {

void _E32Startup(TLinAddr aRomHeader, TLinAddr aSuperPage);

// Called by start.S. There is no ROM and no super page yet: Phase 3 brings both.
void BoardMain() {
    _E32Startup(0, 0);
}

void HwInit0() {
    virt::SerialInit();
    virt::Print("Noon nanokernel\n");
}

// --- Stopping. For exceptions, see exception.cpp -------------------------------------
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

}  // extern "C"
