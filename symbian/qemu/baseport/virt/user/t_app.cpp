// Starts the servers of the app framework, lists the apps, and starts one by its name: run.py app.
// On a phone, Symbian's eiksrvs.exe and the home screen do this.

#include <apacmdln.h>
#include <apadef.h>
#include <apgcli.h>
#include <domainmanager.h>
#include <e32base.h>
#include <e32debug.h>
#include <ssm/ssmstate.h>
#include <viewclipartner.h>
#include <vwsappst.h>

namespace {

_LIT(kWanted, "Hello");

/** Starts an app when the view server needs one of its views. */
class AppStarter : public MVwsAppStarter {
public:
    void StartAppL(TUid uid, TThreadId& thread) override {
        RApaLsSession apps;
        User::LeaveIfError(apps.Connect());
        TApaAppInfo info;
        TInt r = apps.GetAppInfo(info, uid);
        if (r == KErrNone) {
            TRAP(r, StartL(apps, info, thread));
        }
        apps.Close();
        User::LeaveIfError(r);
    }

    static void StartL(RApaLsSession& apps, const TApaAppInfo& info, TThreadId& thread) {
        CApaCommandLine* const command = CApaCommandLine::NewLC();
        command->SetExecutableNameL(info.iFullName);
        command->SetCommandL(EApaCommandRun);
        User::LeaveIfError(apps.StartApp(*command, thread));
        CleanupStack::PopAndDestroy(command);
    }
};

void StartServerL(const TDesC& name) {
    RProcess server;
    User::LeaveIfError(server.Create(name, KNullDesC));
    TRequestStatus started;
    server.Rendezvous(started);
    server.Resume();
    User::WaitForRequest(started);
    server.Close();
    User::LeaveIfError(started.Int());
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

void MainL() {
    SetStateNormalL();
    RDebug::Printf("System state normal");
    auto* const starter = new (ELeave) AppStarter;      // the view server's, for as long as it lives
    User::LeaveIfError(CVwsSessionWrapper::StartViewServer(*starter));
    RDebug::Printf("View server started");
    StartServerL(_L("apsexe.exe"));
    RDebug::Printf("App server started");

    RApaLsSession apps;
    User::LeaveIfError(apps.Connect());
    TRequestStatus listed;
    apps.RegisterListPopulationCompleteObserver(listed);
    User::WaitForRequest(listed);
    User::LeaveIfError(apps.GetAllApps());
    TApaAppInfo info;
    TApaAppInfo wanted;
    while (apps.GetNextApp(info) == KErrNone) {
        TBuf8<KMaxFileName> name;
        name.Copy(info.iFullName);
        TBuf8<KMaxFileName> caption;
        caption.Copy(info.iCaption);
        RDebug::Printf("App %08x \"%S\": %S", info.iUid.iUid, &caption, &name);
        if (info.iCaption == kWanted) {
            wanted = info;
        }
    }
    if (wanted.iUid == KNullUid) {
        User::Leave(KErrNotFound);
    }

    TThreadId id;
    AppStarter::StartL(apps, wanted, id);
    RThread app;
    User::LeaveIfError(app.Open(id));
    TRequestStatus ended;
    app.Logon(ended);
    User::WaitForRequest(ended);
    TBuf8<KMaxExitCategoryName> category;
    category.Copy(app.ExitCategory());
    RDebug::Printf("App ended: %d %S %d", app.ExitType(), &category, app.ExitReason());
    app.Close();
    apps.Close();
}

}  // namespace

TInt E32Main() {
    CTrapCleanup* const cleanup = CTrapCleanup::New();
    TRAPD(r, MainL());
    if (r != KErrNone) {
        RDebug::Printf("t_app: %d", r);
    }
    delete cleanup;
    return r;
}
