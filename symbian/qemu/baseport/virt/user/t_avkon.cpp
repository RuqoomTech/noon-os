// Starts the servers of the app framework and of Avkon, in the order of Symbian's own start-up
// lists, and then an app: run.py avkon. On a phone, Symbian's state manager and home screen do this.

#include <AknCapServerClient.h>
#include <apacmdln.h>
#include <apgcli.h>
#include <domainmanager.h>
#include <f32file.h>
#include <e32base.h>
#include <e32debug.h>
#include <ssm/ssmstate.h>

namespace {

void StartServerL(const TDesC& name) {
    RProcess server;
    User::LeaveIfError(server.Create(name, KNullDesC));
    TRequestStatus started;
    server.Rendezvous(started);
    server.Resume();
    User::WaitForRequest(started);
    TBuf8<KMaxFileName> text;
    text.Copy(name);
    RDebug::Printf("Started %S: %d", &text, started.Int());
    const bool ended = server.ExitType() != EExitPending;
    server.Close();
    User::LeaveIfError(ended ? KErrDied : started.Int());
}

/** Tells every program that the system has started, as Symbian's state manager does (ssmserver.exe). */
void SetStateNormalL() {
    User::LeaveIfError(RDmDomainManager::AddDomainHierarchy(KDmHierarchyIdStartup));
    RDmDomainManager manager;
    User::LeaveIfError(manager.Connect(KDmHierarchyIdStartup));
    TRequestStatus status;
    manager.RequestSystemTransition(TSsmState(ESsmNormal, KSsmAnySubState).Int(), ETraverseDefault, status);
    User::WaitForRequest(status);
    manager.Close();
    User::LeaveIfError(status.Int());
}

/** S60's test apps read their version from a file on C: that their installer puts there. */
void WriteTestVersionL() {
    RFs files;
    User::LeaveIfError(files.Connect());
    CleanupClosePushL(files);
    files.MkDir(_L("c:\\BCTestLog\\"));
    RFile file;
    User::LeaveIfError(file.Replace(files, _L("c:\\BCTestLog\\release_note.txt"), EFileWrite));
    const TInt written = file.Write(_L8("50.9.6\r\n"));
    file.Close();
    User::LeaveIfError(written);
    CleanupStack::PopAndDestroy();
}

/** Starts an app through the app server, as the menu of a phone does, and waits until it is closed. */
void RunAppL(const TDesC& name) {
    RApaLsSession apps;
    User::LeaveIfError(apps.Connect());
    CleanupClosePushL(apps);
    CApaCommandLine* const line = CApaCommandLine::NewLC();
    line->SetExecutableNameL(name);
    TThreadId id;
    User::LeaveIfError(apps.StartApp(*line, id));
    RThread app;
    User::LeaveIfError(app.Open(id));
    TRequestStatus ended;
    app.Logon(ended);
    User::WaitForRequest(ended);
    TBuf8<KMaxFileName> text;
    text.Copy(name);
    RDebug::Printf("Closed %S: %d", &text, ended.Int());
    app.Close();
    CleanupStack::PopAndDestroy(2);
}

void MainL() {
    StartServerL(_L("ssmutilsrv.exe"));  // the alarm server asks it to wake the phone
    SetStateNormalL();
    StartServerL(_L("eiksrvs.exe"));    // it starts the view server and the app server too
    RAknUiServer::StartAknCapserverL();  // through the app server, as it is an app; the one for notes starts when needed
    RDebug::Printf("Avkon started");
    WriteTestVersionL();
    for (;;) {
        RunAppL(_L("bctestlist.exe"));
        RunAppL(_L("bctestnote.exe"));
    }
}

}  // namespace

TInt E32Main() {
    CTrapCleanup* const cleanup = CTrapCleanup::New();
    TRAPD(r, MainL());
    if (r != KErrNone) {
        RDebug::Printf("t_avkon: %d", r);
        User::WaitForAnyRequest();  // or the window server starts this again
    }
    delete cleanup;
    return r;
}
