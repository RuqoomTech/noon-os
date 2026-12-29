// Symbian's tick on QEMU's virt board.

#include "tick.h"

#include <aarch64.h>

#include "interrupt.h"
#include "serial.h"
#include "timer.h"

namespace virt {

void TickStart() {
    AArch64::SetIrqHandler(reinterpret_cast<TLinAddr>(&BoardInterrupt));
    InterruptInit();
    InterruptEnable(kInterruptTimer);
    TimerStart(kTickMicroseconds);
}

}  // namespace virt

extern "C" void BoardInterrupt() {
    const unsigned id = virt::InterruptAcknowledge();
    if (id == virt::kInterruptNone) {
        return;                                 // it went away in the meantime
    }
    if (id != virt::kInterruptTimer) {
        virt::Print("Unexpected interrupt ");
        virt::PrintNumber(id);
        virt::PrintChar('\n');
        virt::PowerOff();
    }
    virt::TimerNext();
    virt::InterruptEnd(id);
    static_cast<NTimerQ*>(NTimerQ::TimerAddress())->Tick();
}
