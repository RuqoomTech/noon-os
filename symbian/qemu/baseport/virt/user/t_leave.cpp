// What Symbian's own tests do not ask of a leave (ADR 0037): that TRAP puts back every register
// that a function must keep, and that traps nest. The runner is ../kerneltest/programs.cpp.

#include <e32math.h>
#include <e32test.h>

namespace {

RTest test(_L("T_LEAVE"));

struct Registers {
    TUint64 whole[10];                          // x19 to x28
    TUint64 floating[8];                        // d8 to d15
};

// Fills the registers with something else and leaves. Its own epilogue never runs.
__attribute__((noinline)) void ClobberAndLeave(TInt reason) {
    asm volatile(
        "mov x19, #1 \n mov x20, #1 \n mov x21, #1 \n mov x22, #1 \n mov x23, #1 \n"
        "mov x24, #1 \n mov x25, #1 \n mov x26, #1 \n mov x27, #1 \n mov x28, #1 \n"
        "fmov d8, x19 \n fmov d9, x19 \n fmov d10, x19 \n fmov d11, x19 \n"
        "fmov d12, x19 \n fmov d13, x19 \n fmov d14, x19 \n fmov d15, x19 \n"
        : : : "x19", "x20", "x21", "x22", "x23", "x24", "x25", "x26", "x27", "x28",
              "d8", "d9", "d10", "d11", "d12", "d13", "d14", "d15");
    User::Leave(reason);
    asm volatile("");                           // or the compiler puts the registers back before the call
}

extern "C" TInt TrapALeave() {
    TRAPD(r, ClobberAndLeave(-7));
    return r;
}

// Loads the registers, traps a leave and stores them again. Returns what the trap caught.
__attribute__((noinline)) TInt Around(const Registers& before, Registers& after) {
    register const Registers* in asm("x0") = &before;
    register Registers* out asm("x1") = &after;
    asm volatile(
        "str x1, [sp, #-16]! \n"
        "ldp x19, x20, [x0] \n ldp x21, x22, [x0, #16] \n ldp x23, x24, [x0, #32] \n"
        "ldp x25, x26, [x0, #48] \n ldp x27, x28, [x0, #64] \n"
        "ldp d8, d9, [x0, #80] \n ldp d10, d11, [x0, #96] \n"
        "ldp d12, d13, [x0, #112] \n ldp d14, d15, [x0, #128] \n"
        "bl TrapALeave \n"
        "ldr x1, [sp], #16 \n"
        "stp x19, x20, [x1] \n stp x21, x22, [x1, #16] \n stp x23, x24, [x1, #32] \n"
        "stp x25, x26, [x1, #48] \n stp x27, x28, [x1, #64] \n"
        "stp d8, d9, [x1, #80] \n stp d10, d11, [x1, #96] \n"
        "stp d12, d13, [x1, #112] \n stp d14, d15, [x1, #128] \n"
        : "+r"(in), "+r"(out) : : "memory", "cc", "x2", "x3", "x4", "x5", "x6", "x7", "x8", "x9", "x10",
          "x11", "x12", "x13", "x14", "x15", "x16", "x17", "x30", "x19", "x20", "x21", "x22", "x23",
          "x24", "x25", "x26", "x27", "x28", "d0", "d1", "d2", "d3", "d4", "d5", "d6", "d7", "d8", "d9",
          "d10", "d11", "d12", "d13", "d14", "d15", "d16", "d17", "d18", "d19", "d20", "d21", "d22",
          "d23", "d24", "d25", "d26", "d27", "d28", "d29", "d30", "d31");
    return static_cast<TInt>(reinterpret_cast<T_IntPtr>(in));
}

// Each level traps the leave of the one below it, and leaves with its own reason.
void NestL(TInt depth) {
    CBufFlat* const kept = CBufFlat::NewL(64);
    CleanupStack::PushL(kept);
    if (depth > 0) {
        TRAPD(r, NestL(depth - 1));
        test(r == -(depth - 1) - 1);
    }
    User::Leave(-depth - 1);
}

// The software numbers against the processor's, for the four operations.
TInt CompareNumbers(TInt count) {
    TInt64 seed = 42;
    TInt wrong = 0;
    for (TInt i = 0; i < count; ++i) {
        const TReal a = (Math::FRand(seed) - 0.5) * (1 << (i % 30));
        const TReal b = (Math::FRand(seed) - 0.5) * (1 << (i % 23)) + 1e-9;
        const TRealX x(a);
        const TRealX y(b);
        const TReal right[4] = {a + b, a - b, a * b, a / b};
        const TRealX got[4] = {x + y, x - y, x * y, x / y};
        for (TInt j = 0; j < 4; ++j) {
            const TReal value = got[j];
            wrong += value != right[j];                         // to the last bit
        }
    }
    return wrong;
}

}  // namespace

TInt E32Main() {
    test.Title();
    test.Start(_L("Registers"));
    Registers before;
    for (TInt i = 0; i < 10; ++i) {
        before.whole[i] = 0x1111111111111111ull * (i + 1);
    }
    for (TInt i = 0; i < 8; ++i) {
        before.floating[i] = 0x0123456789ABCDEFull + i;
    }
    Registers after;
    Mem::FillZ(&after, sizeof(after));
    test(Around(before, after) == -7);
    test(Mem::Compare(reinterpret_cast<const TUint8*>(&before), sizeof(before),
                      reinterpret_cast<const TUint8*>(&after), sizeof(after)) == 0);

    test.Next(_L("Nested traps"));
    CTrapCleanup* const cleanup = CTrapCleanup::New();
    test(cleanup != nullptr);
    __UHEAP_MARK;
    TRAPD(r, NestL(20));
    test(r == -21);
    __UHEAP_MARKEND;
    delete cleanup;

    test.Next(_L("Software numbers"));
    test(CompareNumbers(20000) == 0);
    test.End();
    return KErrNone;
}
