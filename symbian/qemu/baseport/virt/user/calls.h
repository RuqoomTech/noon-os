// System calls for programs without euser.dll. Include it in one file of each.
#pragma once

#define __GEN_USER_EXEC_CODE__
#include <e32cmn.h>
#include <e32cmn_private.h>
#include <e32hal.h>
#include <e32std.h>
#include <e32std_private.h>
#include <e32svr.h>
#include <u32std.h>
#include <u32exec.h>

// Like TPtrC8 and TPtr8, whose functions are in euser.dll.
struct Text {
    TInt length;                                // with the type in the top four bits
    const char* text;
};
struct Space {
    TInt length;
    TInt max;
    char* text;
};

inline void PrintLine(const char* text) {
    TInt length = 0;
    while (text[length]) {
        ++length;
    }
    Text descriptor = {EPtrC << KShiftDesType | length, text};
    Exec::DebugPrint(&descriptor, 0);
}

[[noreturn]] inline void Exit(TInt reason) {
    Exec::ProcessKill(KCurrentProcessHandle, EExitKill, reason, nullptr);
    __builtin_trap();
}
