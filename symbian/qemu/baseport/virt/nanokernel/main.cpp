// The Phase 2 demo: two Symbian threads of the same priority take turns.
//
// First each one hands over to the other with a semaphore. Then neither ever gives way, and
// the timer has to take turns for them. At the end the core sleeps between two ticks.

#include <aarch64.h>

#include "serial.h"
#include "tick.h"
#include "timer.h"

namespace {

constexpr unsigned kTurns = 5;                  // of each thread, in each part
constexpr TInt kTimeslice = 20;                 // ticks of 1 ms
constexpr TInt kStackSize = 4096;

struct DemoThread {
    alignas(NThread) char thread[sizeof(NThread)];
    alignas(16) TUint8 stack[kStackSize];
    NFastSemaphore semaphore;
    volatile bool finished;

    NThread* Get() { return reinterpret_cast<NThread*>(thread); }
};
DemoThread threads[2];
volatile unsigned lastToPrint;                  // 0 or 1

void PrintThread(unsigned me) {
    virt::Print("  Thread ");
    virt::PrintNumber(me + 1);
}

void TakeTurnsBySemaphore(unsigned me) {
    for (unsigned turn = 0; turn < kTurns; ++turn) {
        NKern::FSWait(&threads[me].semaphore);
        PrintThread(me);
        virt::PrintChar('\n');
        NKern::FSSignal(&threads[1 - me].semaphore);
    }
}

void TakeTurnsByTimer(unsigned me) {
    for (unsigned turn = 0; turn < kTurns; ++turn) {
        // Keeps the core busy. The other thread runs only if an interrupt switches to it.
        while (lastToPrint == me) {
        }
        PrintThread(me);
        virt::Print(", ");
        virt::PrintNumber(NKern::TickCount());
        virt::Print(" ms\n");
        lastToPrint = me;
    }
}

void ThreadMain(TAny* parameter) {
    const auto me = static_cast<unsigned>(reinterpret_cast<TUintPtr>(parameter));
    TakeTurnsBySemaphore(me);
    if (me == 0) {
        NKern::FSWait(&threads[0].semaphore);   // until thread 2 has had its last turn
        virt::Print("By timer:\n");
        lastToPrint = 1;
    } else {
        lastToPrint = 1;                        // thread 1 begins again
        NKern::FSSignal(&threads[0].semaphore);
    }
    TakeTurnsByTimer(me);
    threads[me].finished = true;
}

void CreateThread(unsigned number) {
    DemoThread& next = threads[number];
    SNThreadCreateInfo info = {};
    info.iFunction = ThreadMain;
    info.iStackBase = next.stack;
    info.iStackSize = kStackSize;
    info.iPriority = 10;
    info.iTimeslice = kTimeslice;
    info.iParameterBlock = reinterpret_cast<const TUint32*>(static_cast<TUintPtr>(number));
    if (NKern::ThreadCreate(next.Get(), info) != KErrNone) {
        virt::Print("Could not create a thread\n");
        virt::PowerOff();
    }
    NKern::FSSetOwner(&next.semaphore, next.Get());
    NKern::ThreadResume(next.Get());            // it runs at once, and waits
}

// Sleeps for 100 ticks. If the core really sleeps, each tick wakes it once.
void ShowIdle() {
    constexpr unsigned kTicks = 100;
    unsigned wakes = 0;
    for (const TUint32 start = NKern::TickCount(); NKern::TickCount() - start < kTicks; ++wakes) {
        NKern::Idle();
    }
    virt::Print("Idle for ");
    virt::PrintNumber(kTicks);
    virt::Print(" ms, woken ");
    virt::PrintNumber(wakes);
    virt::Print(" times\n");
}

}  // namespace

extern "C" {

extern char __stack_base[], __stack_top[];      // from virt.ld

// The initial thread uses the stack that the machine started on. It is Symbian's null
// thread: it has the lowest priority, and sleeps when no other thread can run.
void KernelMain() {
    alignas(NThread) static char initialThread[sizeof(NThread)];

    NKern::Init0(nullptr);
    NTimerQ::Init1(virt::kTickMicroseconds);

    SNThreadCreateInfo info = {};
    info.iStackBase = __stack_base;
    info.iStackSize = static_cast<TInt>(__stack_top - __stack_base);
    NKern::Init(reinterpret_cast<NThread*>(initialThread), info);
    virt::TickStart();

    virt::Print("By semaphore:\n");
    CreateThread(0);
    CreateThread(1);
    NKern::FSSignal(&threads[0].semaphore);     // thread 1 begins
    while (!threads[0].finished || !threads[1].finished) {
        NKern::Idle();
    }
    ShowIdle();
    virt::Print("Done\n");
    virt::PowerOff();
}

}  // extern "C"
