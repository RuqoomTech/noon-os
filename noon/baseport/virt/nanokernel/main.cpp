// The nanokernel's first program.

#include <aarch64.h>

#include "serial.h"
#include "tick.h"
#include "timer.h"

extern "C" {

extern char __stack_base[], __stack_top[];      // from virt.ld

// The first thread uses the stack that the machine started on.
void KernelMain() {
    alignas(NThread) static char initialThread[sizeof(NThread)];

    NKern::Init0(nullptr);
    NTimerQ::Init1(virt::kTickMicroseconds);

    SNThreadCreateInfo info = {};
    info.iStackBase = __stack_base;
    info.iStackSize = static_cast<TInt>(__stack_top - __stack_base);
    NKern::Init(reinterpret_cast<NThread*>(initialThread), info);

    virt::TickStart();
    while (NKern::TickCount() < 10) {           // without ticks, run.py reports a timeout
    }
    virt::Print("10 ticks\n");

    for (;;) {
        NKern::Idle();
    }
}

}  // extern "C"
