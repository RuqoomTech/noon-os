// Two programs with a window each, one window over the other: run.py window. That compares a
// picture taken by QEMU, and which program gets a key or a touch.

#include <e32base.h>
#include <e32debug.h>
#include <biditext.h>
#include <bitdev.h>
#include <bitstd.h>
#include <fbs.h>
#include <w32std.h>

namespace {

const TSize kPictureSize(64, 64);

/** A connection to the window server with one window, which gets keys and touches. */
class Window {
public:
    Window(const char* name, const TPoint& position, const TSize& size)
        : name(name), position(position), size(size) {}

    void OpenL() {
        User::LeaveIfError(session.Connect());
        screen = new (ELeave) CWsScreenDevice(session);
        User::LeaveIfError(screen->Construct());
        User::LeaveIfError(screen->CreateContext(gc));
        group = RWindowGroup(session);          // only now: they keep the session's buffer
        window = RWindow(session);
        User::LeaveIfError(group.Construct(1));
        User::LeaveIfError(window.Construct(group, 2));
        window.SetExtent(position, size);
        window.Activate();
    }

    void BeginL(const TRgb& background) {
        window.SetBackgroundColor(background);
        window.Invalidate();
        window.BeginRedraw();
        gc->Activate(window);
        gc->Clear();
    }

    void End() {
        gc->Deactivate();
        window.EndRedraw();
        session.Finish();                       // until the server has done all of it
    }

    void TextL(const TDesC& typeface, const TDesC& text, TInt y) {
        TFontSpec wanted(typeface, 48);
        wanted.iFontStyle.SetBitmapType(EAntiAliasedGlyphBitmap);
        CFont* font;
        User::LeaveIfError(screen->GetNearestFontToDesignHeightInPixels(font, wanted));
        gc->UseFont(font);
        auto* const line = TBidiText::NewL(text, 1);    // puts Arabic in the order to draw it
        line->WrapText(size.iWidth - 80, *font, nullptr);
        line->DrawText(*gc, TPoint(40, y));
        delete line;
        gc->DiscardFont();
        screen->ReleaseFont(font);
    }

    /** Says what arrives, until the escape key does. */
    void Listen() {
        for (;;) {
            TRequestStatus status;
            session.EventReady(&status);
            User::WaitForRequest(status);
            TWsEvent event;
            session.GetEvent(event);
            if (event.Type() == EEventKey) {
                RDebug::Printf("%s: key %d", name, event.Key()->iCode);
                if (event.Key()->iCode == EKeyEscape) {
                    return;
                }
            } else if (event.Type() == EEventPointer) {
                const TPointerEvent& pointer = *event.Pointer();
                RDebug::Printf("%s: %s at %d, %d", name, pointer.iType == TPointerEvent::EButton1Down ? "touch" : "up",
                               pointer.iPosition.iX, pointer.iPosition.iY);
            }
        }
    }

    const char* const name;
    const TPoint position;
    const TSize size;
    RWsSession session;
    CWsScreenDevice* screen = nullptr;
    CWindowGc* gc = nullptr;
    RWindowGroup group;
    RWindow window;
};

/** A picture that this program draws and the other one shows too: a square with a cross. */
CFbsBitmap* DrawPictureL() {
    auto* const bitmap = new (ELeave) CFbsBitmap;
    User::LeaveIfError(bitmap->Create(kPictureSize, EColor64K));
    CFbsBitmapDevice* const device = CFbsBitmapDevice::NewL(bitmap);
    CFbsBitGc* gc;
    User::LeaveIfError(device->CreateContext(gc));
    gc->SetBrushStyle(CGraphicsContext::ESolidBrush);
    gc->SetBrushColor(KRgbYellow);
    gc->Clear();
    gc->SetPenColor(KRgbBlack);
    gc->SetPenSize(TSize(5, 5));
    gc->DrawLine(TPoint(8, 8), TPoint(55, 55));
    gc->DrawLine(TPoint(55, 8), TPoint(8, 55));
    delete gc;
    delete device;
    return bitmap;
}

void ShowFrontL(TInt picture) {
    Window front("Front", TPoint(110, 420), TSize(500, 400));
    front.OpenL();
    auto* const bitmap = new (ELeave) CFbsBitmap;
    User::LeaveIfError(bitmap->Duplicate(picture));
    front.BeginL(TRgb(0xF0, 0xF0, 0xF0));
    front.TextL(_L("Noto Sans"), _L("In front"), 80);
    front.TextL(_L("Noto Naskh Arabic UI"), _L("\x0641\x064A \x0627\x0644\x0623\x0645\x0627\x0645"), 160);
    front.gc->BitBlt(TPoint(40, 240), bitmap);
    front.End();
    RProcess::Rendezvous(KErrNone);
    front.Listen();
}

void ShowBackL() {
    const TInt width = 720;
    Window back("Back", TPoint(0, 0), TSize(width, 1600));
    back.OpenL();
    const TSize size = back.screen->SizeInPixels();
    RDebug::Printf("Screen %d x %d, display mode %d", size.iWidth, size.iHeight, back.screen->DisplayMode());
    const CFbsBitmap* const bitmap = DrawPictureL();

    back.BeginL(TRgb(0x20, 0x40, 0x60));
    CWindowGc& gc = *back.gc;
    gc.SetPenStyle(CGraphicsContext::ENullPen);
    gc.SetBrushStyle(CGraphicsContext::ESolidBrush);
    gc.SetBrushColor(KRgbRed);
    gc.DrawRect(TRect(TPoint(40, 40), TSize(200, 100)));
    gc.SetBrushColor(KRgbGreen);
    gc.DrawRect(TRect(TPoint(260, 40), TSize(200, 100)));
    gc.SetBrushColor(KRgbBlue);
    gc.DrawEllipse(TRect(TPoint(480, 40), TSize(200, 100)));
    gc.SetBrushStyle(CGraphicsContext::ENullBrush);
    gc.SetPenStyle(CGraphicsContext::ESolidPen);
    gc.SetPenColor(KRgbWhite);
    back.TextL(_L("Noto Sans"), _L("Hello from Symbian"), 260);
    back.TextL(_L("Noto Naskh Arabic UI"), _L("\x0645\x0631\x062D\x0628\x064B\x0627 \x0645\x0646 \x0646\x0638\x0627\x0645 \x0646\x0648\x0646"), 360);
    gc.DrawLine(TPoint(0, 1000), TPoint(width, 400));      // the other window hides a part of it
    gc.BitBlt(TPoint(40, 1000), bitmap);
    back.End();

    TBuf<32> commandLine;
    commandLine.Num(bitmap->Handle());
    RProcess other;
    User::LeaveIfError(other.Create(_L("t_window.exe"), commandLine));
    TRequestStatus started, ended;
    other.Rendezvous(started);
    other.Logon(ended);
    other.Resume();
    User::WaitForRequest(started);
    User::LeaveIfError(started.Int());
    RDebug::Printf("Ready");
    back.Listen();
    back.session.Close();                       // its window goes, and the other one gets the keys
    RDebug::Printf("Back: gone");
    User::WaitForRequest(ended);
    other.Close();
}

}  // namespace

TInt E32Main() {
    TBuf<32> commandLine;
    User::CommandLine(commandLine);
    TInt picture = 0;
    const TBool isFront = TLex(commandLine).Val(picture) == KErrNone;
    CTrapCleanup* const cleanup = CTrapCleanup::New();
    TRAPD(r, isFront ? ShowFrontL(picture) : ShowBackL());
    delete cleanup;
    return r;
}
