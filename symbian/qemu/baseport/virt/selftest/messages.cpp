// Checks of message arguments (task 3.5): what a program packs into TIpcArgs must come out of
// RMessage2 in the server, and a wrong message handle must not be accepted.
//
// It compiles kernel/sipc.cpp itself. Most of that file needs parts of the kernel that do not
// build yet, so the linker leaves out what no test reaches (selftest.mmp). The few functions
// that the rest calls stand in for the kernel's.

#include "check.h"
#include "kernpriv.h"

#define __MEMMODEL_H__                          // needs task 3.11; sipc.cpp uses none of it
#define __K32EXEC_H__                           // execs.h needs the system call list: task 3.9
class ExecHandler {
public:
    static TInt ServerCreateWithOptions(const TDesC8*, TInt, TInt, TInt);
    static TInt ServerCreate(const TDesC8*, TInt);
    static TInt SessionCreate(const TDesC&, TInt, const TSecurityPolicy*, TInt);
    static TInt SessionCreateFromHandle(TInt, TInt, const TSecurityPolicy*, TInt);
    static void SetSessionPtr(RMessageK*, const TAny*);
    static void TransferSession(RMessageK*, TInt);
    static void ServerReceive(DServer*, TRequestStatus&, TAny*);
    static void ServerCancel(DServer*);
    static TInt SessionSend(TInt, TInt, TAny*, TRequestStatus*);
    static TInt SessionSendSync(TInt, TInt, TAny*, TRequestStatus*);
    static void MessageComplete(RMessageK*, TInt);
    static TInt SessionShare(TInt&, TInt);
    static void MessageConstructFromPtr(RMessageK*, TAny*);
    static TInt MessageGetDesLength(RMessageK*, TInt);
    static TInt MessageGetDesMaxLength(RMessageK*, TInt);
    static const TRequestStatus* MessageClientStatus(RMessageK*);
    static TInt MessageIpcCopy(RMessageK*, TInt, SIpcCopyInfo&, TInt);
    static TInt MessageClient(DThread*, TOwnerType);
    static TInt MessageSetProcessPriority(DThread*, TProcessPriority);
    static TInt ProcessSetPriority(DProcess*, TProcessPriority);
    static void MessageKill(TInt, TExitType, TInt, const TDesC*);
    static TInt MessageOpenObject(RMessageK*, TObjectType, TInt, TOwnerType);
    static void MessageCompleteWithHandle(RMessageK*, TInt);

    // For the test. The kernel's classes let ExecHandler see their private parts.
    static void Read(RMessageK& message, const TIpcArgs& args) {
        // As SessionSend does with the five values that the system call copies.
        message.iMsgArgs.ReadDesHeaders(reinterpret_cast<const T_IntPtr*>(&args));
    }
    static void Written(RMessageK& message, TInt i) { message.iMsgArgs.SetDesWritten(i); }
    static void Complete(RMessageK& message) {
        RMessageK::CallbackFunc(&message, EUserModeCallbackRun);
    }
};

static DThread* current;
#undef TheCurrentThread
#define TheCurrentThread current

#pragma clang diagnostic push                   // Symbian's code, but not its pointer casts
#pragma clang diagnostic ignored "-Wextra"
#pragma clang diagnostic ignored "-Wunused-but-set-variable"
#include "../../../../kernelhwsrv/kernel/eka/kernel/sipc.cpp"
#pragma clang diagnostic pop

// --- What stands in for the kernel ---------------------------------------------------
static int panics, completed;
static const TAny* unreadable;                  // a descriptor at this address is bad

K::SMsgInfo K::MsgInfo;

// The client's descriptors have a program's addresses, whose top half is not the kernel's.
// One that lost its top half is not found.
constexpr TUintPtr kProgram = 0x1200000000, kTopHalf = 0xFFFFFFFF00000000;

static TAny* InProgram(const TAny* here) {
    return reinterpret_cast<TAny*>((reinterpret_cast<TUintPtr>(here) & ~kTopHalf) | kProgram);
}

static TUint32* FromProgram(const TAny* address) {
    const TUintPtr value = reinterpret_cast<TUintPtr>(address);
    return (value & kTopHalf) == kProgram ? reinterpret_cast<TUint32*>(value | kTopHalf) : nullptr;
}

TAny* Kern::SafeRead(const TAny* from, TAny* to, TInt size) {
    memcpy(to, from, size);
    return nullptr;
}

