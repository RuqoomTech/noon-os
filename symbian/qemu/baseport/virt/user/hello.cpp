// The first normal program: it starts at E32Main and uses euser.dll (task 3.40). It is the first
// process of the full kernel, until the file server takes that place.
#include <e32debug.h>
#include <e32hal.h>
#include <e32std.h>
#include <e32svr.h>

TInt E32Main() {
    RDebug::Print(_L("Hello from user mode"));

    const TFileName name = RProcess().FileName();
    TMemoryInfoV1Buf memory;
    UserHal::MemoryInfo(memory);
    RDebug::Print(_L("I am %S. %d of %d KB of memory are free"), &name,
                  memory().iFreeRamInBytes / 1024, memory().iTotalRamInBytes / 1024);

    TBuf<40> text;
    TTime now;
    now.HomeTime();
    TRAPD(error, now.FormatL(text, _L("%F%Y-%M-%D %H:%T:%S")));
    if (error == KErrNone) {
        RDebug::Print(_L("The time is %S"), &text);
    }

    // The kernel stops if the first process ends.
    User::WaitForAnyRequest();
    return KErrNone;
}
