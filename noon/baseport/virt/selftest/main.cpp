// Checks of single nanokernel functions, run before the scheduler exists.
//
// Prints each check that fails, then "Self-test: <n> checks, <n> failed".

#include <aarch64.h>
#include <e32cmn.h>
#include <e32atomics.h>

#include "interrupt.h"
#include "serial.h"
#include "tick.h"
#include "timer.h"

namespace {

unsigned checks, failed;

void Check(bool ok, const char* what, int line) {
    ++checks;
    if (ok) {
        return;
    }
    if (++failed <= 20) {                       // enough to see what is wrong
        virt::Print("Failed: ");
        virt::Print(what);
        virt::Print(", line ");
        virt::PrintNumber(static_cast<unsigned>(line));
        virt::PrintChar('\n');
    }
}
#define CHECK(condition) Check((condition), #condition, __LINE__)

// --- Memory --------------------------------------------------------------------------
constexpr unsigned kSize = 64;
alignas(8) TUint8 buffer[kSize];
alignas(8) TUint8 expected[kSize];

bool Same() {
    for (unsigned i = 0; i < kSize; ++i) {
        if (buffer[i] != expected[i]) {
            return false;
        }
    }
    return true;
}

// A different value in every byte, written one by one: no function under test is used.
void Reset() {
    for (unsigned i = 0; i < kSize; ++i) {
        const_cast<volatile TUint8*>(buffer)[i] = static_cast<TUint8>(i + 1);
        const_cast<volatile TUint8*>(expected)[i] = static_cast<TUint8>(i + 1);
    }
}

void TestFill() {
    for (unsigned start = 0; start < 16; ++start) {
        for (unsigned length = 0; length <= 40; ++length) {
            Reset();
            for (unsigned i = 0; i < length; ++i) {
                const_cast<volatile TUint8*>(expected)[start + i] = 0xA5;
            }
            // Only the low byte of the value counts.
            CHECK(memset(buffer + start, 0x7FFFFFA5, length) == buffer + start);
            CHECK(Same());

            Reset();
            for (unsigned i = 0; i < length; ++i) {
                const_cast<volatile TUint8*>(expected)[start + i] = 0;
            }
            CHECK(memclr(buffer + start, length) == buffer + start);
            CHECK(Same());
        }
    }
}

void TestWordMove() {
    // Every pair of word positions, so the blocks overlap in both directions.
    for (unsigned to = 0; to < 32; to += 4) {
        for (unsigned from = 0; from < 32; from += 4) {
            for (unsigned length = 0; length <= 32; length += 4) {
                Reset();
                for (unsigned i = 0; i < length; ++i) {
                    const_cast<volatile TUint8*>(expected)[to + i] = static_cast<TUint8>(from + i + 1);
                }
                CHECK(wordmove(buffer + to, buffer + from, length) == buffer + to);
                CHECK(Same());
            }
        }
    }
}

// --- Atomics and bits ----------------------------------------------------------------
void TestAtomics() {
    // The neighbours must not change.
    alignas(8) TUint8 bytes[4] = {1, 2, 3, 4};
    CHECK(__e32_atomic_swp_ord8(&bytes[1], 0xFE) == 2);
    CHECK(bytes[0] == 1 && bytes[1] == 0xFE && bytes[2] == 3 && bytes[3] == 4);

    TUint64 longs[3] = {1, 0x1122334455667788, 3};
    CHECK(__e32_atomic_swp_ord64(&longs[1], 0x99AABBCCDDEEFF00) == 0x1122334455667788);
    CHECK(longs[0] == 1 && longs[1] == 0x99AABBCCDDEEFF00 && longs[2] == 3);

    TUint32 words[3] = {1, 0xFFFFFFFE, 3};
    CHECK(__e32_atomic_add_ord32(&words[1], 3) == 0xFFFFFFFE);
    CHECK(words[0] == 1 && words[1] == 1 && words[2] == 3);   // wraps, without a carry
    CHECK(__e32_atomic_add_ord32(&words[1], 0xFFFFFFFF) == 1);  // how Symbian subtracts
    CHECK(words[1] == 0);
}

void TestBits() {
    CHECK(__e32_find_ms1_32(0) == -1);
    CHECK(__e32_find_ls1_32(0) == -1);
    CHECK(__e32_find_ms1_64(0) == -1);
    for (TInt bit = 0; bit < 32; ++bit) {
        const TUint32 one = TUint32(1) << bit;
        CHECK(__e32_find_ms1_32(one) == bit);
        CHECK(__e32_find_ms1_32(one | (one - 1)) == bit);
        CHECK(__e32_find_ls1_32(one) == bit);
        CHECK(__e32_find_ls1_32(~(one - 1)) == bit);
    }
    for (TInt bit = 0; bit < 64; ++bit) {
        const TUint64 one = TUint64(1) << bit;
        CHECK(__e32_find_ms1_64(one) == bit);
        CHECK(__e32_find_ms1_64(one | (one - 1)) == bit);
    }
}

// --- Interrupts and the kernel lock --------------------------------------------------
TUint64 Daif() {
    TUint64 daif;
    asm volatile("mrs %0, daif" : "=r"(daif));
    return daif;
}

// The four masks: D (0x200) and A (0x100) must never change, I (0x80) and F (0x40) must.
void TestInterrupts() {
    const TUint64 start = Daif();
    const TUint64 others = start & 0x300;
    CHECK((start & 0xC0) == 0xC0);              // off at start-up

    NKern::EnableAllInterrupts();
    CHECK(Daif() == others);
    const TInt on = NKern::DisableAllInterrupts();
    CHECK(Daif() == (others | 0xC0));
    const TInt off = NKern::DisableAllInterrupts();     // nested
    CHECK(Daif() == (others | 0xC0));
    NKern::RestoreInterrupts(off);
    CHECK(Daif() == (others | 0xC0));
    NKern::RestoreInterrupts(on);
    CHECK(Daif() == others);
    NKern::RestoreInterrupts(off);
    CHECK(Daif() == start);
}

// Without a waiting reschedule, or with the kernel locked more than once. The calls to the
// scheduler are tested when it is written (task 2.6).
void TestKernelLock() {
    volatile TInt& locked = TheScheduler.iKernCSLocked;
    const TInt oldCount = locked;
    NThreadBase* const oldThread = TheScheduler.iCurrentThread;
    auto* const thread = reinterpret_cast<NThread*>(buffer);
    TheScheduler.iCurrentThread = thread;

    locked = 0;
    NKern::Lock();
    CHECK(locked == 1);
    CHECK(NKern::LockC() == thread);
    CHECK(locked == 2);
    CHECK(!NKern::PreemptionPoint());
    TheScheduler.iRescheduleNeededFlag = 1;
    CHECK(!NKern::PreemptionPoint());           // locked twice: must not reschedule
    CHECK(locked == 2);
    NKern::Unlock();
    CHECK(locked == 1);
    TheScheduler.iRescheduleNeededFlag = 0;
    CHECK(!NKern::PreemptionPoint());           // nothing is waiting
    CHECK(locked == 1);
    NKern::Unlock();
    CHECK(locked == 0);

    TheScheduler.iCurrentThread = oldThread;
    locked = oldCount;
}

// --- Interrupt controller and timer --------------------------------------------------
// Interrupts stay switched off in the core: it looks, and takes none.

// Is an interrupt waiting for the core? Bit 7 of ISR_EL1.
bool Waiting() {
    TUint64 status;
    asm volatile("isb\n mrs %0, isr_el1" : "=r"(status));
    return status & 0x80;
}

TUint64 Compare() {
    TUint64 compare;
    asm volatile("mrs %0, cntv_cval_el0" : "=r"(compare));
    return compare;
}

// Waits for an interrupt, but not for more than a second.
bool WaitForInterrupt() {
    const TUint64 end = virt::TimerCount() + virt::TimerFrequency();
    while (!Waiting()) {
        if (virt::TimerCount() > end) {
            return false;
        }
    }
    return true;
}

// Nothing may be waiting, unless the PC was slow and the next tick is already due.
bool QuietUntilDue() {
    const bool waiting = Waiting();
    return !waiting || virt::TimerCount() >= Compare();
}

void TestTimer() {
    constexpr unsigned kTicks = 100;
    const TInt interrupts = NKern::DisableAllInterrupts();
    const TUint64 period = virt::TimerFrequency() * virt::kTickMicroseconds / 1000000;
    CHECK(period > 0);

    virt::InterruptInit();
    CHECK(!Waiting());
    CHECK(virt::InterruptAcknowledge() == virt::kInterruptNone);

    // The timer fires, but the controller keeps it back until it is switched on there.
    const TUint64 before = virt::TimerCount();
    virt::TimerStart(virt::kTickMicroseconds);
    const TUint64 first = Compare();
    CHECK(first >= before + period);
    CHECK(first <= virt::TimerCount() + period);
    while (virt::TimerCount() < first) {
    }
    CHECK(!Waiting());
    CHECK(virt::InterruptAcknowledge() == virt::kInterruptNone);
    virt::InterruptEnable(virt::kInterruptTimer);
    CHECK(WaitForInterrupt());

    // Given back while the timer still asks, the interrupt comes again.
    CHECK(virt::InterruptAcknowledge() == virt::kInterruptTimer);
    CHECK(!Waiting());                          // taken, so not offered twice
    virt::InterruptEnd(virt::kInterruptTimer);
    CHECK(WaitForInterrupt());

    for (unsigned tick = 0; tick < kTicks; ++tick) {
        const bool came = WaitForInterrupt();
        CHECK(came);
        if (!came) {
            break;                              // or each of them would wait a second
        }
        CHECK(Compare() == first + tick * period);      // no drift, none lost
        CHECK(virt::TimerCount() >= Compare());         // not early
        CHECK(virt::InterruptAcknowledge() == virt::kInterruptTimer);
        virt::TimerNext();
        virt::InterruptEnd(virt::kInterruptTimer);
        CHECK(QuietUntilDue());
    }

    CHECK(WaitForInterrupt());
    virt::InterruptDisable(virt::kInterruptTimer);
    CHECK(!Waiting());
    virt::InterruptEnable(virt::kInterruptTimer);
    CHECK(WaitForInterrupt());
    virt::TimerStop();
    CHECK(!Waiting());
    CHECK(virt::InterruptAcknowledge() == virt::kInterruptNone);
    virt::InterruptDisable(virt::kInterruptTimer);
    NKern::RestoreInterrupts(interrupts);
}

// --- Interrupts and Symbian's tick ---------------------------------------------------
extern "C" TUint64 MixRegisters(TUint64 rounds);        // registers.S
extern "C" void RudeInterrupt();

// Waits until the tick count has gone up by this much, but not for more than a second.
bool WaitForTicks(unsigned ticks) {
    const TUint32 start = NKern::TickCount();
    const TUint64 end = virt::TimerCount() + virt::TimerFrequency();
    while (NKern::TickCount() - start < ticks) {
        if (virt::TimerCount() > end) {
            return false;
        }
    }
    return true;
}

// What NestingInterrupt saw in the first interrupt, and in one that came on top of it.
struct Seen {
    TUintPtr stack;
    TInt count;
};
Seen seen[2];
unsigned depth;
bool nestedTicks = true;

// Lets another interrupt in while it is still handling the first.
void NestingInterrupt() {
    if (depth < 2) {
        seen[depth] = {reinterpret_cast<TUintPtr>(__builtin_frame_address(0)),
                       AArch64InterruptInfo.iIrqNestCount};
    }
    ++depth;
    BoardInterrupt();
    if (depth == 1) {
        NKern::EnableAllInterrupts();
        nestedTicks = WaitForTicks(2) && nestedTicks;
        NKern::DisableAllInterrupts();
    }
    --depth;
}

// Works with every register until this many ticks have passed, or a second. Returns false if
// an interrupt changed one of them.
constexpr TUint64 kRounds = 5000;
bool WorkDuringTicks(unsigned ticks, TUint64 expected) {
    const TUint32 start = NKern::TickCount();
    const TUint64 end = virt::TimerCount() + virt::TimerFrequency();
    bool same = true;
    while (NKern::TickCount() - start < ticks && virt::TimerCount() < end) {
        same = MixRegisters(kRounds) == expected && same;
    }
    return same;
}

// Runs before there are threads. A fake one is enough: nothing may call the scheduler here.
// If something does, its stub stops the program.
void TestTicks() {
    alignas(NThread) static char fakeThread[sizeof(NThread)];
    constexpr unsigned kTicks = 50;
    auto* const thread = reinterpret_cast<NThread*>(fakeThread);
    auto& needed = *const_cast<volatile TUint8*>(&TheScheduler.iRescheduleNeededFlag);
    volatile TInt& locked = TheScheduler.iKernCSLocked;
    const TInt oldCount = locked;
    NThreadBase* const oldThread = TheScheduler.iCurrentThread;
    TheScheduler.iCurrentThread = thread;
    locked = 0;

    const TInt interrupts = NKern::DisableAllInterrupts();
    NTimerQ::Init1(virt::kTickMicroseconds);
    CHECK(NKern::TickPeriod() == static_cast<TInt>(virt::kTickMicroseconds));
    const TUint64 expectedMix = MixRegisters(kRounds);

    // The program works on while the ticks are counted.
    const TUint32 start = NKern::TickCount();
    const TUint64 startTime = virt::TimerCount();
    const TUint64 period = virt::TimerFrequency() * virt::kTickMicroseconds / 1000000;
    virt::TickStart();
    AArch64::SetIrqHandler(reinterpret_cast<TLinAddr>(&RudeInterrupt));
    NKern::EnableAllInterrupts();
    CHECK(WorkDuringTicks(kTicks, expectedMix));        // no register was lost
    const TUint32 ticks = NKern::TickCount() - start;
    CHECK(ticks >= kTicks);
    CHECK(ticks <= (virt::TimerCount() - startTime) / period);
    CHECK((Daif() & 0xC0) == 0);                // interrupts are on again after each one
    CHECK(!needed);

    // The time slice ends: a reschedule is needed, but it must wait for the kernel lock.
    locked = 1;
    thread->iTime = 3;
    CHECK(WaitForTicks(4));
    CHECK(thread->iTime == 0);
    CHECK(needed);
    needed = 0;
    locked = 0;

    // One interrupt on top of another. The second overwrites the processor's note of where
    // to go back to, so the program must again be busy with something that would notice.
    AArch64::SetIrqHandler(reinterpret_cast<TLinAddr>(&NestingInterrupt));
    CHECK(WorkDuringTicks(kTicks, expectedMix));
    NKern::DisableAllInterrupts();
    const auto stack = reinterpret_cast<TUintPtr>(AArch64_IrqStack);
    CHECK(seen[0].stack > stack && seen[0].stack < stack + IRQ_STACK_SIZE);
    CHECK(seen[1].stack > stack && seen[1].stack < seen[0].stack);
    CHECK(seen[0].count == 0);
    CHECK(seen[1].count == 1);
    CHECK(AArch64InterruptInfo.iIrqNestCount == -1);
    CHECK(depth == 0);
    CHECK(nestedTicks);                         // the second ones did come

    virt::TimerStop();
    virt::InterruptDisable(virt::kInterruptTimer);
    AArch64::SetIrqHandler(0);
    TheScheduler.iCurrentThread = oldThread;
    locked = oldCount;
    NKern::RestoreInterrupts(interrupts);
}

// --- Threads -------------------------------------------------------------------------
// There is no scheduler yet. SwitchStack takes its place: it goes to a new thread, and the
// thread's exit handler comes back.
extern "C" void SwitchStack(TLinAddr* savedSp, TLinAddr newSp);         // registers.S
extern "C" void __StartThread();

constexpr TInt kThreadStack = 4096;
alignas(16) TUint8 threadStack[kThreadStack];
TLinAddr mainSp;

// What the thread and its exit handler saw.
struct {
    unsigned runs, exits;
    TAny* parameter;
    TUintPtr stack;
    bool interruptsOn, unlocked, registersKept;
    NThread* exited;
} thread;

void ThreadFunction(TAny* parameter) {
    ++thread.runs;
    thread.parameter = parameter;
    thread.stack = reinterpret_cast<TUintPtr>(__builtin_frame_address(0));
    thread.interruptsOn = (Daif() & 0xC0) == 0;
    thread.unlocked = TheScheduler.iKernCSLocked == 0;
    // Interrupts on the thread's own stack.
    const TInt off = NKern::DisableAllInterrupts();
    const TUint64 expectedMix = MixRegisters(kRounds);
    NKern::RestoreInterrupts(off);
    thread.registersKept = WorkDuringTicks(5, expectedMix);
}

TDfc* ThreadExit(NThread* exited) {
    ++thread.exits;
    thread.exited = exited;
    NKern::DisableAllInterrupts();
    TLinAddr dead;
    SwitchStack(&dead, mainSp);                 // does not return
    return nullptr;
}

const SNThreadHandlers threadHandlers = {ThreadExit, NTHREAD_DEFAULT_STATE_HANDLER,
                                         NTHREAD_DEFAULT_EXCEPTION_HANDLER,
                                         NTHREAD_DEFAULT_TIMEOUT_HANDLER};

SNThreadCreateInfo ThreadInfo() {
    SNThreadCreateInfo info = {};
    info.iFunction = ThreadFunction;
    info.iStackBase = threadStack;
    info.iStackSize = kThreadStack;
    info.iPriority = 10;
    info.iHandlers = &threadHandlers;
    return info;
}

// Runs the thread until it exits.
void Run(NThread* next) {
    NThreadBase* const oldThread = TheScheduler.iCurrentThread;
    volatile TInt& locked = TheScheduler.iKernCSLocked;
    const TInt oldCount = locked;
    const TInt interrupts = NKern::DisableAllInterrupts();
    thread = {};
    TheScheduler.iCurrentThread = next;
    locked = 0;
    virt::TickStart();
    SwitchStack(&mainSp, next->iSavedSP);
    virt::TimerStop();
    virt::InterruptDisable(virt::kInterruptTimer);
    AArch64::SetIrqHandler(0);
    TheScheduler.iCurrentThread = oldThread;
    locked = oldCount;
    NKern::RestoreInterrupts(interrupts);
}

void TestThreadArguments(NThread* next) {
    const auto create = [next](TInt stackSize, TInt blockSize, TInt priority) {
        static const TUint32 block[4] = {};
        SNThreadCreateInfo info = ThreadInfo();
        info.iStackSize = stackSize;
        info.iParameterBlock = block;
        info.iParameterBlockSize = blockSize;
        info.iPriority = priority;
        return next->Create(info, EFalse);
    };
    CHECK(create(0x200, 0, 1) == KErrNone);
    CHECK(create(0x1FF, 0, 1) == KErrArgument);
    CHECK(create(KMinTInt, 0, 1) == KErrArgument);
    CHECK(create(0x210, 16, 63) == KErrNone);
    CHECK(create(0x20F, 16, 63) == KErrArgument);       // the block takes the room
    CHECK(create(kThreadStack, 12, 1) == KErrArgument); // not a multiple of 8
    CHECK(create(kThreadStack, -8, 1) == KErrArgument);
    CHECK(create(kThreadStack, 0, 0) == KErrArgument);  // only for the initial thread
    CHECK(create(kThreadStack, 0, 64) == KErrArgument);
    SNThreadCreateInfo info = ThreadInfo();
    info.iStackBase = nullptr;
    CHECK(next->Create(info, EFalse) == KErrArgument);
}

void TestThreads() {
    alignas(NThread) static char storage[sizeof(NThread)];
    auto* const next = reinterpret_cast<NThread*>(storage);
    TestThreadArguments(next);

    // With a parameter block, and a stack whose end is not aligned.
    alignas(8) const TUint32 block[4] = {11, 22, 33, 44};
    for (TUint8& byte : threadStack) {
        byte = 0xCC;
    }
    SNThreadCreateInfo info = ThreadInfo();
    info.iStackSize = kThreadStack - 8;
    info.iParameterBlock = block;
    info.iParameterBlockSize = sizeof(block);
    NThreadBase* const current = TheScheduler.iCurrentThread;
    CHECK(next->Create(info, EFalse) == KErrNone);
    CHECK(TheScheduler.iCurrentThread == current);
    CHECK(next->iSuspendCount == -1);           // it waits for NKern::ThreadResume

    const TLinAddr top = reinterpret_cast<TLinAddr>(threadStack) + kThreadStack;
    const TLinAddr blockCopy = top - 32;        // 8 + 16 bytes, and 8 more to align it
    const auto* const frame = reinterpret_cast<const SThreadStack*>(next->iSavedSP);
    CHECK(next->iSavedSP == blockCopy - sizeof(SThreadStack));
    CHECK(frame->iX[0] == reinterpret_cast<TUint64>(&ThreadFunction));
    CHECK(frame->iX[1] == blockCopy);
    CHECK(frame->iLr == reinterpret_cast<TUint64>(&__StartThread));
    CHECK(frame->iSpEl0 == 0 && frame->iTpidrEl0 == 0 && frame->iFp == 0);
    for (unsigned i = 2; i < 10; ++i) {
        CHECK(frame->iX[i] == 0);
    }
    for (unsigned i = 0; i < 4; ++i) {
        CHECK(reinterpret_cast<const TUint32*>(blockCopy)[i] == block[i]);
    }
    CHECK(threadStack[kThreadStack - 8] == 0xCC);       // outside the stack it was given
    CHECK(reinterpret_cast<const TUint8*>(frame)[-1] == 0xCC);

    // It runs, returns, and so exits.
    Run(next);
    CHECK(thread.runs == 1);
    CHECK(reinterpret_cast<TLinAddr>(thread.parameter) == blockCopy);
    CHECK(thread.stack < next->iSavedSP + sizeof(SThreadStack));
    CHECK(thread.stack > reinterpret_cast<TUintPtr>(threadStack));
    CHECK(thread.interruptsOn);
    CHECK(thread.unlocked);
    CHECK(thread.registersKept);
    CHECK(thread.exits == 1);
    CHECK(thread.exited == next);

    // Without a block the parameter itself arrives, all 64 bits of it.
    const auto parameter = static_cast<TUintPtr>(0x1122334455667788);
    info = ThreadInfo();
    info.iParameterBlock = reinterpret_cast<const TUint32*>(parameter);
    CHECK(next->Create(info, EFalse) == KErrNone);
    CHECK(next->iSavedSP == top - sizeof(SThreadStack));
    Run(next);
    CHECK(thread.runs == 1 && thread.exits == 1);
    CHECK(reinterpret_cast<TUintPtr>(thread.parameter) == parameter);

    // Killed before it ran: it must exit without calling its function. The two fields are
    // set as NThreadBase::Kill does. Kill itself needs the scheduler.
    CHECK(next->Create(info, EFalse) == KErrNone);
    next->iCsCount = 1;
    next->iCsFunction = NThreadBase::ECSExitPending;
    next->ForceExit();
    Run(next);
    CHECK(thread.runs == 0);
    CHECK(thread.exits == 1);
    CHECK(thread.exited == next);
}

// --- Tracing -------------------------------------------------------------------------
TUint32 traced[4];

TBool TraceHandler(TUint32 header, TUint32, TUint32, TUint32 a1, TUint32 a2, T_UintPtr a3,
                   TUint32, TUint32 pc) {
    traced[0] = header;
    traced[1] = a1 + a2;
    traced[2] = static_cast<TUint32>(a3);
    traced[3] = pc;
    return ETrue;
}

[[gnu::noinline]] void TestTrace() {
    constexpr TUint32 kCategory = 200;
    constexpr TUint32 kHeader = kCategory << BTrace::ECategoryIndex * 8 | 16;
    const BTrace::THandler oldHandler = BTraceData.iHandler;
    BTraceData.iHandler = TraceHandler;
    CHECK(!BTrace::Out(kHeader, 1, 2, 4));      // its category is off
    CHECK(traced[0] == 0);
    BTraceData.iFilter[kCategory] = 1;
    CHECK(BTrace::Out(kHeader, 1, 2, 4));
    CHECK(traced[0] == kHeader && traced[1] == 3 && traced[2] == 4);
    // The caller's address, as 32 bits. This function is far smaller than 4 KB.
    CHECK(traced[3] - static_cast<TUint32>(reinterpret_cast<TUintPtr>(&TestTrace)) < 4096);
    BTraceData.iFilter[kCategory] = 0;
    BTraceData.iHandler = oldHandler;
}

}  // namespace

extern "C" void KernelMain() {
    TestFill();
    TestWordMove();
    TestAtomics();
    TestBits();
    TestInterrupts();
    TestKernelLock();
    TestTimer();
    TestTicks();
    TestThreads();
    TestTrace();

    virt::Print("Self-test: ");
    virt::PrintNumber(checks);
    virt::Print(" checks, ");
    virt::PrintNumber(failed);
    virt::Print(" failed\n");
    virt::PowerOff();
}
