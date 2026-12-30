// Programs in user mode, system calls and address spaces (tasks 3.29 to 3.34 and 3.38). The
// other half is ../user/usertest.cpp, the secondary file of the ROM.

#include "kerneltest.h"

#include <e32kpan.h>
#include <e32rom.h>

namespace {

// The program's code. All its processes share it. The first one makes it, and it stays: only the
// loader has a way to let go of it.
TAny* code;

// Starts usertest.exe. The caller must close its first thread.
DThread* Start(char what) {
    TProcessCreateInfo info;
    const auto* entry = reinterpret_cast<const TRomEntry*>(Epoc::RomHeader().iSecondaryFile);
    Epoc::RomProcessInfo(info, *reinterpret_cast<const TRomImageHeader*>(entry->iAddressLin));
    info.iHandle = code;
    info.iFileName = _L8("z:\\sys\\bin\\usertest.exe");
    info.iRootNameOffset = 11;
    info.iRootNameLength = 12;
    info.iExtOffset = 19;

    NKern::ThreadEnterCS();
    HBuf* command = HBuf::New(TPtrC8(reinterpret_cast<const TUint8*>(&what), 1));
    DProcess* process = nullptr;
    const TInt r = Kern::ProcessCreate(process, info, command, nullptr);
    CHECK(r == KErrNone);
    if (r != KErrNone) {
        NKern::ThreadLeaveCS();
        return nullptr;
    }
    code = info.iHandle;
    CHECK(process->Loaded(info) == KErrNone);
    DThread* const thread = process->FirstThread();         // the process closes itself
    thread->Open();
    NKern::LockSystem();
    process->Resume();                          // it may be gone after this
    NKern::UnlockSystem();
    NKern::ThreadLeaveCS();
    return thread;
}

void Finish(char what, DThread* thread, TExitType type, TInt reason) {
    if (!thread) {
        return;
    }
    const bool dead = WaitUntilDead(thread);
    const bool right = dead && thread->iExitType == type && thread->iExitReason == reason;
    CHECK(right);
    if (!right) {
        Kern::Printf("Program %c: exit type %d, reason %d", what, thread->iExitType, thread->iExitReason);
    }
    if (type == EExitPanic) {
        CHECK(thread->iExitCategory == _L8("KERN-EXEC"));
    }
    NKern::ThreadEnterCS();
    thread->Close(nullptr);
    NKern::ThreadLeaveCS();
}

void Two(char one, char other) {
    const TUint before = NKern::TickCount();
    const TInt priority = NKern::CurrentThread()->iPriority;
    NKern::ThreadSetPriority(NKern::CurrentThread(), 40);   // or the first would run before the second exists
    DThread* const first = Start(one);
    DThread* const second = Start(other);
    NKern::ThreadSetPriority(NKern::CurrentThread(), priority);
    Finish(one, first, EExitKill, KErrNone);
    Finish(other, second, EExitKill, KErrNone);
    CHECK(Near(NKern::TickCount() - before, 200, 100));     // they took turns: 400 is one after the other
}

void One(char what, TExitType type, TInt reason) {
    Finish(what, Start(what), type, reason);
}

}  // namespace

void TestProcesses() {
    One('w', EExitKill, KErrNone);
    const TInt before = Kern::FreeRamInBytes();
    Two('r', 's');
    Two('m', 'n');
    for (char crash = 'A'; crash <= 'P'; ++crash) {
        const TInt reason = crash == 'M' || crash == 'N' ? EInvalidSystemCall : crash == 'O' ? EBadHandle : ECausedException;
        One(crash, EExitPanic, reason);
    }
    NKern::Sleep(100);
    CHECK(Kern::FreeRamInBytes() == before);
}
