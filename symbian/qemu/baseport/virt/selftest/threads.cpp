// Checks of threads and of the scheduler.
//
// The program itself is the initial thread. It has the lowest priority, so a thread that it
// starts runs at once, and the program goes on when all of them wait or have finished.

#define __INCLUDE_NTHREADBASE_DEFINES__         // iNState, i_ThrdAttr
#include "check.h"
#include "tick.h"
#include "timer.h"

extern char __stack_base[], __stack_top[];      // from virt.ld
extern "C" void __StartThread();

// registers.S. NKern::FSWait, with a value made from seed in every register that must
// survive it. Returns 0 if all did.
extern "C" TUint64 WaitKeepingRegisters(NFastSemaphore* semaphore, TUint64 seed);

namespace {

constexpr TInt kSlots = 3;                      // the last one is for the DFC thread
constexpr TInt kThreadStack = 4096;
alignas(16) TUint8 stacks[kSlots][kThreadStack];
alignas(NThread) char storage[kSlots][sizeof(NThread)];
TUint64 expectedMix;

NThread* Slot(int slot) {
    return reinterpret_cast<NThread*>(storage[slot]);
}

TAny* Number(TUintPtr number) {                 // as a thread's parameter
    return reinterpret_cast<TAny*>(number);
}

// --- Starting threads and waiting for them -------------------------------------------
volatile unsigned exits;
NThread* volatile lastExited;

TDfc* ThreadExit(NThread* exited) {
    exits = exits + 1;
    lastExited = exited;
    return nullptr;
}

const SNThreadHandlers handlers = {ThreadExit, NTHREAD_DEFAULT_STATE_HANDLER,
                                   NTHREAD_DEFAULT_EXCEPTION_HANDLER,
                                   NTHREAD_DEFAULT_TIMEOUT_HANDLER};

SNThreadCreateInfo ThreadInfo(int slot, NThreadFunction function, TInt priority) {
    SNThreadCreateInfo info = {};
    info.iFunction = function;
    info.iStackBase = stacks[slot];
    info.iStackSize = kThreadStack;
    info.iPriority = priority;
    info.iHandlers = &handlers;
    return info;
}

// Creates a thread, which then waits for NKern::ThreadResume.
NThread* Create(int slot, NThreadFunction function, TInt priority, TAny* parameter = nullptr,
                TInt timeslice = 0, TUint32 attributes = 0) {
    SNThreadCreateInfo info = ThreadInfo(slot, function, priority);
    info.iParameterBlock = static_cast<const TUint32*>(parameter);
    info.iTimeslice = timeslice;
    info.iAttributes = attributes;
    CHECK(NKern::ThreadCreate(Slot(slot), info) == KErrNone);
    return Slot(slot);
}

// Waits until this many threads have finished since exits was 0, or for two seconds.
bool WaitForExits(unsigned count) {
    const TUint64 end = virt::TimerCount() + 2 * virt::TimerFrequency();
    while (exits < count && virt::TimerCount() < end) {
    }
    return exits == count;
}

// Runs one thread until it finishes.
bool Run(NThread* next) {
    exits = 0;
    NKern::ThreadResume(next);
    return WaitForExits(1);
}

// Makes two threads ready before either can run.
void ResumeBoth(NThread* first, NThread* second) {
    NKern::Lock();
    NKern::ThreadResume(first);
    NKern::ThreadResume(second);
    NKern::Unlock();
}

// --- The order in which things happen ------------------------------------------------
char sequence[16];
volatile unsigned length;

void Log(char step) {
    if (length < sizeof(sequence)) {
        sequence[length] = step;
        length = length + 1;
    }
}

// Was this the order? Starts a new one.
bool Order(const char* steps) {
    unsigned i = 0;
    while (i < length && steps[i] == sequence[i]) {
        ++i;
    }
    const bool same = i == length && steps[i] == 0;
    length = 0;
    return same;
}

// --- The first stack frame -----------------------------------------------------------
struct {                                        // what the thread saw
    unsigned runs;
    TAny* parameter;
    TUintPtr stack;
    bool interruptsOn, unlocked, registersKept;
} thread;

void FrameThread(TAny* parameter) {
    ++thread.runs;
    thread.parameter = parameter;
    thread.stack = reinterpret_cast<TUintPtr>(__builtin_frame_address(0));
    thread.interruptsOn = (Daif() & 0xC0) == 0;
    thread.unlocked = TheScheduler.iKernCSLocked == 0;
    thread.registersKept = WorkDuringTicks(5, expectedMix);
}

void TestThreadArguments(NThread* next) {
    const auto create = [next](TInt stackSize, TInt blockSize, TInt priority) {
        static const TUint32 block[4] = {};
        SNThreadCreateInfo info = ThreadInfo(0, FrameThread, 10);
        info.iStackSize = stackSize;
        info.iParameterBlock = block;
        info.iParameterBlockSize = blockSize;
        info.iPriority = priority;
        return next->Create(info, EFalse);
    };
    CHECK(create(0x400, 0, 1) == KErrNone);
    CHECK(create(0x3FF, 0, 1) == KErrArgument);
    CHECK(create(KMinTInt, 0, 1) == KErrArgument);
    CHECK(create(0x410, 16, 63) == KErrNone);
    CHECK(create(0x40F, 16, 63) == KErrArgument);       // the block takes the room
    CHECK(create(kThreadStack, 12, 1) == KErrArgument); // not a multiple of 8
    CHECK(create(kThreadStack, -8, 1) == KErrArgument);
    CHECK(create(kThreadStack, 0, 0) == KErrArgument);  // only for the initial thread
    CHECK(create(kThreadStack, 0, 64) == KErrArgument);
    SNThreadCreateInfo info = ThreadInfo(0, FrameThread, 10);
    info.iStackBase = nullptr;
    CHECK(next->Create(info, EFalse) == KErrArgument);
}

void TestFrame() {
    NThread* const next = Slot(0);
    TestThreadArguments(next);

    // With a parameter block, and a stack whose end is not aligned.
    alignas(8) const TUint32 block[4] = {11, 22, 33, 44};
    for (TUint8& byte : stacks[0]) {
        byte = 0xCC;
    }
    SNThreadCreateInfo info = ThreadInfo(0, FrameThread, 10);
    info.iStackSize = kThreadStack - 8;
    info.iParameterBlock = block;
    info.iParameterBlockSize = sizeof(block);
    NThreadBase* const current = TheScheduler.iCurrentThread;
    CHECK(next->Create(info, EFalse) == KErrNone);
    CHECK(TheScheduler.iCurrentThread == current);
    CHECK(next->iSuspendCount == -1);           // it waits for NKern::ThreadResume

    const TLinAddr top = reinterpret_cast<TLinAddr>(stacks[0]) + kThreadStack;
    const TLinAddr blockCopy = top - 32;        // 8 + 16 bytes, and 8 more to align it
    const auto* const frame = reinterpret_cast<const SThreadStack*>(next->iSavedSP);
    CHECK(next->iSavedSP == blockCopy - sizeof(SThreadStack));
    CHECK(frame->iX[0] == reinterpret_cast<TUint64>(&FrameThread));
    CHECK(frame->iX[1] == blockCopy);
    CHECK(frame->iLr == reinterpret_cast<TUint64>(&__StartThread));
    CHECK(frame->iSpEl0 == 0 && frame->iTpidrEl0 == 0 && frame->iFp == 0);
    for (unsigned i = 2; i < 10; ++i) {
        CHECK(frame->iX[i] == 0);
    }
    for (unsigned i = 0; i < 4; ++i) {
        CHECK(reinterpret_cast<const TUint32*>(blockCopy)[i] == block[i]);
    }
    CHECK(stacks[0][kThreadStack - 8] == 0xCC);       // outside the stack it was given
    CHECK(reinterpret_cast<const TUint8*>(frame)[-1] == 0xCC);

    // It runs, returns, and so exits.
    const TLinAddr firstSp = next->iSavedSP;
    CHECK(Run(next));
    CHECK(thread.runs == 1);
    CHECK(reinterpret_cast<TLinAddr>(thread.parameter) == blockCopy);
    CHECK(thread.stack < firstSp + sizeof(SThreadStack));
    CHECK(thread.stack > reinterpret_cast<TUintPtr>(stacks[0]));
    CHECK(thread.interruptsOn);
    CHECK(thread.unlocked);
    CHECK(thread.registersKept);
    CHECK(lastExited == next);

    thread = {};
    // Without a block the parameter itself arrives, all 64 bits of it.
    const auto parameter = static_cast<TUintPtr>(0x1122334455667788);
    info = ThreadInfo(0, FrameThread, 10);
    info.iParameterBlock = reinterpret_cast<const TUint32*>(parameter);
    CHECK(next->Create(info, EFalse) == KErrNone);
    CHECK(next->iSavedSP == top - sizeof(SThreadStack));
    CHECK(Run(next));
    CHECK(thread.runs == 1);
    CHECK(reinterpret_cast<TUintPtr>(thread.parameter) == parameter);
}

// --- Two threads pass a semaphore back and forth -------------------------------------
constexpr unsigned kPasses = 2000;
NFastSemaphore semaphores[2];
volatile unsigned turn;
bool inOrder, registersKept[2];

void PassThread(TAny* parameter) {
    const auto me = reinterpret_cast<TUintPtr>(parameter);
    for (unsigned pass = 0; pass < kPasses; ++pass) {
        const TUint64 changed = WaitKeepingRegisters(&semaphores[me], (me + 1) << 32 | pass);
        registersKept[me] = registersKept[me] && changed == 0;
        inOrder = inOrder && turn == pass * 2 + me;
        turn = turn + 1;
        NKern::FSSignal(&semaphores[1 - me]);
    }
}

void TestSemaphore(TInt priority0, TInt priority1) {
    exits = turn = 0;
    inOrder = registersKept[0] = registersKept[1] = true;
    for (int i = 0; i < 2; ++i) {
        NThread* const next = Create(i, PassThread, i ? priority1 : priority0, Number(i));
        semaphores[i].Reset();
        NKern::FSSetOwner(&semaphores[i], next);
        NKern::ThreadResume(next);
        CHECK(next->iNState == NThread::EWaitFastSemaphore);
    }
    NKern::FSSignal(&semaphores[0]);
    CHECK(WaitForExits(2));
    CHECK(turn == 2 * kPasses);
    CHECK(inOrder);
    CHECK(registersKept[0]);
    CHECK(registersKept[1]);
}

// --- The timer takes turns between two threads ---------------------------------------
volatile TUintPtr running;
volatile unsigned turns;
constexpr unsigned kTurns = 20;
TUint64 workTime;                               // so that nobody works for ever

void WorkThread(TAny* parameter) {              // never waits
    const auto me = reinterpret_cast<TUintPtr>(parameter);
    const TUint64 end = virt::TimerCount() + workTime;
    while (turns < kTurns && virt::TimerCount() < end) {
        if (running != me) {
            running = me;
            turns = turns + 1;
        }
        registersKept[me] = MixRegisters(kRounds) == expectedMix && registersKept[me];
    }
}

void TestTimeslice(TInt timeslice) {
    exits = turns = 0;
    running = 2;
    // Long enough for a busy PC, or a few ticks if there is nothing to wait for.
    workTime = virt::TimerFrequency() / (timeslice ? 1 : 100);
    registersKept[0] = registersKept[1] = true;
    const TUint expired = TheScheduler.iTimeSliceExpireCounter;
    ResumeBoth(Create(0, WorkThread, 10, Number(0), timeslice),
               Create(1, WorkThread, 10, Number(1), timeslice));
    CHECK(WaitForExits(2));
    CHECK(registersKept[0]);
    CHECK(registersKept[1]);
    if (timeslice) {
        CHECK(turns >= kTurns);
        CHECK(TheScheduler.iTimeSliceExpireCounter - expired >= kTurns - 1);
    } else {
        CHECK(turns == 2);                      // one after the other
        CHECK(TheScheduler.iTimeSliceExpireCounter == expired);
    }
}

// --- The DFC thread ------------------------------------------------------------------
// Symbian's timers finish their work there, so NKern::Sleep needs it.
TDfcQue dfcQueue;

void StartDfcThread() {
    NThread* const next = Create(2, TDfcQue::ThreadFunction, 27, &dfcQueue);
    dfcQueue.iThread = next;
    NKern::ThreadResume(next);
    CHECK(next->iNState == NThread::EWaitDfc);
    NTimerQ::Init3(&dfcQueue);
}

// --- An interrupt wakes a thread that is more important ------------------------------
constexpr unsigned kWakes = 10;
volatile unsigned wakes;
bool onTime;

void SleepThread(TAny*) {
    for (unsigned i = 0; i < kWakes; ++i) {
        const TUint32 before = NKern::TickCount();
        NKern::Sleep(2);
        onTime = NKern::TickCount() - before >= 2 && onTime;
        wakes = wakes + 1;
    }
}

void BusyThread(TAny*) {
    const TUint64 end = virt::TimerCount() + virt::TimerFrequency();
    while (wakes < kWakes && virt::TimerCount() < end) {
        registersKept[0] = MixRegisters(kRounds) == expectedMix && registersKept[0];
    }
    Log(wakes == kWakes ? 'y' : 'n');
}

void TestWakeUp() {
    exits = wakes = 0;
    onTime = registersKept[0] = true;
    ResumeBoth(Create(0, SleepThread, 20), Create(1, BusyThread, 10));
    CHECK(WaitForExits(2));
    CHECK(Order("y"));                          // it woke while the other was still busy
    CHECK(onTime);
    CHECK(registersKept[0]);
}

// --- Fast mutexes --------------------------------------------------------------------
NFastMutex mutex;

void MutexThread(TAny*) {
    Log('b');
    NKern::FMWait(&mutex);
    Log('d');
    NKern::FMSignal(&mutex);
    Log('e');
}

void LogThread(TAny* parameter) {
    Log(static_cast<char>(reinterpret_cast<TUintPtr>(parameter)));
}

void HoldThread(TAny*) {                        // keeps the mutex past its timeslice
    NKern::FMWait(&mutex);
    NKern::ThreadResume(Slot(1));               // of the same priority, so it must wait
    WaitForTicks(4);
    Log('a');
    NKern::FMSignal(&mutex);
    Log('c');
}

void TestMutex() {
    // The holder is the least important thread, but the first one waits for it. The second
    // must not come in between.
    exits = 0;
    NKern::FMWait(&mutex);
    Log('a');
    ResumeBoth(Create(0, MutexThread, 20), Create(1, LogThread, 10, Number('f')));
    Log('c');
    NKern::FMSignal(&mutex);
    Log('g');
    CHECK(Order("abcdefg"));
    CHECK(WaitForExits(2));
    CHECK(!mutex.iHoldingThread && !mutex.iWaiting);

    // A timeslice that ends inside the mutex counts when the mutex is free.
    exits = 0;
    Create(1, LogThread, 10, Number('b'), 1);
    NKern::ThreadResume(Create(0, HoldThread, 10, nullptr, 1));
    CHECK(WaitForExits(2));
    CHECK(Order("abc"));

    // A thread that may not run while someone holds the system lock.
    exits = 0;
    NKern::LockSystem();
    NKern::ThreadResume(Create(0, LogThread, 10, Number('b'), 0, KThreadAttImplicitSystemLock));
    Log('a');
    CHECK(TheScheduler.iLock.iWaiting);
    NKern::UnlockSystem();
    Log('c');
    CHECK(Order("abc"));
    CHECK(WaitForExits(1));

    // The same, but it already has another mutex: it goes on, and stops when it frees it.
    // Set by hand, because it takes three threads to get there.
    NThreadBase* const me = TheScheduler.iCurrentThread;
    NKern::FMWait(&mutex);
    NKern::Lock();
    me->i_ThrdAttr = KThreadAttImplicitSystemLock;
    TheScheduler.iLock.iHoldingThread = Slot(0);
    RescheduleNeeded();
    NKern::Unlock();
    CHECK(TheScheduler.iCurrentThread == me);
    CHECK(mutex.iWaiting);
    CHECK(!TheScheduler.iLock.iWaiting);
    TheScheduler.iLock.iHoldingThread = nullptr;
    me->i_ThrdAttr = 0;
    NKern::FMSignal(&mutex);
}

// --- Killing threads -----------------------------------------------------------------
void WaitThread(TAny*) {
    Log('a');
    NKern::FSWait(&semaphores[0]);
    Log('x');
}

void KillThread(TAny*) {
    Log('b');
    NKern::ThreadKill(Slot(0));
    Log('c');
}

void KilledHolderThread(TAny*) {
    NKern::FMWait(&mutex);
    Log('a');
    NKern::ThreadResume(Slot(1));
    Log('d');
    NKern::FMSignal(&mutex);
    Log('x');
}

void TestKill() {
    // Before it ran.
    exits = 0;
    NThread* const next = Create(0, LogThread, 10, Number('x'));
    NKern::ThreadKill(next);
    CHECK(WaitForExits(1));
    CHECK(lastExited == next);
    CHECK(next->iNState == NThread::EDead);
    CHECK(Order(""));

    // While it waits.
    exits = 0;
    Create(0, WaitThread, 10);
    semaphores[0].Reset();
    NKern::FSSetOwner(&semaphores[0], next);
    NKern::ThreadResume(next);
    NKern::ThreadKill(next);
    CHECK(WaitForExits(1));
    CHECK(Order("a"));
    CHECK(semaphores[0].iCount == 0);

    // While it holds a mutex: it may finish with that first.
    exits = 0;
    Create(1, KillThread, 20);
    NKern::ThreadResume(Create(0, KilledHolderThread, 10));
    CHECK(WaitForExits(2));
    CHECK(Order("abcd"));
    CHECK(!mutex.iHoldingThread);
}

// --- DFCs that run at once, and preemption points ------------------------------------
struct {
    unsigned runs;
    TInt context, locked;
} dfcSaw;

void DfcFunction(TAny* semaphore) {
    ++dfcSaw.runs;
    dfcSaw.context = NKern::CurrentContext();
    dfcSaw.locked = TheScheduler.iKernCSLocked;
    if (semaphore) {
        static_cast<NFastSemaphore*>(semaphore)->Signal();
    }
}

void DfcWaitThread(TAny*) {
    NKern::FSWait(&semaphores[0]);
    Log('b');
}

void TestDfc() {
    volatile TInt& locked = TheScheduler.iKernCSLocked;
    TDfc alone(DfcFunction, nullptr);
    TDfc waking(DfcFunction, &semaphores[0]);

    CHECK(NKern::CurrentContext() == NKern::EThread);
    NKern::Lock();
    alone.Add();
    CHECK(dfcSaw.runs == 0);
    NKern::Unlock();
    CHECK(dfcSaw.runs == 1);
    CHECK(dfcSaw.context == NKern::EIDFC);
    CHECK(dfcSaw.locked == 1);
    CHECK(locked == 0);
    CHECK((Daif() & 0xC0) == 0);

    // What Reschedule promises its callers, even if there was nothing to do.
    NKern::Lock();
    TScheduler::Reschedule();
    CHECK((Daif() & 0xC0) == 0xC0);
    CHECK(locked == 0);
    NKern::EnableAllInterrupts();

    // One that wakes a thread.
    exits = 0;
    Create(0, DfcWaitThread, 10);
    semaphores[0].Reset();
    NKern::FSSetOwner(&semaphores[0], Slot(0));
    NKern::ThreadResume(Slot(0));
    NKern::Lock();
    waking.Add();
    Log('a');
    NKern::Unlock();
    Log('c');
    CHECK(Order("abc"));
    CHECK(WaitForExits(1));

    exits = 0;
    NKern::Lock();
    NKern::ThreadResume(Create(0, LogThread, 10, Number('b')));
    Log('a');
    CHECK(NKern::PreemptionPoint());
    Log('c');
    CHECK(locked == 1);
    CHECK((Daif() & 0xC0) == 0);
    NKern::Unlock();
    CHECK(Order("abc"));
    CHECK(WaitForExits(1));
}

// --- An interrupt on top of another --------------------------------------------------
TDfc* volatile fromInterrupt;                   // the next interrupt adds this one
bool cameOnTop;
unsigned runsInside;

void AddingInterrupt() {
    BoardInterrupt();
    if (TDfc* const dfc = fromInterrupt) {
        fromInterrupt = nullptr;
        dfc->Add();
        NKern::EnableAllInterrupts();
        cameOnTop = WaitForTicks(2);
        NKern::DisableAllInterrupts();
        runsInside = dfcSaw.runs;
    }
}

// Only the end of the first interrupt may run the DFC, on the thread's stack.
void TestNestedInterrupt() {
    TDfc dfc(DfcFunction, nullptr);
    dfcSaw = {};
    AArch64::SetIrqHandler(reinterpret_cast<TLinAddr>(&AddingInterrupt));
    fromInterrupt = &dfc;
    CHECK(WaitForTicks(5));
    AArch64::SetIrqHandler(reinterpret_cast<TLinAddr>(&RudeInterrupt));
    CHECK(cameOnTop);
    CHECK(runsInside == 0);
    CHECK(dfcSaw.runs == 1);
    CHECK(dfcSaw.context == NKern::EIDFC);
    CHECK(dfcSaw.locked == 1);
}

// --- Idle ----------------------------------------------------------------------------
void TestIdle() {
    // It sleeps until an interrupt comes. Without sleeping it would return far more often.
    constexpr unsigned kTicks = 50;
    unsigned returns = 0;
    const TUint32 start = NKern::TickCount();
    const TUint64 end = virt::TimerCount() + virt::TimerFrequency();
    while (NKern::TickCount() - start < kTicks && virt::TimerCount() < end) {
        NKern::Idle();
        ++returns;
    }
    CHECK(NKern::TickCount() - start >= kTicks);
    CHECK(returns <= kTicks + 5);               // fewer if the PC is busy and ticks bunch up
    CHECK((Daif() & 0xC0) == 0);
    CHECK(TheScheduler.iKernCSLocked == 0);

    // DFCs that wait until there is nothing else to do.
    dfcSaw = {};
    TDfc idle(DfcFunction, nullptr, &dfcQueue, 1);
    const TUint32 generation = NKern::IdleGenerationCount();
    CHECK(idle.QueueOnIdle());
    CHECK(WaitForTicks(2));
    CHECK(dfcSaw.runs == 0);
    NKern::Idle();
    CHECK(WaitForTicks(2));
    CHECK(dfcSaw.runs == 1);
    CHECK(dfcSaw.context == NKern::EThread);
    CHECK(NKern::IdleGenerationCount() == generation + 1);
}

// --- Trace records of a switch and of an interrupt -----------------------------------
#ifdef BTRACE_CPU_USAGE                         // debug build only
constexpr TUint32 kSwitchHeader = BTRACE_HEADER_C(4, BTrace::ECpuUsage,
                                                  BTrace::ENewThreadContext);
TUint32 switchedTo[4];
unsigned switches;

TBool SwitchHandler(TUint32 header, TUint32, TUint32 context, TUint32, TUint32, T_UintPtr,
                    TUint32, TUint32) {
    if (header == kSwitchHeader && switches < 4) {
        switchedTo[switches++] = context;
    }
    return ETrue;
}

void TestSwitchTrace() {
    const BTrace::THandler oldHandler = TheScheduler.iBTraceHandler;
    TheScheduler.iBTraceHandler = SwitchHandler;
    TheScheduler.iCpuUsageFilter = 1;
    exits = 0;
    NKern::ThreadResume(Create(0, LogThread, 10, Number('a')));
    TheScheduler.iCpuUsageFilter = 0;
    TheScheduler.iBTraceHandler = oldHandler;
    CHECK(WaitForExits(1));
    CHECK(Order("a"));
    CHECK(switches == 2);
    CHECK(switchedTo[0] == BTRACE_WORD(Slot(0)));
    CHECK(switchedTo[1] == BTRACE_WORD(NKern::CurrentThread()));
}

unsigned irqStarts, irqEnds;
bool irqInOrder;

TBool InterruptHandler(TUint32 header, TUint32, TUint32, TUint32, TUint32, T_UintPtr, TUint32,
                       TUint32) {
    if (header == BTRACE_HEADER(4, BTrace::ECpuUsage, BTrace::EIrqStart)) {
        ++irqStarts;
    } else if (header == BTRACE_HEADER(4, BTrace::ECpuUsage, BTrace::EIrqEnd)) {
        ++irqEnds;
        irqInOrder = irqInOrder && irqEnds <= irqStarts;
    }
    return ETrue;
}

void SleepOnceThread(TAny*) {
    NKern::Sleep(1);
}

void TestInterruptTrace() {
    const BTrace::THandler oldHandler = TheScheduler.iBTraceHandler;
    TheScheduler.iBTraceHandler = InterruptHandler;
    irqStarts = irqEnds = 0;
    irqInOrder = true;
    TheScheduler.iCpuUsageFilter = 1;
    CHECK(WaitForTicks(5));
    TheScheduler.iCpuUsageFilter = 0;
    CHECK(irqStarts > 0);
    CHECK(irqEnds == irqStarts);
    CHECK(irqInOrder);

    // An interrupt that wakes a thread has no end record: the switch marks its end.
    irqStarts = irqEnds = exits = 0;
    TheScheduler.iCpuUsageFilter = 1;
    NKern::ThreadResume(Create(0, SleepOnceThread, 10));
    CHECK(WaitForExits(1));
    TheScheduler.iCpuUsageFilter = 0;
    TheScheduler.iBTraceHandler = oldHandler;
    CHECK(irqEnds < irqStarts);
}
#endif

}  // namespace

void TestThreads() {
    alignas(NThread) static char initialThread[sizeof(NThread)];
    const TInt interrupts = NKern::DisableAllInterrupts();
    expectedMix = MixRegisters(kRounds);
    NKern::RestoreInterrupts(interrupts);

    SNThreadCreateInfo info = {};
    info.iStackBase = __stack_base;
    info.iStackSize = static_cast<TInt>(__stack_top - __stack_base);
    NKern::Init(reinterpret_cast<NThread*>(initialThread), info);
    CHECK((Daif() & 0xC0) == 0);
    CHECK(TheScheduler.iKernCSLocked == 0);
    virt::TickStart();
    AArch64::SetIrqHandler(reinterpret_cast<TLinAddr>(&RudeInterrupt));

    TestFrame();
    TestSemaphore(10, 10);
    TestSemaphore(10, 20);
    TestTimeslice(1);
    TestTimeslice(0);
    StartDfcThread();
    TestWakeUp();
    TestMutex();
    TestKill();
    TestDfc();
    TestNestedInterrupt();
    TestIdle();
#ifdef BTRACE_CPU_USAGE
    TestSwitchTrace();
    TestInterruptTrace();
#endif
    CHECK(TheScheduler.iKernCSLocked == 0);
}