TAny* K::USafeWrite(TAny* to, const TAny* from, TInt size) {
    TUint32* const here = FromProgram(to);
    if (!here) {
        return to;
    }
    memcpy(here, from, size);
    return nullptr;
}

extern "C" void kumemput32(TAny* to, const TAny* from, TInt size) {
    memcpy(to, from, size);
}

TInt K::USafeReadAndParseDesHeader(TAny* address, TDesHeader& header) {
    const TUint32* const words = FromProgram(address);
    if (address == unreadable || !words) {
        return KErrBadDescriptor;
    }
    header.Set(words[0], reinterpret_cast<TLinAddr>(words + 2), static_cast<TInt>(words[1]));
    return KErrNone;
}

void K::PanicCurrentThread(TInt reason) {
    ::Check(reason == EBadMessageHandle, "the panic is for a bad handle", __LINE__);
    ++panics;
}

void TClientRequest::CallbackFunc(TAny*, TUserModeCallbackReason) {
    ++completed;
}

// One thread, so this need not be atomic.
extern "C" TUint8 __e32_atomic_add_ord8(volatile TAny* address, TUint8 value) {
    volatile TUint8& byte = *static_cast<volatile TUint8*>(address);
    const TUint8 old = byte;
    byte = static_cast<TUint8>(old + value);
    return old;
}

// sipc.cpp refers to these where it frees a message, which no test does.
[[noreturn]] static void NotHere(TInt line) {
    heap::Stop("messages.cpp has no such function", line);
}
void K::Fault(K::TFault) { NotHere(__LINE__); }
void K::PanicKernExec(TInt) { NotHere(__LINE__); }
DThread* K::ThreadEnterCS() { NotHere(__LINE__); }
DThread* K::ThreadLeaveCS() { NotHere(__LINE__); }
void Kern::Printf(const char*, ...) { NotHere(__LINE__); }
TInt DObject::AsyncClose() { NotHere(__LINE__); }
void M::DestroyVirtualPinObject(TVirtualPinObject*&) { NotHere(__LINE__); }
void TClientRequest::Reset() { NotHere(__LINE__); }
TClientRequest::TState TClientRequest::State() { NotHere(__LINE__); }

