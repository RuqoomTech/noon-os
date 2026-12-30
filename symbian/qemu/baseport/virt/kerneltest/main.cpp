// Checks of the full kernel: threads, time, memory and exceptions. The checks of the nanokernel
// alone are in ../selftest.

#include "kerneltest.h"

#include <e32hal.h>
#include <u32hal.h>

#include "fwcfg.h"
#include "mmu.h"
#include "serial.h"

namespace {

int checks;
int failures;

bool Near(TInt value, TInt expected, TInt more) {
    return value >= expected && value <= expected + more;
}

// --- Threads -------------------------------------------------------------------------
struct Shared {
    DSemaphore* start;
    DSemaphore* done;
    DMutex* mutex;
    char order[16];
    TInt length;
    TInt lowPriority;                           // the low thread's while the high one waits

    void Add(char c) { order[length++] = c; }
};

TInt Low(TAny* argument) {
    Shared& s = *static_cast<Shared*>(argument);
    Kern::MutexWait(*s.mutex);
    s.Add('l');
    Kern::SemaphoreSignal(*s.start);            // the high thread runs and wants the mutex
    s.lowPriority = NKern::CurrentThread()->iPriority;
    s.Add('L');
    Kern::MutexSignal(*s.mutex);
    s.Add('e');
    Kern::SemaphoreSignal(*s.done);
    return KErrNone;
}

TInt High(TAny* argument) {
    Shared& s = *static_cast<Shared*>(argument);
    Kern::SemaphoreWait(*s.start);
    s.Add('h');
    Kern::MutexWait(*s.mutex);
    s.Add('H');
    Kern::MutexSignal(*s.mutex);
    Kern::SemaphoreSignal(*s.done);
    return KErrNone;
}

void TestThreads() {
    static Shared s;
    CHECK(Kern::SemaphoreCreate(s.start, _L8("start"), 0) == KErrNone);
    CHECK(Kern::SemaphoreCreate(s.done, _L8("done"), 0) == KErrNone);
    CHECK(Kern::MutexCreate(s.mutex, _L8("mutex"), KMutexOrdGeneral0) == KErrNone);
    DThread* const high = StartThread(_L8("high"), &High, &s, 12);
    DThread* const low = StartThread(_L8("low"), &Low, &s, 3);
    CHECK(high && low);
    CHECK(Kern::SemaphoreWait(*s.done, 1000) == KErrNone);
    CHECK(Kern::SemaphoreWait(*s.done, 1000) == KErrNone);
    CHECK(s.length == 5 && memcompare(reinterpret_cast<const TUint8*>(s.order), 5,
                                     reinterpret_cast<const TUint8*>("lhLHe"), 5) == 0);
    CHECK(s.lowPriority == 12);                 // it inherits the priority of the one that waits
    CHECK(WaitUntilDead(high) && WaitUntilDead(low));
    CHECK(low->iExitType == EExitKill && low->iExitReason == KErrNone);
    high->Close(nullptr);
    low->Close(nullptr);
    CHECK(Kern::SemaphoreWait(*s.done, 20) == KErrTimedOut);
    s.start->Close(nullptr);
    s.done->Close(nullptr);
    s.mutex->Close(nullptr);
}

// --- Exceptions ----------------------------------------------------------------------
constexpr TUintPtr kNowhere = 0x50000000;

// The kernel's own threads are critical: the system stops if one goes wrong. A user's thread is
// not, and this makes the current one like that.
void NotCritical() {
    NKern::LockSystem();
    Kern::CurrentThread().iFlags &= ~(KThreadFlagSystemCritical | KThreadFlagSystemPermanent);
    NKern::UnlockSystem();
}

TInt BadWrite(TAny*) {
    NotCritical();
    *reinterpret_cast<volatile TUint32*>(kNowhere) = 1;
    return KErrNone;
}

TInt BadJump(TAny*) {
    NotCritical();
    reinterpret_cast<void (*)()>(kNowhere)();
    return KErrNone;
}

void TestExceptions() {
    // A thread that goes wrong ends. The others go on.
    TThreadFunction const functions[] = {&BadWrite, &BadJump};
    for (TThreadFunction function : functions) {
        DThread* const thread = StartThread(_L8("bad"), function, nullptr, 12);
        CHECK(thread && WaitUntilDead(thread));
        CHECK(thread->iExitType == EExitPanic && thread->iExitReason == ECausedException);
        CHECK(thread->iExitCategory == _L8("KERN-EXEC"));
        thread->Close(nullptr);
    }

    // Traps, which put back the registers and the stack.
    TInt trapped = 0;
    for (TInt i = 0; i < 100; ++i) {
        XTRAPD(r, XT_DEFAULT, *reinterpret_cast<volatile TUint32*>(kNowhere) = 1);
        trapped += r == KErrBadDescriptor;
    }
    CHECK(trapped == 100);
    XTRAPD(r, XT_DEFAULT, trapped = 7);
    CHECK(r == KErrNone && trapped == 7);
}

// --- Time ----------------------------------------------------------------------------
TInt timerCalls;
TInt timerContext;
void TimerCall(TAny* context) {
    timerContext = NKern::CurrentContext();
    if (++timerCalls < 5) {
        static_cast<NTimer*>(context)->Again(3);
    }
}

// The time that QEMU gives the machine, in seconds since the start of 2000.
constexpr TUint32 kSeconds1970To2000 = 946684800;
TInt64 ClockSeconds() {
    return *reinterpret_cast<volatile TUint32*>(virt::kSerialAddress + 0x10000) - TInt64(kSeconds1970To2000);
}

TInt tickCalls;
void TickCall(TAny*) { ++tickCalls; }

TInt dfcOrder;
void DfcCall(TAny* number) {
    dfcOrder = dfcOrder * 10 + static_cast<TInt>(reinterpret_cast<T_IntPtr>(number));
}

void TestTime() {
    const TUint32 before = NKern::TickCount();
    const TUint32 counter = NKern::FastCounter();
    const TTimeK time = Kern::SystemTime();
    NKern::Sleep(100);
    CHECK(Near(static_cast<TInt>(NKern::TickCount() - before), 100, 100));
    const TInt ms = static_cast<TInt>(TUint64(NKern::FastCounter() - counter) * 1000 / NKern::FastCounterFrequency());
    CHECK(Near(ms, 98, 200));
    CHECK(Near(static_cast<TInt>(Kern::SystemTime() - time), 80000, 200000));
    // Symbian counts from the start of year 0, which it puts 730497 days before 2000: before 1600,
    // every fourth year is a leap year (euser/us_time.cpp).
    const TInt64 wrong = Kern::SystemTime() / 1000000 - TInt64(730497) * 86400 - ClockSeconds();
    CHECK(wrong >= -2 && wrong <= 2);
    CHECK(Kern::TickPeriod() == 15625);

    NTimer timer;
    new (&timer) NTimer(&TimerCall, &timer);
    timer.OneShot(5);
    NKern::Sleep(50);
    CHECK(timerCalls == 5 && timerContext == NKern::EInterrupt);

    TTickLink tick;
    NKern::ThreadEnterCS();
    tick.Periodic(31250, &TickCall, nullptr);   // microseconds: every second tick
    NKern::Sleep(500);
    tick.Cancel();
    NKern::ThreadLeaveCS();
    CHECK(Near(tickCalls, 12, 8));              // 500 ms are 32 ticks of 1/64 second

    const TUint32 start = NKern::FastCounter();
    Kern::NanoWait(2000000);
    CHECK(NKern::FastCounter() - start >= static_cast<TUint32>(NKern::FastCounterFrequency()) / 500);

    TDfcQue* queue = nullptr;
    const TBufC8<8> name(_S8("dfcs"));
    CHECK(Kern::DfcQCreate(queue, 20, &name) == KErrNone);
    TDfc first(&DfcCall, reinterpret_cast<TAny*>(1), queue, 1);
    TDfc second(&DfcCall, reinterpret_cast<TAny*>(2), queue, 5);
    NKern::Lock();
    first.Add();
    second.Add();
    NKern::Unlock();
    NKern::Sleep(5);
    CHECK(dfcOrder == 21);                      // the more urgent one goes first
}

// --- Memory --------------------------------------------------------------------------
// The physical address that the processor itself finds, or 1 if it finds none.
TUint64 Translate(TLinAddr address, bool write) {
    TUint64 result;
    if (write) {
        asm volatile("at s1e1w, %1 \n isb \n mrs %0, par_el1" : "=r"(result) : "r"(address));
    } else {
        asm volatile("at s1e1r, %1 \n isb \n mrs %0, par_el1" : "=r"(result) : "r"(address));
    }
    return result & 1 ? 1 : (result & 0x0000FFFFFFFFF000) | (address & 0xFFF);
}

// All five kinds of descriptor, as the kernel reads and writes a user's.
void TestDescriptors() {
    const TBufC8<16> constant(_S8("five!"));
    TBuf8<16> buffer(_S8("abc"));
    TUint8 bytes[16] = {'x', 'y'};
    TPtr8 pointer(bytes, 2, 16);
    const TPtrC8 constPointer(bytes, 2);
    TInt length = 0;
    TInt max = 0;
    CHECK(Kern::KUDesInfo(constant, length, max) == constant.Ptr() && length == 5 && max == -1);
    CHECK(Kern::KUDesInfo(constPointer, length, max) == bytes && length == 2 && max == -1);
    CHECK(Kern::KUDesInfo(pointer, length, max) == bytes && length == 2 && max == 16);
    CHECK(Kern::KUDesInfo(buffer, length, max) == buffer.Ptr() && length == 3 && max == 16);
    Kern::KUDesPut(buffer, constant);
    CHECK(buffer == constant);
    Kern::KUDesPut(pointer, constant);
    CHECK(pointer == constant && bytes[4] == '!');
    TBuf8<8> copy;
    Kern::KUDesGet(copy, pointer);
    CHECK(copy == constant);
    // An RBuf8 is user code, so this one is made by hand.
    struct { TInt length; TUint8 data[16]; } cell = {3, {'o', 'n', 'e'}};
    SBufCPtr8 indirect = {EBufCPtr << KShiftDesType | 3, 16, reinterpret_cast<SBufC8*>(&cell)};
    TDes8& des = reinterpret_cast<TDes8&>(indirect);
    CHECK(Kern::KUDesInfo(des, length, max) == cell.data && length == 3 && max == 16);
    Kern::KUDesPut(des, constant);
    CHECK(cell.length == 5 && indirect.length == (EBufCPtr << KShiftDesType | 5) && cell.data[4] == '!');
}

void TestHeap() {
    void* cells[64];
    bool right = true;
    for (TInt round = 0; round < 20; ++round) {
        for (TInt i = 0; i < 64; ++i) {
            const TInt size = 1 + i * 37 + round * 11;
            cells[i] = Kern::Alloc(size);
            right = right && cells[i] && !(reinterpret_cast<TUintPtr>(cells[i]) & 15);
            if (cells[i]) {
                memset(cells[i], i, static_cast<TUint>(size));
            }
        }
        for (TInt i = 0; i < 64; i += 2) {
            cells[i] = Kern::ReAlloc(cells[i], 2000 + i);
        }
        for (TInt i = 0; i < 64; ++i) {
            right = right && *static_cast<TUint8*>(cells[i]) == i;
            Kern::Free(cells[i]);
        }
    }
    CHECK(right);
    void* const large = Kern::Alloc(300000);    // the heap must grow for it
    CHECK(large);
    memset(large, 0x55, 300000);
    Kern::Free(large);
}

void TestChunk() {
    TChunkCreateInfo info;
    info.iType = TChunkCreateInfo::ESharedKernelMultiple;
    info.iMaxSize = 0x500000;                   // more than one page table
    info.iMapAttr = EMapAttrCachedMax;
    info.iOwnsMemory = ETrue;
    DChunk* chunk = nullptr;
    TLinAddr base = 0;
    TUint32 attributes = 0;
    const TInt before = Kern::FreeRamInBytes();
    NKern::ThreadEnterCS();
    CHECK(Kern::ChunkCreate(info, chunk, base, attributes) == KErrNone);
    CHECK(Kern::ChunkCommit(chunk, 0, 0x10000) == KErrNone);
    CHECK(Kern::ChunkCommit(chunk, 0x1FF000, 0x3000) == KErrNone);      // over the end of a table
    TUint32 physical = 0;
    CHECK(Kern::ChunkCommitContiguous(chunk, 0x400000, 0x8000, physical) == KErrNone);
    CHECK(before - Kern::FreeRamInBytes() >= 0x1B000);

    const TInt starts[] = {0, 0x1FF000, 0x400000};
    const TInt sizes[] = {0x10000, 0x3000, 0x8000};
    bool right = true;
    for (TInt i = 0; i < 3; ++i) {
        for (TInt at = 0; at < sizes[i]; at += 8) {
            *reinterpret_cast<volatile TUint64*>(base + starts[i] + at) = TUint64(starts[i] + at) * 3 + 1;
        }
    }
    for (TInt i = 0; i < 3; ++i) {
        for (TInt at = 0; at < sizes[i]; at += 8) {
            right = right && *reinterpret_cast<volatile TUint64*>(base + starts[i] + at) == TUint64(starts[i] + at) * 3 + 1;
        }
    }
    CHECK(right);

    // The kernel and the processor agree on where the pages are.
    CHECK(Translate(base + 0x403008, true) == physical + 0x3008);
    CHECK(Epoc::LinearToPhysical(base + 0x403008) == physical + 0x3008);
    CHECK(Translate(base + 0x1FF000, true) == Epoc::LinearToPhysical(base + 0x1FF000));
    CHECK(Translate(base + 0x10000, false) == 1);
    CHECK(Epoc::LinearToPhysical(base + 0x10000) == KPhysAddrInvalid);
    TLinAddr linear = 0;
    CHECK(Kern::ChunkAddress(chunk, 0x1000, 0x1000, linear) == KErrNone && linear == base + 0x1000);
    CHECK(Kern::ChunkAddress(chunk, 0x20000, 0x1000, linear) == KErrNotFound);
    CHECK(Kern::ChunkClose(chunk) == 1);        // it is gone
    NKern::ThreadLeaveCS();
    CHECK(Translate(base, false) == 1);
    NKern::Sleep(20);
    CHECK(before - Kern::FreeRamInBytes() <= 0x4000);   // some of it holds page tables now
}

void TestPhysical() {
    TPhysAddr physical = 0;
    NKern::ThreadEnterCS();
    CHECK(Epoc::AllocPhysicalRam(0x30000, physical, 16) == KErrNone);
    CHECK((physical & 0xFFFF) == 0);
    DPlatChunkHw* cached = nullptr;
    DPlatChunkHw* device = nullptr;
    CHECK(DPlatChunkHw::New(cached, physical, 0x30000, EMapAttrSupRw | EMapAttrCachedMax) == KErrNone);
    volatile TUint32* const words = reinterpret_cast<volatile TUint32*>(cached->LinearAddress());
    for (TInt i = 0; i < 0x30000 / 4; ++i) {
        words[i] = TUint32(i) * 7;
    }
    CHECK(words[0x2FFFC / 4] == 0x2FFFCu / 4 * 7);
    CHECK(Translate(cached->LinearAddress() + 0x21234, true) == physical + 0x21234);
    CHECK(cached->PhysicalAddress() == physical);
    cached->Close(nullptr);
    CHECK(Epoc::FreePhysicalRam(physical, 0x30000) == KErrNone);

    CHECK(DPlatChunkHw::New(device, 0x09010000, 0x1000, EMapAttrSupRo | EMapAttrFullyBlocking) == KErrNone);
    CHECK(*reinterpret_cast<volatile TUint32*>(device->LinearAddress() + 0xFE0) == 0x31);   // the clock's ID
    CHECK(Translate(device->LinearAddress(), false) == 0x09010000);
    CHECK(Translate(device->LinearAddress(), true) == 1);       // it is read-only
    device->Close(nullptr);
    NKern::ThreadLeaveCS();

    // The ROM: everybody may read it, nobody may write.
    CHECK(Translate(KRomLinearBase, false) != 1 && Translate(KRomLinearBase, true) == 1);
}

// --- The hardware --------------------------------------------------------------------
// The clock's alarm: a device's interrupt, with a number above the core's own 32.
constexpr TInt kClockInterrupt = 32 + 2;
volatile TUint32* const clockRegisters = reinterpret_cast<volatile TUint32*>(KPrimaryIOBase + KChunkSize + 0x10000);
volatile TInt alarms;

void Alarm(TAny*) {
    ++alarms;
    clockRegisters[0x1C / 4] = 1;               // RTCICR: that was all
}

void TestHardware() {
    CHECK(Interrupt::Bind(kClockInterrupt, &Alarm, nullptr) == KErrNone);
    CHECK(Interrupt::Bind(kClockInterrupt, &Alarm, nullptr) == KErrInUse);
    CHECK(Interrupt::Bind(1000, &Alarm, nullptr) == KErrArgument);
    CHECK(Interrupt::Enable(kClockInterrupt) == KErrNone);
    clockRegisters[0x04 / 4] = clockRegisters[0] + 1;           // RTCMR: in a second
    clockRegisters[0x10 / 4] = 1;                               // RTCIMSC: tell the core
    for (TInt i = 0; i < 300 && !alarms; ++i) {
        NKern::Sleep(10);
    }
    CHECK(alarms == 1);
    clockRegisters[0x10 / 4] = 0;
    CHECK(Interrupt::Unbind(kClockInterrupt) == KErrNone);
    CHECK(Interrupt::Enable(kClockInterrupt) == KErrGeneral);

    TMemoryInfoV1Buf memory;
    CHECK(Kern::HalFunction(EHalGroupKernel, EKernelHalMemoryInfo, &memory, nullptr) == KErrNone);
    CHECK(memory().iTotalRamInBytes > 120 << 20 && memory().iTotalRamInBytes < 128 << 20);  // without the ROM
    CHECK(memory().iFreeRamInBytes > 100 << 20 && memory().iFreeRamInBytes < 128 << 20);
    TVariantInfoV01Buf variant;
    CHECK(Kern::HalFunction(EHalGroupVariant, EVariantHalVariantInfo, &variant, nullptr) == KErrNone);
    CHECK(variant().iProcessorClockInKHz > 0);
    TMachineInfoV1Buf unknown;
    CHECK(Kern::HalFunction(99, 0, &unknown, nullptr) == KErrNotSupported);
}

void AllTests() {
    TestThreads();
    TestExceptions();
    TestTime();
    TestDescriptors();
    TestHeap();
    TestChunk();
    TestPhysical();
    TestHardware();
}

TInt TestThread(TAny*) {
    NKern::Sleep(20);                           // let the start-up finish
    char number = 0;
    if (virt::FwCfgRead("opt/noon/crash", &number, 1) == 1) {
        Crash(number - '0');
        Kern::Printf("No crash");
    } else {
        AllTests();
        Kern::Printf("Kernel test: %d checks, %d failed", checks, failures);
    }
    virt::PowerOff();
}

}  // namespace

