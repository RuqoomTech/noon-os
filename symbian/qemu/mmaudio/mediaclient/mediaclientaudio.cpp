// Symbian's library for playing sounds, where there is no sound. The app framework links to it for
// key clicks and alerts. A tone is prepared and played in silence, as with the volume at zero, because
// Avkon's key-sound server needs a tone player to start. An attempt to make a player of recordings
// leaves with "not supported", which its callers accept. Its headers are the originals:
// mdaaudiotoneplayer.h, mdaaudiosampleplayer.h.

#include <mdaaudiosampleplayer.h>
#include <mdaaudiotoneplayer.h>
#include <mda/client/utility.h>

EXPORT_C CMdaServer* CMdaServer::NewL() { return new(ELeave) CMdaServer; }

EXPORT_C CMdaServer::~CMdaServer() {}

EXPORT_C void CMdaServer::AddListenerL(MMdaObjectEventListener&) { User::Leave(KErrNotSupported); }

EXPORT_C void CMdaServer::RemoveListener(MMdaObjectEventListener&) {}

// --- Tones -------------------------------------------------------------------------
// What a tone player keeps. The observer hears of each step from the active scheduler, as with real
// sound, and may delete the player in that call: nothing here is used after it.
class CMMFMdaAudioToneUtility : public CActive {
public:
    explicit CMMFMdaAudioToneUtility(MMdaAudioToneObserver& aObserver) : CActive(EPriorityStandard), iObserver(aObserver) {
        CActiveScheduler::Add(this);
    }
    ~CMMFMdaAudioToneUtility() override { Cancel(); }
    void Start(TMdaAudioToneUtilityState aNext) {
        Cancel();
        iNext = aNext;
        iStatus = KRequestPending;
        SetActive();
        TRequestStatus* status = &iStatus;
        User::RequestComplete(status, KErrNone);
    }

    TMdaAudioToneUtilityState iState = EMdaAudioToneUtilityNotReady;
    TInt iVolume = 0;
    TInt iBalance = KMMFBalanceCenter;
    MMdaAudioTonePlayStartObserver* iStartObserver = nullptr;

private:
    void DoCancel() override {}
    void RunL() override {
        const TBool played = iState == EMdaAudioToneUtilityPlaying;
        iState = iNext;
        if (played) iObserver.MatoPlayComplete(KErrNone);
        else iObserver.MatoPrepareComplete(KErrNone);
    }

    MMdaAudioToneObserver& iObserver;
    TMdaAudioToneUtilityState iNext = EMdaAudioToneUtilityNotReady;
};

static constexpr TInt KToneMaxVolume = 10;  // a phone's volume has ten steps in S60

EXPORT_C CMdaAudioToneUtility* CMdaAudioToneUtility::NewL(MMdaAudioToneObserver& aObserver, CMdaServer*) {
    auto* self = new(ELeave) CMdaAudioToneUtility;
    CleanupStack::PushL(self);
    self->iProperties = new(ELeave) CMMFMdaAudioToneUtility(aObserver);
    CleanupStack::Pop(self);
    return self;
}

EXPORT_C CMdaAudioToneUtility* CMdaAudioToneUtility::NewL(MMdaAudioToneObserver& aObserver, CMdaServer* aServer, TInt, TInt) {
    return NewL(aObserver, aServer);
}

CMdaAudioToneUtility::~CMdaAudioToneUtility() { delete iProperties; }

TMdaAudioToneUtilityState CMdaAudioToneUtility::State() { return iProperties->iState; }
TInt CMdaAudioToneUtility::MaxVolume() { return KToneMaxVolume; }
TInt CMdaAudioToneUtility::Volume() { return iProperties->iVolume; }
void CMdaAudioToneUtility::SetVolume(TInt aVolume) { iProperties->iVolume = Min(Max(aVolume, 0), KToneMaxVolume); }
void CMdaAudioToneUtility::SetPriority(TInt, TInt) {}
void CMdaAudioToneUtility::SetDTMFLengths(TTimeIntervalMicroSeconds32, TTimeIntervalMicroSeconds32, TTimeIntervalMicroSeconds32) {}
void CMdaAudioToneUtility::SetRepeats(TInt, const TTimeIntervalMicroSeconds&) {}
void CMdaAudioToneUtility::SetVolumeRamp(const TTimeIntervalMicroSeconds&) {}
TInt CMdaAudioToneUtility::FixedSequenceCount() { return 0; }
const TDesC& CMdaAudioToneUtility::FixedSequenceName(TInt) { return KNullDesC; }

