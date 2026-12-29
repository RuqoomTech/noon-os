// The nanokernel's first program.

#include <aarch64.h>

extern "C" {

extern char __stack_base[], __stack_top[];      // from virt.ld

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

}  // extern "C"
