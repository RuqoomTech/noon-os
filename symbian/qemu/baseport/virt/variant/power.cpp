// The power controller of QEMU's virt board. It follows Symbian's template, power.cpp in
// symbian/kernelhwsrv/bsptemplate/asspandvariant/template_variant/specific.

#include <kernel.h>
#include <kpower.h>

#include "serial.h"

TInt BinaryPowerInit();                         // Symbian's battery and power functions, bpower.cpp

namespace {

class VirtPowerController : public DPowerController {
public:
    VirtPowerController() { Register(); }
    void CpuIdle() override { asm volatile("wfi" : : : "memory"); }
    void EnableWakeupEvents() override { wakeupEventsOn_ = true; }
    void DisableWakeupEvents() override { wakeupEventsOn_ = false; }
    void AbsoluteTimerExpired() override;
    void PowerDown(TTimeK wakeupTime) override;

private:
    bool wakeupEventsOn_ = false;
};

void VirtPowerController::AbsoluteTimerExpired() {
    if (iTargetState == EPwStandby && wakeupEventsOn_) {
        wakeupEventsOn_ = false;                // one is enough
        WakeupEvent();
    }
}

// The last step of a change of power state.
void VirtPowerController::PowerDown(TTimeK /*wakeupTime*/) {
    switch (iTargetState) {
    case EPwStandby:
        wakeupEventsOn_ = false;                // QEMU has no standby: wake up at once
        break;
    case EPwRestart:
        virt::Restart();
        break;
    default:
        virt::PowerOff();
        break;
    }
}

// Symbian's power manager needs at least one device that it can switch off. The serial port has no
// power of its own, so it is ready at once.
class SerialPower : public DPowerHandler {
public:
    SerialPower() : DPowerHandler(_L("Serial")) { Add(); }
    void PowerDown(TPowerState) override { PowerDownDone(); }
    void PowerUp() override { PowerUpDone(); }
};

}  // namespace

// An extension that returns an error here is not called again with
// KModuleEntryReasonExtensionInit1. Symbian's template does the same.
TInt KernelModuleEntry(TInt reason) {
    if (reason != KModuleEntryReasonExtensionInit0) {
        return KErrArgument;
    }
    __KTRACE_OPT(KPOWER, Kern::Printf("Starting the power controller"));
    const TInt r = BinaryPowerInit();
    if (r != KErrNone) {
        Kern::Fault("VirtPower", r);
    }
    if (!new VirtPowerController || !new SerialPower) {
        Kern::Fault("VirtPower", KErrNoMemory);
    }
    return KErrGeneral;
}
