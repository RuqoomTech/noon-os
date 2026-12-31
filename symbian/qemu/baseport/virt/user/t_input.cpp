// Says which keys and touches arrive, until the Escape key goes up: run.py input.

#include <e32debug.h>
#include <e32keys.h>
#include <e32svr.h>

TInt E32Main() {
    // The kernel gives keys and touches only to the window server, so this program is it for now.
    UserSvr::WsRegisterThread();
    UserSvr::CaptureEventHook();
    RDebug::Printf("Ready");
    for (;;) {
        TRawEventBuf buf;
        TRequestStatus status;
        UserSvr::RequestEvent(buf, status);
        User::WaitForRequest(status);
        const TRawEvent& event = buf();
        switch (event.Type()) {
        case TRawEvent::EKeyDown:
            RDebug::Printf("Key %d down", event.ScanCode());
            break;
        case TRawEvent::EKeyUp:
            RDebug::Printf("Key %d up", event.ScanCode());
            if (event.ScanCode() == EStdKeyEscape) {
                UserSvr::ReleaseEventHook();
                return KErrNone;
            }
            break;
        case TRawEvent::EButton1Down:
            RDebug::Printf("Touch at %d, %d", event.Pos().iX, event.Pos().iY);
            break;
        case TRawEvent::EButton1Up:
            RDebug::Printf("Up at %d, %d", event.Pos().iX, event.Pos().iY);
            break;
        case TRawEvent::EPointerMove:
            RDebug::Printf("Move to %d, %d", event.Pos().iX, event.Pos().iY);
            break;
        default:
            break;
        }
    }
}
