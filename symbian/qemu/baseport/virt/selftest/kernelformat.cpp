// Checks of the kernel's own text formatting (task 3.6b): every letter that Kern::AppendFormat
// knows, and addresses with all their digits.
//
// It compiles kernel/sutils.cpp itself. Most of that file needs parts of the kernel that do not
// build yet, so the linker leaves out what no test reaches (selftest.mmp).

#include "check.h"
#include "kernpriv.h"
#include <e32panic.h>

#define __K32EXEC_H__                           // execs.h needs the system call list: task 3.9
class ExecHandler {
public:
    static void RequestSignal(TInt);
};

// Other files of the self-test stand in for some functions that sutils.cpp has too. Weak
// functions give way to theirs. Its other pointers in 32 bits are task 3.12.
extern "C" __attribute__((weak)) void NKFault(const char*, TInt);
__attribute__((weak)) TBool KDebugNum(TInt);
__attribute__((weak)) TInt KCrazySchedulerEnabled();
__attribute__((weak)) void Panic(TCdtPanic);
#pragma clang attribute push(__attribute__((weak)), apply_to = function(is_member))
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wextra"
#pragma clang diagnostic ignored "-Wall"
#pragma clang diagnostic ignored "-Wpointer-to-int-cast"
#pragma clang diagnostic ignored "-Wvoid-pointer-to-int-cast"
#pragma clang diagnostic ignored "-Wint-to-pointer-cast"
#pragma clang diagnostic ignored "-Wint-to-void-pointer-cast"
#pragma clang diagnostic ignored "-Wshorten-64-to-32"
#include "../../../../kernelhwsrv/kernel/eka/kernel/sutils.cpp"
#pragma clang diagnostic pop
#pragma clang attribute pop

// --- What stands in for the kernel ---------------------------------------------------
NFastMutex DObject::Lock;
NFastMutex TMessageQue::MsgLock;
NFastMutex TLogon::LogonLock;
TMiscNotifierMgr K::TheMiscNotifierMgr;
extern const SNThreadHandlers EpocThreadHandlers = {};

TMiscNotifierMgr::TMiscNotifierMgr() : iCompletionDfc(nullptr, nullptr, 0), iIdleDfc(nullptr, nullptr) {}

static const TAny* named;                       // the object whose name was asked for

void DObject::TraceAppendFullName(TDes8& name, TBool lock) {
    named = this;
    name.Append(lock ? _L8("full") : _L8("unlocked"));
}

void DObject::TraceAppendName(TDes8& name, TBool lock) {
    named = this;
    name.Append(lock ? _L8("short") : _L8("unlocked"));
}

void DCodeSeg::TraceAppendFullName(TDes& name) {
    named = this;
    name.Append(_L8("code"));
}

namespace {

bool Gives(const char* expected, const char* format, ...) {
    TBuf8<256> text;
    VA_LIST list;
    VA_START(list, format);
    Kern::AppendFormat(text, format, list);
    VA_END(list);
    TInt i = 0;
    while (i < text.Length() && expected[i] != 0 && text.Ptr()[i] == static_cast<TUint8>(expected[i])) {
        ++i;
    }
    return i == text.Length() && expected[i] == 0;
}

void TestValues() {
    CHECK(Gives("5 -7 4294967289 ff ff", "%d %d %u %x %X", 5, -7, -7, 255, 255));
    CHECK(Gives("    5|00005|000000ff|123", "%5d|%05d|%08x|%2d", 5, 5, 255, 123));
    constexpr Uint64 kBig = 0x8000000A00000001;
    CHECK(Gives("8000000a00000001 7 0000000000000007", "%lx %lX %016lx", kBig, 7ull, 7ull));
    CHECK(Gives("xyz", "%c%c%c", 'x', 'y', 'z'));
    CHECK(Gives("100% 5", "%d%% %d", 100, 5));
    const TPtrC8 text(_L8("abc"));
    CHECK(Gives("abc abc   abc", "%s %S %5S", "abc", &text, &text));
    CHECK(Gives("(null) long", "%S %ls", nullptr, "long"));
    // Six arguments fit in the registers, after the text and the format; here two are taken.
    CHECK(Gives("1 8000000a00000001 abc 4 5 6 7 8000000a00000001 abc 10",
                "%d %lx %S %d %d %d %d %lx %S %d", 1, kBig, &text, 4, 5, 6, 7, kBig, &text, 10));
}

TAny* At(TUint64 address) {
    return reinterpret_cast<TAny*>(address);
}

void TestAddresses() {
    CHECK(Gives("NULL NULL NULL NULL NULL NULL", "%M %m %T %O %o %C",
                nullptr, nullptr, nullptr, nullptr, nullptr, nullptr));
    CHECK(Gives("SysLock ObjLock MsgLock LogonLock MiscNtfMgrLock", "%M %M %M %M %M",
                &TheScheduler.iLock, &DObject::Lock, &TMessageQue::MsgLock, &TLogon::LogonLock,
                &K::TheMiscNotifierMgr.iLock));
    CHECK(Gives("0000123456789abc ffffff8012345678 5", "%M %M %d",
                At(0x123456789ABC), At(0xFFFFFF8012345678), 5));
    CHECK(Gives("0000123456789abc ffffff8012345678 5", "%m %m %d",
                At(0x123456789ABC), At(0xFFFFFF8012345678), 5));

    // Room for a thread, which only its handlers' address makes one of Symbian's.
    alignas(DThread) static TUint8 room[sizeof(DThread)];
    DThread* const thread = reinterpret_cast<DThread*>(room);
    thread->iNThread.iHandlers = &EpocThreadHandlers;
    CHECK(Gives("full 5", "%T %d", &thread->iNThread, 5) && named == thread);
    thread->iNThread.iHandlers = nullptr;
    char address[17] = {};
    for (TInt i = 0; i < 16; ++i) {
        address[i] = "0123456789abcdef"[reinterpret_cast<TUint64>(&thread->iNThread) >> (60 - 4 * i) & 15];
    }
    CHECK(Gives(address, "%T", &thread->iNThread));

    named = nullptr;
    CHECK(Gives("full 5", "%O %d", thread, 5) && named == thread);
    named = nullptr;
    CHECK(Gives("short 5", "%o %d", thread, 5) && named == thread);
    CHECK(Gives("code 5", "%C %d", At(0x123456789ABC), 5) && named == At(0x123456789ABC));
}

}  // namespace

void TestKernelFormat() {
    TestValues();
    TestAddresses();
}
