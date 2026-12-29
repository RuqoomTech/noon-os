// What the files of the self-test share.
#pragma once

#include <aarch64.h>

// Counts a check, and prints it if it failed.
void Check(bool ok, const char* what, int line);
#define CHECK(condition) Check((condition), #condition, __LINE__)

TUint64 Daif();                                 // the interrupt masks

// registers.S
extern "C" TUint64 MixRegisters(TUint64 rounds);
extern "C" void RudeInterrupt();
constexpr TUint64 kRounds = 5000;

// Waits until the tick count has gone up by this much, but not for more than a second.
bool WaitForTicks(unsigned ticks);

// Works with every register until this many ticks have passed, or a second. Returns false if
// one of them changed. expected is MixRegisters(kRounds), found without interrupts.
bool WorkDuringTicks(unsigned ticks, TUint64 expected);

// mapping.cpp
void TestMapping();

// threads.cpp. Starts the scheduler, which stays on.
void TestThreads();
