// The board library of QEMU's virt board: what the kernel asks of the hardware. It follows
// Symbian's template, symbian/kernelhwsrv/bsptemplate/asspandvariant (assp.cpp, interrupts.cpp
// and variant.cpp).

#include <aarch64.h>
#include <assp.h>
#include <u32hal.h>

#include "clock.h"
#include "interrupt.h"
#include "mconf.h"
#include "mmu.h"
#include "serial.h"
#include "timer.h"

namespace {

class VirtBoard : public Asic {
public:
    TMachineStartupType StartupReason() override;
    void Init1() override;
    void Init3() override;
    void DebugOutput(TUint character) override;
    void Idle() override;
    TInt MsTickPeriod() override;
    TInt SystemTimeInSecondsFrom2000(TInt& time) override;
    TInt SetSystemTimeInSecondsFrom2000(TInt time) override;
    TUint32 NanoWaitCalibration() override;
    TInt VariantHal(TInt function, TAny* a1, TAny* a2) override;
    TPtr8 MachineConfiguration() override;
};

VirtBoard theBoard;
SInterruptHandler handlers[virt::kInterruptCount];

// --- Interrupts ----------------------------------------------------------------------
void Spurious(TAny* id) {
    Kern::Fault("Interrupt nobody asked for", static_cast<TInt>(reinterpret_cast<T_IntPtr>(id)));
}

// The kernel calls this for every IRQ, on the interrupt stack.
void DispatchInterrupt() {
    const TUint id = virt::InterruptAcknowledge();
    if (id >= virt::kInterruptCount) {
        return;                                 // it went away in the meantime
    }
    handlers[id].iIsr(handlers[id].iPtr);
    virt::InterruptEnd(id);
}

void InterruptsInit1() {
    for (TInt id = 0; id < TInt(virt::kInterruptCount); ++id) {
        handlers[id] = {reinterpret_cast<TAny*>(static_cast<T_IntPtr>(id)), &Spurious};
    }
    virt::InterruptInit();
    AArch64::SetIrqHandler(reinterpret_cast<TLinAddr>(&DispatchInterrupt));
}

TInt CheckId(TInt id) {
    return TUint(id) < virt::kInterruptCount ? KErrNone : KErrArgument;
}

TInt CheckBound(TInt id) {
    const TInt r = CheckId(id);
    return r == KErrNone && handlers[id].iIsr == &Spurious ? KErrGeneral : r;
}

// --- Crashes -------------------------------------------------------------------------
// Symbian has a debugger here, or restarts. The kernel has printed the reason and, after an
// exception, the registers. This adds who called whom, and switches the machine off.
void PrintAddress(TUint64 address) {
    virt::Print("\r\n  ");                      // run.py adds the name of the function
    virt::PrintHex(address);
}

void Crashed(TAny* registers) {
    static bool again;
    if (!again && registers) {
        again = true;
        const auto& info = *static_cast<const TAArch64ExcInfo*>(registers);
        virt::Print("\r\nCalls:");
        PrintAddress(info.iPc);
        // Each frame has the address of the one before it and a return address.
        TUint64 frame = info.iX[29];
        for (TInt depth = 0; depth < 24 && frame > KKernelSectionBase && frame % 16 == 0; ++depth) {
            const TUint64* const words = reinterpret_cast<const TUint64*>(frame);
            PrintAddress(words[1]);
            if (words[0] <= frame) {
                break;                          // the stack grows down, so this was the last
            }
            frame = words[0];
        }
    }
    virt::Print("\r\nCrashed\r\n");
    virt::PowerOff();
}

// --- The tick ------------------------------------------------------------------------
void Tick(TAny* queue) {
    virt::TimerNext();
    static_cast<NTimerQ*>(queue)->Tick();
}

}  // namespace

EXPORT_C TInt Interrupt::Bind(TInt anId, TIsr anIsr, TAny* aPtr) {
    TInt r = CheckId(anId);
    if (r == KErrNone) {
        const TInt irq = NKern::DisableAllInterrupts();
        if (handlers[anId].iIsr != &Spurious) {
            r = KErrInUse;
        } else {
            handlers[anId] = {aPtr, anIsr};
        }
        NKern::RestoreInterrupts(irq);
    }
    return r;
}

