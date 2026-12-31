// The keyboard: QEMU's virtio-keyboard. Without one there are no keys, and nothing else changes.
//
// It follows Symbian's template, bsptemplate/asspandvariant/template_variant/specific/
// keyboard_interrupt.cpp. It turns QEMU's numbers of keys into Symbian's; ekdata.dll says which
// letter that is.

#include <e32keys.h>
#include <kern_priv.h>
#include <platform.h>

#include "virtioinput.h"

namespace {

// By the number of the key in Linux, which virtio uses: include/uapi/linux/input-event-codes.h.
const TUint8 kKeys[] = {
    // 0
    EStdKeyNull, EStdKeyEscape, '1', '2', '3', '4', '5', '6', '7', '8',
    // 10
    '9', '0', EStdKeyMinus, EStdKeyEquals, EStdKeyBackspace, EStdKeyTab, 'Q', 'W', 'E', 'R',
    // 20
    'T', 'Y', 'U', 'I', 'O', 'P', EStdKeySquareBracketLeft, EStdKeySquareBracketRight, EStdKeyEnter, EStdKeyLeftCtrl,
    // 30
    'A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L', EStdKeySemiColon,
    // 40: the key left of 1 is Symbian's "XXX", which has ` and ~
    EStdKeySingleQuote, EStdKeyXXX, EStdKeyLeftShift, EStdKeyBackSlash, 'Z', 'X', 'C', 'V', 'B', 'N',
    // 50
    'M', EStdKeyComma, EStdKeyFullStop, EStdKeyForwardSlash, EStdKeyRightShift, EStdKeyNkpAsterisk, EStdKeyLeftAlt,
    EStdKeySpace, EStdKeyCapsLock, EStdKeyF1,
    // 60
    EStdKeyF2, EStdKeyF3, EStdKeyF4, EStdKeyF5, EStdKeyF6, EStdKeyF7, EStdKeyF8, EStdKeyF9, EStdKeyF10, EStdKeyNumLock,
    // 70
    EStdKeyScrollLock, EStdKeyNkp7, EStdKeyNkp8, EStdKeyNkp9, EStdKeyNkpMinus, EStdKeyNkp4, EStdKeyNkp5, EStdKeyNkp6,
    EStdKeyNkpPlus, EStdKeyNkp1,
    // 80
    EStdKeyNkp2, EStdKeyNkp3, EStdKeyNkp0, EStdKeyNkpFullStop, EStdKeyNull, EStdKeyNull, EStdKeyHash, EStdKeyF11,
    EStdKeyF12, EStdKeyNull,
    // 90
    EStdKeyNull, EStdKeyNull, EStdKeyNull, EStdKeyNull, EStdKeyNull, EStdKeyNull, EStdKeyNkpEnter, EStdKeyRightCtrl,
    EStdKeyNkpForwardSlash, EStdKeyPrintScreen,
    // 100
    EStdKeyRightAlt, EStdKeyNull, EStdKeyHome, EStdKeyUpArrow, EStdKeyPageUp, EStdKeyLeftArrow, EStdKeyRightArrow,
    EStdKeyEnd, EStdKeyDownArrow, EStdKeyPageDown,
    // 110
    EStdKeyInsert, EStdKeyDelete, EStdKeyNull, EStdKeyNull, EStdKeyDecVolume, EStdKeyIncVolume, EStdKeyOff, EStdKeyNull,
    EStdKeyNull, EStdKeyPause,
    // 120: the Windows key is Symbian's "function", as on Psion's machines
    EStdKeyNull, EStdKeyNull, EStdKeyNull, EStdKeyNull, EStdKeyNull, EStdKeyLeftFunc, EStdKeyRightFunc, EStdKeyMenu,
};
static_assert(sizeof(kKeys) == 128);

virt::VirtioInput* theKeyboard;
TBool theKeyboardIsOn = ETrue;

void Handle(TAny*, const virt::InputEvent& event) {
    // A key that is held is no news: Symbian repeats it itself.
    if (!theKeyboardIsOn || event.type != virt::kEventKey || event.value > 1 || event.code >= sizeof(kKeys) ||
        kKeys[event.code] == EStdKeyNull) {
        return;
    }
    TRawEvent raw;
    raw.Set(event.value ? TRawEvent::EKeyDown : TRawEvent::EKeyUp, kKeys[event.code], 0);
    Kern::AddEvent(raw);
}

TInt HalFunction(TAny*, TInt function, TAny* a1, TAny*) {
    switch (function) {
    case EKeyboardHalKeyboardInfo: {
        TPckgBuf<TKeyboardInfoV01> info;
        info().iKeyboardType = EKeyboard_Full;
        info().iDeviceKeys = 0;
        info().iAppsKeys = 0;
        Kern::InfoCopy(*static_cast<TDes8*>(a1), info);
        return KErrNone;
    }
    case EKeyboardHalSetKeyboardState:
        if (!Kern::CurrentThreadHasCapability(ECapabilityPowerMgmt,
                                              __PLATSEC_DIAGNOSTIC_STRING("Checked by the keyboard's HAL function"))) {
            return KErrPermissionDenied;
        }
        theKeyboardIsOn = a1 != nullptr;
        return KErrNone;
    case EKeyboardHalKeyboardState:
        kumemput32(a1, &theKeyboardIsOn, sizeof(theKeyboardIsOn));
        return KErrNone;
    default:
        return KErrNotSupported;
    }
}

TInt StartKeyboard() {
    theKeyboard = new virt::VirtioInput;
    if (!theKeyboard) {
        return KErrNoMemory;
    }
    TInt r = theKeyboard->Find(EFalse);
    if (r == KErrNotFound) {
        return KErrNone;
    }
    if (r == KErrNone) {
        r = Kern::AddHalEntry(EHalGroupKeyboard, &HalFunction, nullptr);
    }
    if (r == KErrNone) {
        r = theKeyboard->Start(Kern::DfcQue0(), &Handle, nullptr);
    }
    return r;
}

}  // namespace

DECLARE_STANDARD_EXTENSION() {
    NKern::ThreadEnterCS();
    const TInt r = StartKeyboard();
    NKern::ThreadLeaveCS();
    return r;
}
