// Draws on the whole screen: run.py screen. That compares a picture taken by QEMU.

#include <e32base.h>
#include <e32debug.h>
#include <e32svr.h>
#include <hal.h>
#include <u32hal.h>
#include <videodriver.h>

TInt E32Main() {
    TVideoInfoV01Buf buf;
    const TInt r = UserSvr::HalFunction(EHalGroupDisplay, EDisplayHalCurrentModeInfo, &buf, nullptr);
    if (r != KErrNone) {
        RDebug::Printf("There is no screen (%d)", r);
        return r;
    }
    const TVideoInfoV01& info = buf();
    TInt width = 0;
    TInt height = 0;
    HAL::Get(HAL::EDisplayXPixels, width);
    HAL::Get(HAL::EDisplayYPixels, height);
    RDebug::Printf("Screen %d x %d, %d bits, %d x %d twips", width, height, info.iBitsPerPixel,
                   info.iSizeInTwips.iWidth, info.iSizeInTwips.iHeight);
    // The address is in 32 bits, and widening gives all of it: lcd.cpp.
    auto* line = reinterpret_cast<TUint8*>(static_cast<T_IntPtr>(info.iVideoAddress)) + info.iOffsetToFirstPixel;
    for (TInt y = 0; y < height; ++y, line += info.iOffsetBetweenLines) {
        auto* const pixels = reinterpret_cast<TUint32*>(line);
        for (TInt x = 0; x < width; ++x) {      // every pixel has a colour of its own
            const TUint32 red = x & 0xFF;
            const TUint32 green = y & 0xFF;
            const TUint32 blue = (x >> 8) << 4 | y >> 8;
            pixels[x] = red << 16 | green << 8 | blue;
        }
    }
    RDebug::Printf("Ready");
    User::After(60000000);                      // run.py ends it
    return KErrNone;
}
