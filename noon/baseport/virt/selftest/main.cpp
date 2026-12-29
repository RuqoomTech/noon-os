// Checks of single nanokernel functions, run before the scheduler exists.
//
// Prints each check that fails, then "Self-test: <n> checks, <n> failed".

#include <aarch64.h>
#include <e32cmn.h>
#include <e32atomics.h>

#include "serial.h"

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

}  // namespace

extern "C" void KernelMain() {
    TestFill();
    TestWordMove();
    TestAtomics();
    TestBits();
    TestInterrupts();
    TestKernelLock();

    virt::Print("Self-test: ");
    virt::PrintNumber(checks);
    virt::Print(" checks, ");
    virt::PrintNumber(failed);
    virt::Print(" failed\n");
    virt::PowerOff();
}
