#include "calls.h"

extern "C" TInt64 KeepRegisters(TUint64 seed, TUint64 loops);

namespace {

constexpr TUint kTogether = 200;                // ticks two processes take turns: ten timeslices
constexpr TUint64 kNotMapped = 0x50000000;
constexpr TUint64 kKernelData = 0xFFFFFFFFC8000000;
constexpr TUint64 kRom = 0xFFFFFFFF80000000;

int counted = 5;                                // a value from the ROM
int cleared[2000];                              // and more than a page of zeros

TInt Registers(TUint64 seed) {
    const TUint start = Exec::NTickCount();
    do {
        if (KeepRegisters(seed, 2'000'000)) {
            return 1;
        }
    } while (Exec::NTickCount() - start < kTogether);
    return KErrNone;
}

// Two processes do this at once, with the same addresses.
TInt OwnMemory(TInt id) {
    if (counted != 5 || cleared[0] || cleared[1999]) {
        return 1;
    }
    const TUint start = Exec::NTickCount();
    for (TInt round = 0; Exec::NTickCount() - start < kTogether; ++round) {
        counted = id + round;
        cleared[1999] = id * round;
        for (volatile TInt i = 0; i < 200'000; i = i + 1) {
        }
        if (counted != id + round || cleared[1999] != id * round) {
            return 2;
        }
    }
    return KErrNone;
}

TInt Wait() {
    TRequestStatus status = KRequestPending;
    const TUint before = Exec::NTickCount();
    Exec::AfterHighRes(20'000, status);         // microseconds
    Exec::WaitForAnyRequest();
    const TUint ticks = Exec::NTickCount() - before;
    return status.Int() == KErrNone && ticks >= 20 && ticks < 200 ? KErrNone : 1;
}

[[gnu::noinline]] TInt Deep(TInt depth) {
    volatile char space[1000];
    space[0] = static_cast<char>(depth);
    return depth ? Deep(depth + 1) + space[0] : 0;
}

template <typename T> volatile T& At(TUint64 address) {
    return *reinterpret_cast<volatile T*>(address);
}

// Every one of these must end the process, and only that.
void Crash(char what) {
    volatile TUint32 code = 0xD65F03C0;         // ret, on the stack
    [[maybe_unused]] volatile TInt read;
    switch (what) {
    case 'A': At<TInt>(0) = 1; break;
    case 'B': At<TInt>(kKernelData) = 1; break;
    case 'C': read = At<TInt>(kKernelData); break;
    case 'D': At<TInt>(kRom) = 1; break;
    case 'E': reinterpret_cast<void (*)()>(kNotMapped)(); break;
    case 'F': reinterpret_cast<void (*)()>(const_cast<TUint32*>(&code))(); break;
    case 'G': asm volatile("udf #0"); break;
    case 'H': asm volatile("mrs x0, sctlr_el1" : : : "x0"); break;
    case 'I': Deep(1); break;
    case 'J': read = At<TInt>(kNotMapped + 1); break;
    case 'K': Exec::DebugPrint(reinterpret_cast<TAny*>(kKernelData), 0); break;
    case 'L':                                   // its other arguments are at the address in x2
        asm volatile("mov x2, %0 \n svc %1" : : "r"(kNotMapped), "i"(EExecSessionSendSync)
                     : "x0", "x1", "x2", "x3", "x30", "memory");
        break;
    case 'M': asm volatile("svc #0x7000" : : : "x0", "x1", "x2", "x3", "x30", "memory"); break;
    case 'N': asm volatile("svc #0xF000" : : : "x0", "x1", "x2", "x3", "x30", "memory"); break;
    case 'O': Exec::ProcessId(12345); break;
    case 'P': Exec::ProcessCommandLine(KCurrentProcessHandle, *reinterpret_cast<TDes8*>(kKernelData)); break;
    }
}

}  // namespace

extern "C" void UserMain(TInt, TAny*) {
    TInt count = 1;
    TLinAddr entry;
    E32Loader::StaticCallList(count, &entry);   // fills counted and cleared
    char line[8] = {};
    Space command = {EPtr << KShiftDesType, sizeof(line), line};
    Exec::ProcessCommandLine(KCurrentProcessHandle, reinterpret_cast<TDes8&>(command));
    switch (line[0]) {
    case 'r': Exit(Registers(0x1111'2222'3333'4444));
    case 's': Exit(Registers(0x5555'6666'7777'8888));
    case 'm': Exit(OwnMemory(1000));
    case 'n': Exit(OwnMemory(7000));
    case 'w': Exit(Wait());
    default: Crash(line[0]);
    }
    Exit(99);
}
