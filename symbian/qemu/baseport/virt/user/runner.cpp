// Runs one of the test programs, and says how it ended: run.py e32test. The file server starts it
// as the first program, estart.exe.

#include <e32base.h>
#include <e32debug.h>
#include <e32power.h>
#include <e32property.h>
#include <e32svr.h>

#include "options.h"

namespace {

void Run(const TDesC& program, const TDesC& commandLine) {
    TBuf8<virt::kOptionSize> name;
    name.Copy(program);
    RProcess process;
    TInt r = process.Create(program, commandLine);
    if (r != KErrNone) {
        RDebug::Printf("Program %S: it does not start (%d)", &name, r);
        return;
    }
    TRequestStatus status;
    process.Logon(status);
    const TUint32 start = User::NTickCount();
    process.Resume();
    User::WaitForRequest(status);
    const TInt ms = static_cast<TInt>(User::NTickCount() - start);  // one a millisecond
    const TExitType type = process.ExitType();
    TBuf8<KMaxExitCategoryName> category;
    category.Copy(process.ExitCategory());
    r = process.ExitReason();
    process.Close();
    if (type == EExitKill && r == KErrNone) {
        RDebug::Printf("Program %S: it ended well, %d ms", &name, ms);
    } else {
        RDebug::Printf("Program %S: %s %S %d", &name, type == EExitPanic ? "panic" : "it ended with", &category, r);
    }
}

}  // namespace

TInt E32Main() {
    UserSvr::LocalePropertiesSetDefaults();     // a start-up program does this (Symbian's estart.cpp)
    TBuf8<virt::kOptionSize> option;
    const TInt r = RProperty::Get(virt::kOptions, virt::EOptionTest, option);
    if (r == KErrNone) {
        TBuf<virt::kOptionSize> text;
        text.Copy(option);
        const TInt space = text.Locate(' ');
        Run(space < 0 ? TPtrC(text) : text.Left(space), space < 0 ? TPtrC() : text.Mid(space + 1));
    } else {
        RDebug::Printf("Nothing to run (%d)", r);
    }
    Power::EnableWakeupEvents(EPwOff);
    return Power::PowerDown();
}