EXPORT_C TInt Interrupt::Unbind(TInt anId) {
    const TInt r = Disable(anId);
    if (r == KErrNone) {
        const TInt irq = NKern::DisableAllInterrupts();
        handlers[anId] = {reinterpret_cast<TAny*>(static_cast<T_IntPtr>(anId)), &Spurious};
        NKern::RestoreInterrupts(irq);
    }
    return r;
}

EXPORT_C TInt Interrupt::Enable(TInt anId) {
    const TInt r = CheckBound(anId);
    if (r == KErrNone) {
        virt::InterruptEnable(static_cast<unsigned>(anId));
    }
    return r;
}

EXPORT_C TInt Interrupt::Disable(TInt anId) {
    const TInt r = CheckBound(anId);
    if (r == KErrNone) {
        virt::InterruptDisable(static_cast<unsigned>(anId));
    }
    return r;
}

EXPORT_C TInt Interrupt::Clear(TInt anId) {
    const TInt r = CheckBound(anId);
    if (r == KErrNone) {
        virt::InterruptClear(static_cast<unsigned>(anId));
    }
    return r;
}

// No interrupt interrupts another here, so they have no priorities.
EXPORT_C TInt Interrupt::SetPriority(TInt anId, TInt) {
    return CheckId(anId) == KErrNone ? KErrNotSupported : KErrArgument;
}

// --- The board -----------------------------------------------------------------------
TMachineStartupType VirtBoard::StartupReason() {
    return EStartupCold;
}

void VirtBoard::Init1() {
    __KTRACE_OPT(KBOOT, Kern::Printf("VirtBoard::Init1()"));
    InterruptsInit1();
    Kern::SetInitialTimeHandler(&virt::ClockRead);  // without it, the time is that of the ROM
}

void VirtBoard::Init3() {
    __KTRACE_OPT(KBOOT, Kern::Printf("VirtBoard::Init3()"));
    TInt r = Interrupt::Bind(virt::kInterruptTimer, &Tick, NTimerQ::TimerAddress());
    if (r == KErrNone) {
        r = Interrupt::Enable(virt::kInterruptTimer);
    }
    if (r != KErrNone) {
        Kern::Fault("VirtBoard tick", r);
    }
    virt::TimerStart(virt::kTickMicroseconds);
}

void VirtBoard::DebugOutput(TUint character) {
    virt::PrintChar(static_cast<char>(character));
}

void VirtBoard::Idle() {
    asm volatile("wfi" : : : "memory");
}

TInt VirtBoard::MsTickPeriod() {
    return virt::kTickMicroseconds;
}

TInt VirtBoard::SystemTimeInSecondsFrom2000(TInt& time) {
    time = virt::ClockRead();
    return KErrNone;
}

TInt VirtBoard::SetSystemTimeInSecondsFrom2000(TInt time) {
    virt::ClockSet(time);
    return KErrNone;
}

// For a wait that counts instructions. This kernel reads the counter instead (K::DoNanoWait).
TUint32 VirtBoard::NanoWaitCalibration() {
    return 1;
}

TInt VirtBoard::VariantHal(TInt function, TAny* a1, TAny* /*a2*/) {
    switch (function) {
    case EVariantHalVariantInfo: {
        TVariantInfoV01Buf buffer;
        TVariantInfoV01& info = buffer();
        info.iRomVersion = Epoc::RomHeader().iVersion;
        info.iMachineUniqueId = TInt64(0);
        info.iLedCapabilities = 0;
        info.iProcessorClockInKHz = static_cast<TInt>(virt::TimerFrequency() / 1000);
        info.iSpeedFactor = 1;
        Kern::InfoCopy(*static_cast<TDes8*>(a1), buffer);
        return KErrNone;
    }
    case EVariantHalDebugPortGet: {
        TUint32 port = static_cast<TUint32>(Kern::SuperPage().iDebugPort);
        kumemput32(a1, &port, sizeof(port));
        return KErrNone;
    }
    default:
        return KErrNotSupported;
    }
}

TPtr8 VirtBoard::MachineConfiguration() {
    return TPtr8(reinterpret_cast<TUint8*>(&Kern::MachineConfig()), sizeof(TActualMachineConfig),
                 sizeof(TActualMachineConfig));
}

// The kernel's first call into this library, before any other part of the kernel has started.
void AsicInitialise() {
    virt::SerialInit();
    Epoc::SetMonitorEntryPoint(&Crashed);
}

// The kernel asks for function number 1 to get the board.
EXPORT_C Asic* VariantInitialise() {
    return &theBoard;
}
