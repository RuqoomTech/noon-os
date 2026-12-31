// S60's way to the phone, where there is no phone. Avkon asks it whether typed digits are an
// emergency number: here none is (ADR 0007). Its header is the original: cphcltemergencycall.h.

#include <cphcltemergencycall.h>

CPhCltEmergencyCall::CPhCltEmergencyCall(MPhCltEmergencyCallObserver* aObserver)
    : CActive(EPriorityStandard), iObserver(aObserver) {}

EXPORT_C TInt CPhCltEmergencyCall::IsEmergencyPhoneNumber(const TDesC&, TBool& aIsEmergencyNumber) {
    aIsEmergencyNumber = EFalse;
    return KErrNone;
}

EXPORT_C TInt CPhCltEmergencyCall::FindEmergencyPhoneNumber(TDes&, TBool& aIsEmergencyNumber) {
    aIsEmergencyNumber = EFalse;
    return KErrNone;
}

EXPORT_C TInt CPhCltEmergencyCall::IsEmergencyPhoneNumber(const TDesC&, TDes&, TBool& aIsEmergencyNumber) {
    aIsEmergencyNumber = EFalse;
    return KErrNone;
}

namespace {

class CNoEmergencyCall : public CPhCltEmergencyCall {
public:
    explicit CNoEmergencyCall(MPhCltEmergencyCallObserver* aObserver) : CPhCltEmergencyCall(aObserver) {}

    TInt IsEmergencyPhoneNumber(const TDesC& aNumber, TBool& aIsEmergencyNumber) override {
        return CPhCltEmergencyCall::IsEmergencyPhoneNumber(aNumber, aIsEmergencyNumber);
    }
    TInt FindEmergencyPhoneNumber(TDes& aNumber, TBool& aIsEmergencyNumber) override {
        return CPhCltEmergencyCall::FindEmergencyPhoneNumber(aNumber, aIsEmergencyNumber);
    }
    TInt IsEmergencyPhoneNumber(const TDesC& aNumber, TDes& aMatched, TBool& aIsEmergencyNumber) override {
        return CPhCltEmergencyCall::IsEmergencyPhoneNumber(aNumber, aMatched, aIsEmergencyNumber);
    }
    void DialEmergencyCallL(const TDesC&) override { User::Leave(KErrNotSupported); }

private:
    void RunL() override {}
    void DoCancel() override {}
};

} // namespace

EXPORT_C CPhCltEmergencyCall* CPhCltEmergencyCall::NewL(MPhCltEmergencyCallObserver* aObserver) {
    return new(ELeave) CNoEmergencyCall(aObserver);
}
