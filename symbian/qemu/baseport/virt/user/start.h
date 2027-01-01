// What a program that starts the system does first: t_avkon.cpp and t_home.cpp. On a phone, Symbian's
// state manager does this, from its own start-up lists.

#ifndef START_H
#define START_H

#include <domainmanager.h>
#include <e32base.h>
#include <e32debug.h>
#include <f32file.h>
#include <ssm/ssmstate.h>

/** Waits until the server is ready. A program that only prepares something may have ended by then. */
inline void StartServerL(const TDesC& name) {
    RProcess server;
    User::LeaveIfError(server.Create(name, KNullDesC));
    TRequestStatus started;
    server.Rendezvous(started);
    server.Resume();
    User::WaitForRequest(started);
    TBuf8<KMaxFileName> text;
    text.Copy(name);
    RDebug::Printf("Started %S: %d", &text, started.Int());
    const bool failed = server.ExitType() != EExitPending && (server.ExitType() != EExitKill || server.ExitReason() != KErrNone);
    server.Close();
    User::LeaveIfError(failed ? KErrDied : started.Int());
}

/** Tells every program that the system has started, as Symbian's state manager does (ssmserver.exe). */
inline void SetStateNormalL() {
    User::LeaveIfError(RDmDomainManager::AddDomainHierarchy(KDmHierarchyIdStartup));
    RDmDomainManager manager;
    User::LeaveIfError(manager.Connect(KDmHierarchyIdStartup));
    TRequestStatus status;
    manager.RequestSystemTransition(TSsmState(ESsmNormal, KSsmAnySubState).Int(), ETraverseDefault, status);
    User::WaitForRequest(status);
    manager.Close();
    User::LeaveIfError(status.Int());
}

#endif