void Check(bool ok, const char* what, int line) {
    ++checks;
    if (!ok) {
        ++failures;
        Kern::Printf("FAIL line %d: %s", line, what);
    }
}

DThread* StartThread(const TDesC8& name, TThreadFunction function, TAny* argument, TInt priority) {
    SThreadCreateInfo info;
    info.iType = EThreadSupervisor;
    info.iFunction = function;
    info.iPtr = argument;
    info.iSupervisorStack = nullptr;
    info.iSupervisorStackSize = 0;
    info.iInitialThreadPriority = priority;
    info.iName.Set(name);
    info.iTotalSize = sizeof(info);
    if (Kern::ThreadCreate(info) != KErrNone) {
        return nullptr;
    }
    DThread* const thread = static_cast<DThread*>(info.iHandle);
    thread->Open();
    Kern::ThreadResume(*thread);
    return thread;
}

bool WaitUntilDead(DThread* thread) {
    for (TInt i = 0; i < 100 && thread->iWaitLink.iSpare1 != DThread::EDead; ++i) {
        NKern::Sleep(10);
    }
    return thread->iWaitLink.iSpare1 == DThread::EDead;
}

TInt KernelModuleEntry(TInt reason) {
    if (reason == KModuleEntryReasonExtensionInit0) {
        return KErrNone;
    }
    return reason == KModuleEntryReasonExtensionInit1 && StartThread(_L8("test"), &TestThread, nullptr, 8)
               ? KErrNone : KErrArgument;
}
