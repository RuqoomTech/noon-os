// The screen: QEMU's ramfb, one picture in memory. Without "-device ramfb" on QEMU's command line
// there is no screen, and programs that ask for one get "not supported".
//
// It follows Symbian's template, bsptemplate/asspandvariant/template_variant/specific/lcd.cpp.
// ramfb has no brightness, no contrast and no second, "secure" picture, so those are left out.
// Sources of the numbers for QEMU: docs/research/qemu-virt.md. ADR 0042.

#include <kern_priv.h>
#include <platform.h>
#include <videodriver.h>

#include "devicememory.h"
#include "fwcfg.h"
#include "screen.h"

namespace {

constexpr TInt kWidth = virt::kScreenWidth;
constexpr TInt kLineBytes = kWidth * 4;
// 270 pixels an inch, and 1440 twips an inch.
constexpr TInt kTwipsPerInch = 1440;
constexpr TInt kPixelsPerInch = 270;
constexpr TInt kColours = 1 << 24;
constexpr TInt kModes = 1;

const char kSettingsFile[] = "etc/ramfb";
constexpr TUint32 kFormatXrgb8888 = 0x34325258;     // "XR24": blue, green, red and a spare byte

struct __attribute__((packed)) Settings {           // every number has its highest byte first
    TUint64 address;                                // physical
    TUint32 format;
    TUint32 flags;
    TUint32 width;
    TUint32 height;
    TUint32 lineBytes;
};

TInt theHeight;
virt::DeviceMemory thePicture;
TBool theScreenIsOn = ETrue;                        // only remembered: ramfb cannot switch off

TInt Number(TAny* argument) {
    return static_cast<TInt>(reinterpret_cast<T_IntPtr>(argument));
}

TInt Give(TAny* to, TInt value) {
    kumemput32(to, &value, sizeof(value));
    return KErrNone;
}

template <class T>
TInt GiveInfo(TAny* to, const T& info) {
    const TPckgC<T> package(info);
    Kern::InfoCopy(*static_cast<TDes8*>(to), package);
    return KErrNone;
}

TVideoInfoV01 VideoInfo() {
    TVideoInfoV01 info;
    info.iSizeInPixels = TSize{kWidth, theHeight};
    info.iSizeInTwips = TSize{kWidth * kTwipsPerInch / kPixelsPerInch, theHeight * kTwipsPerInch / kPixelsPerInch};
    info.iIsMono = EFalse;
    info.iIsPalettized = EFalse;
    info.iBitsPerPixel = 32;
    // Kernel addresses are the last 2 GB, so the reader gets this one back by widening the TInt.
    info.iVideoAddress = static_cast<TInt>(reinterpret_cast<T_IntPtr>(thePicture.Address()));
    info.iOffsetToFirstPixel = 0;
    info.iOffsetBetweenLines = kLineBytes;
    info.iIsPixelOrderRGB = ETrue;
    info.iIsPixelOrderLandscape = EFalse;
    info.iDisplayMode = 0;
    return info;
}

TBool Allowed(TCapability capability) {
    return Kern::CurrentThreadHasCapability(capability, __PLATSEC_DIAGNOSTIC_STRING("Checked by the screen's HAL function"));
}

TInt HalFunction(TAny*, TInt function, TAny* a1, TAny* a2) {
    switch (function) {
    case EDisplayHalScreenInfo: {
        TScreenInfoV01 info;
        info.iWindowHandleValid = EFalse;
        info.iWindowHandle = nullptr;
        info.iScreenAddressValid = ETrue;
        info.iScreenAddress = thePicture.Address();
        info.iScreenSize = TSize{kWidth, theHeight};
        return GiveInfo(a1, info);
    }
    case EDisplayHalWsRegisterSwitchOnScreenHandling:
        return KErrNone;
    case EDisplayHalWsSwitchOnScreen:
        theScreenIsOn = ETrue;
        return KErrNone;
    case EDisplayHalSetState:
        if (!Allowed(ECapabilityPowerMgmt)) {
            return KErrPermissionDenied;
        }
        theScreenIsOn = Number(a1) != 0;
        return KErrNone;
    case EDisplayHalState:
        return Give(a1, theScreenIsOn);
    case EDisplayHalColors:
        return Give(a1, kColours);
    case EDisplayHalModeCount:
        return Give(a1, kModes);
    case EDisplayHalMode:
        return Give(a1, 0);
    case EDisplayHalSetMode:
        if (!Allowed(ECapabilityMultimediaDD)) {
            return KErrPermissionDenied;
        }
        return Number(a1) == 0 ? KErrNone : KErrArgument;
    case EDisplayHalCurrentModeInfo:
        return GiveInfo(a1, VideoInfo());
    case EDisplayHalSpecifiedModeInfo: {
        TInt mode;
        kumemget32(&mode, a1, sizeof(mode));
        return mode == 0 ? GiveInfo(a2, VideoInfo()) : KErrArgument;
    }
    case EDisplayHalSecure:
        return Give(a1, EFalse);
    default:
        return KErrNotSupported;
    }
}

// Tells QEMU where the picture is.
TInt Show() {
    virt::DeviceMemory memory;
    const TInt r = memory.Create(virt::kFwCfgWriteSize, virt::kDeviceMemoryAttributes);
    if (r != KErrNone) {
        return r;
    }
    auto& settings = *reinterpret_cast<Settings*>(memory.Address());
    settings.address = __builtin_bswap64(thePicture.Physical());
    settings.format = __builtin_bswap32(kFormatXrgb8888);
    settings.flags = 0;
    settings.width = __builtin_bswap32(kWidth);
    settings.height = __builtin_bswap32(theHeight);
    settings.lineBytes = __builtin_bswap32(kLineBytes);
    const bool done = virt::FwCfgWrite(kSettingsFile, memory.Address(), memory.Physical(), sizeof(settings));
    memory.Close();
    return done ? KErrNone : KErrHardwareNotAvailable;
}

TInt StartScreen() {
    if (virt::FwCfgRead(kSettingsFile, nullptr, 0) != static_cast<TInt>(sizeof(Settings))) {
        return KErrNone;                            // QEMU has no ramfb
    }
    theHeight = virt::ScreenHeight();
    // Programs draw in the picture themselves, as on Symbian's boards.
    TInt r = thePicture.Create(kLineBytes * theHeight, EMapAttrUserRw | EMapAttrCachedMax);
    if (r == KErrNone) {
        r = Show();
    }
    if (r == KErrNone) {
        r = Kern::AddHalEntry(EHalGroupDisplay, &HalFunction, nullptr);
    }
    return r;
}

}  // namespace

DECLARE_STANDARD_EXTENSION() {
    NKern::ThreadEnterCS();
    const TInt r = StartScreen();
    NKern::ThreadLeaveCS();
    return r;
}
