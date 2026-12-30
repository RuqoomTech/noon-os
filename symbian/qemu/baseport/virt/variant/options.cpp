// Publishes the options of QEMU's command line as properties, for programs to read.

#include <kernel.h>
#include <sproperty.h>

#include "fwcfg.h"
#include "options.h"

namespace {

const char* const kNames[] = {"opt/noon/test"};         // in the order of virt::TOption

TInt Publish(TInt option) {
    TBuf8<virt::kOptionSize> text;
    const TInt length = virt::FwCfgRead(kNames[option], const_cast<TUint8*>(text.Ptr()), text.MaxLength());
    if (length <= 0) {
        return KErrNone;                        // a program finds no property
    }
    text.SetLength(Min(length, text.MaxLength()));

    static _LIT_SECURITY_POLICY_PASS(kEveryone);
    static _LIT_SECURITY_POLICY_FAIL(kNobody);
    RPropertyRef property;
    TInt r = property.Attach(virt::kOptions, option);
    if (r == KErrNone) {
        r = property.Define(RProperty::EText, kEveryone, kNobody, virt::kOptionSize);
    }
    if (r == KErrNone) {
        r = property.Set(text);
    }
    property.Close();
    return r;
}

}  // namespace

DECLARE_STANDARD_EXTENSION() {
    NKern::ThreadEnterCS();
    TInt r = KErrNone;
    for (TInt option = 0; option < static_cast<TInt>(sizeof(kNames) / sizeof(kNames[0])) && r == KErrNone; ++option) {
        r = Publish(option);
    }
    NKern::ThreadLeaveCS();
    return r;
}
