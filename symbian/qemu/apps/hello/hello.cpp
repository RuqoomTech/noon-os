// The smallest app that uses Symbian's app framework: one view with a text, an English line and an
// Arabic one, set by Symbian's text layout. A touch moves a dot and says where it was. It has no
// title and no softkeys: those are Avkon's (stage D).

#include <apgwgnam.h>
#include <biditext.h>
#include <coeaui.h>
#include <coecntrl.h>
#include <coemain.h>
#include <coeview.h>
#include <e32debug.h>
#include <frmtlay.h>
#include <frmtview.h>
#include <hello.rsg>
#include <txtfmlyr.h>
#include <txtrich.h>
#include <w32std.h>

#include "hello.rh"

namespace {

const TUid kUidHello = {TInt32(KUidHelloValue)};
const TUid kUidView = {1};
const TInt kMargin = 40;
const TInt kTextHeight = 600;
const TInt kFontHeight = 360;                   // in twips, 1440 to an inch

_LIT(kResourceFile, "z:\\resource\\apps\\hello.rsc");
_LIT(kLatinFont, "Noto Sans");
_LIT(kArabicFont, "Noto Naskh Arabic UI");
_LIT(kArabic, "\x0623\x0648\x0644 \x062A\x0637\x0628\x064A\x0642 \x0639\x0644\x0649 \x0646\x0648\x0646");

/** The app's only view. It fills the screen. */
class HelloView : public CCoeControl, public MCoeView {
public:
    void ConstructL();
    ~HelloView() override;
    TVwsViewId ViewId() const override { return TVwsViewId(kUidHello, kUidView); }

private:
    // CCoeControl
    void Draw(const TRect& area) const override;
    void HandlePointerEventL(const TPointerEvent& event) override;
    // MCoeView
    void ViewActivatedL(const TVwsViewId& previous, TUid messageId, const TDesC8& message) override;
    void ViewDeactivated() override { MakeVisible(EFalse); }

    void AddParagraphL(const TDesC& words, const TDesC& font);

    CParaFormatLayer* paragraphs = nullptr;
    CCharFormatLayer* characters = nullptr;
    CRichText* text = nullptr;
    CTextLayout* layout = nullptr;
    CTextView* view = nullptr;
    TPoint touched;
};

void HelloView::ConstructL() {
    CreateWindowL();
    SetExtentToWholeScreen();

    paragraphs = CParaFormatLayer::NewL();
    TCharFormatMask mask;
    mask.SetAttrib(EAttFontHeight);
    characters = CCharFormatLayer::NewL(TCharFormat(kLatinFont, kFontHeight), mask);
    text = CRichText::NewL(paragraphs, characters);

    HBufC* const greeting = iCoeEnv->AllocReadResourceLC(R_HELLO_TEXT);
    AddParagraphL(*greeting, kLatinFont);
    CleanupStack::PopAndDestroy(greeting);
    AddParagraphL(kArabic, kArabicFont);

    const TRect area(TPoint(kMargin, kMargin), TSize(Size().iWidth - 2 * kMargin, kTextHeight));
    layout = CTextLayout::NewL(text, area.Width());
    view = CTextView::NewL(layout, area, iCoeEnv->ScreenDevice(), iCoeEnv->ScreenDevice(), &Window(),
                           &iCoeEnv->RootWin(), &iCoeEnv->WsSession());
    view->FormatTextL();
    MakeVisible(EFalse);                        // until the view server activates the view
    ActivateL();
}

HelloView::~HelloView() {
    delete view;
    delete layout;
    delete text;
    delete characters;
    delete paragraphs;
}

void HelloView::AddParagraphL(const TDesC& words, const TDesC& font) {
    if (text->LdDocumentLength() > 0) {
        text->InsertL(text->LdDocumentLength(), CEditableText::EParagraphDelimiter);
    }
    const TInt position = text->LdDocumentLength();
    text->InsertL(position, words);
    TCharFormatMask mask;
    mask.SetAttrib(EAttFontTypeface);
    text->ApplyCharFormatL(TCharFormat(font, kFontHeight), mask, position, words.Length());
}

void HelloView::Draw(const TRect& area) const {
    CWindowGc& gc = SystemGc();
    gc.SetBrushStyle(CGraphicsContext::ESolidBrush);
    gc.SetBrushColor(KRgbWhite);
    gc.SetPenStyle(CGraphicsContext::ENullPen);
    gc.DrawRect(Rect());
    if (touched != TPoint()) {
        gc.SetBrushColor(TRgb(0x00, 0x80, 0x40));
        gc.DrawEllipse(TRect(touched - TPoint(30, 30), TSize(60, 60)));
    }
    TRAP_IGNORE(view->DrawL(area, gc));
}

void HelloView::HandlePointerEventL(const TPointerEvent& event) {
    if (event.iType == TPointerEvent::EButton1Down) {
        RDebug::Printf("Hello: touch at %d, %d", event.iPosition.iX, event.iPosition.iY);
        touched = event.iPosition;
        DrawNow();
    }
}

void HelloView::ViewActivatedL(const TVwsViewId&, TUid, const TDesC8&) {
    MakeVisible(ETrue);
    DrawNow();
    iCoeEnv->WsSession().Finish();              // until the window server has drawn it
    RDebug::Printf("Hello: on the screen");
}

class HelloUi : public CCoeAppUi {
public:
    void ConstructL() {
        CCoeAppUi::ConstructL();
        texts = iCoeEnv->AddResourceFileL(kResourceFile);
        view = new (ELeave) HelloView;
        view->ConstructL();
        RegisterViewL(*view);
        AddToStackL(*view, view);
        ActivateViewL(view->ViewId());
    }

    ~HelloUi() override {
        if (view) {
            RemoveFromStack(view);
            DeregisterView(*view);
        }
        delete view;
        if (texts) {
            iCoeEnv->DeleteResourceFile(texts);
        }
    }

private:
    TKeyResponse HandleKeyEventL(const TKeyEvent& key, TEventCode type) override {
        if (type == EEventKey && key.iCode == EKeyEscape) {
            CActiveScheduler::Stop();           // ends CCoeEnv::ExecuteD()
            return EKeyWasConsumed;
        }
        return EKeyWasNotConsumed;
    }

    HelloView* view = nullptr;
    TInt texts = 0;
};

void StartL(CCoeEnv& env) {
    env.ConstructL();
    CApaWindowGroupName* const name = CApaWindowGroupName::NewLC(env.WsSession());
    name->SetAppUid(kUidHello);
    name->SetCaptionL(_L("Hello"));
    User::LeaveIfError(name->SetWindowGroupName(env.RootWin()));
    CleanupStack::PopAndDestroy(name);
    auto* const ui = new (ELeave) HelloUi;
    env.SetAppUi(ui);                           // the environment deletes it
    ui->ConstructL();
}

}  // namespace

TInt E32Main() {
    auto* const env = new CCoeEnv;
    if (!env) {
        return KErrNoMemory;
    }
    TRAPD(r, StartL(*env));
    if (r != KErrNone) {
        RDebug::Printf("Hello: cannot start, %d", r);
        env->DestroyEnvironment();
        return r;
    }
    env->ExecuteD();
    return KErrNone;
}
