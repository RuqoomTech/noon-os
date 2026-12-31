// What Symbian's own tests do not ask of a leave (ADR 0040): that TRAP puts back every register
// that a function must keep, that traps nest, and what C++ exceptions of any type do.

#include <e32math.h>
#include <e32panic.h>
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

// --- C++ exceptions, which leaves are made of (ADR 0040) ---

TInt Destroyed = 0;

struct Local {
    ~Local() { ++Destroyed; }
};

__attribute__((noinline)) void ChangeAndLeaveL(TInt*& pointer, TInt* value) {
    Local local;
    pointer = value;
    User::Leave(KErrGeneral);
}

// What was changed before a leave stays changed, and local objects are destroyed.
TBool KeepsChanges() {
    TInt value = 5;
    TInt* pointer = nullptr;
    Destroyed = 0;
    TRAPD(r, ChangeAndLeaveL(pointer, &value));
    return r == KErrGeneral && pointer == &value && Destroyed == 1;
}

struct Left { virtual ~Left() {} TInt left = 1; };
struct Right { virtual ~Right() {} TInt right = 2; };
struct Both : Left, Right { TInt both[40] = {3}; };     // too large for the room on the stack
struct Virtual : virtual Right { TInt own = 4; };
struct Counted {
    static TInt Alive;
    Counted() { ++Alive; }
    Counted(const Counted&) { ++Alive; }
    ~Counted() { --Alive; }
};
TInt Counted::Alive = 0;

__attribute__((noinline)) void Throw(TInt kind) {
    static Both both;
    static const TInt number = 6;
    switch (kind) {
        case 0: throw 42;
        case 1: throw Both();
        case 2: throw Virtual();
        case 3: throw &both;
        case 4: throw &number;
        case 5: throw Counted();
        case 6: User::Leave(-6);
        default: throw 'x';
    }
}

// Which handler takes it, and what the handler gets.
TInt Catch(TInt kind) {
    try {
        Throw(kind);
    } catch (int& number) {
        return number;
    } catch (const Right& right) {
        return 100 + right.right;
    } catch (Right* right) {
        return 200 + right->right;
    } catch (TInt*) {
        return -1;                                      // it would lose the "const"
    } catch (const void* address) {
        return 300 + *static_cast<const TInt*>(address);
    } catch (Counted counted) {
        return 400 + Counted::Alive;                    // the one thrown and this copy
    } catch (XLeaveException& leave) {
        return 500 - leave.GetReason();
    } catch (...) {
        return 600;
    }
    return -2;
}

struct TrapsInside {
    // A leave inside the clean-up for another exception
    ~TrapsInside() {
        TRAPD(r, User::Leave(-8));
        Destroyed += std::uncaught_exception() ? -r : 0;
    }
};

// Each level catches, throws again, and has an object to destroy.
void Rethrow(TInt depth) {
    TrapsInside inside;
    try {
        if (depth == 0) {
            throw Both();
        }
        Rethrow(depth - 1);
    } catch (Left&) {
        throw;
    }
}

TBool Rethrown() {
    Destroyed = 0;
    try {
        Rethrow(9);
    } catch (Both& both) {
        return both.both[0] == 3 && Destroyed == 80 && !std::uncaught_exception();
    }
    return EFalse;
}

// A leave out of code that the processor stopped. The handler runs on the same stack.
void LeaveFromHandler(TExcType) { User::Leave(-11); }

__attribute__((noinline)) TInt ReadFrom(const TInt* address) {
    Local local;
    return *const_cast<const volatile TInt*>(address) + 1;
}

TInt LeaveFromException() {
    Destroyed = 0;
    User::SetExceptionHandler(LeaveFromHandler, KExceptionFault | KExceptionAbort);
    TInt value = 1;
    TRAPD(r, value = ReadFrom(reinterpret_cast<const TInt*>(16)));
    User::SetExceptionHandler(nullptr, 0);
    return value == 1 ? r : KErrGeneral;
}

TInt LeavesWithoutTrap(TAny*) {
    User::Leave(-1);
    return KErrNone;
}

TInt ThrowsWithoutHandler(TAny*) {
    Throw(0);
    return KErrNone;
}

void MustNotThrow() noexcept { Throw(0); }

TInt ThrowsFromNoexcept(TAny*) {
    try {
        MustNotThrow();
    } catch (...) {
    }
    return KErrNone;
}

// Runs a function in a thread of its own and says how it ended.
TBool Ends(TThreadFunction function, TExitType type, TInt reason) {
    RThread thread;
    test(thread.Create(KNullDesC, function, KDefaultStackSize, nullptr, nullptr) == KErrNone);
    TRequestStatus status;
    thread.Logon(status);
    const TBool justInTime = User::JustInTime();
    User::SetJustInTime(EFalse);
    thread.Resume();
    User::WaitForRequest(status);
    User::SetJustInTime(justInTime);
    const TBool ok = thread.ExitType() == type && thread.ExitReason() == reason;
    if (!ok) {
        test.Printf(_L("ended with %d %d\n"), thread.ExitType(), thread.ExitReason());
    }
    thread.Close();
    return ok;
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

    test.Next(_L("What a leave keeps"));
    test(KeepsChanges());

    test.Next(_L("Other exceptions"));
    __UHEAP_MARK;
    const TInt expected[] = {42, 102, 102, 202, 306, 402, 506, 600};
    for (TInt i = 0; i < 8; ++i) {
        const TInt got = Catch(i);
        if (got != expected[i]) {
            test.Printf(_L("exception %d: %d\n"), i, got);
        }
        test(got == expected[i]);
    }
    test(Counted::Alive == 0);
    test(Rethrown());
    __UHEAP_MARKEND;

    test.Next(_L("A leave from an exception handler"));
    test(LeaveFromException() == -11);

    test.Next(_L("What nobody catches"));
    test(Ends(LeavesWithoutTrap, EExitPanic, EUserLeaveWithoutTrap));
    test(Ends(ThrowsWithoutHandler, EExitKill, KErrAbort));
    test(Ends(ThrowsFromNoexcept, EExitKill, KErrAbort));

    test.Next(_L("Software numbers"));
    test(CompareNumbers(20000) == 0);
    test.End();
    return KErrNone;
}
