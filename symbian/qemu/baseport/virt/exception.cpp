// Reports an exception on the serial port and switches the machine off.
//
// Phase 3 brings Symbian's own report (Exc::Fault). This one needs only the serial port.
//
// Reason codes: Arm, A-profile Architecture Registers (DDI 0601), "ESR_EL1, Exception
// Syndrome Register". docs/research/qemu-virt.md says how they were checked.

#include <aarch64.h>

#include "serial.h"

namespace {

// Fields of ESR_EL1.
constexpr unsigned kReasonShift = 26;           // EC, 6 bits
constexpr TUint64 kFaultMask = 0x3F;            // DFSC or IFSC: what kind of memory fault
constexpr TUint64 kDataWrite = 1u << 6;         // WnR: writing, not reading
constexpr TUint64 kNoAddress = 1u << 10;        // FnV: FAR_EL1 is not valid
constexpr TUint64 kBrkNumber = 0xFFFF;

enum Reason : unsigned {
    kUnknown = 0x00,
    kFloatingPoint = 0x07,
    kIllegalState = 0x0E,
    kSystemCall = 0x15,
    kSystemRegister = 0x18,
    kInstructionAbortUser = 0x20,
    kInstructionAbort = 0x21,
    kPcAlignment = 0x22,
    kDataAbortUser = 0x24,
    kDataAbort = 0x25,
    kSpAlignment = 0x26,
    kBreakpoint = 0x3C,
};

const char* ReasonName(unsigned reason) {
    switch (reason) {
    case kUnknown: return "undefined instruction";
    case kFloatingPoint: return "floating point is switched off";
    case kIllegalState: return "illegal execution state";
    case kSystemCall: return "system call";
    case kSystemRegister: return "system register not allowed";
    case kInstructionAbortUser:
    case kInstructionAbort: return "cannot run code there";
    case kPcAlignment: return "jump to an unaligned address";
    case kDataAbortUser:
    case kDataAbort: return "bad memory access";
    case kSpAlignment: return "unaligned stack pointer";
    case kBreakpoint: return "breakpoint instruction";
    default: return "other";
    }
}

const char* FaultName(TUint64 fault) {
    if (fault == 0x10) {
        return "nothing at that address";       // external abort
    }
    if (fault == 0x21) {
        return "unaligned";
    }
    switch (fault >> 2) {                       // the low two bits are the table level
    case 1: return "not mapped";
    case 2: return "access flag not set";
    case 3: return "not permitted";
    default: return "other";
    }
}

void PrintRegister(const char* name, TUint64 value) {
    virt::Print(name);
    virt::PrintHex(value);
}

void PrintReason(const TAArch64ExcInfo& info) {
    static const char* const kinds[] = {"", "unexpected interrupt (IRQ)", "unexpected interrupt (FIQ)",
                                        "system error (SError)"};
    const unsigned kind = info.iVector & 3;
    if (kind != 0) {
        virt::Print(kinds[kind]);
        return;
    }
    const unsigned reason = (info.iSyndrome >> kReasonShift) & 0x3F;
    virt::Print(ReasonName(reason));
    const bool data = reason == kDataAbort || reason == kDataAbortUser;
    if (data || reason == kInstructionAbort || reason == kInstructionAbortUser) {
        if (data) {
            virt::Print(info.iSyndrome & kDataWrite ? ", writing" : ", reading");
        }
        virt::Print(", ");
        virt::Print(FaultName(info.iSyndrome & kFaultMask));
        if (!(info.iSyndrome & kNoAddress)) {
            PrintRegister("\n  address ", info.iFaultAddress);
        }
    } else if (reason == kBreakpoint) {
        virt::Print(", number ");
        virt::PrintNumber(static_cast<unsigned>(info.iSyndrome & kBrkNumber));
    }
}

}  // namespace

// Called by the nanokernel's exception vectors, on a stack of its own. No information means
// that the report itself caused an exception.
extern "C" void ExcFault(TAny* aExcInfo) {
    if (!aExcInfo) {
        virt::Print("\nException while reporting an exception\n");
        virt::PowerOff();
    }
    const auto& info = *static_cast<const TAArch64ExcInfo*>(aExcInfo);

    virt::Print("Exception: ");
    PrintReason(info);
    virt::Print(info.iVector < 8 ? "\n  in the kernel" : "\n  in user mode");
    // run.py finds these two by name and adds the function and the line.
    PrintRegister("\n  pc ", info.iPc);
    PrintRegister("\n  lr ", info.iX[30]);
    // Entries 4 to 7 are the only ones that were using SP_EL1.
    PrintRegister("\n  sp ", (info.iVector >> 2) == 1 ? info.iSp : info.iSpEl0);
    PrintRegister("\n  pstate ", info.iPstate);
    PrintRegister("  esr ", info.iSyndrome);
    PrintRegister("  far ", info.iFaultAddress);
    for (unsigned i = 0; i < 31; ++i) {
        virt::Print(i % 4 == 0 ? "\n  x" : "  x");
        virt::PrintNumber(i);
        PrintRegister(i < 10 ? "  " : " ", info.iX[i]);
    }
    virt::PrintChar('\n');
    virt::PowerOff();
}