void CMdaAudioToneUtility::PrepareToPlayTone(TInt, const TTimeIntervalMicroSeconds&) {
    CancelPlay();
    iProperties->iState = EMdaAudioToneUtilityNotReady;
    iProperties->Start(EMdaAudioToneUtilityPrepared);
}
void CMdaAudioToneUtility::PrepareToPlayDTMFString(const TDesC&) { PrepareToPlayTone(0, 0); }
void CMdaAudioToneUtility::PrepareToPlayDesSequence(const TDesC8&) { PrepareToPlayTone(0, 0); }
void CMdaAudioToneUtility::PrepareToPlayFileSequence(const TDesC&) { PrepareToPlayTone(0, 0); }
void CMdaAudioToneUtility::PrepareToPlayFixedSequence(TInt) { PrepareToPlayTone(0, 0); }
EXPORT_C void CMdaAudioToneUtility::PrepareToPlayDualTone(TInt, TInt, const TTimeIntervalMicroSeconds&) { PrepareToPlayTone(0, 0); }
EXPORT_C void CMdaAudioToneUtility::PrepareToPlayFileSequence(RFile&) { PrepareToPlayTone(0, 0); }

void CMdaAudioToneUtility::CancelPrepare() {
    if (iProperties->iState == EMdaAudioToneUtilityNotReady) iProperties->Cancel();
}

void CMdaAudioToneUtility::Play() {
    if (iProperties->iState != EMdaAudioToneUtilityPrepared) return;
    iProperties->iState = EMdaAudioToneUtilityPlaying;
    iProperties->Start(EMdaAudioToneUtilityPrepared);
    if (iProperties->iStartObserver) iProperties->iStartObserver->MatoPlayStarted(KErrNone);
}

void CMdaAudioToneUtility::CancelPlay() {
    if (iProperties->iState != EMdaAudioToneUtilityPlaying) return;
    iProperties->Cancel();
    iProperties->iState = EMdaAudioToneUtilityPrepared;
}

EXPORT_C TInt CMdaAudioToneUtility::Pause() { return KErrNotSupported; }
EXPORT_C TInt CMdaAudioToneUtility::Resume() { return KErrNotSupported; }
EXPORT_C void CMdaAudioToneUtility::SetBalanceL(TInt aBalance) { iProperties->iBalance = aBalance; }
EXPORT_C TInt CMdaAudioToneUtility::GetBalanceL() { return iProperties->iBalance; }
EXPORT_C TAny* CMdaAudioToneUtility::CustomInterface(TUid) { return nullptr; }
EXPORT_C void CMdaAudioToneUtility::RegisterPlayStartCallback(MMdaAudioTonePlayStartObserver& aObserver) {
    iProperties->iStartObserver = &aObserver;
}

// --- Recordings --------------------------------------------------------------------
EXPORT_C CMdaAudioPlayerUtility* CMdaAudioPlayerUtility::NewFilePlayerL(const TDesC&, MMdaAudioPlayerCallback&,
                                                                        TInt, TInt, CMdaServer*) {
    User::Leave(KErrNotSupported);
    return nullptr;
}

EXPORT_C CMdaAudioPlayerUtility* CMdaAudioPlayerUtility::NewL(MMdaAudioPlayerCallback&, TInt, TInt) {
    User::Leave(KErrNotSupported);
    return nullptr;
}

EXPORT_C CMdaAudioPlayerUtility* CMdaAudioPlayerUtility::NewDesPlayerReadOnlyL(const TDesC8&, MMdaAudioPlayerCallback&,
                                                                               TInt, TInt, CMdaServer*) {
    User::Leave(KErrNotSupported);
    return nullptr;
}

// No player is ever made, so nothing reaches the functions below.

EXPORT_C void CMdaAudioPlayerUtility::OpenFileL(const RFile&) { User::Leave(KErrNotSupported); }

EXPORT_C TInt CMdaAudioPlayerUtility::Pause() { return KErrNotSupported; }

EXPORT_C TInt CMdaAudioPlayerUtility::GetPosition(TTimeIntervalMicroSeconds&) { return KErrNotSupported; }

EXPORT_C void CMdaAudioPlayerUtility::SetPosition(const TTimeIntervalMicroSeconds&) {}
