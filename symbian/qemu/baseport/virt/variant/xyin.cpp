// The pointer: QEMU's virtio-tablet, used as a touch screen. Only a press of the left button is a
// touch, and positions count while it lasts.
//
// Symbian has code for touch screens, kernel/eka/drivers/xyin/d_xyin.cpp. It smooths the samples of
// a real panel, which is not needed here: QEMU's positions are exact.

#include <kern_priv.h>
#include <platform.h>

#include "screen.h"
#include "virtioinput.h"

namespace {

// Linux, include/uapi/linux/input-event-codes.h.
constexpr TUint16 kAxisX = 0;
constexpr TUint16 kAxisY = 1;
constexpr TUint16 kButtonLeft = 0x110;
constexpr TUint16 kButtonTouch = 0x14A;

class Pointer {
public:
    TInt Start();
    static void Handle(TAny* self, const virt::InputEvent& event) { static_cast<Pointer*>(self)->Handle(event); }
    static TInt HalFunction(TAny* self, TInt function, TAny* a1, TAny* a2);

private:
    void Handle(const virt::InputEvent& event);

    virt::VirtioInput input_;
    TBool on_ = ETrue;
    TInt height_ = virt::ScreenHeight();
    TPoint largest_{};
    TPoint position_{};                           // on the screen
    TPoint said_{};                               // what Symbian knows
    TBool pressed_ = EFalse;
    TBool saidPressed_ = EFalse;
};

TInt Pointer::Start() {
    TInt r = input_.Find(ETrue);
    if (r == KErrNotFound) {
        return KErrNone;
    }
    if (r == KErrNone) {
        largest_ = {Max(input_.Maximum(kAxisX), 1), Max(input_.Maximum(kAxisY), 1)};
        r = Kern::AddHalEntry(EHalGroupDigitiser, &HalFunction, this);
    }
    if (r == KErrNone) {
        r = input_.Start(Kern::DfcQue0(), &Handle, this);
    }
    return r;
}

void Pointer::Handle(const virt::InputEvent& event) {
    if (event.type == virt::kEventPosition) {
        const TInt64 value = event.value;
        if (event.code == kAxisX) {
            position_.iX = static_cast<TInt>(value * (virt::kScreenWidth - 1) / largest_.iX);
        } else if (event.code == kAxisY) {
            position_.iY = static_cast<TInt>(value * (height_ - 1) / largest_.iY);
        }
    } else if (event.type == virt::kEventKey && (event.code == kButtonLeft || event.code == kButtonTouch)) {
        pressed_ = event.value != 0;
    } else if (event.type == virt::kEventEnd && on_) {
        TRawEvent raw;
        if (pressed_ != saidPressed_) {
            raw.Set(pressed_ ? TRawEvent::EButton1Down : TRawEvent::EButton1Up, position_.iX, position_.iY);
        } else if (pressed_ && (position_.iX != said_.iX || position_.iY != said_.iY)) {
            raw.Set(TRawEvent::EPointerMove, position_.iX, position_.iY);
        } else {
            return;
        }
        saidPressed_ = pressed_;
        said_ = position_;
        Kern::AddEvent(raw);
    }
}

TInt Pointer::HalFunction(TAny* self, TInt function, TAny* a1, TAny* a2) {
    static TInt orientation = 0;                // HALData::EDigitiserOrientation_default; only remembered
    Pointer& pointer = *static_cast<Pointer*>(self);
    const auto allowed = [](TCapability capability) {
        return Kern::CurrentThreadHasCapability(capability, __PLATSEC_DIAGNOSTIC_STRING("Checked by the pointer's HAL function"));
    };
    switch (function) {
    case EDigitiserHalXYInfo: {
        TPckgBuf<TDigitiserInfoV01> info;
        info().iOffsetToDisplay = TPoint{0, 0};
        info().iDigitiserSize = TSize{virt::kScreenWidth, pointer.height_};
        Kern::InfoCopy(*static_cast<TDes8*>(a1), info);
        return KErrNone;
    }
    case EDigitiserHalSetXYState:
        if (!allowed(ECapabilityPowerMgmt)) {
            return KErrPermissionDenied;
        }
        pointer.on_ = a1 != nullptr;
        return KErrNone;
    case EDigitiserHalXYState:
        kumemput32(a1, &pointer.on_, sizeof(pointer.on_));
        return KErrNone;
    case EDigitiserOrientation:                 // a2: set it, or tell it
        if (!a2) {
            kumemput32(a1, &orientation, sizeof(orientation));
            return KErrNone;
        }
        if (!allowed(ECapabilityWriteDeviceData)) {
            return KErrPermissionDenied;
        }
        orientation = static_cast<TInt>(reinterpret_cast<T_IntPtr>(a1));
        return KErrNone;
    default:
        return KErrNotSupported;
    }
}

}  // namespace

DECLARE_STANDARD_EXTENSION() {
    NKern::ThreadEnterCS();
    auto* const pointer = new Pointer;
    const TInt r = pointer ? pointer->Start() : KErrNoMemory;
    NKern::ThreadLeaveCS();
    return r;
}
