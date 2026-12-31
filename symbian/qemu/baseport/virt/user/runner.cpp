// Runs one of the test programs, and says how it ended: run.py e32test. The file server starts it
// as the first program, estart.exe. Drive C: is QEMU's virtual disk, or without it a new disk in
// memory.

#include <hal.h>
#include <e32base.h>
#include <e32debug.h>
#include <e32hal.h>
#include <e32power.h>
#include <e32property.h>
#include <e32svr.h>
#include <f32file.h>
#include <f32file_private.h>
#include <u32hal.h>

#include "options.h"

namespace {

void Run(const TDesC& program, const TDesC& commandLine) {
    TBuf8<virt::kOptionSize> name;
    name.Copy(program);
    RProcess process;
    TInt r = process.Create(program, commandLine);
    if (r != KErrNone) {
        RDebug::Printf("Program %S: it does not start (%d)", &name, r);
        return;
    }
    TRequestStatus status;
    process.Logon(status);
    const TUint32 start = User::NTickCount();
    process.Resume();
    User::WaitForRequest(status);
    const TInt ms = static_cast<TInt>(User::NTickCount() - start);  // one a millisecond
    const TExitType type = process.ExitType();
    TBuf8<KMaxExitCategoryName> category;
    category.Copy(process.ExitCategory());
    r = process.ExitReason();
    process.Close();
    if (type == EExitKill && r == KErrNone) {
        RDebug::Printf("Program %S: it ended well, %d ms", &name, ms);
    } else {
        RDebug::Printf("Program %S: %s %S %d", &name, type == EExitPanic ? "panic" : "it ended with", &category, r);
    }
}

// As TFSStartup of Symbian's estart.cpp does it for each of its drives.
TInt MakeDriveC() {
    // Local drive 0 is QEMU's virtual disk, 1 the one in memory: variantmediadef.h.
    TDriveInfoV1Buf drives;
    UserHal::DriveInfo(drives);
    const TInt disk = drives().iRegisteredDriveBitmask & 1 ? 0 : 1;
    RFs fs;
    TInt r = fs.Connect();
    if (r != KErrNone) {
        return r;
    }
    TLocalDriveMappingInfoBuf buf;
    TLocalDriveMappingInfo& mapping = buf();
    for (TInt i = 0; i < KMaxLocalDrives; ++i) {
        mapping.iDriveMapping[i] = i == disk ? static_cast<TInt>(EDriveC) : -1;
    }
    mapping.iOperation = TLocalDriveMappingInfo::EWriteMappingsAndSet;
    r = fs.SetLocalDriveMapping(buf);
    if (r == KErrNone) {
        r = fs.AddFileSystem(_L("EFAT32"));
    }
    if (r == KErrNone) {
        r = fs.MountFileSystem(_L("FAT"), EDriveC);
    }
    if (r == KErrCorrupt) {                     // it has no file system yet
        RFormat format;
        TInt left;
        r = format.Open(fs, _L("C:"), EHighDensity, left);
        while (r == KErrNone && left) {
            r = format.Next(left);
        }
        format.Close();
    }
    TRequestStatus status;
    fs.StartupInitComplete(status);             // the loader looks for programs on C: from here
    User::WaitForRequest(status);
    fs.Close();
    return r;
}

// The window server, in a ROM that has one. Without -NOSHELL it would start a program of its own.
void StartWindows() {
    RProcess server;
    TInt r = server.Create(_L("z:\\sys\\bin\\ewsrv.exe"), _L("-NOSHELL"));
    if (r == KErrNotFound) {
        return;
    }
    if (r == KErrNone) {
        TRequestStatus status;
        server.Rendezvous(status);
        server.Resume();
        User::WaitForRequest(status);
        r = server.ExitType() == EExitPending ? status.Int() : KErrDied;
        server.Close();
    }
    if (r != KErrNone) {
        RDebug::Printf("The window server does not start (%d)", r);
    }
}

}  // namespace

TInt E32Main() {
    UserSvr::LocalePropertiesSetDefaults();     // a start-up program does this (Symbian's estart.cpp)
    TInt drive;
    HAL::Get(HAL::ESystemDrive, drive);         // the first use defines all attributes, which needs WriteDeviceData
    if (const TInt error = MakeDriveC()) {
        RDebug::Printf("There is no drive C: (%d)", error);
    }
    StartWindows();
    TBuf8<virt::kOptionSize> option;
    const TInt r = RProperty::Get(virt::kOptions, virt::EOptionTest, option);
    if (r == KErrNone) {
        TBuf<virt::kOptionSize> text;
        text.Copy(option);
        const TInt space = text.Locate(' ');
        Run(space < 0 ? TPtrC(text) : text.Left(space), space < 0 ? TPtrC() : text.Mid(space + 1));
    } else {
        RDebug::Printf("Nothing to run (%d)", r);
    }
    // A test may have told the power manager not to switch off (t_suser does).
    UserSvr::HalFunction(EHalGroupPower, EPowerHalPowerManagerTestMode, nullptr, nullptr);
    Power::EnableWakeupEvents(EPwOff);
    return Power::PowerDown();
}
