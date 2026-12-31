// Nokia's helper for protected content (DRM), where no content is protected. The skin server asks it
// about every theme and wallpaper; the answers here are those the real one gave for a plain file.
// Its header is the original: DRMHelper.h. Only what the system calls is here (ADR 0007).

#include <DRMHelper.h>

// The class holds a session with the real helper's server. It is never opened.
RDRMHelper::RDRMHelper() {}

CDRMHelper::CDRMHelper() {}

EXPORT_C CDRMHelper* CDRMHelper::NewL() { return new(ELeave) CDRMHelper; }

EXPORT_C CDRMHelper::~CDRMHelper() {}

void CDRMHelper::HandleServerAppExit(TInt) {}

EXPORT_C TInt CDRMHelper::SetAutomatedType(TDRMHelperAutomatedType) { return KErrNone; }

EXPORT_C TInt CDRMHelper::CanSetAutomated(const TDesC&, TBool& aValue) {
    aValue = ETrue;
    return KErrNone;
}

EXPORT_C TInt CDRMHelper::SetAutomatedSilent(const TDesC&, TBool) { return KErrNone; }

EXPORT_C TInt CDRMHelper::RemoveAutomated(const TDesC8&) { return KErrNone; }

EXPORT_C TInt CDRMHelper::CheckRightsAmountL(const TDesC8&, TInt, TInt) { return KErrNone; }

EXPORT_C TInt CDRMHelper::ConsumeFile2(const TDesC&, TUint32, TDRMHelperConsumeAction) { return KErrNone; }

EXPORT_C TInt CDRMHelper::ConsumeFile2(RFile&, TUint32, TDRMHelperConsumeAction) { return KErrNone; }

// Callers take this error as "the file is not protected".
EXPORT_C void CDRMHelper::GetRightsDetailsL(const TDesC&, TUint32, TBool&, TBool&, CDRMHelperRightsConstraints*&,
                                            CDRMHelperRightsConstraints*&, CDRMHelperRightsConstraints*&,
                                            CDRMHelperRightsConstraints*&) {
    User::Leave(KErrArgument);
}

// Nothing makes one of these, as GetRightsDetailsL always leaves.
EXPORT_C CDRMHelperRightsConstraints::~CDRMHelperRightsConstraints() {}

EXPORT_C TBool CDRMHelperRightsConstraints::FullRights() { return ETrue; }

EXPORT_C void CDRMHelperRightsConstraints::GetCountersL(TUint32&, TUint32&) { User::Leave(KErrNotFound); }
