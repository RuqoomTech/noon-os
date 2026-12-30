// What the files of the self-test share.
#pragma once

#ifdef __KERNEL_MODE__
#include <aarch64.h>
#else
#include <e32std.h>                             // text.cpp is user code
#endif

// Counts a check, and prints it if it failed.
void Check(bool ok, const char* what, int line);
#define CHECK(condition) Check((condition), #condition, __LINE__)

TUint64 Daif();                                 // the interrupt masks

// registers.S
extern "C" TUint64 MixRegisters(TUint64 rounds);
extern "C" void RudeInterrupt();
constexpr TUint64 kRounds = 5000;
// Calls the function. Returns false if it did not return but called GiveUp.
extern "C" bool Attempt(void (*function)(void*), void* argument);
extern "C" [[noreturn]] void GiveUp();

// Waits until the tick count has gone up by this much, but not for more than a second.
bool WaitForTicks(unsigned ticks);

// Works with every register until this many ticks have passed, or a second. Returns false if
// one of them changed. expected is MixRegisters(kRounds), found without interrupts.
bool WorkDuringTicks(unsigned ticks, TUint64 expected);

// mapping.cpp
void TestMapping();

// threads.cpp. Starts the scheduler, which stays on.
void TestThreads();

// arrays.cpp
void TestArrays();

// A small heap for the tests of other code. Unlike Symbian's, it notices at once when a cell is
// written past its end, and its release build can refuse memory too.
namespace heap {
void* Alloc(TInt size);                         // nullptr if there is no room. Not zeroed
void* ReAlloc(void* cell, TInt size);
void Free(void* cell);
TInt Length(const void* cell);                   // the size that was asked for
[[noreturn]] void Stop(const char* why, TInt number);
extern int cells;                               // how many are in use
extern TInt bytes;                              // and their total size
extern bool full;                               // set it to make every request fail
}  // namespace heap

// handles.cpp and messages.cpp. Both need the scheduler.
void TestHandles();
extern const void* lastMutex;                   // that the stand-in for Kern::MutexWait was given
void TestMessages();

// text.cpp and format.cpp: user code, so the floating-point registers must be on.
void TestText();
void TestFormat();

// kernelformat.cpp. It uses the text classes that text.mmp builds as user code.
void TestKernelFormat();

// kernelheap.cpp
void TestKernelHeap();
