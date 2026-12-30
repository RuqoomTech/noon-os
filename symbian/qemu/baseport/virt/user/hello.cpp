#include "calls.h"

extern "C" void UserMain(TInt, TAny*) {
    PrintLine("Hello from user mode");
    for (;;) {                                  // the first process may never end: the kernel stops if it does
        Exec::WaitForAnyRequest();
    }
}
