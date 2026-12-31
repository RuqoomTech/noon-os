// Symbian's library for pictures in the memory of a graphics chip, where there is no such chip
// (ADR 0047). The drawing code links to it; every attempt to open it says "not supported".
// Its header is the original: graphicsresourceinterface.

#include <sgresource/sgimage.h>

EXPORT_C TInt RSgDriver::Open() { return KErrNotSupported; }

EXPORT_C void RSgDriver::Close() {}

EXPORT_C TInt RSgDriver::GetInterface(TUid, TAny*& aInterfacePtr) const {
    aInterfacePtr = nullptr;
    return KErrBadHandle;                       // as for a driver that is not open
}

EXPORT_C TVersion RSgDriver::Version() { return TVersion(1, 1, 0); }

EXPORT_C TInt RSgDrawable::Open(TSgDrawableId, const TSgAttributeArrayBase*) { return KErrNotSupported; }

EXPORT_C void RSgDrawable::Close() {}

EXPORT_C TSgDrawableId RSgDrawable::Id() const { return KSgNullDrawableId; }

EXPORT_C TUid RSgDrawable::DrawableType() const { return KNullUid; }

EXPORT_C TInt RSgDrawable::GetInterface(TUid, TAny*& aInterfacePtr) const {
    aInterfacePtr = nullptr;
    return KErrBadHandle;
}

EXPORT_C TInt RSgImage::Create(const TSgImageInfo&, const TAny*, TInt, const TSgAttributeArrayBase*) {
    return KErrNotSupported;
}

EXPORT_C TInt RSgImage::Create(const TSgImageInfo&, const RSgImage&, const TSgAttributeArrayBase*) {
    return KErrNotSupported;
}

EXPORT_C TInt RSgImage::GetInfo(TSgImageInfo&) const { return KErrBadHandle; }

EXPORT_C TInt RSgImage::GetAttribute(TUid, TInt&) const { return KErrBadHandle; }

EXPORT_C TInt RSgImage::GetPixelFormats(TUint32, RArray<TInt>&, const TSgAttributeArrayBase*) {
    return KErrNotSupported;
}
