// Checks of single nanokernel functions, most of them before the scheduler runs.
//
// Prints each check that fails, then "Self-test: <n> checks, <n> failed".

#include <e32cmn.h>
#include <e32atomics.h>

#include "check.h"
#include "interrupt.h"
#include "serial.h"
#include "tick.h"
#include "timer.h"

namespace {

unsigned checks, failed;

}  // namespace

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

namespace {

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

void TestCopy() {
    // Every pair of positions and every length, so the blocks overlap in both directions.
    for (unsigned to = 0; to < 20; ++to) {
        for (unsigned from = 0; from < 20; ++from) {
            for (unsigned length = 0; length <= 40; ++length) {
                Reset();
                for (unsigned i = 0; i < length; ++i) {
                    const_cast<volatile TUint8*>(expected)[to + i] = static_cast<TUint8>(from + i + 1);
                }
                bool right = memmove(buffer + to, buffer + from, length) == buffer + to && Same();
                if (to + length <= from || from + length <= to) {
                    Reset();
                    for (unsigned i = 0; i < length; ++i) {
                        const_cast<volatile TUint8*>(expected)[to + i] = static_cast<TUint8>(from + i + 1);
                    }
                    right = memcpy(buffer + to, buffer + from, length) == buffer + to && Same() && right;
                }
                CHECK(right);
            }
        }
    }
}

void TestCompare() {
    static const TUint8 kLeft[] = {1, 2, 200, 4}, kRight[] = {1, 2, 3, 4};
    CHECK(memcompare(kLeft, 2, kRight, 2) == 0 && memcompare(kLeft, 0, kRight, 0) == 0);
    CHECK(memcompare(kLeft, 4, kRight, 4) > 0 && memcompare(kRight, 4, kLeft, 4) < 0);
    CHECK(memcompare(kLeft, 2, kRight, 4) < 0 && memcompare(kLeft, 2, kRight, 0) > 0);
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

    // The ones that Symbian's own tests use (task 3.4b). One core cannot show their order.
    const auto alone = [&words](TUint32 middle) { return words[0] == 1 && words[1] == middle && words[2] == 3; };
    words[1] = 0xFFFFFFFE;
    CHECK(__e32_atomic_load_acq32(&words[1]) == 0xFFFFFFFE);
    CHECK(__e32_atomic_add_rlx32(&words[1], 3) == 0xFFFFFFFE && alone(1));
    CHECK(__e32_atomic_add_acq32(&words[1], 4) == 1 && alone(5));
    CHECK(__e32_atomic_add_rel32(&words[1], 0xFFFFFFFF) == 5 && alone(4));
    CHECK(__e32_atomic_store_rel32(&words[1], 0x80000001) == 0x80000001 && alone(0x80000001));
    CHECK(__e32_atomic_store_ord32(&words[1], 0x90000002) == 0x90000002 && alone(0x90000002));
    CHECK(__e32_atomic_store_rel64(&longs[1], 0x1122334455667788) == 0x1122334455667788);
    CHECK(longs[0] == 1 && longs[1] == 0x1122334455667788 && longs[2] == 3);
    CHECK(__e32_atomic_store_ord64(&longs[1], 0x99AABBCCDDEEFF00) == 0x99AABBCCDDEEFF00);
    CHECK(longs[0] == 1 && longs[1] == 0x99AABBCCDDEEFF00 && longs[2] == 3);
    // The threshold itself counts as reached, and -1 is less than 0.
    words[1] = 7;
    CHECK(__e32_atomic_tas_ord32(&words[1], 7, 100, -100) == 7 && alone(107));
    CHECK(__e32_atomic_tas_ord32(&words[1], 108, 100, -108) == 107 && alone(0xFFFFFFFF));
    CHECK(__e32_atomic_tas_ord32(&words[1], 0, 100, -4) == -1 && alone(0xFFFFFFFB));
    CHECK(__e32_atomic_tas_ord32(&words[1], -5, 5, 1) == -5 && alone(0));
}

// Every operation in every size and order (task 3.16). "top" has only the highest bit set: a
// function of the wrong size would lose it, and "tas" must take it as less than 0.
#define TEST_ORDER(n, order) {                                                                     \
    using Word = TUint##n;                                                                         \
    const Word top = static_cast<Word>(Word(1) << (n - 1));                                        \
    const Word all = static_cast<Word>(~Word(0));                                                  \
    Word three[3] = {all, 5, all};                                                                 \
    Word& word = three[1];                                                                         \
    CHECK(__e32_atomic_swp_##order##n(&word, top | 6) == 5 && word == (top | 6));                  \
    CHECK(__e32_atomic_add_##order##n(&word, top | 1) == (top | 6) && word == 7);                  \
    CHECK(__e32_atomic_ior_##order##n(&word, top | 8) == 7 && word == (top | 15));                 \
    CHECK(__e32_atomic_and_##order##n(&word, top | 9) == (top | 15) && word == (top | 9));         \
    CHECK(__e32_atomic_xor_##order##n(&word, 3) == (top | 9) && word == (top | 10));               \
    CHECK(__e32_atomic_axo_##order##n(&word, 2, top | 1) == (top | 10) && word == (top | 3));      \
    CHECK(__e32_atomic_tau_##order##n(&word, 100, 1, 50) == (top | 3) && word == (top | 4));       \
    CHECK(__e32_atomic_tas_##order##n(&word, 0, 50, 1) == static_cast<TInt##n>(top | 4));          \
    CHECK(word == (top | 5));                                                                      \
    Word wanted = 5;                                                                               \
    CHECK(!__e32_atomic_cas_##order##n(&word, &wanted, 1) && word == (top | 5) && wanted == word); \
    CHECK(__e32_atomic_cas_##order##n(&word, &wanted, 1) && word == 1 && wanted == (top | 5));     \
    CHECK(three[0] == all && three[2] == all);                                                     \
}
#define TEST_SIZE(n) {                                                                             \
    TEST_ORDER(n, rlx) TEST_ORDER(n, acq) TEST_ORDER(n, rel) TEST_ORDER(n, ord)                    \
    TUint##n word = 1;                                                                             \
    CHECK(__e32_atomic_store_rel##n(&word, 200) == 200 && __e32_atomic_load_acq##n(&word) == 200); \
    CHECK(__e32_atomic_store_ord##n(&word, 100) == 100 && __e32_atomic_load_acq##n(&word) == 100); \
}

void TestAllAtomics() {
    TEST_SIZE(8)
    TEST_SIZE(16)
    TEST_SIZE(32)
    TEST_SIZE(64)
}

void TestBits() {
    CHECK(__e32_find_ms1_32(0) == -1);
    CHECK(__e32_find_ls1_32(0) == -1);
    CHECK(__e32_find_ms1_64(0) == -1);
    CHECK(__e32_find_ls1_64(0) == -1);
    CHECK(__e32_bit_count_64(0) == 0 && __e32_bit_count_64(~TUint64(0)) == 64);
    CHECK(__e32_bit_count_64(0x8000000100000001) == 3);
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
        CHECK(__e32_find_ls1_64(one) == bit);
        CHECK(__e32_find_ls1_64(~(one - 1)) == bit);
    }
}

// --- Interrupts and the kernel lock --------------------------------------------------
}  // namespace

TUint64 Daif() {
    TUint64 daif;
    asm volatile("mrs %0, daif" : "=r"(daif));
    return daif;
}

namespace {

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
    // Symbian's fast counter is the low half of the timer's count.
    const TUint32 count = static_cast<TUint32>(virt::TimerCount());
    const TUint32 fast = NKern::FastCounter();
    CHECK(fast - count <= static_cast<TUint32>(virt::TimerCount()) - count);
    while (NKern::FastCounter() == fast) {      // it goes on by itself
    }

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
}  // namespace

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

namespace {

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

}  // namespace

bool WorkDuringTicks(unsigned ticks, TUint64 expected) {
    const TUint32 start = NKern::TickCount();
    const TUint64 end = virt::TimerCount() + virt::TimerFrequency();
    bool same = true;
    while (NKern::TickCount() - start < ticks && virt::TimerCount() < end) {
        same = MixRegisters(kRounds) == expected && same;
    }
    return same;
}

namespace {

// Runs before there are threads. A fake one is enough: nothing may call the scheduler here.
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

// --- Tracing -------------------------------------------------------------------------
TUint32 traced[5];

TBool TraceHandler(TUint32 header, TUint32, TUint32 context, TUint32 a1, TUint32 a2, T_UintPtr a3,
                   TUint32, TUint32 pc) {
    traced[0] = header;
    traced[1] = a1 + a2;
    traced[2] = static_cast<TUint32>(a3);
    traced[3] = pc;
    traced[4] = context;
    return ETrue;
}

constexpr TUint32 kCategory = 200;
constexpr TUint32 kHeader = kCategory << BTrace::ECategoryIndex * 8 | 16;

void TraceContext(TAny*) {
    BTrace::OutX(kHeader, 1, 2, 4);
}

// Joins the parts of a record again. The last 4 bytes come as a value, more as an address.
char joined[200];
TInt joinedSize;
TInt parts;

TBool JoiningHandler(TUint32 header, TUint32 header2, TUint32, TUint32 a1, TUint32 a2, T_UintPtr a3,
                     TUint32, TUint32 pc) {
    const TInt size = static_cast<TInt>(header & 0xff) - 20;    // the sizes of the other words
    const TUint32 part = parts == 0 ? BTrace::EMultipartFirst
                                    : joinedSize + size < 165 ? BTrace::EMultipartMiddle
                                                              : BTrace::EMultipartLast;
    CHECK(header2 == part && a1 == 165 && a2 == (parts == 0 ? 7u : static_cast<TUint32>(joinedSize)));
    CHECK(size > 0 && joinedSize + size <= 165);
    memcpy(joined + joinedSize, size <= 4 ? static_cast<const TAny*>(&a3) : reinterpret_cast<const TAny*>(a3), size);
    joinedSize += size;
    ++parts;
    traced[3] = pc;
    return ETrue;
}

volatile bool interruptTraced;
void TracingInterrupt() {
    TraceContext(nullptr);
    interruptTraced = true;
    BoardInterrupt();
}

[[gnu::noinline]] void TestTrace() {
    const BTrace::THandler oldHandler = BTraceData.iHandler;
    BTraceData.iHandler = TraceHandler;
    CHECK(!BTrace::Out(kHeader, 1, 2, 4));      // its category is off
    CHECK(traced[0] == 0);
    BTraceData.iFilter[kCategory] = 1;
    CHECK(BTrace::Out(kHeader, 1, 2, 4));
    CHECK(traced[0] == kHeader && traced[1] == 3 && traced[2] == 4);
    // The caller's address, as 32 bits. This function is far smaller than 4 KB.
    CHECK(traced[3] - static_cast<TUint32>(reinterpret_cast<TUintPtr>(&TestTrace)) < 4096);

    // OutX also says what was running: a thread, a DFC or an interrupt.
    traced[4] = 0;
    CHECK(BTrace::OutX(kHeader, 1, 2, 4));
    CHECK(traced[0] == kHeader && traced[1] == 3 && traced[2] == 4);
    CHECK(traced[3] - static_cast<TUint32>(reinterpret_cast<TUintPtr>(&TestTrace)) < 4096);
    CHECK(traced[4] == BTRACE_WORD(NKern::CurrentThread()));
    TDfc dfc(TraceContext, nullptr);
    NKern::Lock();
    dfc.Add();
    NKern::Unlock();
    CHECK(traced[4] == 3);
    AArch64::SetIrqHandler(reinterpret_cast<TLinAddr>(&TracingInterrupt));
    CHECK(WaitForTicks(2) && interruptTraced);
    AArch64::SetIrqHandler(reinterpret_cast<TLinAddr>(&BoardInterrupt));
    CHECK(traced[4] == 2);

    // Up to 8 bytes travel as two values, more as the first 4 bytes and an address.
    alignas(4) char text[165];                  // trace data starts at a whole word
    for (TInt i = 0; i < 165; ++i) {
        text[i] = static_cast<char>(i + 1);
    }
    constexpr TUint32 kBare = kCategory << BTrace::ECategoryIndex * 8 | 8;
    CHECK(BTrace::OutBig(kBare, 7, text, 8));
    CHECK(traced[0] == kBare + 8 && traced[1] == 7 + 0x04030201 && traced[2] == 0x08070605);
    CHECK(traced[3] - static_cast<TUint32>(reinterpret_cast<TUintPtr>(&TestTrace)) < 4096);
    CHECK(traced[4] == BTRACE_WORD(NKern::CurrentThread()));
    CHECK(BTrace::OutBig(kBare, 7, text, 12));
    CHECK(traced[2] == static_cast<TUint32>(reinterpret_cast<TUintPtr>(text + 4)));

    // What does not fit into one record comes in parts: here 80, 80 and 5 bytes.
    BTraceData.iHandler = JoiningHandler;
    traced[3] = 0;
    CHECK(BTrace::OutBig(kBare, 7, text, 165));
    CHECK(parts == 3 && joinedSize == 165 && memcompare(reinterpret_cast<const TUint8*>(text), 165,
                                                        reinterpret_cast<const TUint8*>(joined), 165) == 0);
    CHECK(traced[3] - static_cast<TUint32>(reinterpret_cast<TUintPtr>(&TestTrace)) < 4096);
    BTraceData.iHandler = TraceHandler;

    BTraceData.iFilter[kCategory] = 0;
    traced[0] = 0;
    CHECK(!BTrace::OutBig(kBare, 7, text, 8));
    CHECK(!BTrace::OutX(kHeader, 1, 2, 4));
    CHECK(traced[0] == 0);
    BTraceData.iHandler = oldHandler;
}

// User code may use the floating-point registers, which are off in the kernel. No other thread
// uses them, so a thread switch need not save them (that is task 3.38).
void TestUserCode() {
    constexpr TUint64 kFpen = 3 << 20;          // CPACR_EL1.FPEN: trap nothing (Arm DDI 0487)
    TUint64 cpacr;
    asm volatile("mrs %0, cpacr_el1" : "=r"(cpacr));
    asm volatile("msr cpacr_el1, %0\n isb" : : "r"(cpacr | kFpen));
    TestText();
    TestFormat();
    TestKernelFormat();
    asm volatile("msr cpacr_el1, %0\n isb" : : "r"(cpacr));
}

}  // namespace

extern "C" void KernelMain() {
    TestMapping();
    TestFill();
    TestCopy();
    TestCompare();
    TestWordMove();
    TestAtomics();
    TestAllAtomics();
    TestBits();
    TestInterrupts();
    TestKernelLock();
    TestTimer();
    TestTicks();
    TestThreads();
    TestArrays();
    TestHandles();
    TestMessages();
    TestKernelHeap();
    TestUserCode();
    TestTrace();

    virt::Print("Self-test: ");
    virt::PrintNumber(checks);
    virt::Print(" checks, ");
    virt::PrintNumber(failed);
    virt::Print(" failed\n");
    virt::PowerOff();
}
