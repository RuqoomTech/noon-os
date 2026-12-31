// Symbian's library for playing sounds, where there is no sound. The app framework links to it for
// key clicks and alerts; every attempt to make a player leaves with "not supported", which its
// callers accept. Its headers are the originals: mdaaudiotoneplayer.h, mdaaudiosampleplayer.h.

#include <mdaaudiosampleplayer.h>
#include <mdaaudiotoneplayer.h>
#include <mda/client/utility.h>

EXPORT_C CMdaServer* CMdaServer::NewL() { return new(ELeave) CMdaServer; }

EXPORT_C CMdaServer::~CMdaServer() {}

EXPORT_C void CMdaServer::AddListenerL(MMdaObjectEventListener&) { User::Leave(KErrNotSupported); }

EXPORT_C void CMdaServer::RemoveListener(MMdaObjectEventListener&) {}

EXPORT_C CMdaAudioToneUtility* CMdaAudioToneUtility::NewL(MMdaAudioToneObserver&, CMdaServer*) {
    User::Leave(KErrNotSupported);
    return nullptr;
}

EXPORT_C CMdaAudioToneUtility* CMdaAudioToneUtility::NewL(MMdaAudioToneObserver&, CMdaServer*, TInt, TInt) {
    User::Leave(KErrNotSupported);
    return nullptr;
}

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
