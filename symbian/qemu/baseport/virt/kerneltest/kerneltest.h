// What the files of the kernel test share.
#pragma once

#include <aarch64.h>
#include <assp.h>
#include <kern_priv.h>
#include <platform.h>

// Counts a check, and prints it if it failed.
void Check(bool ok, const char* what, int line);
#define CHECK(condition) Check((condition), #condition, __LINE__)

// Starts a supervisor thread. The caller must close it: it stays readable after it has ended.
DThread* StartThread(const TDesC8& name, TThreadFunction function, TAny* argument, TInt priority);
bool WaitUntilDead(DThread* thread);            // false if that takes more than a second

// crash.cpp: a crash that the whole kernel must report. Returns if there is no such number.
void Crash(TInt number);