namespace {

// --- The layout, which both sides of the system call must agree on -------------------
static_assert(sizeof(TIpcArgs) == 5 * sizeof(T_IntPtr));
static_assert(_FOFF(TIpcArgs, iFlags) == 4 * sizeof(T_IntPtr));
static_assert(RMessageK::KMessageSize == 256 && sizeof(RMessageK) > 128);

struct Layout : RMessage2 {                     // sees the protected parts
    static constexpr bool Same() {
        return sizeof(RMessage2) == 64 && sizeof(RMessageU2) == 56 &&
               _FOFF(Layout, iFunction) == _FOFF(RMessageU2, iFunction) &&
               _FOFF(Layout, iArgs) == _FOFF(RMessageU2, iArgs) &&
               _FOFF(Layout, iSessionPtr) == _FOFF(RMessageU2, iSessionPtr);
    }
};
static_assert(Layout::Same());
// No gap, where the program would see what was on the kernel's stack.
static_assert(sizeof(RMessageU2) == 2 * sizeof(TInt) + 6 * sizeof(T_IntPtr));

// --- One client, one server, eight messages ------------------------------------------
constexpr int kMessages = 8;
constexpr TInt kSize = RMessageK::KMessageSize;
alignas(kSize) TUint8 pool[kMessages][kSize];
alignas(DThread) TUint8 thread[sizeof(DThread)];
alignas(DSession) TUint8 session[sizeof(DSession)];
RMessageK& message = *reinterpret_cast<RMessageK*>(pool[3]);
DProcess* const kServer = reinterpret_cast<DProcess*>(0x00000034C8123450);
TAny* const kCookie = reinterpret_cast<TAny*>(0x123456789ABCDEF0);

TAny* Address(TUintPtr value) {
    return reinterpret_cast<TAny*>(value);
}

TInt LowHalf(const TAny* pointer) {
    return static_cast<TInt>(reinterpret_cast<TUintPtr>(pointer));
}

// What the server gets.
RMessage2 Receive() {
    struct { TUint64 words[9]; } buffer;
    memset(&buffer, 0xEE, sizeof(buffer));
    NKern::LockSystem();
    ExecHandler::MessageConstructFromPtr(&message, &buffer);     // unlocks
    CHECK(buffer.words[5] == 0);                                // the spare word
    CHECK(buffer.words[7] == 0xEEEEEEEEEEEEEEEE);               // not the kernel's to write
    return *reinterpret_cast<RMessage2*>(&buffer);
}

RMessage2 Send(const TIpcArgs& args) {
    ExecHandler::Read(message, args);
    return Receive();
}

void TestNumbersAndPointers() {
    TAny* const high = Address(0xFFFFFFFF80001234);
    TAny* const whole = Address(0x0123456789ABCDEF);
    const RMessage2 first = Send(TIpcArgs(-5, high, whole, 0x7FFFFFFF));
    CHECK(first.Handle() == LowHalf(&message) && first.Function() == 7);
    CHECK(first.Session() == kCookie);
    CHECK(first.Int0() == -5 && first.Int3() == 0x7FFFFFFF);
    CHECK(first.Ptr1() == high && first.Int1() == LowHalf(high));
    CHECK(first.Ptr2() == whole && first.Int2() == LowHalf(whole));

    // In the other places.
    const RMessage2 second = Send(TIpcArgs(whole, 0x80000000U, ETrue, high));
    CHECK(second.Ptr0() == whole && second.Ptr3() == high);
    CHECK(static_cast<TUint>(second.Int1()) == 0x80000000 && second.Int2() == 1);
    for (int i = 0; i < KMaxMessageArguments; ++i) {
        CHECK(message.ArgType(i) == TIpcArgs::EUnspecified);
    }

    // One at a time.
    TIpcArgs args;
    args.Set(0, high);
    args.Set(1, whole);
    args.Set(2, -1);
    args.Set(3, whole);
    const RMessage2 third = Send(args);
    CHECK(third.Ptr0() == high && third.Ptr1() == whole);
    CHECK(third.Int2() == -1 && third.Ptr3() == whole);

    // Those left out change nothing for the others.
    const RMessage2 fourth = Send(TIpcArgs(TIpcArgs::ENothing, whole, TIpcArgs::ENothing));
    CHECK(fourth.Ptr1() == whole);

    message.iFunction = RMessage2::EDisConnect;                 // has no arguments
    const RMessage2 last = Receive();
    CHECK(last.Function() == RMessage2::EDisConnect && last.Session() == kCookie);
    CHECK(!last.Ptr0() && !last.Ptr1() && !last.Ptr2() && !last.Ptr3());
    message.iFunction = 7;
}

void TestDescriptors() {
    // A type and length, a maximum length, then the text. Where the text is, is not checked:
    // TDesHeader still keeps 32 bits of that address (task 3.12).
    static TUint32 raw[3][4] = {{TUint32(EBuf) << 28 | 3, 8}, {TUint32(EBuf) << 28 | 5, 8}, {0, 0}};
    CHECK((reinterpret_cast<TUintPtr>(raw) | ~kTopHalf) == ~TUintPtr(0));
    const TDesC8* const constant = static_cast<const TDesC8*>(InProgram(raw[0]));
    TDes8* const writable = static_cast<TDes8*>(InProgram(raw[1]));
    const TDesC8* const bad = static_cast<const TDesC8*>(InProgram(raw[2]));
    RHandleBase handle;
    handle.SetHandle(0x40010002);
    unreadable = bad;

    TIpcArgs set;                                               // both ways to fill it
    set.Set(0, handle);
    set.Set(1, constant);
    set.Set(2, writable);
    set.Set(3, bad);
    const TIpcArgs made(handle, constant, writable, bad);
    const TIpcArgs* const both[] = {&set, &made};
    for (const TIpcArgs* args : both) {
        const RMessage2 received = Send(*args);
        CHECK(received.Int0() == handle.Handle() && message.Arg(0) == handle.Handle());
        CHECK(received.Ptr1() == constant && message.Ptr(1) == constant);
        CHECK(received.Ptr2() == writable && message.Ptr(2) == writable);
        CHECK(received.Ptr3() == bad);
        CHECK(message.ArgType(0) == TIpcArgs::EHandle);
        CHECK(message.ArgType(1) == TIpcArgs::EDesC8 && message.DesLength(1) == 3);
        CHECK(message.ArgType(2) == TIpcArgs::EDes8 && message.DesLength(2) == 5);
        CHECK(message.DesMaxLength(2) == 8);
        CHECK(message.ArgType(3) == TIpcArgs::EUnspecified && !message.IsDescriptor(3));
    }

    // The server wrote to one. Its new length goes back to the client's own descriptor.
    message.Descriptor(2).SetTypeAndLength(TUint32(EBuf) << 28 | 6);
    ExecHandler::Written(message, 2);
    message.iAccessCount = 2;                                   // so that it is not freed
    NKern::LockSystem();
    message.SetCompleting();
    NKern::UnlockSystem();
    ExecHandler::Complete(message);
    CHECK(completed == 1 && message.iAccessCount == 1);
    CHECK(raw[1][0] == (TUint32(EBuf) << 28 | 6) && raw[1][1] == 8);
    CHECK(raw[0][0] == (TUint32(EBuf) << 28 | 3));
}

// Who gets a message for this handle?
bool Accepted(TInt handle) {
    return RMessageK::MessageK(handle, current) == &message;
}

bool Refused(TInt handle) {
    return RMessageK::MessageK(handle, current) == nullptr;
}

void TestMessageHandles() {
    const TInt handle = LowHalf(&message);
    NKern::LockSystem();
    message.SetFree();
    CHECK(message.IsFree() && Refused(handle));
    message.SetInitialising();
    CHECK(message.IsInitialising() && Refused(handle));
    SDblQue queue;
    message.SetDelivered(queue);
    CHECK(message.IsDelivered() && !message.IsAccepted() && Refused(handle));
    message.SetAccepted(kServer);
    CHECK(message.IsAccepted() && !message.IsDelivered() && !message.IsFree());
    CHECK(Accepted(handle));

    // Once it is completed, or free again, the old mark of the process does not count.
    message.SetCompleting();
    CHECK(Refused(handle));
    message.SetFree();
    CHECK(Refused(handle));
    message.SetAccepted(kServer);
    CHECK(Accepted(handle));

    // Inside a message, where the client's own data could look like an accepted message.
    RMessageK& forged = *reinterpret_cast<RMessageK*>(pool[4] + 64);
    forged.SetAccepted(kServer);
    CHECK(Refused(LowHalf(&forged)));

    // Not a message: beside this one, one that is free, and outside the pool.
    CHECK(Refused(handle + 4) && Refused(handle + 128) && Refused(handle - 1));
    CHECK(Refused(handle + kSize) && Refused(handle - kSize));
    CHECK(Refused(handle + (kMessages - 3) * kSize) && Refused(handle - 4 * kSize));
    CHECK(Refused(0) && Refused(-1) && Refused(handle ^ TInt(0x80000000)));

    // Another process, even one whose address has the same low half.
    current->iOwningProcess = reinterpret_cast<DProcess*>(0x00000034C8123460);
    CHECK(Refused(handle));
    current->iOwningProcess = reinterpret_cast<DProcess*>(0x00000001C8123450);
    CHECK(Refused(handle));
    current->iOwningProcess = kServer;
    CHECK(Accepted(handle));

    // The last block of the pool, and one that would end outside it.
    RMessageK& last = *reinterpret_cast<RMessageK*>(pool[kMessages - 1]);
    last.SetAccepted(kServer);
    CHECK(RMessageK::MessageK(LowHalf(&last), current) == &last);
    K::MsgInfo.iMaxSize -= kSize;
    CHECK(Refused(LowHalf(&last)));
    K::MsgInfo.iMaxSize += kSize;

    // A system call panics the thread if the handle is bad, or the message a disconnection.
    CHECK(RMessageK::MessageK(handle) == &message && panics == 0);
    RMessageK::MessageK(handle + kSize);
    CHECK(panics == 1);
    message.iFunction = RMessage2::EDisConnect;
    RMessageK::MessageK(handle);
    CHECK(panics == 2);
    message.iFunction = 7;
    NKern::UnlockSystem();
}

}  // namespace

void TestMessages() {
    current = reinterpret_cast<DThread*>(thread);
    current->iOwningProcess = kServer;
    K::MsgInfo.iBase = pool[0];
    K::MsgInfo.iMaxSize = sizeof(pool);
    message.iSession = reinterpret_cast<DSession*>(session);
    message.iSession->iSessionCookie = kCookie;
    message.iFunction = 7;
    TestNumbersAndPointers();
    TestDescriptors();
    TestMessageHandles();
}
